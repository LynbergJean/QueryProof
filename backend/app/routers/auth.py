from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pymongo.asynchronous.database import AsyncDatabase

from app.core.security import hash_password
from app.db.mongo_db import get_db
from app.models.audit import AuditAction, AuditEvent
from app.models.users import UserCreate, UserPublic
from app.repositories import audit, users

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserPublic)
async def register(
    new_user: UserCreate,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
):
    try:
        user = await users.create(
            db,
            email=new_user.email,
            full_name=new_user.full_name,
            hashed_password=hash_password(new_user.password.get_secret_value()),
        )
    except users.EmailTaken:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")
    ip = request.client.host if request.client else None
    await audit.record(db, AuditEvent(action=AuditAction.REGISTER, user_id=user.id, ip=ip))
    return user
