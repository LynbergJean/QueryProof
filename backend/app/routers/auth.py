from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pymongo.asynchronous.database import AsyncDatabase

from app.core.security import create_access_token, hash_password, verify_password
from app.core.tables import KNOWN_TABLES
from app.db.mongo_db import get_db
from app.dependencies import CurrentUser
from app.models.audit import AuditAction, AuditEvent
from app.models.tokens import Token
from app.models.users import UserCreate, UserPublic
from app.repositories import audit, permissions, users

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
    await permissions.set_tables(db, user.id, sorted(KNOWN_TABLES))
    ip = request.client.host if request.client else None
    await audit.record(db, AuditEvent(action=AuditAction.REGISTER, user_id=user.id, ip=ip))
    return user


@router.post("/login", response_model=Token)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
):
    user = await users.find_by_email(db, form.username)
    ip = request.client.host if request.client else None
    if not verify_password(form.password, user.hashed_password if user else None):
        await audit.record(
            db,
            AuditEvent(
                action=AuditAction.LOGIN_FAILED,
                user_id=user.id if user else None,
                ip=ip,
                detail={"email": form.username.lower()},
            ),
        )
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Wrong email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    await audit.record(db, AuditEvent(action=AuditAction.LOGIN, user_id=user.id, ip=ip))
    return Token(access_token=create_access_token(user.id))


@router.get("/me", response_model=UserPublic)
async def me(user: CurrentUser):
    return user


@router.get("/me/activity", response_model=list[AuditEvent])
async def my_activity(user: CurrentUser, db: Annotated[AsyncDatabase, Depends(get_db)]):
    return await audit.for_user(db, user.id)
