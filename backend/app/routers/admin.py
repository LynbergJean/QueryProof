from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pymongo.asynchronous.database import AsyncDatabase
from queryproof.semantic import Guide

from app.db.mongo_db import get_db
from app.dependencies import AdminUser, get_admin
from app.models.appeals import Appeal, AppealDecision
from app.models.audit import AuditAction, AuditEvent
from app.models.permissions import Permission, TableAccess
from app.models.query_issues import IssueReview, QueryIssue
from app.models.restrictions import BanRequest, Restriction
from app.models.schema_map import MapFeedback
from app.models.users import UserInDB
from app.repositories import (
    appeals,
    audit,
    map_feedback,
    permissions,
    query_issues,
    restrictions,
    users,
)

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


@router.get("/users/{user_id}/restrictions", response_model=list[Restriction])
async def get_restrictions(user_id: str, db: Annotated[AsyncDatabase, Depends(get_db)]):
    user = await find_user(db, user_id)
    return await restrictions.history(db, user.id)


@router.post(
    "/users/{user_id}/ban", response_model=Restriction, status_code=status.HTTP_201_CREATED
)
async def ban(
    user_id: str,
    body: BanRequest,
    admin: AdminUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
):
    user = await find_user(db, user_id)
    if user.id == admin.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "You can't ban yourself.")
    restriction = await restrictions.add(
        db, Restriction(user_id=user.id, kind="ban", reason=body.reason, by=admin.id)
    )
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.USER_BANNED,
            user_id=admin.id,
            ip=request.client.host if request.client else None,
            detail={"for_user_id": user.id, "by": "admin", "reason": body.reason},
        ),
    )
    return restriction


@router.delete("/users/{user_id}/ban", status_code=status.HTTP_204_NO_CONTENT)
async def lift_restrictions(
    user_id: str,
    admin: AdminUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
):
    user = await find_user(db, user_id)
    if not await restrictions.lift(db, user.id, datetime.now(UTC)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This user isn't paused or banned.")
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.USER_UNBANNED,
            user_id=admin.id,
            ip=request.client.host if request.client else None,
            detail={"for_user_id": user.id},
        ),
    )


@router.get("/query-issues", response_model=list[QueryIssue])
async def get_query_issues(db: Annotated[AsyncDatabase, Depends(get_db)]):
    return await query_issues.open_items(db)


@router.post("/query-issues/{issue_id}/review", response_model=QueryIssue)
async def review_query_issue(
    issue_id: str, body: IssueReview, db: Annotated[AsyncDatabase, Depends(get_db)]
):
    reviewed = await query_issues.review(db, issue_id, body.use, body.note, datetime.now(UTC))
    if reviewed is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such query to review.")
    return reviewed
@router.get("/appeals", response_model=list[Appeal])
async def get_appeals(db: Annotated[AsyncDatabase, Depends(get_db)]):
    return await appeals.open_items(db)


@router.post("/appeals/{appeal_id}/decision", response_model=Appeal)
async def decide_appeal(
    appeal_id: str,
    body: AppealDecision,
    admin: AdminUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
):
    appeal = await appeals.find(db, appeal_id)
    if appeal is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such appeal.")
    now = datetime.now(UTC)
    decided = await appeals.decide(db, appeal_id, body.accept, body.reply, admin.id, now)
    if decided is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This appeal was already decided.")
    if body.accept:
        await restrictions.lift(db, appeal.user_id, now)
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.APPEAL_DECIDED,
            user_id=admin.id,
            ip=request.client.host if request.client else None,
            detail={
                "appeal_id": appeal_id,
                "for_user_id": appeal.user_id,
                "accepted": str(body.accept).lower(),
            },
        ),
    )
    return decided

