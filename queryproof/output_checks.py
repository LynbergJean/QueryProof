"""Checks on what the AI says, before anyone sees it.

The safety check reads every message going in. This reads every answer coming out. An
answer that repeats a run of RUN_LENGTH words from our own instructions is withheld:
that is how a prompt-extraction attack would show, if one got past the safety check.
"""

import re

RUN_LENGTH = 10


def _runs(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(words[i : i + RUN_LENGTH]) for i in range(len(words) - RUN_LENGTH + 1)}


class LeakCheck:
    """Knows our instructions, and spots an answer that repeats them."""

    def __init__(self, *instructions: str):
        self._runs = set().union(*(_runs(text) for text in instructions))

    def leaks(self, text: str) -> bool:
        return not self._runs.isdisjoint(_runs(text))
