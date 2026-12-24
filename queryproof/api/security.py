import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from .errors import Unauthorized

ALGORITHM = "HS256"
hasher = PasswordHasher()


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(hasher.hash, password)


async def password_matches(password: str, password_hash: str) -> bool:
    try:
        return await asyncio.to_thread(hasher.verify, password_hash, password)
    except VerificationError:
        return False


class Tokens:
    def __init__(self, secret: str, minutes: int):
        self._secret = secret
        self._lifetime = timedelta(minutes=minutes)

    def create(self, user_id: UUID) -> str:
        expires = datetime.now(UTC) + self._lifetime
        return jwt.encode({"sub": str(user_id), "exp": expires}, self._secret, ALGORITHM)

    def read(self, token: str) -> UUID:
        try:
            claims = jwt.decode(
                token, self._secret, [ALGORITHM], options={"require": ["sub", "exp"]}
            )
            return UUID(claims["sub"])
        except (jwt.InvalidTokenError, ValueError) as error:
            raise Unauthorized("Your login is not valid or has expired. Log in again.") from error
