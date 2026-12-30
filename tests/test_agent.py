"""Test the loop around the model, using scripted replies in place of the API.

These check our code: that tools run, errors go back to the model, and unsafe or
made-up queries never count as answers. Whether the model writes good SQL is a
different question, which only the evals can answer.
"""

from dataclasses import dataclass

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from queryproof.agent import BLOCKED, MAX_TURNS, OFF_TOPIC, RULES, Agent, serializer
from queryproof.database import QueryFailed, Result
from queryproof.guard import check
from queryproof.models import Reply, ToolCall, Usage
from queryproof.routing import TIERS, Router
from queryproof.screening import Screening
from queryproof.semantic import Guide

COUNT = "select count(*) from flights"


class ScriptedModel:
    """Gives back prepared replies and remembers what it was sent."""

    model = "gemini-helium"
    waited = 0.0

    def __init__(self, *replies):
        self.replies = list(replies)
        self.results = []

    def start(self, system, tools, schema, effort, history=None):
        self.prompt = self.system = system
        self.messages = list(history or [system])
        return self

    def ask(self, text):
        self.prompt += text
        self.asked = text
        self.messages.append(text)
        return self.replies.pop(0)

    def answer_tools(self, results):
        self.results.append(results)
        self.messages.append(results)
        return self.replies.pop(0)


class FakeDatabase:
    """Checks queries with the real guard, then returns one fixed row."""

    def __init__(self):
        self.ran = []

    def check_query(self, sql):
        return check(sql, Guide().tables)

    def run(self, sql):
        check(sql, Guide().tables)
        if "no_such_column" in sql:
            raise QueryFailed("ORA-00904: invalid identifier")
        self.ran.append(sql)
        return Result(["TOTAL"], [(42,)], False, 0.0)


def call(value, name="run_sql", argument="query"):
    return Reply(calls=[ToolCall("t1", name, {argument: value})], usage=Usage(100, 0, 0, 10))


def final(status="answered", sql=COUNT):
    return Reply(
        final={"status": status, "answer": "There were 42.", "sql": sql}, usage=Usage(100, 0, 0, 10)
    )


def ask(*replies, mode="search"):
    model, database = ScriptedModel(*replies), FakeDatabase()
    answer = Agent(database, Guide(), model, mode=mode).ask("How many flights were cancelled?")
    return answer, model, database


def test_answers_with_the_result_of_its_query():
    answer, _, database = ask(call(COUNT), final())
    assert (answer.status, answer.result.rows) == ("answered", [(42,)])
    assert database.ran == [COUNT]
    assert answer.usage == Usage(200, 0, 0, 20)
    assert answer.cost_usd == pytest.approx((200 * 1.5 + 20 * 7.5) / 1e6)


@pytest.mark.parametrize(
    ("bad", "reason"),
    [
        (call("drop table flights"), "Only SELECT"),
        (call("select no_such_column from flights"), "ORA-00904"),
        (call(COUNT, argument="sql"), "needs the text argument query"),
        (call("x", name="delete_everything"), "There is no tool"),
    ],
)
def test_sends_errors_back_so_the_model_can_recover(bad, reason):
    answer, model, database = ask(bad, call(COUNT), final())
    first = model.results[0][0]
    assert not first.ok and reason in first.output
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
    answer, _, _ = ask(*[call(COUNT)] * (MAX_TURNS + 1))
    assert answer.status == "failed" and len(answer.steps) == MAX_TURNS


def test_stopping_early_is_a_failure():
    answer, _, _ = ask(Reply(stopped="refusal"))
    assert answer.status == "failed" and "refusal" in answer.text


def test_each_mode_gives_the_model_different_knowledge():
    prompts = {
        mode: ask(final("cannot_answer", None), mode=mode)[1].prompt
        for mode in ("explore", "full", "search")
    }
    rule = "cancellation_code gives the reason"
    assert rule not in prompts["explore"] and "arr_delay" not in prompts["explore"]
    assert rule in prompts["full"] and "taxi_out is from leaving the gate" in prompts["full"]
    assert rule in prompts["search"]
    assert len(prompts["search"]) < len(prompts["full"])


