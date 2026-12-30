"""Один запрос в OpenAI Images API без кеша и платных повторов."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageDraw

from src.core.photo_gallery import example_path
from src.db.models import Job, JobStatus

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
    from src.pipeline.picture import MEDIA_SIDE

    with Image.open(source, formats=["JPEG"]) as image:
        if max(image.size) > MEDIA_SIDE:
            raise PhotoError("photo_input")
        # По контракту Images маска и вход должны совпадать и по формату, и по размеру.
        files = {"image[]": ("input.png", _png(image.convert("RGB")), "image/png")}
        if strokes:
            files["mask"] = ("mask.png", _mask(image.size, strokes), "image/png")
        return files


def _reference_files(source: Path | None, spec: dict) -> list:
    # The mask belongs to the first image. Never resolve a client URL or path.
    parts = list(_edit_files(source, spec.get("strokes") or []).items()) if source else []
    if spec.get("reference"):
        with Image.open(example_path(spec["reference"]), formats=["WEBP"]) as ref:
            parts.append(("image[]", ("example.png", _png(ref.convert("RGB")), "image/png")))
    return parts


PHOTO_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


def result_extension(job: Job | None, retention_days: int) -> str | None:
    """The same expiry applies to previews, originals, resends and new renders."""
    if (job is None or getattr(job, "kind", None) != "photo" or job.status != JobStatus.DONE
            or job.files_purged_at is not None or not job.result_key):
        return None
    born = getattr(job, "finished_at", None) or job.created_at
    if retention_days > 0 and born and born + timedelta(days=retention_days) <= datetime.now(UTC):
        return None
    ext = Path(job.result_key).suffix[1:]
    return ext if ext in PHOTO_TYPES else None


def reusable_key(job: Job | None, user_id: int, retention_days: int) -> str | None:
    if job is None or job.user_id != user_id or not result_extension(job, retention_days):
        return None
    if not re.fullmatch(
        rf"results/[0-9]{{4}}/[0-9]{{2}}/[0-9]{{2}}/{re.escape(str(job.id))}/photo\.(png|jpg|webp)",
        job.result_key,
    ):
        return None
    return job.result_key


def check_input(path: Path, *, result: bool = False) -> None:
    """Bound memory before decoding either a normalized upload or an Images master."""
    from src.pipeline.picture import MEDIA_SIDE

    if path.stat().st_size > (_MAX_RESPONSE if result else 8 * 1024 * 1024):
        raise PhotoError("photo_input")
    formats = ["PNG", "JPEG", "WEBP"] if result else ["JPEG"]
    try:
        with Image.open(path, formats=formats) as image:
            if (max(image.size) > (3840 if result else MEDIA_SIDE)
                    or image.width * image.height > 8_294_400 or getattr(image, "is_animated", False)):
                raise PhotoError("photo_input")
            image.load()
    except (OSError, ValueError, Image.DecompressionBombError):
        raise PhotoError("photo_input") from None


def _studio_request(spec: dict, references: dict[str, Path]) -> tuple[str, list]:
    avatar = spec["mode"] == "avatar"
    if avatar and "subject" not in references:
        raise PhotoError("photo_input")
    if avatar:
        instructions = [
            ("Create an illustrated head-and-shoulders avatar with a centered face, "
             "keeping hair and features safely inside a circular crop. No camera or props.")
        ]
        if "style" not in references:
            instructions.append(
                "Use clean contours, detailed shading, a dark backdrop and green rim light."
            )
    else:
        instructions = [
            ("Create a realistic editorial photograph with a clear subject in the upper half. "
             "Leave uncluttered space below for a headline to be added later."),
            "Scene: " + spec["prompt"],
        ]
    files = []
    for role, description in (
        ("subject", ("Preserve this subject's identity, facial proportions, skin tone, hair "
                     "and distinguishing features.")),
        ("style", ("Use only the palette, lighting, composition and visual style. "
                   "Never copy this person's identity, objects, camera or lettering.")),
    ):
        path = references.get(role)
        if (role + "_key" in spec) != (path is not None):
            raise PhotoError("photo_input")
        if path is not None:
            check_input(path)
            files.append(("image[]", (role + ".jpg", path.read_bytes(), "image/jpeg")))
            instructions.append(f"Image {len(files)}: {role}. {description}")
    instructions.append("No text, lettering, logos or watermarks.")
    return "\n".join(instructions), files


def _decode(body: bytearray, spec: dict) -> bytes:
    data = json.loads(body)["data"]
    studio = spec["mode"] in ("avatar", "cover")
    if studio and len(data) != 1:
        raise PhotoError("photo_failed")
    encoded = data[0]["b64_json"]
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
        if (studio and image.has_transparency_data
                and image.convert("RGBA").getchannel("A").getextrema()[0] != 255):
            raise PhotoError("photo_failed")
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
    references: dict[str, Path] | None = None,
) -> bytes:
    """Возвращает проверенный оригинал. Внешние URL, ключи файлов и штрихи не отправляем."""
    if not api_key.strip() or not model.strip():
        raise PhotoError("photo_unavailable")
    fields = {k: spec[k] for k in ("prompt", "size", "quality", "output_format", "background")}
    fields.update(model=model.strip(), n=1)
    if spec["mode"] in ("avatar", "cover") and source is None:
        try:
            fields["prompt"], parts = await asyncio.to_thread(_studio_request, spec, references or {})
        except OSError:
            raise PhotoError("photo_input") from None
        if parts:
            endpoint, params = "edits", {"data": fields, "files": parts}
        else:
            endpoint, params = "generations", {"json": fields}
    elif spec["mode"] in ("generate", "edit") and (spec["mode"] == "edit" or spec.get("reference")):
        if (spec["mode"] == "edit") != (source is not None):
            raise PhotoError("photo_input")
        try:
            files = await asyncio.to_thread(_reference_files, source, spec)
        except (OSError, ValueError, Image.DecompressionBombError):
            raise PhotoError("photo_input") from None
        if spec.get("reference"):
            guide = (
                "Edit image 1. Preserve its subject and identity. Use image 2 only as a visual "
                "reference for lighting, palette, atmosphere and framing. Do not transfer its identity."
                if source else
                "Create a new photograph inspired by the supplied example, not a duplicate. "
                "Use its light, palette and framing. Follow the user's subject if specified."
            )
            fields["prompt"] = guide + "\n" + fields["prompt"]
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
