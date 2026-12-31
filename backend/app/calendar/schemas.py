import unicodedata
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.review.schemas import Expected, Status
from app.writing.schemas import Channel, Format, PositiveID


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


def _plain(value: str) -> str:
    if any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in value):
        raise ValueError("请使用纯文本。")
    return value.strip()


class Idea(Input):
    topic: str = Field(min_length=1, max_length=120)
    channel: Channel
    kind: Format

    @field_validator("topic")
    @classmethod
    def topic_line(cls, value: str) -> str:
        if not (topic := _plain(value)):
            raise ValueError("请填写选题。")
        return topic


class Linked(Expected):
    run_id: PositiveID
    event_id: int = Field(ge=0, le=2**63 - 1)


class Create(Input):
    planned_at: str = Field(
        pattern=r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]$"
    )
    note: str = Field(max_length=300)
    target: Linked | Idea

    @field_validator("planned_at")
    @classmethod
    def beijing_minute(cls, value: str) -> str:
        date.fromisoformat(value[:10])
        return value

    @field_validator("note", mode="before")
    @classmethod
    def normalize_newlines(cls, value):
        return value.replace("\r\n", "\n") if isinstance(value, str) else value

    @field_validator("note")
    @classmethod
    def check_note(cls, value: str) -> str:
        _plain(value.replace("\n", ""))
        return value.strip()


class Change(Create):
    version: PositiveID


class Cancel(Input):
    version: PositiveID
    confirmed: bool

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("请确认要取消这条排期。")
        return value


class Summary(BaseModel):
    topic: str
    channel: Channel
    kind: Format


class Plan(Summary):
    id: int
    version: int
    planned_at: str
    note: str
    run_id: int | None
    revision: int | None
    record_id: int | None
    campaign_name: str | None = Field(default=None, exclude_if=lambda value: value is None)


class Draft(Summary):
    id: int
    revision: int
    event_id: int
    title: str
    status: Status
    record_id: int | None


class Record(Summary):
    id: int
    run_id: int
    revision: int
    title: str
    account_name: str
    created_at: str
    manual: bool
    current: bool


class Overview(BaseModel):
    now: str
    plans: list[Plan]
    drafts: list[Draft]
    records: list[Record]