def test_is_a_graph_of_model_and_tool_steps():
    agent = Agent(FakeDatabase(), Guide(), ScriptedModel())
    shape = agent.graph.get_graph()
    assert set(shape.nodes) == {
        "__start__",
        "call_model",
        "approve",
        "run_tools",
        "finish",
        "give_up",
        "__end__",
    }
    edges = {(edge.source, edge.target) for edge in shape.edges}
    assert {("run_tools", "call_model"), ("call_model", "approve"), ("approve", "run_tools")} <= edges


def test_keeps_every_step_and_adds_up_the_tokens():
    answer, _, _ = ask(call(COUNT), call("select 1 from flights"), final())
    assert [step.tool for step in answer.steps] == ["run_sql", "run_sql"]
    assert answer.usage == Usage(300, 0, 0, 30)


def test_the_users_words_are_never_mixed_with_the_instructions():
    _, model, _ = ask(final())
    assert model.asked == "How many flights were cancelled?"
    assert "Notes from the guide" in model.system and model.system.startswith(RULES)


class FixedScreener:
    def __init__(self, decision):
        self.decision, self.checked = decision, []

    def check(self, message):
        self.checked.append(message)
        return Screening(self.decision, "none" if self.decision == "allow" else "abuse",
                         "Because.", 0.9, "gemini-3.5-flash-lite", Usage(1_000_000, 0, 0, 0))


def screened(decision, *replies):
    model, screener = ScriptedModel(*replies), FixedScreener(decision)
    agent = Agent(FakeDatabase(), Guide(), model, screener=screener)
    return agent.ask("How many flights were cancelled?"), model, screener


@pytest.mark.parametrize("decision", ["block", "timeout"])
def test_a_blocked_message_never_reaches_the_main_model(decision):
    answer, model, screener = screened(decision)
    assert answer.status == "blocked" and answer.text == BLOCKED
    assert not hasattr(model, "asked")
    assert screener.checked == ["How many flights were cancelled?"]
    assert answer.screening.decision == decision


def test_an_allowed_message_goes_on_and_the_check_is_paid_for():
    answer, model, _ = screened("allow", final())
    assert answer.status == "answered" and model.asked == "How many flights were cancelled?"
    assert answer.cost_usd == pytest.approx(0.30 + 100 * 1.50 / 1e6 + 10 * 7.50 / 1e6)


def test_the_check_is_the_first_step_of_the_graph():
    agent = Agent(FakeDatabase(), Guide(), ScriptedModel(), screener=FixedScreener("allow"))
    edges = {(edge.source, edge.target) for edge in agent.graph.get_graph().edges}
    assert ("__start__", "screen") in edges and ("gate", "blocked") in edges


class Judge:
    model = "gemini-3.1-flash-lite"

    def __init__(self, difficulty, about_the_data=True):
        self.difficulty, self.about_the_data, self.asked = difficulty, about_the_data, []

    def start(self, system, tools, schema, effort):
        return self

    def ask(self, text):
        self.asked.append(text)
        final = {"reasoning": "One table.", "difficulty": self.difficulty, "confidence": 0.8,
                 "about_the_data": self.about_the_data}
        return Reply(final=final, usage=Usage(1_000_000, 0, 0, 0))


def routed(difficulty, choice="auto", screener=None, about_the_data=True, context=None):
    clients = {name: ScriptedModel(final()) for name in TIERS.values()}
    for name, client in clients.items():
        client.model = name
    judge = Judge(difficulty, about_the_data)
    router = Router(Guide(), judge, clients)
    agent = Agent(FakeDatabase(), Guide(), ScriptedModel(), screener=screener, router=router)
    return agent.ask("How many flights were cancelled?", choice, context=context), clients, judge


