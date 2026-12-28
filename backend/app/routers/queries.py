from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from pymongo.asynchronous.database import AsyncDatabase

from app.core.agents import AgentMaker, get_agent_maker
from app.db.mongo_db import get_db
from app.dependencies import CurrentUser, check_query_limit
from app.models.audit import AuditAction, AuditEvent
from app.models.queries import QueryAnswer, QueryRequest, QueryTable
from app.repositories import audit, permissions

router = APIRouter(prefix="/queries", tags=["queries"])


async def record_query(
    db: AsyncDatabase, user_id: str, ip: str | None, question: str, outcome: str
) -> None:
    await audit.record(
        db,
        AuditEvent(
            action=AuditAction.QUERY,
            user_id=user_id,
            ip=ip,
            detail={"question": question, "status": outcome},
        ),
    )


@router.post("", response_model=QueryAnswer, dependencies=[Depends(check_query_limit)])
async def ask(
    query: QueryRequest,
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
    agents: Annotated[AgentMaker, Depends(get_agent_maker)],
):
    tables = await permissions.tables_for(db, user.id)
    if not tables:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "You can't query any tables yet. Ask an admin for access."
        )
    agent = agents.for_tables(tables)
    ip = request.client.host if request.client else None
    try:
        answer = await run_in_threadpool(agent.ask, query.question)
    except Exception:
        await record_query(db, user.id, ip, query.question, "error")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The AI service didn't answer. Try again later."
        )
    await record_query(db, user.id, ip, query.question, answer.status)
    table = None
    if answer.result is not None:
        table = QueryTable(
            columns=answer.result.columns,
            rows=[list(row) for row in answer.result.rows],
            truncated=answer.result.truncated,
        )
    return QueryAnswer(
        status=answer.status,
        answer=answer.text,
        sql=answer.sql if answer.status == "answered" else None,
        table=table,
        seconds=round(answer.seconds, 1),
    )
