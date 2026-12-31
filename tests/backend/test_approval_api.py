"""Approving queries through the API, with questions saved in MongoDB between requests."""

import pytest
from pymongo import MongoClient
from queryproof.semantic import Guide
from test_queries import COUNT, ScriptedModel, final, give_tables, oracle, run_sql

from app.core.agents import AgentMaker, create_checkpointer, get_agent_maker
from app.core.settings import settings
from app.main import app

__all__ = ["give_tables", "oracle"]

pytestmark = [pytest.mark.mongo, pytest.mark.anyio]

QUESTION = "How many flights were there?"


@pytest.fixture
def model(oracle, db):
    model = ScriptedModel()
    mongo = MongoClient(settings.MONGO_DB_URL, tz_aware=True)

    def fresh_maker():
        saver = create_checkpointer(mongo, settings.MONGO_TEST_DB_NAME)
        return AgentMaker(oracle, Guide("all"), model, checkpointer=saver)

    app.dependency_overrides[get_agent_maker] = fresh_maker
    yield model
    app.dependency_overrides.pop(get_agent_maker, None)
    mongo.close()


@pytest.fixture
async def user(make_user, give_tables):
    user_id, headers = await make_user("user@example.com")
    await give_tables(user_id, ["flights"])
    return user_id, headers


async def wait(api, headers):
    response = await api.post("/queries", json={"question": QUESTION}, headers=headers)
    assert response.status_code == 200
    return response.json()


async def decide(api, headers, thread_id, *decisions):
    return await api.post(
        f"/queries/{thread_id}/decisions", json={"decisions": list(decisions)}, headers=headers
    )


async def test_a_question_waits_for_approval_by_default(api, db, user, model):
    model.replies += [run_sql(COUNT), final()]
    body = await wait(api, user[1])
    assert body["status"] == "needs_approval" and body["pending"] == [COUNT]
    assert body["thread_id"] and body["table"] is None
    saved = await db.query_threads.find_one({"_id": body["thread_id"]})
    assert saved["user_id"] == user[0] and saved["waiting"] is True
    assert await db.checkpoints.count_documents({"thread_id": body["thread_id"]}) > 0


async def test_an_approved_query_runs_from_the_saved_question(api, db, user, model):
    model.replies += [run_sql(COUNT), final()]
    waiting = await wait(api, user[1])
    response = await decide(api, user[1], waiting["thread_id"], {"action": "run"})
    body = response.json()
    assert body["status"] == "answered" and body["table"]["rows"] == [[42]]
    assert body["queries"][0]["approval"] == "run" and body["thread_id"] is None
    event = await db.audit_logs.find_one({"action": "query", "detail.status": "answered"})
    assert event["detail"]["thread_id"] == waiting["thread_id"]
    assert (await db.query_threads.find_one({"_id": waiting["thread_id"]}))["waiting"] is False


@pytest.mark.parametrize(
    ("sql", "problem"),
    [
        ("select count(*) from airlines", "permission"),
        ("delete from flights", "not_allowed"),
        ("selec count(*) form flights", "bad_query"),
    ],
)
async def test_a_persons_failed_query_says_why(api, user, model, sql, problem):
    model.replies += [run_sql(COUNT), final(sql=None, status="cannot_answer")]
    waiting = await wait(api, user[1])
    response = await decide(api, user[1], waiting["thread_id"], {"action": "edit", "sql": sql})
    step = response.json()["queries"][0]
    assert step["approval"] == "edit" and step["proposed"] == COUNT
    assert not step["ok"] and step["problem"] == problem and step["error"]


async def test_asking_for_a_change_waits_again(api, user, model):
    mine = "select count(*) from flights where cancelled = 1"
    model.replies += [run_sql(COUNT), run_sql(mine), final(sql=mine)]
    waiting = await wait(api, user[1])
    response = await decide(
        api, user[1], waiting["thread_id"], {"action": "revise", "note": "Only cancelled ones."}
    )
    body = response.json()
    assert body["status"] == "needs_approval" and body["pending"] == [mine]
    assert body["thread_id"] == waiting["thread_id"]
    done = await decide(api, user[1], waiting["thread_id"], {"action": "run"})
    assert done.json()["status"] == "answered"
    asked = done.json()["queries"][0]
    assert asked["approval"] == "revise" and asked["note"] == "Only cancelled ones."


async def test_someone_elses_question_cannot_be_decided(api, make_user, give_tables, user, model):
    model.replies += [run_sql(COUNT), final()]
    waiting = await wait(api, user[1])
    other_id, other = await make_user("other@example.com")
    await give_tables(other_id, ["flights"])
    response = await decide(api, other, waiting["thread_id"], {"action": "run"})
    assert response.status_code == 404
    assert model.calls == 1


async def test_a_finished_question_cannot_be_decided_again(api, user, model):
    model.replies += [run_sql(COUNT), final()]
    waiting = await wait(api, user[1])
    await decide(api, user[1], waiting["thread_id"], {"action": "run"})
    again = await decide(api, user[1], waiting["thread_id"], {"action": "run"})
    assert again.status_code == 404


@pytest.mark.parametrize(
    "decision",
    [
        {"action": "edit"},
        {"action": "revise"},
        {"action": "revise", "note": "only\u200bcancelled"},
        {"action": "edit", "sql": "select\u202e count(*) from flights"},
        {"action": "drop"},
    ],
)
async def test_a_bad_decision_is_refused_before_the_ai_runs(api, db, user, model, decision):
    model.replies += [run_sql(COUNT), final()]
    waiting = await wait(api, user[1])
    response = await decide(api, user[1], waiting["thread_id"], decision)
    assert response.status_code == 422
    assert model.calls == 1


async def test_a_hidden_character_in_a_note_is_logged(api, db, user, model):
    model.replies += [run_sql(COUNT)]
    waiting = await wait(api, user[1])
    note = {"action": "revise", "note": "only\u200bcancelled"}
    await decide(api, user[1], waiting["thread_id"], note)
    event = await db.audit_logs.find_one({"action": "input_rejected"})
    assert event["detail"]["note"] == "only\\u200bcancelled"


async def test_the_wrong_number_of_decisions_is_refused(api, user, model):
    model.replies += [run_sql(COUNT), final()]
    waiting = await wait(api, user[1])
    response = await decide(api, user[1], waiting["thread_id"], {"action": "run"}, {"action": "run"})
    assert response.status_code == 422 and "one decision for each" in response.json()["detail"]
