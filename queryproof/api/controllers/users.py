from uuid import UUID

from ..records import User
from ..services.users import UserService
from ..shapes import LoginIn, RegisterIn, RoleIn, TokenOut, UserOut


class UserController:
    def __init__(self, service: UserService):
        self.service = service

    async def register(self, body: RegisterIn) -> UserOut:
        raise NotImplementedError

    async def log_in(self, body: LoginIn) -> TokenOut:
        raise NotImplementedError

    async def me(self, user: User) -> UserOut:
        raise NotImplementedError

    async def list_users(self, limit: int, offset: int) -> list[UserOut]:
        raise NotImplementedError

    async def change_role(self, admin: User, user_id: UUID, body: RoleIn) -> UserOut:
        raise NotImplementedError

    async def delete_user(self, admin: User, user_id: UUID) -> None:
        raise NotImplementedError
