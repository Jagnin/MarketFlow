"""Local rendering metadata shared by editable plans and immutable image layouts."""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

PLAIN = r"^[^<>\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]*$"


def plain_text(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("请填写有效文字。")
    return value


def visual_text(value: str) -> str:
    if any(marker in value for marker in ("待核对", "待确认", "待补充", "待核实")):
        raise ValueError("请先处理品牌名或要点中的待办标记。")
    return value.strip()


def check_points(points: list[str]) -> list[str]:
    if len(points) == 1:
        raise ValueError("请填写两个或三个要点，或清空全部要点。")
    if len(set(points)) != len(points):
        raise ValueError("请避免重复的要点。")
    return points


Line = Annotated[str, Field(pattern=PLAIN), AfterValidator(plain_text)]
Point = Annotated[Line, Field(max_length=10), AfterValidator(visual_text)]
Points = Annotated[list[Point], Field(max_length=3), AfterValidator(check_points)]
Variant = Literal["cover", "step", "knowledge", "summary"]


class Brand(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    # An empty name deliberately suppresses the wordmark.
    name: Annotated[str, Field(pattern=PLAIN, max_length=16), AfterValidator(visual_text)]
    font: Literal["sans", "serif"]
    palette: Literal["pine", "ocean", "clay", "plum"]


class BrandSettings(Brand):
    version: int = Field(ge=0)


class Design(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    brand: Brand
    variant: Variant
    index: int = Field(ge=0, le=8)
    total: int = Field(ge=1, le=9)
    points: Points

    @model_validator(mode="after")
    def check_page(self) -> Self:
        if self.index >= self.total or (self.points and self.variant != "knowledge"):
            raise ValueError("请核对排版页码、版式和要点。")
        return self
