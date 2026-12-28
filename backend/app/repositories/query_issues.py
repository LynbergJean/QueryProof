from datetime import datetime

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import DESCENDING
from pymongo.asynchronous.database import AsyncDatabase

from app.models.query_issues import QueryIssue


async def add_many(db: AsyncDatabase, issues: list[QueryIssue]) -> None:
    if not issues:
        return
    documents = []
    for issue in issues:
        document = issue.model_dump(exclude={"id"})
        document["user_id"] = ObjectId(issue.user_id)
        documents.append(document)
    await db.query_issues.insert_many(documents)


async def open_items(db: AsyncDatabase, limit: int = 200) -> list[QueryIssue]:
    cursor = db.query_issues.find({"status": "open"}).sort("at", DESCENDING).limit(limit)
    return [QueryIssue.model_validate(document) async for document in cursor]


async def review(
    db: AsyncDatabase, issue_id: str, use: str, note: str | None, at: datetime
) -> QueryIssue | None:
    try:
        key = ObjectId(issue_id)
    except InvalidId:
        return None
    document = await db.query_issues.find_one_and_update(
        {"_id": key},
        {"$set": {"status": "reviewed", "use": use, "review_note": note, "reviewed_at": at}},
        return_document=True,
    )
    return QueryIssue.model_validate(document) if document else None
