from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.providers.catalog import ProviderInfo
from app.review.schemas import MAX_IMAGES, Expected, Position

from .visual import Brand, Line, Points, Variant

Style = Annotated[Line, Field(max_length=80)]
Shape = Literal["portrait", "square", "wide", "vertical"]


class Copy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    heading: Line = Field(max_length=24)
    caption: Line = Field(max_length=40)
    prompt: Line = Field(max_length=480)


class Suggestions(BaseModel):
    """The text model cannot choose or modify local branding or layouts."""

    model_config = ConfigDict(extra="forbid", strict=True)
    pages: list[Copy] = Field(min_length=1, max_length=MAX_IMAGES)


class Page(Copy):
    variant: Variant | Literal["auto", "classic"] | None = Field(
        None, exclude_if=lambda x: x is None
    )
    points: Points | None = Field(None, exclude_if=lambda x: x is None)


class Pages(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    pages: list[Page] = Field(min_length=1, max_length=MAX_IMAGES)
    brand: Brand | None = Field(None, exclude_if=lambda x: x is None)


class Plan(Pages):
    style: Style
    shape: Shape = "portrait"
    version: int = Field(ge=1)


class Workspace(BaseModel):
    enabled: bool
    plan: Plan | None
    provider: ProviderInfo | None = Field(None, exclude_if=lambda value: value is None)


class Save(Expected, Pages):
    style: Style
    shape: Shape = "portrait"
    version: int = Field(ge=0)


class Brief(Expected):
    count: Position
    style: Style


class Suggestion(Suggestions):
    model: str
    prompt_version: int = Field(default=0, ge=0, exclude_if=lambda value: value == 0)
    cost_micro: int
    input_tokens: int | None
    output_tokens: int | None
