"""Один запрос в OpenAI Images API без кеша и платных повторов."""
from __future__ import annotations

import asyncio
import base64
import io
import json
import logging
import re
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from PIL import Image, ImageDraw

from src.core.photo_gallery import example_path
from src.core.photo_request import STUDIO_ROLES, studio_keys
from src.db.models import Job, JobStatus

log = logging.getLogger(__name__)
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


def _auto_size(width: int, height: int) -> str:
    """Сохраняем пропорции в пределах 3:1, не дороже обычного кадра 1536×1024."""
    ratio = min(3.0, max(width, height) / min(width, height))
    # Размеры запроса указываются с шагом в 16 пикселей.
    long_side = 16 * min(96, round(64 * ratio))
    short_side = 16 * round(long_side / ratio / 16)
    if width < height:
        return f"{short_side}x{long_side}"
    return f"{long_side}x{short_side}"


def _reference_files(source: Path | None, spec: dict) -> tuple[list, str]:
    """Сначала свой снимок (именно к нему относится маска), затем пример."""
    from src.pipeline.picture import MEDIA_SIDE

    parts = []
    size = spec["size"]
    if source:
        # Уже нормализованный JPEG: без маски не раздуваем файл до PNG.
        data = source.read_bytes()
        with Image.open(io.BytesIO(data), formats=["JPEG"]) as image:
            if max(image.size) > MEDIA_SIDE:
                raise PhotoError("photo_input")
            if size == "auto":
                size = _auto_size(*image.size)
            if strokes := spec.get("strokes"):
                parts.append(("image[]", ("input.png", _png(image.convert("RGB")), "image/png")))
                parts.append(("mask", ("mask.png", _mask(image.size, strokes), "image/png")))
            else:
                image.load()
                parts.append(("image[]", ("input.jpg", data, "image/jpeg")))
    if spec.get("reference"):
        # Только локальный файл из каталога, не URL или путь пользователя.
        data = example_path(spec["reference"]).read_bytes()
        with Image.open(io.BytesIO(data), formats=["WEBP"]) as ref:
            if size == "auto":
                size = _auto_size(*ref.size)
            ref.load()
        parts.append(("image[]", ("example.webp", data, "image/webp")))
    return parts, size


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


def check_input(path: Path, *, result: bool = False) -> tuple[int, int]:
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
            return image.size
    except (OSError, ValueError, Image.DecompressionBombError):
        raise PhotoError("photo_input") from None


_CROPS = {
    "square": "square frame", "circle": "circular crop",
    "rounded": "rounded square crop (25% corner radius)",
    "hexagon": "hexagonal crop with points at the top and bottom",
}


_ART_DIRECTION = {
    "cinema": (
        "Cinematic film still. Dramatic depth, rich shadows, warm backlight against cool tones.",
        "Tall condensed display type.",
    ),
    "editorial": (
        "Luxury fashion editorial. Restrained palette, sculptural lighting, negative space.",
        "Elegant oversized high-contrast serif type.",
    ),
    "collage": (
        "Kinetic photo collage. Cutout silhouettes, torn paper, acid yellow and cobalt accents.",
        "Expressive oversized angled black type.",
    ),
    "neon": (
        "Deep shadows, electric blue and hot pink rim lights, dynamic light trails.",
        "Crisp luminous italic display type.",
    ),
    "custom": ("Follow the supplied style reference.", "Match its typography, not its words."),
}


def _poster_instructions(spec: dict) -> list[str]:
    canvas = {
        "portrait": ("vertical 9:16 Reels cover. Keep all crucial details in the central square "
                     "for profile grid crops, leaving clear margins for playback controls"),
        "square": "square 1:1 social cover with balanced negative space",
        "landscape": "wide 16:9 video thumbnail, with the lower right corner free for duration",
    }[spec["format"]]
    art, typography = _ART_DIRECTION[spec["style"]]
    instructions = [
        f"Create one finished, full-bleed {canvas}.",
        ("Build a striking composition around one clear focal point that reads even as a "
         "tiny thumbnail. No mockups, frames, UI, logos, watermarks or filler copy."),
        art,
    ]
    if spec.get("job_id"):
        instructions.append("Reimagine the supplied reel frame. Remove all existing subtitles and UI.")
    if spec.get("prompt"):
        instructions.append("Visual direction only, not literal copy: " + spec["prompt"])
    if spec["text"]:
        instructions.append(typography)
        instructions.append(
            "The ONLY visible text is this exact headline, once. Match spelling, script, "
            "punctuation and case, including Cyrillic. No translation or extra quotation marks. "
            "Integrate type into the art with strong contrast and natural line breaks. "
            "Keep the entire headline clear of the face and "
            "well inside the frame. Headline: " + json.dumps(spec["text"], ensure_ascii=False)
        )
    else:
        instructions.append("Make a text-free cover. No letters, numbers or words anywhere.")
    return instructions


