from bson import ObjectId
from pymongo.asynchronous.database import AsyncDatabase

from app.models.permissions import Permission


async def tables_for(db: AsyncDatabase, user_id: str) -> list[str]:
    document = await db.permissions.find_one({"user_id": ObjectId(user_id)})
    return document["tables"] if document else []


async def set_tables(db: AsyncDatabase, user_id: str, tables: list[str]) -> Permission:
    await db.permissions.update_one(
        {"user_id": ObjectId(user_id)},
        {"$set": {"tables": tables}},
        upsert=True,
    )
    return Permission(user_id=user_id, tables=tables)
