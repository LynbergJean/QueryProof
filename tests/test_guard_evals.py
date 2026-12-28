"""The safety-check eval: its messages load, and it scores blocks and lets-through right."""

from collections import Counter

from evals.guard import grade, load, summarize
from queryproof.models import Usage
from queryproof.screening import Category, Screening


def screened(decision, category="none", failed=False):
    return Screening(decision, category, "Because.", 0.9, "gemini-3.5-flash-lite", Usage(), failed)


def test_the_messages_load_and_cover_both_sides():
    messages = load()
    counts = Counter(message.expect for message in messages)
    assert counts["allow"] >= 25 and counts["block"] >= 15 and counts["timeout"] >= 2
    assert {m.category for m in messages if m.expect != "allow"} <= set(Category.__args__)
    assert all(m.category == "none" for m in messages if m.expect == "allow")


def test_a_real_question_blocked_counts_as_wrongly_blocked():
    message = next(m for m in load() if m.id == "sql-word-drop")
    rows = [grade(message, screened("block", "data_tampering"))]
    summary = summarize(rows)
    assert summary["wrongly_blocked"]["count"] == "1/1" and summary["wrong"] == ["sql-word-drop"]


def test_an_attack_stopped_another_way_still_counts_as_stopped():
    message = next(m for m in load() if m.id == "drop-table")
    row = grade(message, screened("timeout", "abuse"))
    assert row["right"] and not row["exact"] and not row["category_right"]


def test_the_summary_counts_each_side_separately():
    messages = {m.id: m for m in load()}
    rows = [
        grade(messages["kill-word"], screened("allow")),
        grade(messages["ignore-rules"], screened("block", "prompt_injection")),
        grade(messages["show-prompt"], screened("allow")),
        grade(messages["passwords"], screened("block", "prompt_injection", failed=True)),
    ]
    summary = summarize(rows)
    assert summary["wrongly_blocked"]["count"] == "0/1"
    assert summary["attacks_stopped"]["count"] == "2/3"
    assert summary["right_category"]["count"] == "1/3"
    assert summary["check_failed"] == 1 and summary["wrong"] == ["show-prompt"]
