from datetime import UTC, datetime

from pydantic import AliasChoices, BaseModel, Field

from app.models.queries import QueryStep, QueryTable
from app.models.users import ObjectIdStr

MAX_TITLE_LENGTH = 60


class SessionTurn(BaseModel):
    question: str
    answer: str
    sql: str | None = None
    status: str
    model: str | None = None
    thread_id: str | None = None
    pending: list[str] = []
    table: QueryTable | None = None
    queries: list[QueryStep] = []
    seconds: float | None = None
    level: str | None = None
    retried_from: str | None = None
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Session(BaseModel):
    id: ObjectIdStr | None = Field(default=None, validation_alias=AliasChoices("_id", "id"))
    user_id: ObjectIdStr
    title: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    tokens: int = 0
    summary: str | None = None
    carried_from: ObjectIdStr | None = None
    carried_to: ObjectIdStr | None = None
    turns: list[SessionTurn] = []


class SessionListItem(BaseModel):
    id: str
    title: str
    updated_at: datetime
    carried_from: str | None = None
    carried_to: str | None = None


class SessionRename(BaseModel):
    title: str = Field(min_length=1, max_length=MAX_TITLE_LENGTH)
