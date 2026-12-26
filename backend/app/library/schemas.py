from pydantic import BaseModel, ConfigDict, Field


class CreateProduct(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=60, pattern=r"^[^\x00-\x1f\x7f]+$")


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
