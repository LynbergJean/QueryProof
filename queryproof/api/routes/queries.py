from uuid import UUID

from fastapi import APIRouter, Response

from ..dependencies import Developer, Limit, Offset, Queries, Viewer
from ..shapes import QueryDetail, QuerySummary, QuestionIn, SqlIn

router = APIRouter(tags=["queries"])


@router.post("/queries", status_code=202)
async def submit_sql(
    body: SqlIn, user: Developer, controller: Queries, response: Response
) -> QuerySummary:
    query = await controller.submit_sql(user, body)
    response.headers["Location"] = f"/queries/{query.id}"
    return query


@router.post("/questions", status_code=202)
async def submit_question(
    body: QuestionIn, user: Viewer, controller: Queries, response: Response
) -> QuerySummary:
    query = await controller.submit_question(user, body)
    response.headers["Location"] = f"/queries/{query.id}"
    return query


@router.get("/queries")
async def list_queries(
    user: Viewer, controller: Queries, limit: Limit = 50, offset: Offset = 0
) -> list[QuerySummary]:
    return await controller.list_queries(user, limit, offset)


@router.get("/queries/{query_id}")
async def get_query(query_id: UUID, user: Viewer, controller: Queries) -> QueryDetail:
    return await controller.get_query(user, query_id)


@router.delete("/queries/{query_id}", status_code=204)
async def delete_query(query_id: UUID, user: Viewer, controller: Queries) -> None:
    await controller.delete_query(user, query_id)
