from datetime import UTC, datetime

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.models.users import UserInDB


class EmailTaken(Exception):
    pass


async def create(db: AsyncDatabase, email: str, full_name: str, hashed_password: str) -> UserInDB:
    document = {
        "email": email.lower(),
        "full_name": full_name,
        "hashed_password": hashed_password,
        "is_admin": False,
        "created_at": datetime.now(UTC),
    }
    try:
        result = await db.users.insert_one(document)
    except DuplicateKeyError as error:
        raise EmailTaken(email) from error
    return UserInDB.model_validate({**document, "_id": result.inserted_id})


async def find_by_email(db: AsyncDatabase, email: str) -> UserInDB | None:
    document = await db.users.find_one({"email": email.lower()})
    return UserInDB.model_validate(document) if document else None


async def find_by_id(db: AsyncDatabase, user_id: str) -> UserInDB | None:
    try:
        object_id = ObjectId(user_id)
    except InvalidId:
        return None
    document = await db.users.find_one({"_id": object_id})
    return UserInDB.model_validate(document) if document else None
