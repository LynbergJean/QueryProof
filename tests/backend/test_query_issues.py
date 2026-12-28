"""Failed and changed queries are logged once each, for an admin to review."""

import pytest
from test_approval_api import QUESTION, decide, model, user, wait
from test_queries import COUNT, final, give_tables, oracle, run_sql

__all__ = ["give_tables", "model", "oracle", "user"]

pytestmark = [pytest.mark.mongo, pytest.mark.anyio]

MINE = "select count(*) from flights where cancelled = 1"
DENIED = [run_sql("select count(*) from airlines"), final(sql=None, status="cannot_answer")]


async def issues(db):
    return [doc async for doc in db.query_issues.find().sort("at", 1)]


async def test_an_ai_query_that_fails_is_logged(api, db, user, model):
    model.replies += DENIED
    await api.post(
        "/queries", json={"question": QUESTION, "auto_run": True}, headers=user[1]
    )
    [issue] = await issues(db)
    assert issue["kind"] == "failed" and issue["by"] == "ai" and issue["problem"] == "permission"
    assert issue["question"] == QUESTION and issue["status"] == "open"
    assert issue["error"].startswith("Access denied")


async def test_a_good_auto_answer_logs_nothing(api, db, user, model):
    model.replies += [run_sql(COUNT), final()]
    await api.post("/queries", json={"question": QUESTION, "auto_run": True}, headers=user[1])
    assert await issues(db) == []


async def test_a_persons_edit_and_revise_are_logged_once_each(api, db, user, model):
    model.replies += [run_sql(COUNT), run_sql(COUNT), final(sql=MINE)]
    waiting = await wait(api, user[1])
    assert await issues(db) == []
    note = {"action": "revise", "note": "Only cancelled ones."}
    await decide(api, user[1], waiting["thread_id"], note)
    await decide(api, user[1], waiting["thread_id"], {"action": "edit", "sql": MINE})
    revised, edited = await issues(db)
    assert revised["kind"] == "revised" and revised["note"] == "Only cancelled ones."
    assert revised["sql"] == COUNT and revised["by"] == "person"
    assert edited["kind"] == "edited" and edited["sql"] == MINE and edited["proposed"] == COUNT
    assert edited["thread_id"] == waiting["thread_id"]


async def test_a_persons_failed_query_shows_the_databases_error(api, db, user, model):
    model.replies += [run_sql(COUNT), final(sql=None, status="cannot_answer")]
    waiting = await wait(api, user[1])
    response = await decide(
        api, user[1], waiting["thread_id"], {"action": "edit", "sql": "delete from flights"}
    )
    step = response.json()["queries"][0]
    assert step["error"] == "Only SELECT queries are allowed."
    [issue] = await issues(db)
    assert issue["kind"] == "failed" and issue["by"] == "person"
    assert issue["problem"] == "not_allowed"


async def test_an_admin_reviews_each_issue(api, db, make_user, user, model):
    model.replies += DENIED
    await api.post("/queries", json={"question": QUESTION, "auto_run": True}, headers=user[1])
    _, admin = await make_user("boss@example.com", is_admin=True)
    [waiting] = (await api.get("/admin/query-issues", headers=admin)).json()
    response = await api.post(
        f"/admin/query-issues/{waiting['id']}/review",
        json={"use": "eval", "note": "Good test of access denied."},
        headers=admin,
    )
    assert response.json()["status"] == "reviewed" and response.json()["use"] == "eval"
    assert (await api.get("/admin/query-issues", headers=admin)).json() == []
    assert (await api.get("/admin/query-issues", headers=user[1])).status_code == 403
    missing = await api.post(
        "/admin/query-issues/nope/review", json={"use": "ignore"}, headers=admin
    )
    assert missing.status_code == 404
