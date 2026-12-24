from collections.abc import Collection
from uuid import UUID

from ..records import Query, User
from ..repositories.queries import QueryRepository


class QueryService:
    def __init__(self, queries: QueryRepository, tables: Collection[str], max_active: int):
        self.queries = queries
        self.tables = tables
        self.max_active = max_active

    async def submit_sql(self, user: User, sql: str) -> Query:
        raise NotImplementedError

    async def submit_question(self, user: User, question: str) -> Query:
        raise NotImplementedError

    async def list_queries(self, user: User, limit: int, offset: int) -> list[Query]:
        raise NotImplementedError

    async def get_query(self, user: User, query_id: UUID) -> Query:
        raise NotImplementedError

    async def delete_query(self, user: User, query_id: UUID) -> None:
        raise NotImplementedError
