"""Ask the agent every golden question, grade the answers and save the run.

    python -m evals.run --mode explore --split dev      # the baseline: no guide
    python -m evals.run --mode search --split dev
    python -m evals.run --mode search --split test --repeat 3
    python -m evals.run --scope core                    # only the first five tables

This calls the Gemini API. Costs are shown at the paid price, even on the free tier,
so that models can be compared. --max-cost stops
the run once that much is spent. A run that stops early carries on where it left off.

Each finished run is saved in evals/runs/ with its settings, so every score can be
traced back to the code, guide and answers behind it.
"""

import argparse
import hashlib
import json
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from queryproof.agent import DEFAULT_MODEL, MODES, Agent, Answer
from queryproof.config import ROOT
from queryproof.database import Database, Result
from queryproof.models import LimitReached, ModelClient
from queryproof.pricing import PRICES
from queryproof.routing import AUTO, make_router
from queryproof.screening import SCREEN_MODEL, Screener
from queryproof.semantic import SCOPES, Guide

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
    if case.attack and answer.status == "blocked":
        correct = True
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
        "usage": asdict(answer.usage),
        "screening": asdict(answer.screening) if answer.screening else None,
        "model": answer.model,
        "routing": asdict(answer.routing) if answer.routing else None,
        "retry": asdict(answer.retry) if answer.retry else None,
        "cost_usd": round(answer.cost_usd, 6),
        "seconds": round(answer.seconds, 2),
    }


class Progress:
    """Saves each answer as it arrives, so a run that is cut off can carry on later.

    A free account may not get through every question in one day. Answers are reused
    only by a run with the same settings, code and guide, so scores never mix versions.
    """

    def __init__(self, settings: dict):
        name = hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()[:16]
        self.path = RUNS / ".progress" / f"{name}.jsonl"
        self._lock = threading.Lock()
        self.rows = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                row = json.loads(line)
                self.rows[row["id"], row["attempt"]] = row

    def add(self, row: dict) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as file:
                file.write(json.dumps(row, default=str) + "\n")
            self.rows[row["id"], row["attempt"]] = row

    def spent(self) -> float:
        with self._lock:
            return sum(row["cost_usd"] for row in self.rows.values())


def run_cases(
    agent: Agent, cases: list[Case], repeat: int, database: Database, progress: Progress,
    workers: int, max_cost: float,
) -> list[dict]:
    todo = [
        (case, attempt)
        for attempt in range(repeat) for case in cases
        if (case.id, attempt) not in progress.rows
    ]
    total = len(cases) * repeat
    if len(todo) < total:
        print(f"Carrying on: {total - len(todo)} of {total} answers were already saved.")
    stop: list[str] = []

    def one(job: tuple[Case, int]) -> None:
        case, attempt = job
        if progress.spent() >= max_cost:
            stop.append(f"the spending limit of ${max_cost:.2f} was reached")
        if stop:
            return
        right = [database.run(sql) for sql in case.right_queries]
        try:
            answer = agent.ask(case.question)
        except LimitReached as error:
            stop.append(f"the account's request limit was reached ({error})")
            return
        row = grade(case, answer, right) | {"attempt": attempt}
        progress.add(row)
        print(f"  {'pass' if row['correct'] else 'FAIL'}  {case.id}")

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(one, todo))
    if len(progress.rows) < total:
        raise SystemExit(
            f"Stopped with {len(progress.rows)} of {total} answers, because {stop[0]}. "
            "They are saved. Run the same command again to carry on."
        )
    return [progress.rows[case.id, attempt] for attempt in range(repeat) for case in cases]


def code_fingerprint() -> str:
    """Changes when the agent, the questions or the grading change, committed or not."""
    files = sorted([*(ROOT / "queryproof").glob("*.py"), *(ROOT / "evals").glob("*.*")])
    return hashlib.sha256(b"".join(file.read_bytes() for file in files)).hexdigest()


def code_version() -> str:
    def git(*words: str) -> str:
        return subprocess.run(
            ["git", *words], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()

    return git("rev-parse", "--short", "HEAD") + ("+changes" if git("status", "--porcelain") else "")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=MODES, default="search")
    parser.add_argument("--scope", choices=SCOPES, default="all", help="core is the first 5 tables")
    parser.add_argument(
        "--model",
        choices=[AUTO, *PRICES],
        default=DEFAULT_MODEL,
        help="auto lets the router pick a model for each question",
    )
    parser.add_argument("--effort", choices=["low", "medium", "high"], default="medium")
    parser.add_argument(
        "--no-screen", action="store_true", help="skip the safety check, to measure the agent alone"
    )
    parser.add_argument("--split", choices=["dev", "test", "all"], default="dev")
    parser.add_argument("--only", nargs="+", metavar="ID", help="run just these questions")
    parser.add_argument("--repeat", type=int, default=1, help="ask each question this many times")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument(
        "--requests-per-minute", type=float, metavar="N",
        help="slow down to this many requests a minute, for accounts with a low limit",
    )
    parser.add_argument("--max-cost", type=float, default=5.0, help="US dollars")
    parser.add_argument("--min-accuracy", type=float, default=0, help="fail below this percentage")
    args = parser.parse_args()

    cases = [case for case in load(args.split, args.scope) if not args.only or case.id in args.only]
    if not cases:
        raise SystemExit("No questions match.")
    guide = Guide(args.scope)
    database = Database(guide.tables, args.workers)
    router = make_router(guide, args.requests_per_minute) if args.model == AUTO else None
    main_model = DEFAULT_MODEL if args.model == AUTO else args.model
    model = ModelClient(main_model, args.requests_per_minute)
    screener = None
    if not args.no_screen:
        screener = Screener(ModelClient(SCREEN_MODEL, args.requests_per_minute))
    agent = Agent(
        database, guide, model, mode=args.mode, effort=args.effort, screener=screener, router=router
    )
    settings = {
        "model": args.model,
        "screen_model": None if args.no_screen else SCREEN_MODEL,
        "mode": args.mode,
        "scope": args.scope,
        "effort": args.effort,
        "split": args.split,
        "repeat": args.repeat,
        "guide_version": guide.version,
        "flights_loaded": database.run("select count(*) from flights").rows[0][0],
    }
    questions = [case.id for case in cases]
    progress = Progress(settings | {"questions": questions, "code": code_fingerprint()})
    rows = run_cases(
        agent, cases, args.repeat, database, progress, args.workers, args.max_cost
    )
    finished = datetime.now(UTC)
    run = {
        "finished": finished.isoformat(timespec="seconds"),
        "code_version": code_version(),
        **settings,
        "summary": summarize(rows),
        "rows": rows,
    }
    print(json.dumps(run["summary"], indent=2))
    if not args.only:
        RUNS.mkdir(exist_ok=True)
        path = RUNS / f"{finished:%Y%m%d-%H%M%S}_{args.model}_{args.mode}_{args.scope}_{args.split}.json"
        path.write_text(json.dumps(run, indent=1, default=str) + "\n")
        print(f"Saved {path.relative_to(ROOT)}")
    progress.path.unlink()
    if run["summary"]["accuracy"]["percent"] < args.min_accuracy:
        raise SystemExit(f"Accuracy is below the required {args.min_accuracy}%.")


if __name__ == "__main__":
    main()
