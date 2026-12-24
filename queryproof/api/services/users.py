from uuid import UUID

from ..records import Role, User
from ..repositories.users import UserRepository
from ..security import Tokens


class UserService:
    def __init__(self, users: UserRepository, tokens: Tokens):
        self.users = users
        self.tokens = tokens

    async def register(self, email: str, password: str) -> User:
        raise NotImplementedError

    async def log_in(self, email: str, password: str) -> str:
        raise NotImplementedError

    async def list_users(self, limit: int, offset: int) -> list[User]:
        raise NotImplementedError

    async def change_role(self, admin: User, user_id: UUID, role: Role) -> User:
        raise NotImplementedError

    async def delete_user(self, admin: User, user_id: UUID) -> None:
        raise NotImplementedError
