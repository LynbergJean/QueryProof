from datetime import UTC, datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, Field

from app.models.users import ObjectIdStr


class BanRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=300)


class Restriction(BaseModel):
    id: ObjectIdStr | None = Field(default=None, validation_alias=AliasChoices("_id", "id"))
    user_id: ObjectIdStr
    kind: Literal["pause", "ban"]
    reason: str
    by: str
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    until: datetime | None = None
    lifted_at: datetime | None = None
