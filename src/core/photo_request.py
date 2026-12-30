"""Допустимые параметры заказа. Модель, число файлов и цена задаются сервером."""
from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter, model_validator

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
    size: Literal["auto", "1024x1024", "1024x1536", "1536x1024", "864x1536", "1536x864"]
    quality: Literal["auto", "low", "medium", "high"]
    output_format: Literal["png", "jpeg", "webp"]
    background: Literal["auto", "opaque", "transparent"]

    @model_validator(mode="after")
    def _compatible(self) -> Self:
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


PHOTO_ORDER = TypeAdapter(Annotated[GeneratePhoto | EditPhoto, Field(discriminator="mode")])
