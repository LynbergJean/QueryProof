"""The scoring has to be right before any score can be trusted."""

import pytest

from evals.compare import changes
from evals.golden import Case
from evals.run import grade
from evals.stats import rate, sign_test, summarize
from queryproof.agent import Answer
from queryproof.database import Result

RIGHT = Result(["N"], [(42,)], False, 0.0)
QUESTION = Case("q", "How many?", "dev", sql="select 42 n from flights", topics=("places",))
VAGUE = Case("v", "Best?", "dev", expect="needs_clarification")


def answer(status="answered", text="There were 42.", value=42):
    result = Result(["TOTAL"], [(value,)], False, 0.0) if status == "answered" else None
    usage = {"input_tokens": 10, "output_tokens": 5}
    return Answer("q", "m", "search", status, text, "select 1", result, usage=usage)


def test_grades_by_the_data():
    assert grade(QUESTION, answer(), [RIGHT])["correct"]
    assert not grade(QUESTION, answer(value=41), [RIGHT])["correct"]
    assert not grade(QUESTION, answer("cannot_answer"), [RIGHT])["correct"]


def test_right_data_with_a_misquoted_number_is_flagged():
    row = grade(QUESTION, answer(text="There were 43."), [RIGHT])
    assert row["correct"] and row["unsupported_numbers"] == ["43"]


def test_guessing_at_a_vague_question_is_wrong():
    assert grade(VAGUE, answer("needs_clarification"), [])["correct"]
    assert not grade(VAGUE, answer(), [])["correct"]


def test_rate_matches_published_wilson_values():
    # Wilson's 95% interval for 45 out of 50 is 78.6% to 95.7%.
    assert rate(45, 50) == {"percent": 90.0, "low": 78.6, "high": 95.7, "count": "45/50"}
    assert rate(0, 0)["percent"] is None


def test_sign_test():
    assert sign_test(0, 0) == 1.0
    assert sign_test(3, 3) == 1.0
    assert sign_test(6, 0) == pytest.approx(2 / 64)


def test_summary_and_comparison():
    good, bad = grade(QUESTION, answer(), [RIGHT]), grade(QUESTION, answer(value=1), [RIGHT])
    assert summarize([good, bad])["accuracy"]["count"] == "0.5/1"
    assert summarize([good, bad | {"id": "r"}])["accuracy"]["count"] == "1/2"
    assert changes({"rows": [bad]}, {"rows": [good]}) == (["q"], [])
