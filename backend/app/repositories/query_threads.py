from datetime import datetime, timedelta

from pymongo.asynchronous.database import AsyncDatabase


async def keep(
    db: AsyncDatabase, thread_id: str, user_id: str, at: datetime, hours: int
) -> None:
    await db.query_threads.update_one(
        {"_id": thread_id},
        {
            "$set": {"user_id": user_id, "waiting": True, "at": at},
            "$setOnInsert": {"expires_at": at + timedelta(hours=hours)},
        },
        upsert=True,
    )


async def is_waiting_for(db: AsyncDatabase, thread_id: str, user_id: str) -> bool:
    found = await db.query_threads.find_one(
        {"_id": thread_id, "user_id": user_id, "waiting": True}
    )
    return found is not None


async def done(db: AsyncDatabase, thread_id: str) -> None:
    await db.query_threads.update_one({"_id": thread_id}, {"$set": {"waiting": False}})


async def steps_logged(db: AsyncDatabase, thread_id: str) -> int:
    found = await db.query_threads.find_one({"_id": thread_id}, {"steps_logged": 1})
    return (found or {}).get("steps_logged", 0)


async def set_steps_logged(db: AsyncDatabase, thread_id: str, count: int) -> None:
    await db.query_threads.update_one({"_id": thread_id}, {"$set": {"steps_logged": count}})
