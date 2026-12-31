"""The router must pick a level, pass on a user's choice, and fall back to the proven model."""

import pytest

from queryproof.models import LimitReached, Reply, Usage
from queryproof.routing import (
    FALLBACK,
    ROUTE_MODEL,
    ROUTE_RULES,
    ROUTE_SCHEMA,
    TIERS,
    Router,
    escalate,
)
from queryproof.semantic import Guide


class FakeJudge:
    model = ROUTE_MODEL

    def __init__(self, *replies):
        self.replies, self.started = list(replies), []

    def start(self, system, tools, schema, effort):
        self.started.append((system, tools, schema))
        return self

    def ask(self, text):
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def judged(difficulty="hard", confidence=0.7, about_the_data=True):
    final = {"reasoning": "Joins four tables.", "difficulty": difficulty, "confidence": confidence,
             "about_the_data": about_the_data}
    return Reply(final=final, usage=Usage(10, 0, 0, 5))


def router(*replies):
    return Router(Guide(), FakeJudge(*replies), {model: object() for model in TIERS.values()})


@pytest.mark.parametrize("difficulty", list(TIERS))
def test_a_judgement_picks_its_level(difficulty):
    routing = router(judged(difficulty)).choose("Which route lost the most money?")
    assert routing.model == TIERS[difficulty] and routing.difficulty == difficulty
    assert routing.confidence == 0.7 and not routing.failed


def test_the_router_says_when_a_question_is_not_about_the_data():
    assert router(judged()).choose("How many flights?").about_the_data
    routing = router(judged("simple", about_the_data=False)).choose("What's the best car?")
    assert not routing.about_the_data and routing.difficulty == "simple"


def test_a_failed_judgement_still_lets_the_question_through():
    assert router(TimeoutError(), ConnectionError()).choose("q").about_the_data


def test_the_levels_go_from_cheapest_to_most_capable():
    assert list(TIERS) == ["simple", "light", "standard", "hard", "hardest"]
    assert TIERS["simple"] == ROUTE_MODEL and TIERS[FALLBACK] == "gemini-helium"
    assert TIERS["hardest"] == "gemini-4-carbon"


def test_the_router_sees_the_tables_but_never_the_answer_tools():
    judge = FakeJudge(judged())
    Router(Guide(), judge, {}).choose("How many flights?")
    system, tools, schema = judge.started[0]
    assert system.startswith(ROUTE_RULES) and "flights" in system
    assert tools == [] and schema == ROUTE_SCHEMA


def test_a_bad_reply_is_tried_again():
    routing = router(Reply(stopped="broken", usage=Usage(10, 0, 0, 5)), judged("simple")).choose("q")
    assert routing.difficulty == "simple" and routing.usage == Usage(20, 0, 0, 10)


@pytest.mark.parametrize("bad", [None, {"difficulty": "extreme"}, {"reasoning": "x"}])
def test_two_bad_replies_fall_back_to_the_proven_model(bad):
    routing = router(Reply(final=bad), Reply(final=bad)).choose("q")
    assert routing.model == TIERS[FALLBACK] and routing.failed


def test_errors_fall_back_too():
    routing = router(TimeoutError(), ConnectionError()).choose("q")
    assert routing.model == TIERS[FALLBACK]
    assert routing.reasoning == (
        f"Sent to the {FALLBACK} model because the router could not run (ConnectionError)."
    )


def test_running_out_of_requests_stops():
    with pytest.raises(LimitReached):
        router(LimitReached("quota")).choose("q")


def test_a_users_choice_skips_the_judge():
    judge = FakeJudge()
    routing = Router(Guide(), judge, {"gemini-4-carbon": object()}).choose("q", "gemini-4-carbon")
    assert routing.model == "gemini-4-carbon" and judge.started == []


@pytest.mark.parametrize(
    ("failed", "next_model"),
    [
        ("gemini-3.1-flash-lite", "gemini-helium"),
        ("gemini-3.5-flash-lite", "gemini-helium"),
        ("gemini-helium", "gemini-4-carbon"),
        ("gemini-4-neon", "gemini-4-carbon"),
        ("gemini-4-carbon", None),
        ("gemini-unknown", None),
    ],
)
def test_a_failure_goes_one_step_up_the_price_list(failed, next_model):
    assert escalate(failed) == next_model
