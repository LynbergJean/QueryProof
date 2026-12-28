from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pymongo.asynchronous.database import AsyncDatabase
from queryproof.semantic import Guide

from app.db.mongo_db import get_db
from app.dependencies import AdminUser, get_admin
from app.models.audit import AuditAction, AuditEvent
from app.models.permissions import Permission, TableAccess
from app.models.schema_map import MapFeedback
from app.models.users import UserInDB
from app.repositories import audit, map_feedback, permissions, users

router = APIRouter(prefix="/admin", tags=["admin"], dependencies=[Depends(get_admin)])

KNOWN_TABLES = frozenset(table.upper() for table in Guide("all").tables)


async def find_user(db: AsyncDatabase, user_id: str) -> UserInDB:
    user = await users.find_by_id(db, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No user has this id.")
    return user


@router.get("/users/{user_id}/tables", response_model=Permission)
async def get_tables(user_id: str, db: Annotated[AsyncDatabase, Depends(get_db)]):
    user = await find_user(db, user_id)
    return Permission(user_id=user.id, tables=await permissions.tables_for(db, user.id))


@router.put("/users/{user_id}/tables", response_model=Permission)
async def set_tables(
    user_id: str,
    access: TableAccess,
    admin: AdminUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
):
    user = await find_user(db, user_id)
    unknown = sorted(set(access.tables) - KNOWN_TABLES)
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"These tables don't exist: {', '.join(unknown)}.",
        )
    permission = await permissions.set_tables(db, user.id, access.tables)
    ip = request.client.host if request.client else None
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.TABLES_CHANGED,
            user_id=admin.id,
            ip=ip,
            detail={"for_user_id": user.id, "tables": ",".join(access.tables)},
        ),
    )
    return permission


@router.get("/map-feedback", response_model=list[MapFeedback])
async def get_map_feedback(db: Annotated[AsyncDatabase, Depends(get_db)]):
    return await map_feedback.open_items(db)
