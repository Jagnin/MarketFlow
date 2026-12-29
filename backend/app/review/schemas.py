from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from app.planning.visual import Design
from app.writing.schemas import Channel, Excerpt, Format, PositiveID, SourceChoice

Action = Literal["submit", "approve", "return"]
Status = Literal["draft", "pending", "approved"]
MAX_IMAGES = 9
Position = Annotated[int, Field(ge=1, le=MAX_IMAGES)]
Positions = Annotated[list[Position], Field(min_length=1, max_length=MAX_IMAGES)]


class Expected(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: PositiveID
    event_id: int = Field(ge=0)


class Decision(Expected):
    action: Action
    reason: str = Field(default="", max_length=500)
    checked_images: Positions | None = None


class Order(Expected):
    order: Positions


class Edit(Expected):
    title: str = Field(max_length=150, pattern=r"^[^\x00-\x1f\x7f]*$")
    body: str = Field(
        min_length=1, max_length=20000, pattern=r"^[^\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+$"
    )
    kind: Format
    channel: Channel
    audience: str = Field(min_length=1, max_length=60, pattern=r"^[^\x00-\x1f\x7f\u2028\u2029]+$")
    reference: SourceChoice | None = None


class Card(BaseModel):
    id: int
    topic_id: int
    topic: str
    model: str
    title: str
    channel: Channel
    kind: Format
    audience: str
    revision: int
    event_id: int
    status: Status
    reason: str
    created_at: str
    updated_at: str
    number: int
    latest: int
    has_cover: bool
    image_count: int


class Board(BaseModel):
    cards: list[Card]
    today: str
    estimated_micro: int
    held_micro: int


class Log(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    action: Action
    reason: str
    created_at: str
    checked_images: Positions | None


class Caption(BaseModel):
    """Text area in percentages. A branded layout stores its snapshot on the heading."""

    model_config = ConfigDict(extra="forbid", strict=True)
    text: str = Field(min_length=1, max_length=60, pattern=r"^[^\x00-\x1f\x7f]+$")
    theme: Literal["paper", "pine", "night"]
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(ge=12, le=100)
    height: int = Field(ge=8, le=50)
    design: Design | None = Field(default=None, exclude_if=lambda design: design is None)

    @model_validator(mode="after")
    def validate_rectangle(self):
        if not self.text.strip() or self.x + self.width > 100 or self.y + self.height > 100:
            raise ValueError("请核对文字和排版位置。")
        return self


def validate_layout(captions: list[Caption]) -> list[Caption]:
    if any(c.design for c in captions[1:]):
        raise ValueError("版式信息只能放在第一处文字。")
    if captions[0].design is not None:
        if len(captions) != 2:
            raise ValueError("品牌版式需要标题和短句。")
        if len(captions[0].text) > 24 or len(captions[1].text) > 40:
            raise ValueError("品牌版式的标题和短句最多为 24、40 字。")
    for index, a in enumerate(captions):
        for b in captions[:index]:
            if (
                a.x < b.x + b.width
                and b.x < a.x + a.width
                and a.y < b.y + b.height
                and b.y < a.y + a.height
            ):
                raise ValueError("文字区域不能重叠。")
    return captions


Layout = Annotated[
    list[Caption], Field(min_length=1, max_length=3), AfterValidator(validate_layout)
]


class Cover(BaseModel):
    """A displayed image. Its key only identifies reuse within this manuscript."""

    image_key: PositiveID
    mime: Literal["image/png", "image/jpeg", "image/webp"]
    origin: Literal["upload", "local"]
    width: int
    height: int
    size: int
    layout: Layout | None = None


class Snapshot(BaseModel):
    revision: int
    created_at: str
    title: str
    body: str
    audience: str
    channel: Channel
    kind: Format
    document_id: int
    number: int
    latest: int
    filename: str
    source: str
    excerpts: list[Excerpt]
    events: list[Log]
    cover: Cover | None
    images: list[Cover]


class Manuscript(BaseModel):
    card: Card
    history: list[Snapshot]
    related: list[Card]


class Export(BaseModel):
    filename: str
    content: str
