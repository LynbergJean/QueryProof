from datetime import UTC, datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, Field

from app.models.users import ObjectIdStr

MAX_APPEAL_LENGTH = 1000


class AppealCreate(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_APPEAL_LENGTH)


class AppealDecision(BaseModel):
    accept: bool
    reply: str = Field(min_length=1, max_length=500)


class Appeal(BaseModel):
    id: ObjectIdStr | None = Field(default=None, validation_alias=AliasChoices("_id", "id"))
    user_id: ObjectIdStr
    restriction_id: ObjectIdStr
    kind: Literal["pause", "ban"]
    reason: str
    message: str
    status: Literal["open", "accepted", "rejected"] = "open"
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    decided_by: ObjectIdStr | None = None
    decided_at: datetime | None = None
    reply: str | None = None


class RestrictionShown(BaseModel):
    kind: Literal["pause", "ban"]
    reason: str
    until: datetime | None


class AppealStatus(BaseModel):
    restriction: RestrictionShown | None
    appeals: list[Appeal]
