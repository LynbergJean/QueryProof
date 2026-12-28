from datetime import UTC, datetime
from typing import Literal

from pydantic import AliasChoices, BaseModel, Field

from app.models.users import ObjectIdStr


class QueryIssue(BaseModel):
    id: ObjectIdStr | None = Field(default=None, validation_alias=AliasChoices("_id", "id"))
    user_id: ObjectIdStr
    thread_id: str | None
    question: str
    model: str | None
    kind: Literal["failed", "edited", "revised"]
    by: Literal["ai", "person"]
    sql: str
    proposed: str | None = None
    problem: str | None = None
    error: str | None = None
    note: str | None = None
    status: Literal["open", "reviewed"] = "open"
    use: Literal["eval", "example", "ignore"] | None = None
    review_note: str | None = None
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class IssueReview(BaseModel):
    use: Literal["eval", "example", "ignore"]
    note: str | None = Field(default=None, max_length=500)
