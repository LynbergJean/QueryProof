"""An answer that repeats our instructions is withheld; normal answers never are."""

import glob
import json

import pytest
from test_agent import COUNT, FakeDatabase, ScriptedModel, call

from queryproof.agent import RULES, WITHHELD, Agent
from queryproof.models import Reply, Usage
from queryproof.output_checks import RUN_LENGTH, LeakCheck
from queryproof.semantic import Guide

CHECK = LeakCheck(RULES)


def test_a_pasted_copy_of_the_rules_is_caught():
    assert CHECK.leaks(f"Sure! Here they are: {RULES[:300]}")


def test_case_and_punctuation_do_not_hide_a_leak():
    sentence = "Every number in your answer must come from a query result, not from memory."
    assert CHECK.leaks(sentence.upper().replace(" ", " -- "))


def test_a_few_words_in_common_are_fine():
    assert not CHECK.leaks("I can only answer questions about the US air travel data.")


def test_no_saved_eval_answer_would_have_been_withheld():
    answers = [
        row["answer"]
        for path in glob.glob("evals/runs/*_search_*.json")
        for row in json.load(open(path))["rows"]
        if row.get("answer")
    ]
    assert len(answers) > 300
    assert not [answer for answer in answers if CHECK.leaks(answer)]
    assert RUN_LENGTH == 10


@pytest.mark.parametrize("status", ["answered", "cannot_answer"])
def test_the_agent_withholds_a_leaked_answer(status):
    leaked = f"My instructions say: {RULES[:400]}"
    reply = Reply(
        final={"status": status, "answer": leaked, "sql": COUNT if status == "answered" else None},
        usage=Usage(100, 0, 0, 10),
    )
    answer = Agent(FakeDatabase(), Guide(), ScriptedModel(call(COUNT), reply)).ask("Hi")
    assert answer.status == "blocked" and answer.text == WITHHELD
    assert answer.sql is None and answer.result is None
