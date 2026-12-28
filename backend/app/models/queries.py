from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator
from queryproof.routing import AUTO, CHOICES

MAX_QUESTION_LENGTH = 500


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)
    model: str = AUTO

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


class QueryAnswer(BaseModel):
    status: Literal["answered", "needs_clarification", "cannot_answer", "failed", "blocked"]
    answer: str
    sql: str | None
    table: QueryTable | None
    seconds: float
    model: str | None = None
    level: str | None = None
    retried_from: str | None = None
