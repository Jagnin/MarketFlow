import unicodedata
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, field_validator, model_validator

from app.calendar.schemas import Create, Draft, Idea, Linked, Plan, Record
from app.intelligence.schemas import IdeaInfo, Input, Line, SignalInfo
from app.prompts.schemas import _CREDENTIAL
from app.writing.schemas import Channel, Format, PositiveID

State = Literal["draft", "active", "paused", "completed"]


def _date(value: str) -> str:
    date.fromisoformat(value)
    return value


def _public(value: str) -> str:
    if _CREDENTIAL.search(unicodedata.normalize("NFKC", value)):
        raise ValueError("请勿填写凭据。")
    return value


Day = Annotated[str, Field(pattern=r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}$"), AfterValidator(_date)]
Plain = Annotated[Line, AfterValidator(_public)]


class Brief(Input):
    name: Plain = Field(max_length=60)
    goal: Plain = Field(max_length=160)
    audience: Plain = Field(max_length=60)
    start_on: Day
    end_on: Day
    channels: list[Channel] = Field(min_length=1, max_length=6)
    budget_fen: int = Field(ge=0, le=999_999_999)
    target_posts: int = Field(ge=1, le=10_000)
    target_views: int | None = Field(ge=1, le=1_000_000_000)
    signal_ids: list[PositiveID] = Field(max_length=10)

    @model_validator(mode="after")
    def valid_scope(self):
        if self.start_on > self.end_on:
            raise ValueError("活动结束日期过早。")
        for values in (self.channels, self.signal_ids):
            if len(set(values)) != len(values):
                raise ValueError("所选平台或情报重复。")
        return self


class Version(Input):
    version: PositiveID


class Edit(Brief, Version):
    pass


class Change(Version):
    state: State


class Confirm(Version):
    confirmed: bool

    @field_validator("confirmed")
    @classmethod
    def require_confirmation(cls, value: bool) -> bool:
        if not value:
            raise ValueError("请先确认此次操作。")
        return value


class Archive(Confirm):
    archived: bool


class Spending(Input):
    amount_fen: int = Field(ge=1, le=999_999_999)
    spent_on: Day
    note: Plain = Field(max_length=100)


class Charge(Spending, Version):
    pass


class IdeaChoice(Input):
    idea_id: PositiveID
    idea_version: PositiveID


class Schedule(Create):
    version: PositiveID
    target: Linked | Idea | IdeaChoice

    @field_validator("note")
    @classmethod
    def plain_note(cls, value):
        return _public(value)

    @field_validator("target")
    @classmethod
    def plain_topic(cls, value):
        if isinstance(value, Idea):
            _public(value.topic)
        return value


class PlanChoice(Version):
    plan_id: PositiveID
    plan_version: PositiveID


class RecordChoice(Version):
    record_id: PositiveID


class UnlinkPlan(PlanChoice, Confirm):
    pass


class UnlinkRecord(RecordChoice, Confirm):
    pass


class Metrics(BaseModel):
    views: str | None
    likes: str | None
    saves: str | None
    comments: str | None
    view_samples: int


class PlanItem(BaseModel):
    plan_id: int | None
    version: int | None
    planned_at: str | None
    topic: str
    channel: Channel
    kind: Format
    run_id: int | None
    revision: int | None
    record_id: int | None
    published_at: str | None
    images: int
    status: Literal["topic", "draft", "pending", "approved", "outdated", "manual", "simulated"]
    overdue: bool
    outside: bool


class Platform(BaseModel):
    channel: Channel
    planned: int
    manual: int
    simulated: int
    metrics: Metrics


class Progress(BaseModel):
    items: list[PlanItem]
    manual: int
    simulated: int
    overdue: int
    images: int
    platforms: list[Platform]
    totals: Metrics


class ExpenseInfo(Spending):
    id: int
    voided: bool


class CampaignInfo(Brief, Version):
    id: int
    state: State
    archived: bool
    expenses: list[ExpenseInfo]
    spent_fen: int
    progress: Progress


class Desk(BaseModel):
    now: str
    campaigns: list[CampaignInfo]
    signals: list[SignalInfo]
    ideas: list[IdeaInfo]
    plans: list[Plan]
    drafts: list[Draft]
    records: list[Record]
