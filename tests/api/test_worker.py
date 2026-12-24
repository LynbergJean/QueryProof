import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from queryproof.agent import Answer
from queryproof.api.records import Query
from queryproof.api.worker import Runner, run_one
from queryproof.database import QueryFailed, Result
from queryproof.models import LimitReached

pytestmark = pytest.mark.anyio
RESULT = Result(["DAY", "N"], [(datetime(2025, 7, 1), 42)], False, 0.123)


class Waiting:
    def __init__(self, kind="sql"):
        now = datetime.now(UTC)
        self.query = Query(uuid4(), uuid4(), kind, "text", "running", None, None, now, now, None)
        self.saved = None

    async def claim_next(self):
        query, self.query = self.query, None
        return query

    async def finish(self, _, result):
        self.saved = json.loads(json.dumps(result))

    async def fail(self, _, error):
        self.saved = error


class Fake:
    def __init__(self, outcome):
        self.outcome = outcome

    def run(self, _):
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome

    ask = run


async def test_saves_the_rows():
    waiting = Waiting()
    assert await run_one(waiting, Runner(Fake(RESULT), None))
    assert waiting.saved == {
        "columns": ["DAY", "N"],
        "rows": [["2025-07-01T00:00:00", 42]],
        "truncated": False,
        "seconds": 0.12,
    }


async def test_does_nothing_when_nothing_waits():
    waiting = Waiting()
    waiting.query = None
    assert not await run_one(waiting, Runner(Fake(RESULT), None))


async def test_saves_the_ai_answer():
    waiting = Waiting("question")
    answer = Answer("q", "m", "search", "answered", "There were 42.", "select 1", RESULT)
    await run_one(waiting, Runner(Fake(RESULT), Fake(answer)))
    assert waiting.saved["answer"] == "There were 42." and waiting.saved["table"]["rows"]


@pytest.mark.parametrize(
    ("outcome", "message"),
    [
        (QueryFailed("ORA-00904: invalid identifier"), "ORA-00904"),
        (LimitReached("quota"), "Try again later"),
        (RuntimeError("private detail"), "Something went wrong"),
        (Answer("q", "m", "search", "failed", "The model stopped early."), "stopped early"),
    ],
)
async def test_saves_why_it_failed(outcome, message):
    waiting = Waiting("question")
    await run_one(waiting, Runner(Fake(RESULT), Fake(outcome)))
    assert message in waiting.saved and "private" not in waiting.saved


async def test_questions_fail_clearly_without_an_ai_key():
    waiting = Waiting("question")
    await run_one(waiting, Runner(Fake(RESULT), None))
    assert "not set up" in waiting.saved
