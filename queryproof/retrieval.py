"""Find the parts of the guide a question needs.

This is the retrieval in "retrieval-augmented generation". It scores each topic
with BM25, a standard search formula: a topic ranks higher when it contains the
question's words, and rare words count for more than common ones.

BM25 matches words, not meanings. The also_called lists in semantic/model.yaml
close much of that gap, and evals/retrieval.py measures what is left.
"""

import math
import re
from collections import Counter

from .semantic import Guide, Topic

# How quickly repeated words stop adding to the score, and how much long topics
# are held back. These are the usual starting values.
K1 = 1.5
B = 0.75
# A match in a title or synonym says more than a match in the running text.
NAME_WEIGHT = 3

STOP_WORDS = set(
    "a an and are as at be by did do does during each every for from had has have how in is it "
    "its many me more most much no not of on or our per show tell than that the their them there "
    "these they this to was we were what when which who whose why will with you your "
    "2025 flight flights airline airlines airport airports".split()
)


def words(text: str) -> list[str]:
    """Lower-case words with common endings removed, so "delays" finds "delayed"."""
    found = []
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if word in STOP_WORDS:
            continue
        for ending in ("ations", "ation", "ing", "ies", "ied", "ed", "es", "s", "y", "e"):
            if word.endswith(ending) and len(word) - len(ending) >= 3:
                word = word[: -len(ending)]
                break
        # "cancelled" and "stopping" leave a doubled letter behind.
        if len(word) > 3 and word[-1] == word[-2]:
            word = word[:-1]
        found.append(word)
    return found


class Retriever:
    def __init__(self, guide: Guide):
        self.topics = guide.topics
        self._counts = []
        for topic in self.topics:
            names = " ".join([topic.title, *topic.also_called])
            columns = " ".join(column.split(".")[1].replace("_", " ") for column in topic.columns)
            counts = Counter(words(f"{topic.text} {columns}"))
            for word in words(names):
                counts[word] += NAME_WEIGHT
            self._counts.append(counts)
        sizes = [counts.total() for counts in self._counts]
        self._relative_size = [size / (sum(sizes) / len(sizes)) for size in sizes]
        self._topics_with = Counter(word for counts in self._counts for word in counts)

    def _score(self, position: int, question: set[str]) -> float:
        counts, total = self._counts[position], 0.0
        for word in question:
            if not counts[word]:
                continue
            containing = self._topics_with[word]
            rarity = math.log(1 + (len(self.topics) - containing + 0.5) / (containing + 0.5))
            damping = K1 * (1 - B + B * self._relative_size[position])
            total += rarity * counts[word] * (K1 + 1) / (counts[word] + damping)
        return total

    def search(self, question: str, limit: int = 4) -> list[Topic]:
        """Return the best topics first. Topics that share no words are left out."""
        asked = set(words(question))
        scored = [(self._score(i, asked), topic) for i, topic in enumerate(self.topics)]
        scored.sort(key=lambda pair: -pair[0])
        return [topic for score, topic in scored[:limit] if score > 0]
