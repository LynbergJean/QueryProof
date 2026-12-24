from uuid import UUID

from psycopg_pool import AsyncConnectionPool

from ..records import Kind, Query


class QueryRepository:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def create(self, user_id: UUID, kind: Kind, text: str) -> Query:
        raise NotImplementedError

    async def find(self, query_id: UUID) -> Query | None:
        raise NotImplementedError

    async def find_for_user(self, user_id: UUID, limit: int, offset: int) -> list[Query]:
        raise NotImplementedError

    async def count_active(self, user_id: UUID) -> int:
        raise NotImplementedError

    async def delete(self, query_id: UUID) -> bool:
        raise NotImplementedError

    async def claim_next(self) -> Query | None:
        raise NotImplementedError

    async def finish(self, query_id: UUID, result: dict) -> None:
        raise NotImplementedError

    async def fail(self, query_id: UUID, error: str) -> None:
        raise NotImplementedError
