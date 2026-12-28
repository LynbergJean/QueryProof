from datetime import UTC, datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, Field

from app.models.users import ObjectIdStr


class MapColumn(BaseModel):
    name: str
    type: str
    nullable: bool


class MapTable(BaseModel):
    name: str
    meaning: str
    rows: int
    primary_key: list[str]
    columns: list[MapColumn]


class MapLink(BaseModel):
    name: str
    from_table: str = Field(validation_alias=AliasChoices("from", "from_table"))
    columns: list[str]
    to_table: str = Field(validation_alias=AliasChoices("to", "to_table"))
    to_columns: list[str]


class SchemaMap(BaseModel):
    tables: list[MapTable]
    links: list[MapLink]


class MapFeedbackCreate(BaseModel):
    table: str = Field(min_length=1, max_length=64)
    column: str | None = Field(default=None, min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=1000)


class MapFeedback(MapFeedbackCreate):
    id: ObjectIdStr | None = Field(default=None, validation_alias=AliasChoices("_id", "id"))
    user_id: ObjectIdStr
    status: Literal["open", "resolved"] = "open"
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))
