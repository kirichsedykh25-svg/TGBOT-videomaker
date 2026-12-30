"""Один запрос в OpenAI Images API без кеша и платных повторов."""
from __future__ import annotations

import asyncio
import base64
import io
import json
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageDraw

_API = "https://api.openai.com/v1/images"
# 4K RGBA в PNG + base64 и заголовки JSON.
_MAX_RESPONSE = 48 * 1024 * 1024
_TIMEOUT = 300


class PhotoError(RuntimeError):
    """Только стабильный код: ответ OpenAI может содержать данные заказчика."""


def _png(image: Image.Image) -> bytes:
    buf = io.BytesIO()
    image.save(buf, "PNG")
    return buf.getvalue()


def _mask(size: tuple[int, int], strokes: list[dict]) -> bytes:
    # Координаты кисти нормированы по ВСЕМУ повёрнутому кадру, а не по окну.
    width, height = size
    alpha = Image.new("L", size, 255)
    draw = ImageDraw.Draw(alpha)
    for stroke in strokes:
        diameter = max(1, round(stroke["width"] * min(size)))
        points = [(round(x * (width - 1)), round(y * (height - 1))) for x, y in stroke["points"]]
        draw.line(points, fill=0, width=diameter, joint="curve")
        for x, y in (points[0], points[-1]):
            if diameter == 1:
                draw.point((x, y), fill=0)
            else:
                r = diameter // 2
                draw.ellipse((x - r, y - r, x - r + diameter - 1, y - r + diameter - 1), fill=0)
    mask = Image.new("RGBA", size)
    mask.putalpha(alpha)  # OpenAI перерисовывает прозрачные участки.
    return _png(mask)


def _edit_files(source: Path, strokes: list[dict]) -> dict[str, tuple[str, bytes, str]]:
    # edit-media уже применил EXIF и ограничил длинную сторону JPEG.
    from src.pipeline.reedit import MEDIA_SIDE

    with Image.open(source, formats=["JPEG"]) as image:
        if max(image.size) > MEDIA_SIDE:
            raise PhotoError("photo_input")
        # По контракту Images маска и вход должны совпадать и по формату, и по размеру.
        files = {"image[]": ("input.png", _png(image.convert("RGB")), "image/png")}
        if strokes:
            files["mask"] = ("mask.png", _mask(image.size, strokes), "image/png")
        return files


def _decode(body: bytearray, spec: dict) -> bytes:
    encoded = json.loads(body)["data"][0]["b64_json"]
    raw = base64.b64decode(encoded, validate=True)
    fmt = spec["output_format"].upper()
    with Image.open(io.BytesIO(raw), formats=[fmt]) as image:
        width, height = image.size
        if (max(image.size) > 3840 or not 655_360 <= width * height <= 8_294_400
                or max(image.size) > 3 * min(image.size) or width % 16 or height % 16
                or image.format != fmt or getattr(image, "is_animated", False)
                or spec["size"] not in ("auto", f"{width}x{height}")):
            raise PhotoError("photo_failed")
        image.load()  # проверяем не только заголовок; отдаём исходные байты без пересжатия
    return raw


def _failure(status: int, body: bytearray) -> PhotoError:
    try:
        code = json.loads(body)["error"]["code"]
    except (ValueError, KeyError, TypeError):
        code = None
    if code in ("moderation_blocked", "content_policy_violation", "safety_violations"):
        return PhotoError("photo_moderation")
    if status in (408, 504):
        return PhotoError("photo_timeout")
    if status in (401, 403, 404, 429) or status >= 500:
        return PhotoError("photo_unavailable")
    return PhotoError("photo_failed")


async def make_photo(
    spec: dict[str, Any], source: Path | None, *, api_key: str, model: str,
) -> bytes:
    """Возвращает проверенный оригинал. Внешние URL, ключи файлов и штрихи не отправляем."""
    if not api_key.strip() or not model.strip():
        raise PhotoError("photo_unavailable")
    fields = {k: spec[k] for k in ("prompt", "size", "quality", "output_format", "background")}
    fields.update(model=model.strip(), n=1)
    if spec["mode"] == "edit":
        if source is None:
            raise PhotoError("photo_input")
        try:
            files = await asyncio.to_thread(_edit_files, source, spec.get("strokes") or [])
        except (OSError, ValueError, Image.DecompressionBombError):
            raise PhotoError("photo_input") from None
        endpoint, params = "edits", {"data": fields, "files": files}
    elif spec["mode"] == "generate" and source is None:
        endpoint, params = "generations", {"json": fields}
    else:
        raise PhotoError("photo_input")

    headers = {"Authorization": "Bearer " + api_key.strip()}
    try:
        async with asyncio.timeout(_TIMEOUT), httpx.AsyncClient(
            timeout=httpx.Timeout(_TIMEOUT, connect=15), follow_redirects=False,
        ) as client, client.stream("POST", f"{_API}/{endpoint}", headers=headers, **params) as r:
            body = bytearray()
            async for chunk in r.aiter_bytes():
                if len(body) + len(chunk) > _MAX_RESPONSE:
                    raise PhotoError("photo_failed")
                body.extend(chunk)
            if not r.is_success:
                raise _failure(r.status_code, body)
        return await asyncio.to_thread(_decode, body, spec)
    except (TimeoutError, httpx.TimeoutException):
        raise PhotoError("photo_timeout") from None
    except httpx.HTTPError:
        raise PhotoError("photo_unavailable") from None
    except (OSError, ValueError, TypeError, KeyError, IndexError, Image.DecompressionBombError):
        raise PhotoError("photo_failed") from None
