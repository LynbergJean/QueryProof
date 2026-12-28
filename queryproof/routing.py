"""The model router: a small, fast model judges how hard a question is to answer in SQL,
and picks the model that answers it.

  easy    one table, a simple filter, count or total     cheap model
  medium  a join or two, grouping, dates, ranking        the proven default
  hard    several joins, subqueries, ratios across tables, careful definitions
                                                         the most capable model

A user can also name a model, and then the router only passes it on. If the router
fails, the question goes to the medium model, which the evals have checked.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .models import LimitReached, ModelClient, Usage
from .screening import SCREEN_MODEL
from .semantic import Guide

ROUTE_MODEL = SCREEN_MODEL
AUTO = "auto"
ATTEMPTS = 2

Difficulty = Literal["easy", "medium", "hard"]
TIERS: dict[str, str] = {
    "easy": "gemini-3.1-flash-lite",
    "medium": "gemini-helium",
    "hard": "gemini-4-carbon",
}
FALLBACK: Difficulty = "medium"
CHOICES = (AUTO, *TIERS.values())

ROUTE_RULES = """\
You judge how hard it is to answer a question about a database by writing Oracle SQL.
You never answer the question. Reply with JSON in the given schema.

- easy: one table, with a simple filter, count, total, average, minimum or maximum.
- medium: a join of two or three tables, grouping, date logic, ranking or a top-N list.
- hard: four or more tables, subqueries or window functions, ratios or shares that
  combine tables, comparisons across time periods, or a business term that must be
  defined carefully before it can be counted.

If the question is vague, judge the most likely meaning. If it is not about the data
at all, it is easy: the answer is that the data can't answer it.

reasoning: one short sentence naming the tables and steps you expect.
confidence: from 0 to 1, how sure you are.

The tables:
"""

ROUTE_SCHEMA = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "difficulty": {"type": "string", "enum": list(Difficulty.__args__)},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
    },
    "required": ["reasoning", "difficulty", "confidence"],
    "additionalProperties": False,
}


class Judgement(BaseModel):
    reasoning: str = Field(min_length=1)
    difficulty: Difficulty
    confidence: float = Field(ge=0, le=1)


@dataclass(frozen=True)
class Routing:
    model: str
    difficulty: str | None
    reasoning: str
    confidence: float
    router_model: str | None = None
    usage: Usage = Usage()
    failed: bool = False


class Router:
    def __init__(self, guide: Guide, judge: ModelClient, clients: dict[str, ModelClient]):
        self.judge = judge
        self.clients = clients
        self.rules = ROUTE_RULES + guide.summary

    def client_for(self, model: str) -> ModelClient:
        return self.clients[model]

    def choose(self, question: str, choice: str = AUTO) -> Routing:
        if choice != AUTO:
            if choice not in self.clients:
                raise ValueError(f"{choice} isn't one of the models: {', '.join(CHOICES)}.")
            return Routing(choice, None, "Chosen by the user.", 1.0)
        usage, problem = Usage(), ""
        for _ in range(ATTEMPTS):
            try:
                reply = self.judge.start(self.rules, [], ROUTE_SCHEMA, "low").ask(question)
            except LimitReached:
                raise
            except Exception as error:
                problem = f"the router could not run ({type(error).__name__})"
                continue
            usage += reply.usage
            try:
                judged = Judgement.model_validate(reply.final)
            except ValidationError:
                problem = "the router's reply was not in the agreed format"
                continue
            return Routing(
                TIERS[judged.difficulty],
                judged.difficulty,
                judged.reasoning,
                judged.confidence,
                self.judge.model,
                usage,
            )
        return Routing(
            TIERS[FALLBACK],
            FALLBACK,
            f"Sent to the {FALLBACK} model because {problem}.",
            0.0,
            self.judge.model,
            usage,
            failed=True,
        )


def make_router(guide: Guide, requests_per_minute: float | None = None) -> Router:
    clients = {model: ModelClient(model, requests_per_minute) for model in TIERS.values()}
    return Router(guide, ModelClient(ROUTE_MODEL, requests_per_minute), clients)
