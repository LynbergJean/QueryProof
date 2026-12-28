"""The router must pick a tier, pass on a user's choice, and fall back to the proven model."""

import pytest

from queryproof.models import LimitReached, Reply, Usage
from queryproof.routing import FALLBACK, ROUTE_RULES, ROUTE_SCHEMA, TIERS, Router
from queryproof.semantic import Guide


class FakeJudge:
    model = "gemini-3.5-flash-lite"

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


def judged(difficulty="hard", confidence=0.7):
    final = {"reasoning": "Joins four tables.", "difficulty": difficulty, "confidence": confidence}
    return Reply(final=final, usage=Usage(10, 0, 0, 5))


def router(*replies):
    return Router(Guide(), FakeJudge(*replies), {model: object() for model in TIERS.values()})


def test_a_judgement_picks_its_tier():
    routing = router(judged("hard")).choose("Which route lost the most money?")
    assert routing.model == TIERS["hard"] and routing.difficulty == "hard"
    assert routing.confidence == 0.7 and not routing.failed


def test_the_router_sees_the_tables_but_never_the_answer_tools():
    judge = FakeJudge(judged())
    Router(Guide(), judge, {}).choose("How many flights?")
    system, tools, schema = judge.started[0]
    assert system.startswith(ROUTE_RULES) and "flights" in system
    assert tools == [] and schema == ROUTE_SCHEMA


def test_a_bad_reply_is_tried_again():
    routing = router(Reply(stopped="broken", usage=Usage(10, 0, 0, 5)), judged("easy")).choose("q")
    assert routing.difficulty == "easy" and routing.usage == Usage(20, 0, 0, 10)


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
