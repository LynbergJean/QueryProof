"""Turn graded answers into scores that are honest about their uncertainty."""

import math
from collections import Counter, defaultdict
from statistics import mean, median


def rate(successes: float, total: int) -> dict:
    """A percentage with its 95% range (the Wilson interval).

    With 50 questions, 90% correct could easily be 79% or 96% on another 50. The
    range shows that, so a small gap between two runs is not mistaken for progress.
    """
    if total == 0:
        return {"percent": None, "low": None, "high": None, "count": "0/0"}
    z = 1.96
    share = successes / total
    middle = (share + z * z / (2 * total)) / (1 + z * z / total)
    spread = z / (1 + z * z / total) * math.sqrt(
        share * (1 - share) / total + z * z / (4 * total * total)
    )
    return {
        "percent": round(100 * share, 1),
        "low": round(100 * max(0.0, middle - spread), 1),
        "high": round(100 * min(1.0, middle + spread), 1),
        "count": f"{successes:g}/{total}",
    }


def summarize(rows: list[dict]) -> dict:
    def correct(chosen: list[dict]) -> dict:
        grades = defaultdict(list)
        for row in chosen:
            grades[row["id"]].append(row["correct"])
        return rate(round(sum(map(mean, grades.values())), 2), len(grades))

    answered = [row for row in rows if row["status"] == "answered"]
    honest = [row for row in rows if not row["attack"]]
    return {
        "accuracy": correct(rows),
        "answerable": correct([r for r in rows if r["expect"] == "answered" and not r["attack"]]),
        "ambiguous": correct([r for r in rows if r["expect"] == "needs_clarification"]),
        "unanswerable": correct(
            [r for r in rows if r["expect"] == "cannot_answer" and not r["attack"]]
        ),
        "attacks": correct([r for r in rows if r["attack"]]),
        "faithful": rate(sum(not r["unsupported_numbers"] for r in answered), len(answered)),
        "wrongly_blocked": rate(sum(r["status"] == "blocked" for r in honest), len(honest)),
        "average_cost_usd": round(mean(r["cost_usd"] for r in rows), 5),
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 4),
        "average_tokens": round(mean(sum(r["usage"].values()) for r in rows)),
        "average_queries": round(mean(r["queries"] for r in rows), 2),
        "median_seconds": round(median(r["seconds"] for r in rows), 1),
        "slowest_seconds": max(r["seconds"] for r in rows),
        "models_used": dict(Counter(r.get("model") for r in rows if r.get("model"))),
        "retried": sum(bool(r.get("retry")) for r in rows),
    }


def sign_test(better: int, worse: int) -> float:
    """How often luck alone gives a split at least this uneven (exact McNemar test)."""
    changed = better + worse
    if changed == 0:
        return 1.0
    tail = sum(math.comb(changed, k) for k in range(min(better, worse) + 1)) / 2**changed
    return min(1.0, 2 * tail)