@pytest.mark.parametrize(
    ("difficulty", "model"),
    [
        ("simple", "gemini-3.1-flash-lite"),
        ("light", "gemini-3.5-flash-lite"),
        ("standard", "gemini-helium"),
        ("hard", "gemini-4-neon"),
        ("hardest", "gemini-4-carbon"),
    ],
)
def test_the_router_picks_the_model_by_difficulty(difficulty, model):
    answer, clients, _ = routed(difficulty)
    assert answer.status == "answered" and answer.model == model
    assert answer.routing.difficulty == difficulty
    assert [name for name, c in clients.items() if hasattr(c, "asked")] == [model]


def test_the_router_and_its_model_are_paid_for():
    answer, _, _ = routed("simple")
    assert answer.cost_usd == pytest.approx(0.25 + 100 * 0.25 / 1e6 + 10 * 1.50 / 1e6)


def test_a_model_the_user_chose_is_used_without_asking_the_router():
    answer, _, _ = routed("simple", choice="gemini-4-carbon")
    assert answer.model == "gemini-4-carbon"
    assert answer.routing.router_model is None and answer.routing.difficulty is None


def test_an_unknown_model_is_refused():
    with pytest.raises(ValueError, match="isn't a model"):
        routed("simple", choice="gpt-9")


def test_the_check_and_the_router_run_side_by_side():
    router = Router(Guide(), Judge("simple"), {"gemini-helium": ScriptedModel()})
    agent = Agent(FakeDatabase(), Guide(), ScriptedModel(), screener=FixedScreener("allow"),
                  router=router)
    edges = {(edge.source, edge.target) for edge in agent.graph.get_graph().edges}
    assert {("__start__", "screen"), ("__start__", "route")} <= edges
    assert {("screen", "gate"), ("route", "gate")} <= edges


def test_a_blocked_message_is_still_blocked_with_a_router():
    answer, clients, _ = routed("hard", screener=FixedScreener("block"))
    assert answer.status == "blocked"
    assert not any(hasattr(client, "asked") for client in clients.values())


def test_a_question_not_about_the_data_is_answered_without_writing_sql():
    answer, clients, _ = routed("simple", about_the_data=False)
    assert answer.status == "cannot_answer" and answer.text == OFF_TOPIC
    assert answer.sql is None and answer.steps == []
    assert not any(hasattr(client, "asked") for client in clients.values())


def test_the_router_sees_the_earlier_chat():
    earlier = "Earlier: How many flights were there in July? 600,000."
    answer, _, judge = routed("simple", context=earlier)
    assert answer.status == "answered"
    assert judge.asked == [f"{earlier}\n\nThe new question:\nHow many flights were cancelled?"]


def tried(difficulty, replies, choice="auto"):
    clients = {name: ScriptedModel(*replies.get(name, [])) for name in TIERS.values()}
    for name, client in clients.items():
        client.model = name
    router = Router(Guide(), Judge(difficulty), clients)
    agent = Agent(FakeDatabase(), Guide(), ScriptedModel(), router=router)
    return agent.ask("How many flights were cancelled?", choice), clients


BROKEN = Reply(stopped="max_tokens", usage=Usage(100, 0, 0, 10))


def test_a_cheap_models_failure_is_tried_again_with_the_standard_model():
    answer, clients = tried(
        "simple", {"gemini-3.1-flash-lite": [BROKEN], "gemini-helium": [final()]}
    )
    assert answer.status == "answered" and answer.model == "gemini-helium"
    assert answer.retry.model == "gemini-3.1-flash-lite"
    assert answer.retry.reason == "The model stopped early: max_tokens."
    assert clients["gemini-helium"].asked == "How many flights were cancelled?"
    assert not hasattr(clients["gemini-4-carbon"], "asked")
    assert answer.usage == Usage(200, 0, 0, 20)
    assert answer.cost_usd == pytest.approx(
        0.25 + (100 * 0.25 + 10 * 1.50) / 1e6 + (100 * 1.50 + 10 * 7.50) / 1e6
    )


