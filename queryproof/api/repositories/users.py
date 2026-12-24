from uuid import UUID

from psycopg_pool import AsyncConnectionPool

from ..records import Role, User


class UserRepository:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def create(self, email: str, password_hash: str, role: Role = "viewer") -> User:
        raise NotImplementedError

    async def find_by_id(self, user_id: UUID) -> User | None:
        raise NotImplementedError

    async def find_by_email(self, email: str) -> User | None:
        raise NotImplementedError

    async def find_all(self, limit: int, offset: int) -> list[User]:
        raise NotImplementedError

    async def set_role(self, user_id: UUID, role: Role) -> User | None:
        raise NotImplementedError

    async def delete(self, user_id: UUID) -> bool:
        raise NotImplementedError
