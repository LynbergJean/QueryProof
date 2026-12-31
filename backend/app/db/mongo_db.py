from fastapi import Request
from pymongo import ASCENDING, DESCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.core.settings import settings


def create_client() -> AsyncMongoClient:
    return AsyncMongoClient(settings.MONGO_DB_URL, tz_aware=True)


async def prepare(db: AsyncDatabase) -> None:
    await db.users.create_index("email", unique=True)
    await db.audit_logs.create_index([("user_id", ASCENDING), ("at", DESCENDING)])
    await db.permissions.create_index("user_id", unique=True)
    await db.query_turns.create_index([("user_id", ASCENDING), ("at", ASCENDING)])
    await db.query_turns.create_index("expires_at", expireAfterSeconds=0)
    await db.daily_questions.create_index([("user_id", ASCENDING), ("at", ASCENDING)])
    await db.daily_questions.create_index("expires_at", expireAfterSeconds=0)
    await db.map_feedback.create_index([("status", ASCENDING), ("at", DESCENDING)])
    await db.restrictions.create_index([("user_id", ASCENDING), ("lifted_at", ASCENDING)])
    await db.appeals.create_index("restriction_id", unique=True)
    await db.appeals.create_index([("status", ASCENDING), ("at", ASCENDING)])
    await db.query_threads.create_index("expires_at", expireAfterSeconds=0)
    await db.query_issues.create_index([("status", ASCENDING), ("at", DESCENDING)])
    await db.sessions.create_index([("user_id", ASCENDING), ("updated_at", DESCENDING)])


async def get_db(request: Request) -> AsyncDatabase:
    return request.app.state.mongo[settings.MONGO_MAIN_DB_NAME]
