from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pymongo.asynchronous.database import AsyncDatabase
from queryproof import schema_map

from app.db.mongo_db import get_db
from app.dependencies import CurrentUser
from app.models.audit import AuditAction, AuditEvent
from app.models.schema_map import MapFeedback, MapFeedbackCreate, SchemaMap
from app.models.users import UserInDB
from app.repositories import audit, map_feedback, permissions

router = APIRouter(prefix="/schema", tags=["schema"])

FULL_MAP = schema_map.load()


async def map_for(db: AsyncDatabase, user: UserInDB) -> dict:
    if user.is_admin:
        return FULL_MAP
    return schema_map.for_tables(FULL_MAP, await permissions.tables_for(db, user.id))


@router.get("/map", response_model=SchemaMap)
async def get_map(user: CurrentUser, db: Annotated[AsyncDatabase, Depends(get_db)]):
    return await map_for(db, user)


@router.post("/feedback", response_model=MapFeedback, status_code=status.HTTP_201_CREATED)
async def give_feedback(
    body: MapFeedbackCreate,
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
):
    tables = {table["name"]: table for table in (await map_for(db, user))["tables"]}
    name = body.table.strip().lower()
    if name not in tables:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"There's no table {name} on your map.")
    column = body.column.strip().lower() if body.column else None
    if column and column not in {c["name"] for c in tables[name]["columns"]}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Table {name} has no column {column}.")
    feedback = await map_feedback.add(
        db, MapFeedback(user_id=user.id, table=name, column=column, message=body.message)
    )
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.MAP_FEEDBACK,
            user_id=user.id,
            ip=request.client.host if request.client else None,
            detail={"table": name, "column": column or ""},
        ),
    )
    return feedback