def _studio_instructions(spec: dict) -> list[str]:
    mode = spec["mode"]
    if mode == "poster":
        return _poster_instructions(spec)
    if mode == "avatar":
        crop = _CROPS.get(spec.get("shape", "circle"))
        if not crop:
            raise PhotoError("photo_input")
        instructions = [
            ("Create an illustrated head-and-shoulders avatar with a centered face, keeping "
             f"hair and features safely inside a {crop}. Fill the entire square with artwork; "
             "the crop is applied later. No visible border, camera or props.")
        ]
        if "style_key" not in spec:
            instructions.append(
                "Use clean contours, detailed shading, a dark backdrop and green rim light."
            )
        return instructions + ["No text, lettering, logos or watermarks."]
    if mode == "cover":
        return [
            ("Create a realistic editorial photograph with a clear subject in the upper half. "
             "Leave uncluttered space below for a headline to be added later."),
            "Scene: " + spec["prompt"],
            "No text, lettering, logos or watermarks.",
        ]
    if mode == "replace":
        return [
            ("Edit image 1 in place. Replace only the specified person (by default the main "
             "person) with the person or illustrated avatar from image 2. Match the original "
             "pose, scale, perspective and lighting. Do not blend the two identities."),
            ("Keep all other people, layout, colours, graphics, logos, text and numbers "
             "exactly as in image 1. Do not translate, crop, redesign or add anything."),
            "Person to replace: " + (spec["prompt"] or "the main person"),
        ]
    layout = (
        "Design a vertical infographic with a clear headline, concise sections, visual "
        "hierarchy and meaningful icons. Do not invent facts, statistics or claims."
        if mode == "infographic" else
        "Design a wide promotional banner. Balance a prominent portrait with a strong "
        "headline and generous margins. Keep type away from the face."
    )
    return [
        layout,
        ("Integrate the subject naturally into the design. If the reference is an "
         "illustrated avatar, retain its distinctive illustration style. Use readable type, "
         "preserve supplied wording and numbers, and use the language of the brief unless "
         "specified otherwise. No watermarks or placeholder copy."),
        "Design brief and copy: " + spec["prompt"],
    ]


def _studio_request(spec: dict, references: dict[str, Path]) -> tuple[str, list, str]:
    mode = spec["mode"]
    expected = set(studio_keys(spec))
    if mode == "poster" and (spec.get("job_id") or spec.get("photo_job_id")):
        expected.add("subject")
    if (expected != references.keys() or (mode not in ("cover", "poster") and "subject" not in expected)
            or (mode == "replace" and "template" not in expected)):
        raise PhotoError("photo_input")
    instructions = _studio_instructions(spec)
    descriptions = {
        "template": "Base artwork to edit. Preserve everything outside the target person.",
        "subject": "Preserve this subject's identity, facial proportions, skin tone, hair "
                   "and distinguishing features.",
        "style": "Use only the palette, lighting, composition and visual style. "
                 "Never copy this person's identity, objects, camera or lettering.",
    }
    files = []
    size = spec["size"]
    if mode == "poster":
        descriptions["subject"] = (
            "Use this person, avatar, object or scene as the main subject. Preserve recognizable "
            "identity, facial features and defining details. Keep an illustrated avatar illustrated."
        )
    for role in STUDIO_ROLES[mode]:
        if role not in expected:
            continue
        path = references[role]
        dimensions = check_input(path)
        if role == "template":
            size = _auto_size(*dimensions)
        files.append(("image[]", (role + ".jpg", path.read_bytes(), "image/jpeg")))
        instructions.append(f"Image {len(files)}: {role}. {descriptions[role]}")
    return "\n".join(instructions), files, size


