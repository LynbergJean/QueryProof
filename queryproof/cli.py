"""Ask a question from the terminal.

    queryproof "Which airline cancelled the most flights?"
    queryproof --show-steps "Which airport has the longest taxi time?"
"""

import argparse

from .agent import DEFAULT_MODEL, MODES, Agent, show
from .database import Database
from .models import ModelClient
from .pricing import PRICES
from .semantic import SCOPES, Guide


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("question")
    parser.add_argument("--model", choices=PRICES, default=DEFAULT_MODEL)
    parser.add_argument("--mode", choices=MODES, default="search")
    parser.add_argument("--scope", choices=SCOPES, default="all", help="core is the first 5 tables")
    parser.add_argument("--show-steps", action="store_true", help="print every tool call")
    args = parser.parse_args()

    guide = Guide(args.scope)
    agent = Agent(Database(guide.tables), guide, ModelClient(args.model), mode=args.mode)
    answer = agent.ask(args.question)
    if args.show_steps:
        for step in answer.steps:
            print(f"[{step.tool}] {next(iter(step.input.values()), '')}\n{step.output}\n")
    print(answer.text)
    if answer.sql:
        print(f"\nSQL:\n{answer.sql}")
    if answer.result:
        print(f"\n{show(answer.result)}")
    print(f"\n{answer.status} in {answer.seconds:.1f} seconds, ${answer.cost_usd:.4f}")


if __name__ == "__main__":
    main()
