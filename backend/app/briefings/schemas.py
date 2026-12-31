from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator

from app.intelligence.schemas import Category, Input, Line, Proposal, References, SignalInfo
from app.providers.catalog import ProviderInfo
from app.writing.schemas import Channel, Format, PositiveID


class Focus(Input):
    name: str
    scene: str
    goal: str
    audience: Line = Field(max_length=60)
    channel: Channel
    kind: Format


class Finding(References):
    text: Line = Field(max_length=240)


class Recommendation(Proposal):
    priority: Literal["优先", "关注", "备选"]


class Content(Input):
    changes: list[Finding] = Field(max_length=3)
    needs: list[Finding] = Field(max_length=3)
    ideas: list[Recommendation] = Field(min_length=1, max_length=3)
    action: Finding

    @model_validator(mode="after")
    def needs_evidence(self) -> Self:
        if not self.changes and not self.needs:
            raise ValueError("简报应包含行业观察或潜在需求。")
        return self


class Selection(Input):
    day: str = Field(pattern=r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}$")
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("day")
    @classmethod
    def valid_day(cls, value: str):
        date.fromisoformat(value)
        return value


class Adopt(Input):
    report_id: PositiveID
    index: int = Field(ge=0, le=2)


class Report(BaseModel):
    id: int | None
    automatic: bool = False
    day: str
    created_at: str
    model: str
    fingerprint: str
    focus: Focus
    signals: list[SignalInfo]
    content: Content
    idea_ids: list[int | None]


class Desk(BaseModel):
    day: str
    today: str
    collected: int
    pending: int
    counts: dict[Category, int]
    local: Report | None
    history: list[Report]
    provider: ProviderInfo | None
