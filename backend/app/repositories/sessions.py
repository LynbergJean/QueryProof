from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.models.sessions import Session, SessionListItem, SessionTurn


def _key(session_id: str) -> ObjectId | None:
    try:
        return ObjectId(session_id)
    except (InvalidId, TypeError):
        return None


async def create(db: AsyncDatabase, session: Session) -> Session:
    document = session.model_dump(exclude={"id"})
    document["user_id"] = ObjectId(session.user_id)
    if session.carried_from:
        document["carried_from"] = ObjectId(session.carried_from)
    inserted = await db.sessions.insert_one(document)
    return session.model_copy(update={"id": str(inserted.inserted_id)})


async def find(db: AsyncDatabase, session_id: str, user_id: str) -> Session | None:
    key = _key(session_id)
    if key is None:
        return None
    document = await db.sessions.find_one({"_id": key, "user_id": ObjectId(user_id)})
    return Session.model_validate(document) if document else None


async def list_for(db: AsyncDatabase, user_id: str) -> list[SessionListItem]:
    cursor = db.sessions.find(
        {"user_id": ObjectId(user_id)},
        {"title": 1, "updated_at": 1, "carried_from": 1, "carried_to": 1},
    ).sort("updated_at", DESCENDING)
    return [
        SessionListItem(
            id=str(document["_id"]),
            title=document["title"],
            updated_at=document["updated_at"],
            carried_from=str(document["carried_from"]) if document.get("carried_from") else None,
            carried_to=str(document["carried_to"]) if document.get("carried_to") else None,
        )
        async for document in cursor
    ]


async def add_turn(
    db: AsyncDatabase, session_id: str, turn: SessionTurn, tokens: int, at: datetime
) -> None:
    document = turn.model_dump()
    if turn.table is not None:
        document["table"] = turn.table.model_dump(mode="json")
    if turn.thread_id is not None:
        replaced = await db.sessions.update_one(
            {"_id": ObjectId(session_id), "turns.thread_id": turn.thread_id},
            {
                "$set": {"turns.$": document, "updated_at": at},
                "$inc": {"tokens": tokens},
            },
        )
        if replaced.matched_count == 1:
            return
    await db.sessions.update_one(
        {"_id": ObjectId(session_id)},
        {
            "$push": {"turns": document},
            "$inc": {"tokens": tokens},
            "$set": {"updated_at": at},
        },
    )


async def carried_to(db: AsyncDatabase, session_id: str, new_id: str) -> None:
    await db.sessions.update_one(
        {"_id": ObjectId(session_id)}, {"$set": {"carried_to": ObjectId(new_id)}}
    )


async def rename(db: AsyncDatabase, session_id: str, user_id: str, title: str) -> bool:
    key = _key(session_id)
    if key is None:
        return False
    found = await db.sessions.update_one(
        {"_id": key, "user_id": ObjectId(user_id)}, {"$set": {"title": title}}
    )
    return found.matched_count == 1


async def delete(db: AsyncDatabase, session_id: str, user_id: str) -> bool:
    key = _key(session_id)
    if key is None:
        return False
    gone = await db.sessions.delete_one({"_id": key, "user_id": ObjectId(user_id)})
    return gone.deleted_count == 1
