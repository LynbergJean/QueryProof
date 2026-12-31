from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool
from pymongo.asynchronous.database import AsyncDatabase
from queryproof.agent import Answer, Decision, Step
from queryproof.database import Result
from queryproof.routing import AUTO, TIERS
from queryproof.screening import Screening
from queryproof.sessions import Turn, context, fallback_title, plain_summary

from app.core.agents import AgentMaker, get_agent_maker
from app.db.mongo_db import get_db
from app.core import input_checks, moderation
from app.core.settings import settings
from app.dependencies import (
    CheckedQuestion,
    CurrentUser,
    check_daily_limit,
    check_not_restricted,
    check_query_limit,
)
from app.models.audit import AuditAction, AuditEvent
from app.models.query_issues import QueryIssue
from app.models.sessions import Session, SessionTurn
from app.models.queries import (
    MAX_NOTE_LENGTH,
    MAX_SQL_LENGTH,
    DecisionsRequest,
    ModelOption,
    QueryAnswer,
    QueryRequest,
    QueryStep,
    QueryTable,
)
from app.repositories import audit, permissions, query_issues, query_threads, sessions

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
    thread_id: str | None = None,
) -> None:
    detail = {"question": question, "status": outcome}
    if thread_id is not None:
        detail["thread_id"] = thread_id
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


async def tables_or_refuse(db: AsyncDatabase, user_id: str) -> list[str]:
    tables = await permissions.tables_for(db, user_id)
    if not tables:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "You can't query any tables yet. Ask an admin for access."
        )
    return tables


def issues_in(answer: Answer, user_id: str, steps: list[Step]) -> list[QueryIssue]:
    """The queries worth a person's review: each one that failed, each one a person
    replaced, and each one a person sent back with a note."""
    issues = []
    for step in steps:
        if step.tool != "run_sql" or not isinstance(step.input.get("query"), str):
            continue
        if step.approval == "revise":
            kind, by = "revised", "person"
        elif not step.ok:
            kind, by = "failed", "person" if step.approval == "edit" else "ai"
        elif step.approval == "edit":
            kind, by = "edited", "person"
        else:
            continue
        issues.append(
            QueryIssue(
                user_id=user_id,
                thread_id=answer.thread_id,
                question=answer.question,
                model=answer.model,
                kind=kind,
                by=by,
                sql=step.input["query"],
                proposed=step.input.get("proposed"),
                problem=step.problem,
                error=step.error,
                note=step.note,
            )
        )
    return issues


async def log_issues(db: AsyncDatabase, user_id: str, answer: Answer) -> None:
    """Save the new steps' issues. A question that waited was logged in part before, so
    only the steps after those are new."""
    done = 0
    if answer.thread_id is not None:
        done = await query_threads.steps_logged(db, answer.thread_id)
    await query_issues.add_many(db, issues_in(answer, user_id, answer.steps[done:]))


CONTEXT_STATUSES = ("answered", "needs_clarification", "cannot_answer")
PREVIEW_ROWS = 5


def turns_of(session: Session | None) -> list[Turn]:
    """The turns worth giving as context: real replies, not blocked or failed ones."""
    if session is None:
        return []
    return [
        Turn(turn.question, turn.answer, turn.sql)
        for turn in session.turns
        if turn.status in CONTEXT_STATUSES
    ]


async def session_for(
    db: AsyncDatabase, agents: AgentMaker, user_id: str, session_id: str | None
) -> tuple[Session | None, bool]:
    """The chat this question goes in, and whether it just carried over to a new one.

    None means a new chat, made once the question is answered, so it can be named."""
    if session_id is None:
        return None, False
    session = await sessions.find(db, session_id, user_id)
    if session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There is no such chat.")
    if session.tokens < settings.SESSION_TOKEN_LIMIT:
        return session, False
    turns = turns_of(session)
    if agents.helper is not None:
        summary = await run_in_threadpool(agents.helper.summarize, turns, session.summary)
    else:
        summary = plain_summary(turns)
    carried = await sessions.create(
        db,
        Session(user_id=user_id, title=session.title, summary=summary, carried_from=session.id),
    )
    await sessions.carried_to(db, session.id, carried.id)
    return carried, True


async def new_session(
    db: AsyncDatabase, agents: AgentMaker, user_id: str, answer: Answer
) -> Session:
    if answer.status == "blocked" or agents.helper is None:
        title = fallback_title(answer.question)
    else:
        title = await run_in_threadpool(agents.helper.name, answer.question)
    return await sessions.create(db, Session(user_id=user_id, title=title))


def preview(result: Result | None) -> QueryTable | None:
    """The first few rows of a query's result, to show how the answer was reached."""
    if result is None:
        return None
    return QueryTable(
        columns=result.columns,
        rows=[list(row) for row in result.rows[:PREVIEW_ROWS]],
        truncated=len(result.rows) > PREVIEW_ROWS or result.truncated,
    )


