from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.models.appeals import Appeal


async def add(db: AsyncDatabase, appeal: Appeal) -> Appeal:
    document = appeal.model_dump(exclude={"id"})
    document["user_id"] = ObjectId(appeal.user_id)
    document["restriction_id"] = ObjectId(appeal.restriction_id)
    inserted = await db.appeals.insert_one(document)
    return appeal.model_copy(update={"id": str(inserted.inserted_id)})


async def has_one_for(db: AsyncDatabase, restriction_id: str) -> bool:
    return await db.appeals.find_one({"restriction_id": ObjectId(restriction_id)}) is not None


async def for_user(db: AsyncDatabase, user_id: str) -> list[Appeal]:
    cursor = db.appeals.find({"user_id": ObjectId(user_id)}).sort("at", DESCENDING)
    return [Appeal.model_validate(document) async for document in cursor]


async def open_items(db: AsyncDatabase) -> list[Appeal]:
    cursor = db.appeals.find({"status": "open"}).sort("at", ASCENDING)
    return [Appeal.model_validate(document) async for document in cursor]


async def find(db: AsyncDatabase, appeal_id: str) -> Appeal | None:
    try:
        document = await db.appeals.find_one({"_id": ObjectId(appeal_id)})
    except InvalidId:
        return None
    return Appeal.model_validate(document) if document else None


async def decide(
    db: AsyncDatabase, appeal_id: str, accept: bool, reply: str, admin_id: str, at: datetime
) -> Appeal | None:
    document = await db.appeals.find_one_and_update(
        {"_id": ObjectId(appeal_id), "status": "open"},
        {
            "$set": {
                "status": "accepted" if accept else "rejected",
                "reply": reply,
                "decided_by": ObjectId(admin_id),
                "decided_at": at,
            }
        },
        return_document=True,
    )
    return Appeal.model_validate(document) if document else None
