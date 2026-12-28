from bson import ObjectId
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.models.schema_map import MapFeedback


async def add(db: AsyncDatabase, feedback: MapFeedback) -> MapFeedback:
    document = feedback.model_dump(exclude={"id"})
    document["user_id"] = ObjectId(feedback.user_id)
    inserted = await db.map_feedback.insert_one(document)
    return feedback.model_copy(update={"id": str(inserted.inserted_id)})


async def open_items(db: AsyncDatabase, limit: int = 100) -> list[MapFeedback]:
    cursor = db.map_feedback.find({"status": "open"}).sort("at", DESCENDING).limit(limit)
    return [MapFeedback.model_validate(document) async for document in cursor]
