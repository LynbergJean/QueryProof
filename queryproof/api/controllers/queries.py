from uuid import UUID

from ..records import User
from ..services.queries import QueryService
from ..shapes import QueryDetail, QuerySummary, QuestionIn, SqlIn


class QueryController:
    def __init__(self, service: QueryService):
        self.service = service

    async def submit_sql(self, user: User, body: SqlIn) -> QuerySummary:
        raise NotImplementedError

    async def submit_question(self, user: User, body: QuestionIn) -> QuerySummary:
        raise NotImplementedError

    async def list_queries(self, user: User, limit: int, offset: int) -> list[QuerySummary]:
        raise NotImplementedError

    async def get_query(self, user: User, query_id: UUID) -> QueryDetail:
        raise NotImplementedError

    async def delete_query(self, user: User, query_id: UUID) -> None:
        raise NotImplementedError
