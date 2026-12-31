import math
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from pymongo.asynchronous.database import AsyncDatabase

from app.core import input_checks, moderation
from app.core.security import InvalidToken, read_access_token
from app.core.settings import settings
from app.db.mongo_db import get_db
from app.models.audit import AuditAction, AuditEvent
from app.models.queries import MAX_QUESTION_LENGTH, QueryRequest
from app.models.users import UserInDB
from app.repositories import audit, query_turns, restrictions, users

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    db: Annotated[AsyncDatabase, Depends(get_db)],
) -> UserInDB:
    not_signed_in = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Sign in again: the token is missing, wrong or expired.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        user_id = read_access_token(token)
    except InvalidToken:
        raise not_signed_in
    user = await users.find_by_id(db, user_id)
    if user is None:
        raise not_signed_in
    return user


CurrentUser = Annotated[UserInDB, Depends(get_current_user)]


async def get_admin(user: CurrentUser) -> UserInDB:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only admins can do this.")
    return user


AdminUser = Annotated[UserInDB, Depends(get_admin)]


async def check_not_restricted(
    user: CurrentUser, db: Annotated[AsyncDatabase, Depends(get_db)]
) -> None:
    restriction = await restrictions.active_for(db, user.id, datetime.now(UTC))
    if restriction is None:
        return
    message, wait = moderation.refusal(restriction)
    headers = {"Retry-After": str(wait)} if wait else None
    raise HTTPException(status.HTTP_403_FORBIDDEN, message, headers=headers)


async def check_query_limit(
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
) -> None:
    wait = await query_turns.take_turn(
        db,
        user.id,
        settings.QUERY_LIMIT,
        settings.QUERY_LIMIT_SECONDS,
        settings.QUERY_MIN_GAP_SECONDS,
        datetime.now(UTC),
    )
    if wait is None:
        return
    seconds = max(math.ceil(wait), 1)
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.RATE_LIMITED,
            user_id=user.id,
            ip=request.client.host if request.client else None,
            detail={"wait_seconds": str(seconds)},
        ),
    )
    raise HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Too many questions. Try again in {seconds} seconds.",
        headers={"Retry-After": str(seconds)},
    )


def about(seconds: int) -> str:
    if seconds < 3600:
        minutes = math.ceil(seconds / 60)
        return f"{minutes} minute{'s' if minutes > 1 else ''}"
    hours = math.ceil(seconds / 3600)
    return f"{hours} hour{'s' if hours > 1 else ''}"


async def check_daily_limit(
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
) -> None:
    limit = settings.DAILY_QUESTION_LIMIT
    wait = await query_turns.take_daily_question(db, user.id, limit, datetime.now(UTC))
    if wait is None:
        return
    seconds = max(math.ceil(wait), 1)
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.RATE_LIMITED,
            user_id=user.id,
            ip=request.client.host if request.client else None,
            detail={"wait_seconds": str(seconds), "limit": "daily"},
        ),
    )
    raise HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"You've used your {limit} questions for today. "
        f"You can ask more in about {about(seconds)}.",
        headers={"Retry-After": str(seconds)},
    )


async def checked_question(
    query: QueryRequest,
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
) -> str:
    problem = input_checks.problem_with(query.question, MAX_QUESTION_LENGTH)
    if problem is None:
        return input_checks.clean(query.question)
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.INPUT_REJECTED,
            user_id=user.id,
            ip=request.client.host if request.client else None,
            detail={"reason": problem, "question": input_checks.visible(query.question)},
        ),
    )
    raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)


CheckedQuestion = Annotated[str, Depends(checked_question)]
