import re
import unicodedata
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.writing.schemas import Channel

Scope = Literal["writing", "platform", "planning"]
Counter = Annotated[int, Field(ge=0, le=2**63 - 1)]

# A guard against pasted credentials, not a guarantee that text is safe to share.
_CREDENTIAL = re.compile(
    r"(?:sk-|gh[pousr]_|github_pat_|AIza)[a-z0-9_-]{12,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bbearer\s+[a-z0-9._~+/\-=]{6,}"
    r"""|(?:api[ _-]?key|access[ _-]?token|password|authorization|cookie|密钥|密码)["']?\s*[:=]\s*\S+""",
    re.IGNORECASE,
)


class Address(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    scope: Scope
    channel: Channel | None
    revision: Counter

    @model_validator(mode="after")
    def check_channel(self) -> Self:
        if (self.scope == "platform") != (self.channel is not None):
            raise ValueError("仅平台提示词需要指定目标平台。")
        return self


class Save(Address):
    name: str = Field(min_length=1, max_length=40)
    content: str = Field(min_length=1, max_length=600)

    @field_validator("content", mode="before")
    @classmethod
    def normalize_newlines(cls, value):
        return value.replace("\r\n", "\n") if isinstance(value, str) else value

    @field_validator("name", "content")
    @classmethod
    def plain_text(cls, value: str, info) -> str:
        lines = value.replace("\n", "") if info.field_name == "content" else value
        if not value.strip() or any(
            unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} for c in lines
        ):
            raise ValueError("请使用纯文本，名称限一行。")
        if _CREDENTIAL.search(unicodedata.normalize("NFKC", value)):
            raise ValueError("提示词中请勿包含凭据。")
        return value.strip()


class Switch(Address):
    number: Counter


class Version(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    number: int
    name: str
    content: str
    created_at: str


class Slot(Address):
    active: int
    versions: list[Version]
