from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from queryproof.routing import AUTO, CHOICES

MAX_QUESTION_LENGTH = 500
MAX_SQL_LENGTH = 4000
MAX_NOTE_LENGTH = 500


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)
    model: str = AUTO
    auto_run: bool = False
    session_id: str | None = None

    @field_validator("model")
    @classmethod
    def known_model(cls, model: str) -> str:
        if model not in CHOICES:
            raise ValueError(f"Pick one of: {', '.join(CHOICES)}.")
        return model


class ModelOption(BaseModel):
    id: str
    level: str | None
    label: str


class QueryTable(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


class QueryStep(BaseModel):
    sql: str
    preview: QueryTable | None = None
    proposed: str | None = None
    ok: bool
    problem: Literal["permission", "not_allowed", "bad_query"] | None = None
    error: str | None = None
    approval: Literal["run", "edit", "revise"] | None = None
    note: str | None = None


class QueryAnswer(BaseModel):
    status: Literal[
        "answered", "needs_clarification", "cannot_answer", "failed", "blocked", "needs_approval"
    ]
    answer: str
    sql: str | None
    table: QueryTable | None
    seconds: float
    model: str | None = None
    level: str | None = None
    retried_from: str | None = None
    thread_id: str | None = None
    pending: list[str] = []
    queries: list[QueryStep] = []
    session_id: str | None = None
    session_title: str | None = None
    carried_over: bool = False


class DecisionIn(BaseModel):
    action: Literal["run", "edit", "revise"]
    sql: str | None = Field(default=None, min_length=1, max_length=MAX_SQL_LENGTH)
    note: str | None = Field(default=None, min_length=1, max_length=MAX_NOTE_LENGTH)


class DecisionsRequest(BaseModel):
    decisions: list[DecisionIn] = Field(min_length=1, max_length=10)
