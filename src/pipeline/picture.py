"""Общая подготовка фото для Mini App и воркера без импорта видеомонтажа."""
from io import BytesIO
from pathlib import Path


# Своя картинка ужимается до этой стороны: карточка в кадре 1080 шире не бывает.
MEDIA_SIDE = 1600
# Больше стольких пикселей картинку не принимаем вовсе. Файл в 8 МБ бывает
# однотонным PNG 13000×13000 — это полгигабайта на одну копию в памяти процесса
# бота, то есть способ уронить его для всех. Слишком большие снимки телефона уменьшает
# приложение перед отправкой.
MEDIA_MAX_PIXELS = 40_000_000


def normalise_picture(raw: Path | BytesIO, out: Path) -> float:
    """Картинка человека → JPEG разумного размера. Возвращает ширину/высоту.

    Поворот из EXIF применяется здесь: Chromium в рендере его учитывает не
    всегда, и фото с телефона ложилось бы набок.
    """
    from PIL import Image, ImageOps

    with Image.open(raw) as img:
        # Размер известен из заголовка, до декодирования: огромное отбиваем сразу.
        if img.width * img.height > MEDIA_MAX_PIXELS:
            raise ValueError(f"картинка {img.width}×{img.height} больше {MEDIA_MAX_PIXELS} пикселей")
        # JPEG декодер умеет читать сразу уменьшенным (1/2…1/8) — полный кадр в
        # память не попадает. Уменьшение — ДО поворота и перевода в RGB: те
        # делают копии, и делать их надо с маленькой картинки.
        img.draft("RGB", (MEDIA_SIDE, MEDIA_SIDE))
        img.thumbnail((MEDIA_SIDE, MEDIA_SIDE))
        img = ImageOps.exif_transpose(img).convert("RGB")
        img.save(out, "JPEG", quality=90)
        return img.width / img.height
