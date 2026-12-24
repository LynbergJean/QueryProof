import asyncio
import logging
import os
from datetime import date, datetime

from psycopg import OperationalError

from ..agent import DEFAULT_MODEL, Agent
from ..database import Database, QueryFailed, Result
from ..guard import UnsafeQuery
from ..models import LimitReached, ModelClient, is_gemini
from ..semantic import Guide
from .logs import request_id, set_up_logging
from .records import Query
from .repositories.queries import QueryRepository
from .settings import Settings
from .store import make_pool

logger = logging.getLogger("queryproof.api.worker")
AT_ONCE = 2
POLL_SECONDS = 1
RETRY_SECONDS = 5


class CannotRun(Exception):
    pass


def make_agent(database: Database, guide: Guide) -> Agent | None:
    key = "GEMINI_API_KEY" if is_gemini(DEFAULT_MODEL) else "ANTHROPIC_API_KEY"
    if not os.environ.get(key):
        logger.warning("%s is not set, so questions will fail. SQL still works.", key)
        return None
    return Agent(database, guide, ModelClient(DEFAULT_MODEL))


def to_json(result: Result) -> dict:
    rows = [
        [value.isoformat() if isinstance(value, (date, datetime)) else value for value in row]
        for row in result.rows
    ]
    return {
        "columns": result.columns,
        "rows": rows,
        "truncated": result.truncated,
        "seconds": round(result.seconds, 2),
    }


class Runner:
    def __init__(self, database: Database, agent: Agent | None):
        self.database = database
        self.agent = agent

    def run(self, query: Query) -> dict:
        if query.kind == "sql":
            return to_json(self.database.run(query.text))
        if self.agent is None:
            raise CannotRun("The AI is not set up, so it cannot answer questions.")
        answer = self.agent.ask(query.text)
        if answer.status == "failed":
            raise CannotRun(answer.text)
        return {
            "status": answer.status,
            "answer": answer.text,
            "sql": answer.sql,
            "table": to_json(answer.result) if answer.result else None,
            "cost_usd": answer.cost_usd,
            "seconds": round(answer.seconds, 2),
        }


async def run_one(queries: QueryRepository, runner: Runner) -> bool:
    query = await queries.claim_next()
    if query is None:
        return False
    request_id.set(str(query.id)[:8])
    logger.info("Running %s %s", query.kind, query.id)
    try:
        result = await asyncio.to_thread(runner.run, query)
    except (UnsafeQuery, QueryFailed, CannotRun) as error:
        logger.info("Query %s failed: %s", query.id, error)
        await queries.fail(query.id, str(error))
    except LimitReached:
        logger.warning("The AI's request limit is used up")
        await queries.fail(query.id, "The AI has reached its request limit. Try again later.")
    except Exception:
        logger.exception("Query %s crashed", query.id)
        await queries.fail(query.id, "Something went wrong on our side.")
    else:
        await queries.finish(query.id, result)
        logger.info("Finished %s", query.id)
    return True


async def keep_running(queries: QueryRepository, runner: Runner) -> None:
    while True:
        try:
            worked = await run_one(queries, runner)
        except OperationalError as error:
            logger.error("The app database did not answer: %s", error)
            await asyncio.sleep(RETRY_SECONDS)
            continue
        if not worked:
            await asyncio.sleep(POLL_SECONDS)


async def main() -> None:
    set_up_logging()
    guide = Guide()
    database = Database(guide.tables, size=AT_ONCE)
    runner = Runner(database, make_agent(database, guide))
    async with make_pool(Settings.from_env()) as pool, asyncio.TaskGroup() as tasks:
        logger.info("Worker started")
        for _ in range(AT_ONCE):
            tasks.create_task(keep_running(QueryRepository(pool), runner))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Worker stopped")
