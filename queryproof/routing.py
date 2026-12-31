"""The model router: the cheapest model judges how hard a question is to answer in SQL,
and picks the model that answers it.

  simple    one table, a plain lookup, count or total          gemini-3.1-flash-lite
  light     one table with grouping, dates or a top-N list,    gemini-3.5-flash-lite
            or one plain join
  standard  two or three tables, grouping, dates, ranking      gemini-helium
  hard      four or more tables, subqueries, window functions, gemini-4-neon
            ratios across tables, comparing periods
  hardest   several hard steps at once, or a term that must    gemini-4-carbon
            be defined carefully first

A user can also name a model, and then the router only passes it on. If the router
fails, the question goes to the standard model, which the evals have checked. If a
model the router picked fails to answer, the agent tries once more with the model
escalate names: the standard model after a cheap one, the hardest after the rest.
"""

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .models import LimitReached, ModelClient, Usage
from .semantic import Guide

ROUTE_MODEL = "gemini-3.1-flash-lite"
AUTO = "auto"
ATTEMPTS = 2

Difficulty = Literal["simple", "light", "standard", "hard", "hardest"]
TIERS: dict[str, str] = {
    "simple": "gemini-3.1-flash-lite",
    "light": "gemini-3.5-flash-lite",
    "standard": "gemini-helium",
    "hard": "gemini-4-neon",
    "hardest": "gemini-4-carbon",
}
FALLBACK: Difficulty = "standard"
HARDEST = TIERS["hardest"]
CHOICES = (AUTO, *TIERS.values())


def escalate(model: str) -> str | None:
    """The model to try once more with, after this one failed to answer.

    A cheap model goes up to the standard one, which answers almost everything for a
    fraction of the hardest model's price. The standard and hard models go up to the
    hardest. The hardest, or a model that isn't a level, has nowhere to go.
    """
    levels = list(TIERS.values())
    if model not in levels or model == HARDEST:
        return None
    standard = TIERS[FALLBACK]
    return standard if levels.index(model) < levels.index(standard) else HARDEST

ROUTE_RULES = """\
You judge how hard it is to answer a question about a database by writing Oracle SQL.
You never answer the question. Reply with JSON in the given schema.

- simple: one table, with a plain filter, count, total, average, minimum or maximum.
- light: one table with grouping, a date range or a top-N list, or a single plain join.
- standard: two or three tables joined, with grouping, date logic or ranking.
- hard: four or more tables, subqueries or window functions, ratios or shares that
  combine tables, or comparisons across time periods.
- hardest: several of the hard steps in one question, steps that each depend on the
  one before, or a business term that must be defined carefully before it can be
  counted.

If the question is vague, judge the most likely meaning. When torn between two levels,
pick the higher one.

reasoning: one short sentence naming the tables and steps you expect.
confidence: from 0 to 1, how sure you are.
about_the_data: false only when the request is not a question about this data at all:
another topic (cars, stocks, cooking), a question about the person or about you,
role-play, or a request to act as someone. Then difficulty is simple. A question the
tables might not hold, a vague question or a short follow-up to the earlier chat is
still about the data: true. So is a question about the earlier chat, such as what a
query did or how an answer was worked out.

The tables:
"""

ROUTE_SCHEMA = {
    "type": "object",
    "properties": {
        "reasoning": {"type": "string"},
        "difficulty": {"type": "string", "enum": list(Difficulty.__args__)},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "about_the_data": {"type": "boolean"},
    },
    "required": ["reasoning", "difficulty", "confidence", "about_the_data"],
    "additionalProperties": False,
}


class Judgement(BaseModel):
    reasoning: str = Field(min_length=1)
    difficulty: Difficulty
    confidence: float = Field(ge=0, le=1)
    about_the_data: bool = True


@dataclass(frozen=True)
class Routing:
    model: str
    difficulty: str | None
    reasoning: str
    confidence: float
    router_model: str | None = None
    usage: Usage = Usage()
    failed: bool = False
    about_the_data: bool = True


class Router:
    def __init__(self, guide: Guide, judge: ModelClient, clients: dict[str, ModelClient]):
        self.judge = judge
        self.clients = clients
        self.rules = ROUTE_RULES + guide.summary

    def choose(self, question: str, choice: str = AUTO, context: str | None = None) -> Routing:
        if choice != AUTO:
            if choice not in self.clients:
                raise ValueError(f"{choice} isn't one of the models: {', '.join(CHOICES)}.")
            return Routing(choice, None, "Chosen by the user.", 1.0)
        usage, problem = Usage(), ""
        asked = f"{context}\n\nThe new question:\n{question}" if context else question
        for _ in range(ATTEMPTS):
            try:
                reply = self.judge.start(self.rules, [], ROUTE_SCHEMA, "low").ask(asked)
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
                about_the_data=judged.about_the_data,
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
