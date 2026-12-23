"""Test the loop around the model, using scripted replies in place of the API.

These check our code: that tools run, errors go back to the model, and unsafe or
made-up queries never count as answers. Whether the model writes good SQL is a
different question, which only the evals can answer.
"""

import json
from types import SimpleNamespace

import pytest

from queryproof.agent import MAX_TURNS, Agent
from queryproof.database import QueryFailed, Result
from queryproof.guard import check
from queryproof.semantic import Guide

COUNT = "select count(*) from flights"


class ScriptedClient:
    """Gives back prepared replies and remembers what it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.messages = SimpleNamespace(create=self.create)

    def create(self, **request):
        self.requests.append({**request, "messages": list(request["messages"])})
        return self.replies.pop(0)


class FakeDatabase:
    """Checks queries with the real guard, then returns one fixed row."""

    def __init__(self):
        self.ran = []

    def run(self, sql):
        check(sql)
        if "no_such_column" in sql:
            raise QueryFailed("ORA-00904: invalid identifier")
        self.ran.append(sql)
        return Result(["TOTAL"], [(42,)], False, 0.0)


def reply(stop_reason, *blocks):
    usage = SimpleNamespace(
        input_tokens=100, output_tokens=10, cache_read_input_tokens=0, cache_creation_input_tokens=0
    )
    return SimpleNamespace(stop_reason=stop_reason, content=list(blocks), usage=usage)


def call(sql, name="run_sql", argument="query"):
    return reply(
        "tool_use", SimpleNamespace(type="tool_use", id="t1", name=name, input={argument: sql})
    )


def final(status="answered", sql=COUNT):
    text = json.dumps({"status": status, "answer": "There were 42.", "sql": sql})
    return reply("end_turn", SimpleNamespace(type="text", text=text))


def ask(*replies, mode="search"):
    client, database = ScriptedClient(*replies), FakeDatabase()
    agent = Agent(database, Guide(), client=client, mode=mode)
    return agent.ask("How many flights were cancelled?"), client, database


def test_answers_with_the_result_of_its_query():
    answer, _, database = ask(call(COUNT), final())
    assert (answer.status, answer.result.rows) == ("answered", [(42,)])
    assert database.ran == [COUNT]
    assert answer.usage["input_tokens"] == 200
    assert answer.cost_usd == pytest.approx((200 * 4 + 20 * 20) / 1e6)


@pytest.mark.parametrize(
    ("bad", "reason"),
    [("drop table flights", "Only SELECT"), ("select no_such_column from flights", "ORA-00904")],
)
def test_sends_errors_back_so_the_model_can_recover(bad, reason):
    answer, client, database = ask(call(bad), call(COUNT), final())
    tool_result = client.requests[1]["messages"][-1]["content"][0]
    assert tool_result["is_error"] and reason in tool_result["content"]
    assert answer.status == "answered" and database.ran == [COUNT]


def test_unsafe_final_query_is_not_an_answer():
    answer, _, database = ask(final(sql="delete from flights"))
    assert answer.status == "failed" and database.ran == []


def test_answer_without_a_query_is_not_an_answer():
    answer, _, _ = ask(final(sql=None))
    assert answer.status == "failed"


@pytest.mark.parametrize("status", ["needs_clarification", "cannot_answer"])
def test_can_decline(status):
    answer, _, database = ask(final(status, None))
    assert answer.status == status and database.ran == []


def test_gives_up_after_too_many_turns():
    answer, _, _ = ask(*[call(COUNT)] * MAX_TURNS)
    assert answer.status == "failed" and len(answer.steps) == MAX_TURNS


def test_refusal_is_a_failure():
    answer, _, _ = ask(reply("refusal"))
    assert answer.status == "failed" and "refusal" in answer.text


def test_each_mode_gives_the_model_different_knowledge():
    prompts = {}
    for mode in ("explore", "full", "search"):
        _, client, _ = ask(final("cannot_answer", None), mode=mode)
        request = client.requests[0]
        prompts[mode] = request["system"] + request["messages"][0]["content"]
    rule = "cancellation_code gives the reason"
    assert rule not in prompts["explore"] and "arr_delay" not in prompts["explore"]
    assert rule in prompts["full"] and "taxi_out is from leaving the gate" in prompts["full"]
    assert rule in prompts["search"]
    assert len(prompts["search"]) < len(prompts["full"])
