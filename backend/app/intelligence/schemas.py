import unicodedata
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from app.prompts.schemas import _CREDENTIAL
from app.providers.catalog import ProviderInfo
from app.writing.schemas import Channel, Format, PositiveID

State = Literal["candidate", "saved", "dismissed"]
Category = Literal["行业动态", "用户需求", "竞品观察", "产品更新"]


def _line(value: str) -> str:
    if any(unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in value):
        raise ValueError("请使用单行文本。")
    return value


Line = Annotated[str, Field(min_length=1), AfterValidator(_line)]


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)


class Observation(Input):
    title: Line = Field(max_length=100)
    source: Line = Field(max_length=200)
    category: Category
    summary: str = Field(min_length=1, max_length=1500)
    observed_on: str = Field(pattern=r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}$")

    @field_validator("title", "summary", "source")
    @classmethod
    def no_credentials(cls, value: str) -> str:
        if _CREDENTIAL.search(unicodedata.normalize("NFKC", value)):
            raise ValueError("情报中请勿填写凭据。")
        return value

    @field_validator("observed_on")
    @classmethod
    def valid_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value

    @field_validator("summary")
    @classmethod
    def plain_text(cls, value: str) -> str:
        if any(ord(c) < 32 and c not in "\r\n\t" for c in value):
            raise ValueError("请检查情报摘要。")
        return value.replace("\r\n", "\n")


class SignalRecord(Observation):
    # Imported evidence retains the full canonical article URL and feed name.
    # Keep the existing shorter manual input limit on Observation.
    source: Line = Field(max_length=550)


class SignalInfo(SignalRecord):
    id: int
    archived: bool


class Archive(Input):
    archived: bool


class References(Input):
    signal_ids: list[PositiveID] = Field(min_length=1, max_length=5)

    @field_validator("signal_ids")
    @classmethod
    def unique(cls, ids: list[int]) -> list[int]:
        if len(set(ids)) != len(ids):
            raise ValueError("同一条情报只能选择一次。")
        return ids


class Brief(References):
    audience: Line = Field(max_length=60)
    channel: Channel
    kind: Format


class Proposal(References):
    topic: Line = Field(max_length=120)
    angle: Line = Field(max_length=240)
    reason: Line = Field(max_length=240)


class IdeaInfo(Proposal, Brief):
    id: int
    created_at: str
    model: str
    version: int
    state: State
    plan_id: int | None
    plan_version: int | None
    planned_at: str | None


class Decision(Input):
    version: PositiveID
    state: State


class Schedule(Input):
    version: PositiveID
    planned_at: str = Field(
        pattern=r"^20[0-9]{2}-[0-9]{2}-[0-9]{2}T(?:[01][0-9]|2[0-3]):[0-5][0-9]$"
    )

    @field_validator("planned_at")
    @classmethod
    def valid_time(cls, value: str) -> str:
        date.fromisoformat(value[:10])
        return value


class Overview(BaseModel):
    signals: list[SignalInfo]
    ideas: list[IdeaInfo]
    provider: ProviderInfo | None
    now: str
