from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core import input_checks
from app.db.mongo_db import get_db
from app.dependencies import CurrentUser
from app.models.appeals import (
    MAX_APPEAL_LENGTH,
    Appeal,
    AppealCreate,
    AppealStatus,
    RestrictionShown,
)
from app.models.audit import AuditAction, AuditEvent
from app.repositories import appeals, audit, restrictions

router = APIRouter(prefix="/appeals", tags=["appeals"])


@router.get("/mine", response_model=AppealStatus)
async def mine(user: CurrentUser, db: Annotated[AsyncDatabase, Depends(get_db)]):
    active = await restrictions.active_for(db, user.id, datetime.now(UTC))
    shown = None
    if active is not None:
        shown = RestrictionShown(kind=active.kind, reason=active.reason, until=active.until)
    return AppealStatus(restriction=shown, appeals=await appeals.for_user(db, user.id))


@router.post("", response_model=Appeal, status_code=status.HTTP_201_CREATED)
async def send(
    body: AppealCreate,
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
):
    ip = request.client.host if request.client else None
    active = await restrictions.active_for(db, user.id, datetime.now(UTC))
    if active is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "You aren't paused or banned.")
    problem = input_checks.problem_with(body.message, MAX_APPEAL_LENGTH, "appeal")
    if problem is not None:
        await audit.record(
            db,
            AuditEvent(
                action=AuditAction.INPUT_REJECTED,
                user_id=user.id,
                ip=ip,
                detail={"reason": problem, "appeal": input_checks.visible(body.message)},
            ),
        )
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    appeal = Appeal(
        user_id=user.id,
        restriction_id=active.id,
        kind=active.kind,
        reason=active.reason,
        message=input_checks.clean(body.message),
    )
    try:
        saved = await appeals.add(db, appeal)
    except DuplicateKeyError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "You already appealed this. An admin will reply."
        )
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.APPEAL_SENT,
            user_id=user.id,
            ip=ip,
            detail={"appeal_id": saved.id, "kind": active.kind},
        ),
    )
    return saved
