from pydantic import BaseModel, ConfigDict, field_validator

from app.projects.schemas import Preferences, ProjectName


class CreateProduct(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    name: ProjectName
    profile: Preferences | None = None

    @field_validator("profile")
    @classmethod
    def complete_if_present(cls, value: Preferences | None) -> Preferences:
        if value is None:
            raise ValueError("请提供完整的项目配置，或省略配置。")
        return value


class ProductInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    demo: bool


class VersionInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    number: int
    title: str
    filename: str
    source: str
    created_at: str
    size: int
    sections: int


class DocumentInfo(BaseModel):
    id: int
    name: str
    versions: list[VersionInfo]


class Imported(BaseModel):
    document_id: int
    number: int
