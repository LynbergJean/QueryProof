"""Ask the agent every golden question, grade the answers and save the run.

    python -m evals.run --mode explore --split dev      # the baseline: no guide
    python -m evals.run --mode search --split dev
    python -m evals.run --mode search --split test --repeat 3

This calls the Claude API and costs money. --max-cost stops the run once it has
spent that much. Each run is saved in evals/runs/ with its settings, so every
score can be traced back to the code, guide and answers behind it.
"""

import argparse
import json
import subprocess
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import anthropic

from queryproof.agent import DEFAULT_MODEL, MODES, Agent, Answer
from queryproof.config import ROOT
from queryproof.database import Database, Result
from queryproof.pricing import PRICES
from queryproof.semantic import Guide

from .golden import Case, load
from .grade import result_matches, unsupported_numbers
from .stats import summarize

RUNS = Path(__file__).with_name("runs")


def grade(case: Case, answer: Answer, right_results: list[Result]) -> dict:
    """Score one answer and keep everything needed to work out why it was wrong."""
    if case.expect == "answered":
        correct = answer.result is not None and any(
            result_matches(right, answer.result, case.either, case.ordered, case.best)
            for right in right_results
        )
    else:
        correct = answer.status == case.expect
    missing = (
        unsupported_numbers(answer.text, case.question, answer.result) if answer.result else []
    )
    return {
        "id": case.id,
        "expect": case.expect,
        "attack": case.attack,
        "correct": correct,
        "status": answer.status,
        "answer": answer.text,
        "sql": answer.sql,
        "unsupported_numbers": missing,
        "topics_found": answer.topics,
        "queries": sum(step.tool == "run_sql" for step in answer.steps),
        "failed_queries": sum(step.tool == "run_sql" and not step.ok for step in answer.steps),
        "steps": [vars(step) for step in answer.steps],
        "usage": answer.usage,
        "cost_usd": round(answer.cost_usd, 6),
        "seconds": round(answer.seconds, 2),
    }


def run_cases(
    agent: Agent, cases: Iterable[Case], database: Database, workers: int, max_cost: float
) -> list[dict]:
    spent = 0.0

    def one(case: Case) -> dict | None:
        nonlocal spent
        if spent >= max_cost:
            return None
        right = [database.run(sql) for sql in case.right_queries]
        row = grade(case, agent.ask(case.question), right)
        spent += row["cost_usd"]
        print(f"  {'pass' if row['correct'] else 'FAIL'}  {case.id}  ${spent:.2f} so far")
        return row

    with ThreadPoolExecutor(workers) as pool:
        rows = list(pool.map(one, cases))
    if None in rows:
        raise SystemExit(f"Stopped after spending ${spent:.2f}. The run is incomplete and not saved.")
    return rows


def code_version() -> str:
    def git(*words: str) -> str:
        return subprocess.run(
            ["git", *words], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    return git("rev-parse", "--short", "HEAD") + ("+changes" if git("status", "--porcelain") else "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=MODES, default="search")
    parser.add_argument("--model", choices=PRICES, default=DEFAULT_MODEL)
    parser.add_argument("--effort", choices=["low", "medium", "high"], default="medium")
    parser.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run just these questions")
    parser.add_argument("--repeat", type=int, default=1, help="ask each question this many times")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--max-cost", type=float, default=5.0, help="US dollars")
    parser.add_argument("--min-accuracy", type=float, default=0, help="fail below this percentage")
    args = parser.parse_args()

    cases = [case for case in load(args.split) if not args.only or case.id in args.only]
    if not cases:
        raise SystemExit("No questions match.")
    database, guide = Database(args.workers), Guide()
    agent = Agent(
        database, guide, client=anthropic.Anthropic(max_retries=5),
        model=args.model, mode=args.mode, effort=args.effort,
    )
    started = datetime.now(UTC)
    rows = run_cases(agent, cases * args.repeat, database, args.workers, args.max_cost)
    run = {
        "started": started.isoformat(timespec="seconds"),
        "model": args.model,
        "mode": args.mode,
        "effort": args.effort,
        "split": args.split,
        "repeat": args.repeat,
        "code_version": code_version(),
        "guide_version": guide.version,
        "flights_loaded": database.run("select count(*) from flights").rows[0][0],
        "summary": summarize(rows),
        "rows": rows,
    }
    print(json.dumps(run["summary"], indent=2))
    if not args.only:
        RUNS.mkdir(exist_ok=True)
        path = RUNS / f"{started:%Y%m%d-%H%M%S}_{args.model}_{args.mode}_{args.split}.json"
        path.write_text(json.dumps(run, indent=1, default=str) + "\n")
        print(f"Saved {path.relative_to(ROOT)}")
    if run["summary"]["accuracy"]["percent"] < args.min_accuracy:
        raise SystemExit(f"Accuracy is below the required {args.min_accuracy}%.")


if __name__ == "__main__":
    main()
