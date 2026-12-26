from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.models.audit import AuditEvent


async def record(db: AsyncDatabase, event: AuditEvent) -> None:
    document = event.model_dump()
    if event.user_id is not None:
        document["user_id"] = ObjectId(event.user_id)
    await db.audit_logs.insert_one(document)


async def for_user(db: AsyncDatabase, user_id: str, limit: int = 50) -> list[AuditEvent]:
    try:
        object_id = ObjectId(user_id)
    except InvalidId:
        return []
    cursor = db.audit_logs.find({"user_id": object_id}).sort("at", DESCENDING).limit(limit)
    return [AuditEvent.model_validate(document) async for document in cursor]
