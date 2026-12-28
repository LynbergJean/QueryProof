from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from pymongo.asynchronous.database import AsyncDatabase
from queryproof.routing import AUTO, TIERS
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
from app.models.queries import ModelOption, QueryAnswer, QueryRequest, QueryTable
from app.repositories import audit, permissions

router = APIRouter(prefix="/queries", tags=["queries"])


async def record_query(
    db: AsyncDatabase,
    user_id: str,
    ip: str | None,
    question: str,
    outcome: str,
    screening: Screening | None = None,
    model: str | None = None,
    retried_from: str | None = None,
) -> None:
    detail = {"question": question, "status": outcome}
    if model is not None:
        detail["model"] = model
    if retried_from is not None:
        detail["retried_from"] = retried_from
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


LABELS = {
    "simple": "Cheapest, for one-table counts and lookups",
    "light": "Fast, for one table with grouping or dates",
    "standard": "Standard, for most questions",
    "hard": "Strong, for many tables, subqueries and ratios",
    "hardest": "Most capable, for multi-step analysis",
}


@router.get("/models", response_model=list[ModelOption])
async def models(user: CurrentUser):
    choices = [ModelOption(id=AUTO, level=None, label="Auto: picks a model for each question")]
    choices += [
        ModelOption(id=model, level=level, label=LABELS[level]) for level, model in TIERS.items()
    ]
    return choices


@router.post(
    "",
    response_model=QueryAnswer,
    dependencies=[Depends(check_not_restricted), Depends(check_query_limit)],
)
async def ask(
    question: CheckedQuestion,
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
        answer = await run_in_threadpool(agent.ask, question, query.model)
    except Exception:
        await record_query(db, user.id, ip, question, "error")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The AI service didn't answer. Try again later."
        )
    used = answer.model if answer.status != "blocked" else None
    retried_from = answer.retry.model if answer.retry else None
    await record_query(
        db, user.id, ip, question, answer.status, answer.screening, used, retried_from
    )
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
        model=used,
        level=answer.routing.difficulty if answer.routing else None,
        retried_from=retried_from,
    )
