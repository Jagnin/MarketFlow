import re

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.accounts.schemas import Count, Name, Platform
from app.review.schemas import Expected
from app.writing.schemas import Channel, Format, PositiveID


class NewRecord(Expected):
    account_id: PositiveID
    account_name: Name
    # Include the last undone ID to reject a delayed retry after a later undo.
    previous_id: PositiveID | None


class ManualRecord(NewRecord):
    note_url: str = Field(max_length=4096)
    checked: bool

    @field_validator("checked")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("请确认已人工发布。")
        return value

    @field_validator("note_url")
    @classmethod
    def public_link(cls, value: str) -> str:
        # Match the complete input without following it. Never persist share parameters.
        match = re.fullmatch(
            r"(?ai:https://www\.xiaohongshu\.com)/(?:explore|discovery/item)/"
            r"([a-fA-F0-9]{24})/?(?:[?#][^\s\x00-\x1f\x7f]*)?",
            value,
        )
        if not match:
            raise ValueError("请输入小红书网页版的笔记长链接。")
        return "https://www.xiaohongshu.com/explore/" + match[1].lower()


class Metrics(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    views: Count | None
    likes: Count | None
    saves: Count | None
    comments: Count | None

    @model_validator(mode="after")
    def require_one_value(self):
        if all(value is None for value in self.model_dump().values()):
            raise ValueError("至少填写一项数据。")
        return self


class RecordVersion(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version: PositiveID


class UpdateMetrics(RecordVersion):
    metrics: Metrics


class Destination(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    channel: Platform
    name: str


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    account_name: str
    created_at: str
    version: int
    metrics: Metrics | None
    note_url: str | None


class Item(BaseModel):
    id: int
    revision: int
    event_id: int
    previous_id: int | None
    title: str
    topic: str
    kind: Format
    channel: Channel
    has_cover: bool
    image_count: int
    current: bool
    record: Record | None


class Overview(BaseModel):
    queue: list[Item] = Field(default_factory=list)
    records: list[Item] = Field(default_factory=list)
    accounts: list[Destination]
