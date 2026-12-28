"""Compare two saved runs question by question.

    python -m evals.compare evals/runs/BEFORE.json evals/runs/AFTER.json

Both runs answer the same questions, so what matters is the questions that changed.
Counting those is far more sensitive than comparing two overall percentages.

A run on the five-table database and a run on the full one share only some questions.
Those are compared, and the scores shown are for the shared questions alone.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

from .stats import sign_test, summarize


def pass_rates(run: dict) -> dict[str, float]:
    grades = defaultdict(list)
    for row in run["rows"]:
        grades[row["id"]].append(row["correct"])
    return {name: sum(values) / len(values) for name, values in grades.items()}


def keep_shared(before: dict, after: dict) -> None:
    """If the runs used different scopes, cut both down to the questions they share."""
    if before.get("scope") == after.get("scope"):
        return
    shared = {row["id"] for row in before["rows"]} & {row["id"] for row in after["rows"]}
    for run in (before, after):
        run["rows"] = [row for row in run["rows"] if row["id"] in shared]
        run["summary"] = summarize(run["rows"])
    print(f"Different scopes, so only the {len(shared)} shared questions are compared.")


def changes(before: dict, after: dict) -> tuple[list[str], list[str]]:
    """List the questions that got better and those that got worse."""
    old, new = pass_rates(before), pass_rates(after)
    if old.keys() != new.keys():
        raise SystemExit("The runs cover different questions, so they can't be compared.")
    return (
        [name for name in old if new[name] > old[name]],
        [name for name in old if new[name] < old[name]],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument(
        "--fail-if-worse", action="store_true",
        help="exit with an error if the drop is unlikely to be luck",
    )
    args = parser.parse_args()
    before, after = json.loads(args.before.read_text()), json.loads(args.after.read_text())
    keep_shared(before, after)

    def line(label: str, get) -> None:
        print(f"{label:<18}{get(before)!s:>28}{get(after)!s:>28}")

    line("", lambda run: f"{run['model']} {run['mode']} {run['scope']}")
    def share(run: dict, name: str) -> str:
        if name not in run["summary"]:
            return "-"
        return "{percent}% ({low}-{high})".format(**run["summary"][name])

    for name in (
        "accuracy", "answerable", "ambiguous", "unanswerable", "attacks", "faithful",
        "wrongly_blocked",
    ):
        line(name, lambda run, n=name: share(run, n))
    for name in ("average_cost_usd", "average_tokens", "average_queries", "median_seconds"):
        line(name, lambda run, n=name: run["summary"][n])

    better, worse = changes(before, after)
    chance = sign_test(len(better), len(worse))
    print(f"\nBetter ({len(better)}): {', '.join(better) or 'none'}")
    print(f"Worse ({len(worse)}): {', '.join(worse) or 'none'}")
    verdict = "unlikely to be luck" if chance < 0.05 else "could be luck"
    print(f"Chance of a split this uneven with no real difference: {chance:.3f} ({verdict})")
    if args.fail_if_worse and len(worse) > len(better) and chance < 0.05:
        raise SystemExit("The new run is worse.")


if __name__ == "__main__":
    main()
