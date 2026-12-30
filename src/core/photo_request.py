"""Допустимые параметры заказа. Модель, число файлов и цена задаются сервером."""
from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator

from src.core.photo_gallery import EXAMPLES

MAX_POINTS = 5000
Coordinate = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]


class Stroke(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    # Диаметр в долях короткой стороны, точки в долях ширины и высоты.
    width: float = Field(ge=0.001, le=0.5, allow_inf_nan=False)
    points: list[tuple[Coordinate, Coordinate]] = Field(min_length=1, max_length=MAX_POINTS)


class PhotoParams(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    reference: str | None = None
    size: Literal["auto", "1024x1024", "1024x1536", "1536x1024", "864x1536", "1536x864"]
    quality: Literal["auto", "low", "medium", "high"]
    output_format: Literal["png", "jpeg", "webp"]
    background: Literal["auto", "opaque", "transparent"]

    @model_validator(mode="after")
    def _compatible(self) -> Self:
        if "reference" in self.model_fields_set and self.reference not in EXAMPLES:
            raise ValueError("unknown photo example")
        if "\0" in self.prompt:  # JSONB в PostgreSQL не допускает U+0000
            raise ValueError("invalid prompt")
        if self.background == "transparent" and self.output_format == "jpeg":
            raise ValueError("JPEG has no alpha channel")
        return self


class GeneratePhoto(PhotoParams):
    mode: Literal["generate"]


class EditPhoto(PhotoParams):
    mode: Literal["edit"]
    photo_key: str = Field(max_length=128)
    strokes: list[Stroke] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def _bounded_mask(self) -> Self:
        if sum(len(line.points) for line in self.strokes) > MAX_POINTS:
            raise ValueError("too many points")
        return self


UploadKey = Annotated[str, Field(min_length=1, max_length=128)]
COVER_SIZES = {"portrait": "864x1536", "square": "1024x1024", "landscape": "1536x864"}


class StudioPhoto(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    style_key: UploadKey | None = None

    @model_validator(mode="after")
    def _omit_unused(self) -> Self:
        if any(getattr(self, name) is None for name in self.model_fields_set):
            raise ValueError("omit unused fields")
        return self

    def job_spec(self) -> dict:
        spec = self.model_dump(exclude_unset=True)
        spec.setdefault("prompt", "")
        size = COVER_SIZES[spec.pop("format", "square")]
        return dict(spec, size=size, quality="high", output_format="png", background="opaque")


class AvatarPhoto(StudioPhoto):
    mode: Literal["avatar"]
    subject_key: UploadKey


class CoverPhoto(StudioPhoto):
    mode: Literal["cover"]
    subject_key: UploadKey | None = None
    format: Literal["portrait", "square", "landscape"]
    prompt: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]

    @model_validator(mode="after")
    def _valid_scene(self) -> Self:
        if "\0" in self.prompt:
            raise ValueError("invalid prompt")
        return self


PHOTO_ORDER = TypeAdapter(Annotated[
    GeneratePhoto | EditPhoto | AvatarPhoto | CoverPhoto, Field(discriminator="mode"),
])


def own_media_key(user_id: int, key: object) -> bool:
    return isinstance(key, str) and bool(
        re.fullmatch(rf"edit-media/[0-9]{{4}}/[0-9]{{2}}/[0-9]{{2}}/{int(user_id)}/[0-9a-f]{{32}}\.jpg", key)
    )


def current_upload(key: str, retention_days: int) -> bool:
    """Only the UTC calendar day is encoded in an edit-media handle."""
    try:
        uploaded = datetime.strptime("/".join(key.split("/")[1:4]), "%Y/%m/%d")
    except (ValueError, IndexError):
        return False
    age = (datetime.now(UTC).date() - uploaded.date()).days
    return age >= 0 and (retention_days <= 0 or age < retention_days)
