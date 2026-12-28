from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pymongo.asynchronous.database import AsyncDatabase

from app.core import input_checks
from app.db.mongo_db import get_db
from app.dependencies import CurrentUser
from app.models.sessions import MAX_TITLE_LENGTH, Session, SessionListItem, SessionRename
from app.repositories import sessions

router = APIRouter(prefix="/sessions", tags=["sessions"])

NOT_FOUND = "There is no such chat."


@router.get("", response_model=list[SessionListItem])
async def list_sessions(user: CurrentUser, db: Annotated[AsyncDatabase, Depends(get_db)]):
    return await sessions.list_for(db, user.id)


@router.get("/{session_id}", response_model=Session)
async def get_session(
    session_id: str, user: CurrentUser, db: Annotated[AsyncDatabase, Depends(get_db)]
):
    session = await sessions.find(db, session_id, user.id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
    return session


@router.patch("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def rename_session(
    session_id: str,
    body: SessionRename,
    user: CurrentUser,
    db: Annotated[AsyncDatabase, Depends(get_db)],
):
    problem = input_checks.problem_with(body.title, MAX_TITLE_LENGTH, "title")
    if problem is not None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
    if not await sessions.rename(db, session_id, user.id, input_checks.clean(body.title)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: str, user: CurrentUser, db: Annotated[AsyncDatabase, Depends(get_db)]
):
    if not await sessions.delete(db, session_id, user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_FOUND)