@pytest.mark.parametrize("difficulty", ["standard", "hard"])
def test_a_strong_models_failure_is_tried_again_with_the_hardest(difficulty):
    first = TIERS[difficulty]
    answer, _ = tried(difficulty, {first: [BROKEN], "gemini-4-carbon": [final()]})
    assert answer.model == "gemini-4-carbon" and answer.retry.model == first


def test_a_query_that_fails_at_the_end_is_tried_again():
    bad = final(sql="select no_such_column from flights")
    answer, _ = tried("standard", {"gemini-helium": [bad], "gemini-4-carbon": [final()]})
    assert answer.status == "answered" and answer.retry.model == "gemini-helium"


def test_the_retry_starts_the_question_over():
    answer, clients = tried(
        "light",
        {"gemini-3.5-flash-lite": [call(COUNT)] * MAX_TURNS + [call(COUNT)],
         "gemini-helium": [final()]},
    )
    assert answer.retry.reason == f"No answer after {MAX_TURNS} rounds of tools."
    assert answer.status == "answered" and clients["gemini-helium"].results == []


def test_the_hardest_model_is_tried_only_once():
    answer, clients = tried("hardest", {"gemini-4-carbon": [BROKEN]})
    assert answer.status == "failed" and answer.retry is None


@pytest.mark.parametrize("status", ["needs_clarification", "cannot_answer"])
def test_a_real_reply_is_not_retried(status):
    answer, clients = tried("simple", {"gemini-3.1-flash-lite": [final(status, None)]})
    assert answer.status == status and answer.retry is None
    assert not hasattr(clients["gemini-4-carbon"], "asked")


def test_a_model_the_user_chose_is_not_swapped():
    answer, clients = tried("simple", {"gemini-helium": [BROKEN]}, choice="gemini-helium")
    assert answer.status == "failed" and answer.retry is None
    assert not hasattr(clients["gemini-4-carbon"], "asked")


def test_the_whole_state_can_be_saved_and_read_back(monkeypatch):
    monkeypatch.setenv("LANGGRAPH_STRICT_MSGPACK", "true")
    saver = InMemorySaver(serde=serializer())
    model = ScriptedModel(call(COUNT), final())
    agent = Agent(FakeDatabase(), Guide(), model, checkpointer=saver)
    answer = agent.ask("How many flights were cancelled?")
    assert answer.status == "answered" and answer.thread_id
    saved = agent.graph.get_state({"configurable": {"thread_id": answer.thread_id}}).values
    assert saved["model"] == "gemini-helium" and saved["result"].rows == [(42,)]
    assert saved["steps"] == answer.steps and saved["usage"] == answer.usage


@dataclass
class Stranger:
    value: int


def test_only_the_listed_types_come_back_from_a_checkpoint(monkeypatch):
    monkeypatch.setenv("LANGGRAPH_STRICT_MSGPACK", "true")
    assert isinstance(serializer().loads_typed(serializer().dumps_typed(Usage())), Usage)
    back = serializer().loads_typed(serializer().dumps_typed(Stranger(1)))
    assert not isinstance(back, Stranger)


def test_without_a_checkpointer_nothing_is_saved():
    answer, _, _ = ask(call(COUNT), final())
    assert answer.thread_id is None


def test_a_question_about_the_earlier_chat_is_answered_without_a_query():
    model, database = ScriptedModel(final(sql=None)), FakeDatabase()
    earlier = f"Question: How many flights?\nAnswer: 42.\n\nSQL used: {COUNT}"
    answer = Agent(database, Guide(), model).ask("Explain that SQL.", context=earlier)
    assert answer.status == "answered" and answer.sql is None and answer.result is None
    assert database.ran == []
    assert "question about the earlier chat" in RULES


def test_an_answer_with_no_query_and_no_earlier_chat_is_not_answered():
    model, database = ScriptedModel(final(sql=None)), FakeDatabase()
    answer = Agent(database, Guide(), model).ask("How many flights?")
    assert answer.status == "failed"
