from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

from app.providers.catalog import ProviderInfo

Channel = Literal["通用", "小红书", "抖音", "B站", "微信公众号", "X"]
Format = Literal["短帖", "短文"]
PositiveID = Annotated[int, Field(gt=0, le=2**63 - 1)]


class Topic(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", strict=True)
    topic: str = Field(min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$")
    audience: str = Field(min_length=1, max_length=60, pattern=r"^[^\x00-\x1f\x7f]+$")


class Instructions(Topic):
    kind: Format
    channel: Channel


class SourceChoice(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    document_id: PositiveID
    number: PositiveID
    blocks: list[Annotated[int, Field(ge=0)]] = Field(min_length=1, max_length=5)

    @field_validator("blocks")
    @classmethod
    def unique(cls, blocks: list[int]) -> list[int]:
        if len(set(blocks)) != len(blocks):
            raise ValueError("不能重复选段")
        return sorted(blocks)


class WritingSource(SourceChoice):
    # An explicit opt-in. Preferences themselves must come from the selected project.
    project_revision: PositiveID | None = Field(None, exclude_if=lambda x: x is None)


class Selection(WritingSource, Instructions):
    pass


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    channel: Channel
    kind: Format


class Batch(WritingSource, Topic):
    targets: list[Target] = Field(min_length=2, max_length=6)

    @field_validator("targets")
    @classmethod
    def distinct(cls, targets: list[Target]) -> list[Target]:
        if len({(t.channel, t.kind) for t in targets}) != len(targets):
            raise ValueError("平台和稿型不能同时相同")
        return targets


class Excerpt(BaseModel):
    line: int
    text: str


class Brief(Instructions):
    product: str
    excerpts: list[Excerpt]


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: str = Field(min_length=32, max_length=64)
    confirm_charge: StrictBool


class PromptVersions(BaseModel):
    writing: int
    platform: int
    project: PositiveID | None = Field(None, exclude_if=lambda x: x is None)


class DraftInfo(BaseModel):
    id: int
    created_at: str
    model: str
    prompt_versions: PromptVersions | None = Field(None, exclude_if=lambda x: x is None)
    topic: str
    kind: Format
    channel: Channel


class Draft(DraftInfo):
    audience: str
    filename: str
    number: int
    latest: int
    source: str
    excerpts: list[Excerpt]
    body: str
    input_tokens: int | None
    output_tokens: int | None
    cost_micro: int


class Budget(BaseModel):
    daily_limit: int
    monthly_limit: int
    today: int
    month: int
    held: int


class Desk(BaseModel):
    enabled: bool
    provider: ProviderInfo
    budget: Budget
    drafts: list[DraftInfo]


class Preview(BaseModel):
    ticket: str
    prompt_labels: list[str] = Field(default_factory=list)
    model: str
    provider: ProviderInfo
    messages: list[dict[str, str]]
    estimate_micro: int
    budget: Budget
    max_tokens: int


class BatchPreview(Preview):
    additional: list[list[dict[str, str]]]


class BatchResult(BaseModel):
    drafts: list[Draft]
    error: str = ""
    skipped: int = 0
