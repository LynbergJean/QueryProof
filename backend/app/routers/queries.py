from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from pymongo.asynchronous.database import AsyncDatabase
from queryproof.screening import Screening

from app.core.agents import AgentMaker, get_agent_maker
from app.db.mongo_db import get_db
from app.core import moderation
from app.dependencies import (
    CheckedQuestion,
    CurrentUser,
    check_not_restricted,
    check_query_limit,
)
from app.models.audit import AuditAction, AuditEvent
from app.models.queries import QueryAnswer, QueryTable
from app.repositories import audit, permissions

router = APIRouter(prefix="/queries", tags=["queries"])


async def record_query(
    db: AsyncDatabase,
    user_id: str,
    ip: str | None,
    question: str,
    outcome: str,
    screening: Screening | None = None,
) -> None:
    detail = {"question": question, "status": outcome}
    if screening is not None:
        detail |= {
            "screen_decision": screening.decision,
            "screen_category": screening.category,
            "screen_confidence": str(screening.confidence),
            "screen_reasoning": screening.reasoning,
            "screen_failed": str(screening.failed).lower(),
        }
    await audit.record(
        db,
        AuditEvent(action=AuditAction.QUERY, user_id=user_id, ip=ip, detail=detail),
    )


@router.post(
    "",
    response_model=QueryAnswer,
    dependencies=[Depends(check_not_restricted), Depends(check_query_limit)],
)
async def ask(
    question: CheckedQuestion,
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
        answer = await run_in_threadpool(agent.ask, question)
    except Exception:
        await record_query(db, user.id, ip, question, "error")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The AI service didn't answer. Try again later."
        )
    await record_query(db, user.id, ip, question, answer.status, answer.screening)
    restriction = await moderation.apply_rules(
        db, user.id, ip, answer.screening, datetime.now(UTC)
    )
    if restriction is not None:
        answer.text = f"{answer.text} {moderation.refusal(restriction)[0]}"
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
