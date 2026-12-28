from datetime import datetime, timedelta

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase


async def take_turn(
    db: AsyncDatabase, user_id: str, limit: int, seconds: int, min_gap: int, now: datetime
) -> float | None:
    window = timedelta(seconds=seconds)
    owner = ObjectId(user_id)
    last = await db.query_turns.find_one({"user_id": owner}, sort=[("at", DESCENDING)])
    if last is not None:
        since_last = (now - last["at"]).total_seconds()
        if since_last < min_gap:
            return min_gap - since_last
    turn = await db.query_turns.insert_one(
        {"user_id": owner, "at": now, "expires_at": now + window}
    )
    recent = {"user_id": owner, "at": {"$gt": now - window}}
    if await db.query_turns.count_documents(recent) <= limit:
        return None
    await db.query_turns.delete_one({"_id": turn.inserted_id})
    oldest = await db.query_turns.find_one(recent, sort=[("at", ASCENDING)])
    if oldest is None:
        return 0.0
    return max((oldest["at"] + window - now).total_seconds(), 0.0)
