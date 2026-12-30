import unicodedata
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.intelligence.schemas import Category, Input, Line
from app.prompts.schemas import _CREDENTIAL
from app.writing.schemas import PositiveID

from .transport import FeedError, validate_url

State = Literal["pending", "dismissed", "saved"]


class Options(Input):
    name: Line = Field(max_length=40)
    category: Category
    interval_hours: int

    @field_validator("name")
    @classmethod
    def plain_name(cls, name: str) -> str:
        if _CREDENTIAL.search(unicodedata.normalize("NFKC", name)):
            raise ValueError("请勿填写凭据。")
        return name

    @field_validator("interval_hours")
    @classmethod
    def interval(cls, hours: int) -> int:
        if hours not in {0, 1, 6, 12, 24}:
            raise ValueError("请选择支持的采集间隔。")
        return hours


class Subscribe(Options):
    url: str = Field(min_length=1, max_length=500)
    confirmed: bool

    @field_validator("url")
    @classmethod
    def public_feed(cls, value: str) -> str:
        try:
            return validate_url(value)
        except FeedError as exc:
            raise ValueError(str(exc)) from None


class Revision(Input):
    version: PositiveID


class Settings(Options, Revision):
    paused: bool


class Update(Settings):
    confirmed: bool = False


class Delete(Revision):
    confirmed: bool


class Decision(Input):
    state: State
    category: Category


class Subscription(Settings):
    id: int
    url: str
    last_checked_at: str | None
    last_success_at: str | None
    last_error: str | None
    next_at: str | None
    added: int
    skipped: int
    fetching: bool = False


class Item(BaseModel):
    id: int
    feed_id: int
    title: str
    summary: str
    link: str | None
    published_on: str | None
    collected_at: str
    category: Category
    state: State
    signal_id: int | None


class Inbox(BaseModel):
    feeds: list[Subscription]
    items: list[Item]
    total: int
    counts: dict[State, int]