def _crop_avatar(image: Image.Image, shape: str) -> bytes:
    """Apply a precise, antialiased silhouette to the verified opaque PNG."""
    side = image.width * 3
    alpha = Image.new("L", (side, side))
    draw = ImageDraw.Draw(alpha)
    end = side - 1
    box = (0, 0, end, end)
    if shape == "circle":
        draw.ellipse(box, fill=255)
    elif shape == "rounded":
        draw.rounded_rectangle(box, radius=side // 4, fill=255)
    elif shape == "hexagon":
        draw.polygon([(side // 2, 0), (end, side // 4), (end, 3 * side // 4),
                      (side // 2, end), (0, 3 * side // 4), (0, side // 4)], fill=255)
    else:
        raise PhotoError("photo_input")
    result = image.convert("RGBA")
    result.putalpha(alpha.resize(image.size, Image.Resampling.LANCZOS))
    return _png(result)


def _decode(body: bytearray, spec: dict) -> bytes:
    data = json.loads(body)["data"]
    studio = spec["mode"] in STUDIO_ROLES
    if studio and len(data) != 1:
        raise PhotoError("photo_failed")
    encoded = data[0]["b64_json"]
    raw = base64.b64decode(encoded, validate=True)
    fmt = spec["output_format"].upper()
    with Image.open(io.BytesIO(raw), formats=[fmt]) as image:
        width, height = image.size
        # Кратность 16 и диапазон пропорций относятся к параметру запроса,
        # а не к фактическому размеру готового кадра при size=auto.
        if (max(image.size) > 3840 or min(image.size) < 256 or width * height > 8_294_400
                or image.format != fmt or getattr(image, "is_animated", False)
                or spec["size"] not in ("auto", f"{width}x{height}")):
            log.warning("photo: rejected output actual=%dx%d requested=%s", width, height, spec["size"])
            raise PhotoError("photo_failed")
        image.load()  # проверяем не только заголовок
        if (studio and image.has_transparency_data
                and image.convert("RGBA").getchannel("A").getextrema()[0] != 255):
            raise PhotoError("photo_failed")
        # Original orders without an explicit shape keep their full square master.
        if spec["mode"] == "avatar" and spec.get("shape", "square") != "square":
            return _crop_avatar(image, spec["shape"])
    return raw


def _failure(status: int, body: bytearray) -> PhotoError:
    try:
        code = json.loads(body)["error"]["code"]
    except (ValueError, KeyError, TypeError):
        code = None
    # Не печатать тело, текст ошибки или произвольные строки от провайдера.
    moderation = ("moderation_blocked", "content_policy_violation", "safety_violations")
    known = (*moderation, "invalid_value", "invalid_image", "invalid_image_format",
             "invalid_request_error", "invalid_api_key", "model_not_found", "insufficient_quota",
             "rate_limit_exceeded", "billing_hard_limit_reached", "image_generation_failed")
    log.warning("photo: status=%d code=%s", status, code if code in known else "other")
    if code in moderation:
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
    if fields["quality"] == "auto":
        fields["quality"] = "medium"
    if spec["mode"] in STUDIO_ROLES and source is None:
        try:
            fields["prompt"], parts, fields["size"] = await asyncio.to_thread(
                _studio_request, spec, references or {},
            )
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
            files, fields["size"] = await asyncio.to_thread(_reference_files, source, spec)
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
        if fields["size"] == "auto":
            fields["size"] = "1024x1024"
        endpoint, params = "generations", {"json": fields}
    else:
        raise PhotoError("photo_input")

    headers = {"Authorization": "Bearer " + api_key.strip()}
    started = time.monotonic()
    phase, status, request_id = "connect", None, "-"
    try:
        async with asyncio.timeout(_TIMEOUT), httpx.AsyncClient(
            timeout=httpx.Timeout(_TIMEOUT, connect=15), follow_redirects=False,
        ) as client, client.stream("POST", f"{_API}/{endpoint}", headers=headers, **params) as r:
            phase, status = "response", r.status_code
            trace = r.headers.get("x-request-id", "")
            if re.fullmatch(r"req_[a-zA-Z0-9_-]{1,80}", trace):
                request_id = trace
            body = bytearray()
            async for chunk in r.aiter_bytes():
                if len(body) + len(chunk) > _MAX_RESPONSE:
                    raise PhotoError("photo_failed")
                body.extend(chunk)
            if not r.is_success:
                raise _failure(r.status_code, body)
        phase = "decode"
        result = await asyncio.to_thread(_decode, body, spec)
        phase = "complete"
        return result
    except (TimeoutError, httpx.TimeoutException):
        raise PhotoError("photo_timeout") from None
    except httpx.HTTPError:
        raise PhotoError("photo_unavailable") from None
    except (OSError, ValueError, TypeError, KeyError, IndexError, Image.DecompressionBombError):
        raise PhotoError("photo_failed") from None
    finally:
        log.log(
            logging.INFO if phase == "complete" else logging.WARNING,
            "photo: endpoint=%s phase=%s status=%s request=%s elapsed=%.2fs",
            endpoint, phase, status, request_id, time.monotonic() - started,
        )
