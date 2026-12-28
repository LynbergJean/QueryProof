"""Chat context, names and summaries, with a scripted model."""

import pytest
from test_agent import COUNT, FakeDatabase, ScriptedModel, call, final

from queryproof.agent import Agent
from queryproof.models import LimitReached, Reply
from queryproof.semantic import Guide
from queryproof.sessions import (
    NAME_RULES,
    SUMMARY_RULES,
    TURNS_IN_CONTEXT,
    Helper,
    Turn,
    context,
    fallback_title,
)


class Scripted:
    model = "gemini-3.1-flash-lite"

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def start(self, system, tools, schema, effort):
        self.system = system
        return self

    def ask(self, text):
        self.sent.append(text)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_no_earlier_turns_means_no_context():
    assert context([]) is None


def test_context_keeps_only_the_last_turns():
    turns = [Turn(f"Question {n}?", f"Answer {n}.") for n in range(10)]
    text = context(turns)
    assert "Question 9?" in text and "Question 3?" not in text
    assert text.count("Question:") == TURNS_IN_CONTEXT


def test_context_carries_the_summary_and_sql():
    text = context([Turn("How many?", "42.", COUNT)], "They asked about July delays.")
    assert "They asked about July delays." in text and f"SQL used: {COUNT}" in text


def test_the_agent_puts_context_before_the_question_not_in_the_rules():
    model = ScriptedModel(call(COUNT), final())
    earlier = context([Turn("How many flights in July?", "There were 600,000.")])
    Agent(FakeDatabase(), Guide(), model).ask("And in August?", context=earlier)
    assert model.asked.startswith(earlier) and model.asked.endswith("And in August?")
    assert "600,000" not in model.system


def test_a_chat_is_named_by_the_model():
    helper = Helper(Scripted(Reply(final={"title": "July delays by airline."})))
    assert helper.name("Which airline had the worst delays in July?") == "July delays by airline"
    assert helper.model.system == NAME_RULES


@pytest.mark.parametrize("reply", [Reply(final=None), Reply(final={"title": ""}), TimeoutError()])
def test_a_failed_name_falls_back_to_the_question(reply):
    helper = Helper(Scripted(reply))
    assert helper.name("How many flights?") == "How many flights?"


def test_a_long_question_is_cut_for_the_fallback_title():
    title = fallback_title("word " * 40)
    assert len(title) <= 60 and title.endswith("…")


def test_a_chat_is_summarized_from_its_turns():
    model = Scripted(Reply(final={"summary": "Delays in July, by airline."}))
    summary = Helper(model).summarize([Turn("Delays in July?", "Spirit was worst.")])
    assert summary == "Delays in July, by airline."
    assert model.system == SUMMARY_RULES and "Delays in July?" in model.sent[0]


def test_a_failed_summary_keeps_the_questions():
    summary = Helper(Scripted(Reply(final=None))).summarize([Turn("A?", "a"), Turn("B?", "b")])
    assert summary == "Earlier questions: A?; B?"


def test_running_out_of_requests_is_not_hidden():
    with pytest.raises(LimitReached):
        Helper(Scripted(LimitReached("quota"))).name("How many?")
