from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from pymongo.asynchronous.database import AsyncDatabase

from app.core.security import InvalidToken, read_access_token
from app.db.mongo_db import get_db
from app.models.users import UserInDB
from app.repositories import users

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
