from datetime import datetime
from typing import Annotated

from pydantic import AliasChoices, BaseModel, BeforeValidator, EmailStr, Field, SecretStr, field_validator

ObjectIdStr = Annotated[str, BeforeValidator(str)]


class UserBase(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, email: str) -> str:
        return email.lower()


class UserCreate(UserBase):
    password: SecretStr = Field(min_length=8, max_length=128)


class UserPublic(UserBase):
    id: ObjectIdStr = Field(validation_alias=AliasChoices("_id", "id"))
    is_admin: bool
    created_at: datetime


class UserInDB(UserPublic):
    hashed_password: str