async def reply(
    db: AsyncDatabase,
    user_id: str,
    ip: str | None,
    answer: Answer,
    session: Session | None = None,
    carried_over: bool = False,
) -> QueryAnswer:
    """Log the answer, apply the moderation rules and turn it into the API's answer."""
    used = answer.model if answer.status != "blocked" else None
    retried_from = answer.retry.model if answer.retry else None
    await record_query(
        db,
        user_id,
        ip,
        answer.question,
        answer.status,
        answer.screening,
        used,
        retried_from,
        answer.thread_id,
    )
    await log_issues(db, user_id, answer)
    session_id = session.id if session else None
    table = None
    if answer.result is not None:
        table = QueryTable(
            columns=answer.result.columns,
            rows=[list(row) for row in answer.result.rows],
            truncated=answer.result.truncated,
        )
    queries = [
        QueryStep(
            sql=step.input["query"],
            preview=preview(answer.results.get(step.input["query"])) if step.ok else None,
            proposed=step.input.get("proposed"),
            ok=step.ok,
            problem=step.problem,
            error=step.error,
            approval=step.approval,
            note=step.note,
        )
        for step in answer.steps
        if step.tool == "run_sql" and isinstance(step.input.get("query"), str)
    ]
    if session_id is not None:
        turn = SessionTurn(
            question=answer.question,
            answer=answer.text,
            sql=answer.sql if answer.status == "answered" else None,
            status=answer.status,
            model=used,
            thread_id=answer.thread_id,
            pending=answer.pending if answer.status == "needs_approval" else [],
            table=table,
            queries=queries,
            seconds=round(answer.seconds, 1),
            level=answer.routing.difficulty if answer.routing else None,
            retried_from=retried_from,
        )
        tokens = sum(vars(answer.usage).values())
        await sessions.add_turn(db, session_id, turn, tokens, datetime.now(UTC))
    if answer.thread_id is not None:
        if answer.status == "needs_approval":
            await query_threads.keep(
                db,
                answer.thread_id,
                user_id,
                datetime.now(UTC),
                settings.SAVED_QUESTION_HOURS,
                session_id,
            )
        else:
            await query_threads.done(db, answer.thread_id)
        await query_threads.set_steps_logged(db, answer.thread_id, len(answer.steps))
    restriction = await moderation.apply_rules(
        db, user_id, ip, answer.screening, datetime.now(UTC)
    )
    if restriction is not None:
        answer.text = f"{answer.text} {moderation.refusal(restriction)[0]}".strip()
    return QueryAnswer(
        status=answer.status,
        answer=answer.text,
        sql=answer.sql if answer.status == "answered" else None,
        table=table,
        seconds=round(answer.seconds, 1),
        model=used,
        level=answer.routing.difficulty if answer.routing else None,
        retried_from=retried_from,
        thread_id=answer.thread_id if answer.status == "needs_approval" else None,
        pending=answer.pending,
        queries=queries,
        session_id=session_id,
        session_title=session.title if session else None,
        carried_over=carried_over,
    )


@router.post(
    "",
    response_model=QueryAnswer,
    dependencies=[
        Depends(check_not_restricted),
        Depends(check_query_limit),
        Depends(check_daily_limit),
    ],
)
async def ask(
    question: CheckedQuestion,
    query: QueryRequest,
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
    agents: Annotated[AgentMaker, Depends(get_agent_maker)],
):
    agent = agents.for_tables(await tables_or_refuse(db, user.id))
    ip = request.client.host if request.client else None
    session, carried_over = await session_for(db, agents, user.id, query.session_id)
    earlier = context(turns_of(session), session.summary if session else None)
    try:
        answer = await run_in_threadpool(
            agent.ask, question, query.model, query.auto_run, earlier
        )
    except Exception:
        await record_query(db, user.id, ip, question, "error")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The AI service didn't answer. Try again later."
        )
    if session is None:
        session = await new_session(db, agents, user.id, answer)
    return await reply(db, user.id, ip, answer, session, carried_over)


async def checked_decisions(
    body: DecisionsRequest,
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
) -> list[Decision]:
    """Turn what the person sent into decisions, with the same checks as a question."""
    texts = {"edit": ("sql", MAX_SQL_LENGTH, "SQL"), "revise": ("note", MAX_NOTE_LENGTH, "note")}
    decisions = []
    for given in body.decisions:
        field, limit, what = texts.get(given.action, (None, 0, ""))
        text = getattr(given, field) if field else None
        if text is not None:
            problem = input_checks.problem_with(text, limit, what)
            if problem is not None:
                await audit.record(
                    db,
                    AuditEvent(
                        action=AuditAction.INPUT_REJECTED,
                        user_id=user.id,
                        ip=request.client.host if request.client else None,
                        detail={"reason": problem, field: input_checks.visible(text)},
                    ),
                )
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, problem)
            text = input_checks.clean(text)
        try:
            decisions.append(Decision(given.action, **({field: text} if field else {})))
        except ValueError as error:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
    return decisions


@router.post(
    "/{thread_id}/decisions",
    response_model=QueryAnswer,
    dependencies=[Depends(check_not_restricted), Depends(check_query_limit)],
)
async def decide(
    thread_id: str,
    decisions: Annotated[list[Decision], Depends(checked_decisions)],
    user: CurrentUser,
    request: Request,
    db: Annotated[AsyncDatabase, Depends(get_db)],
    agents: Annotated[AgentMaker, Depends(get_agent_maker)],
):
    if not await query_threads.is_waiting_for(db, thread_id, user.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No question of yours is waiting here.")
    agent = agents.for_tables(await tables_or_refuse(db, user.id))
    ip = request.client.host if request.client else None
    try:
        answer = await run_in_threadpool(agent.resume, thread_id, decisions)
    except ValueError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error))
    except Exception:
        await record_query(db, user.id, ip, "(decisions)", "error", thread_id=thread_id)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "The AI service didn't answer. Try again later."
        )
    session_id = await query_threads.session_of(db, thread_id)
    session = await sessions.find(db, session_id, user.id) if session_id else None
    return await reply(db, user.id, ip, answer, session)
