"""Score the guide search on its own. Needs no database and no API key.

    python -m evals.retrieval

Recall is the share of the topics a question needs that the search found. If the
right topic is never found, no model can use it, so this is measured separately
from the final answer.
"""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from queryproof.retrieval import Retriever
from queryproof.semantic import SCOPES, Guide

from .golden import load

RUNS = Path(__file__).with_name("runs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "test", "all"], default="all")
    parser.add_argument("--scope", choices=SCOPES, default="all", help="core is the first 5 tables")
    parser.add_argument("--limit", type=int, default=4, help="how many topics to return")
    parser.add_argument("--min-recall", type=float, default=0, help="fail below this percentage")
    parser.add_argument("--save", action="store_true", help="save the scores in evals/runs/")
    args = parser.parse_args()

    guide = Guide(args.scope)
    retriever = Retriever(guide)
    needed = found = complete = first = 0
    cases = [case for case in load(args.split, args.scope) if case.topics]
    for case in cases:
        names = [topic.name for topic in retriever.search(case.question, args.limit)]
        hits = [topic for topic in case.topics if topic in names]
        needed += len(case.topics)
        found += len(hits)
        complete += len(hits) == len(case.topics)
        first += bool(names) and names[0] in case.topics
        if len(hits) < len(case.topics):
            print(f"  {case.id}: missed {set(case.topics) - set(hits)}, found {names}")
    scores = {
        "scope": args.scope,
        "split": args.split,
        "questions": len(cases),
        "topics_returned": args.limit,
        "recall_percent": round(100 * found / needed, 1),
        "complete_percent": round(100 * complete / len(cases), 1),
        "right_topic_first_percent": round(100 * first / len(cases), 1),
        "guide_version": guide.version,
    }
    print(json.dumps(scores, indent=2))
    if args.save:
        RUNS.mkdir(exist_ok=True)
        path = RUNS / f"{datetime.now(UTC):%Y%m%d-%H%M%S}_retrieval_{args.scope}_{args.split}.json"
        path.write_text(json.dumps(scores, indent=2) + "\n")
    if scores["recall_percent"] < args.min_recall:
        raise SystemExit(f"Recall is below the required {args.min_recall}%.")


if __name__ == "__main__":
    main()
