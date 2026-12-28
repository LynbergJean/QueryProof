from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.models.restrictions import Restriction


def _owner(user_id: str) -> ObjectId:
    return ObjectId(user_id)


async def add(db: AsyncDatabase, restriction: Restriction) -> Restriction:
    document = restriction.model_dump(exclude={"id"})
    document["user_id"] = _owner(restriction.user_id)
    inserted = await db.restrictions.insert_one(document)
    return restriction.model_copy(update={"id": str(inserted.inserted_id)})


async def active_for(db: AsyncDatabase, user_id: str, now: datetime) -> Restriction | None:
    in_force = {
        "user_id": _owner(user_id),
        "lifted_at": None,
        "$or": [{"kind": "ban"}, {"until": {"$gt": now}}],
    }
    ban = await db.restrictions.find_one(in_force | {"kind": "ban"})
    if ban is not None:
        return Restriction.model_validate(ban)
    pause = await db.restrictions.find_one(in_force, sort=[("until", DESCENDING)])
    return Restriction.model_validate(pause) if pause else None


async def lift(db: AsyncDatabase, user_id: str, now: datetime) -> int:
    lifted = await db.restrictions.update_many(
        {
            "user_id": _owner(user_id),
            "lifted_at": None,
            "$or": [{"kind": "ban"}, {"until": {"$gt": now}}],
        },
        {"$set": {"lifted_at": now}},
    )
    return lifted.modified_count


async def history(db: AsyncDatabase, user_id: str) -> list[Restriction]:
    try:
        owner = _owner(user_id)
    except InvalidId:
        return []
    cursor = db.restrictions.find({"user_id": owner}).sort("at", DESCENDING)
    return [Restriction.model_validate(document) async for document in cursor]


async def blocks_since(db: AsyncDatabase, user_id: str, since: datetime) -> int:
    return await db.audit_logs.count_documents(
        {
            "user_id": _owner(user_id),
            "action": "query",
            "detail.status": "blocked",
            "detail.screen_failed": "false",
            "at": {"$gt": since},
        }
    )
