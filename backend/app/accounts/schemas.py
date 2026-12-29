from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Platform = Literal["小红书", "抖音", "B站", "微信公众号", "X"]
Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=60, pattern=r"^[^\x00-\x1f\x7f]+$"
    ),
]
# Counts must survive a round trip through JavaScript without rounding.
Count = Annotated[int, Field(ge=0, le=2**53 - 1)]


class CreateAccount(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    channel: Platform
    name: Name


class EditAccount(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    name: Name
    archived: bool


class Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, from_attributes=True)
    day: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
    followers: Count
    views: Count
    likes: Count
    comments: Count
    shares: Count

    @field_validator("day")
    @classmethod
    def valid_day(cls, value: str) -> str:
        return date.fromisoformat(value).isoformat()


class SaveEntry(Entry):
    previous: Entry | None


class AccountInfo(BaseModel):
    id: int
    channel: Platform
    name: str
    archived: bool
    entries: list[Entry]


class Overview(BaseModel):
    today: str
    accounts: list[AccountInfo]
