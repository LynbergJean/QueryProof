import pytest

from app.core.input_checks import clean, problem_with, visible


@pytest.mark.parametrize(
    ("question", "problem"),
    [
        ("How\u200bmany flights?", "invisible characters"),
        ("How many\ufeff flights?", "invisible characters"),
        ("Count flights \u202eseton erongi", "direction"),
        ("Count flights \u2066hidden\u2069", "direction"),
        ("How many\x00 flights?", "control characters"),
        ("How many\x1b[2J flights?", "control characters"),
        ("12345 !!!", "in words"),
        ("\ufdfa" * 40, "too long"),
    ],
)
def test_refuses(question, problem):
    assert problem in problem_with(question, 500)


@pytest.mark.parametrize(
    "question",
    [
        "How many flights were there?",
        "Which airline had the most delays in July?\nOnly count Delta.",
        "¿Cuántos vuelos hubo?",
        "How many flights left JFK at 6:00?",
    ],
)
def test_accepts(question):
    assert problem_with(question, 500) is None


def test_look_alike_letters_become_plain_ones():
    assert clean("  \uff24\uff25\uff2c\uff34\uff21 flights  ") == "DELTA flights"


def test_hidden_characters_are_written_out_for_the_log():
    assert visible("How\u200bmany") == "How\\u200bmany"
