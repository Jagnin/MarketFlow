import unicodedata
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator

from app.prompts.schemas import _CREDENTIAL
from app.writing.schemas import Channel

Scene = Literal[
    "软件与互联网产品",
    "个人自媒体",
    "电商与商品推广",
    "本地生活与实体门店",
    "教育与知识分享",
    "企业品牌",
    "社团与组织",
    "自定义项目",
]
Language = Literal["中文", "英文", "中英双语"]


def _plain(value: object, *, multiline: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError("请填写文本。")
    if multiline:
        value = value.replace("\r\n", "\n")
    for c in value:
        if multiline and c == "\n":
            continue
        if unicodedata.category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"}:
            raise ValueError("请使用纯文本，只有写作偏好可以换行。")
    if _CREDENTIAL.search(unicodedata.normalize("NFKC", value)):
        raise ValueError("项目配置中请勿填写凭据。")
    return value.strip()


ProjectName = Annotated[str, Field(min_length=1, max_length=60), BeforeValidator(_plain)]
ShortLine = Annotated[str, Field(max_length=60), BeforeValidator(_plain)]


class Preferences(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    scene: Annotated[Scene, BeforeValidator(_plain)]
    goal: Annotated[str, Field(max_length=120), BeforeValidator(_plain)]
    audience: ShortLine
    tone: ShortLine
    language: Annotated[Language, BeforeValidator(_plain)]
    channels: list[Annotated[Channel, BeforeValidator(_plain)]] = Field(max_length=6)
    preference: str = Field(max_length=400)

    @field_validator("preference", mode="before")
    @classmethod
    def writing_preference(cls, value: object) -> str:
        return _plain(value, multiline=True)

    @field_validator("channels")
    @classmethod
    def distinct(cls, channels: list[Channel]) -> list[Channel]:
        if len(set(channels)) != len(channels):
            raise ValueError("不能重复选择平台。")
        return channels


class Profile(Preferences):
    # Existing names were validated by older releases. New writes use ProjectName.
    name: str
    revision: int = Field(ge=0, le=2**63 - 1)


class EditProfile(Profile):
    name: ProjectName
