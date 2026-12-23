"""Decide whether an answer is right, by comparing data and not wording.

Two correct queries can look nothing alike, so the SQL itself is never compared.
Both are run, and the rows they return are matched. No AI model does the grading:
the same answer always gets the same grade, and grading costs nothing.
"""

import re
from collections.abc import Sequence
from datetime import datetime
from decimal import Decimal
from itertools import product

from queryproof.database import Result

WEEKDAYS = {"MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"}
MONTH_FORMATS = ("%Y-%m", "%m", "%b", "%B", "%b %Y", "%B %Y", "%Y-%m-%d", "%b-%Y", "%m/%Y", "%Y%m")


def is_number(value) -> bool:
    return isinstance(value, (int, float, Decimal)) and not isinstance(value, bool)


def same_number(right, given) -> bool:
    if float(right).is_integer():
        return float(given) == float(right)
    # The agent may round, so accept a value that is right to the number of
    # decimal places it chose. It must keep at least one.
    text = f"{given:f}" if isinstance(given, Decimal) else repr(given)
    places = len(text.partition(".")[2]) if "e" not in text else 6
    return places >= 1 and abs(float(given) - float(right)) <= 0.5 * 10**-places + 1e-9


def same_month(right: datetime, given) -> bool:
    if is_number(given):
        return given == right.month
    for form in MONTH_FORMATS:
        try:
            parsed = datetime.strptime(str(given).strip().title(), form)
        except ValueError:
            continue
        year_matches = "%Y" not in form or parsed.year == right.year
        day_matches = "%d" not in form or parsed.day == 1
        return parsed.month == right.month and year_matches and day_matches
    return False


def same(right, given, month: bool) -> bool:
    """Compare one value from the golden answer with one from the agent's."""
    if right is None or given is None:
        return right is given
    if isinstance(right, datetime):
        if isinstance(given, datetime):
            return right == given
        return same_month(right, given) if month else str(given)[:10] == right.date().isoformat()
    if is_number(right):
        return is_number(given) and same_number(right, given)
    right, given = str(right).strip().upper(), str(given).strip().upper()
    if right in WEEKDAYS:
        return given[:3] == right
    if "_" in right:
        given = given.replace(" ", "_")
    return right == given


def rows_match(right: list[tuple], given: list[tuple], months: Sequence[bool], ordered: bool) -> bool:
    def row_matches(a: tuple, b: tuple) -> bool:
        return all(same(x, y, m) for x, y, m in zip(a, b, months, strict=True))

    if len(right) != len(given):
        return False
    if ordered:
        return all(map(row_matches, right, given))
    unused = list(given)
    for row in right:
        found = next((i for i, other in enumerate(unused) if row_matches(row, other)), None)
        if found is None:
            return False
        del unused[found]
    return True


def result_matches(
    right: Result, given: Result, either: Sequence[str] = (), ordered: bool = False, best: bool = False
) -> bool:
    """True if the agent's rows contain the golden answer. Extra columns are fine."""
    given_rows = given.rows[: len(right.rows)] if best else given.rows
    if not right.rows or len(given_rows) != len(right.rows):
        return False
    choices = {name.upper() for name in either}
    required = [i for i, name in enumerate(right.columns) if name not in choices]
    optional = [i for i, name in enumerate(right.columns) if name in choices]
    for extra in [[i] for i in optional] or [[]]:
        columns = sorted(required + extra)
        months = [right.columns[i] == "MONTH" for i in columns]
        # Pair each golden column with every agent column holding the same values,
        # then check that some pairing also lines the rows up correctly.
        pairs = [
            [
                j for j in range(len(given.columns))
                if rows_match([(r[i],) for r in right.rows], [(g[j],) for g in given_rows], [m], False)
            ]
            for i, m in zip(columns, months, strict=True)
        ]
        for chosen in product(*pairs):
            if len(set(chosen)) == len(chosen) and rows_match(
                [tuple(r[i] for i in columns) for r in right.rows],
                [tuple(g[j] for j in chosen) for g in given_rows],
                months, ordered,
            ):
                return True
    return False


def unsupported_numbers(text: str, question: str, result: Result) -> list[str]:
    """List numbers in the written answer that are in neither the result nor the question.

    This catches a common failure: the query is right, but the sentence misquotes it.
    """
    known = {float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*\.?\d*", question)}
    for row in result.rows:
        for value in row:
            if is_number(value):
                known.add(abs(float(value)))
            elif isinstance(value, datetime):
                known |= {float(value.year), float(value.month), float(value.day)}
            elif value is not None:
                known |= {float(n) for n in re.findall(r"\d+\.?\d*", str(value))}
    # The year of the data, the 15-minute rule and the row count are always fair to mention.
    known |= {2025.0, 15.0, float(len(result.rows))}
    missing = []
    # Digits inside a word, such as N495HA or 737-8, are names and not amounts.
    for match in re.finditer(r"(?<![\w.-])\d[\d,]*(?:\.\d+)?(?![\w-])", text):
        number = match.group().rstrip(",")
        places = len(number.partition(".")[2])
        value = float(number.replace(",", ""))
        if not any(abs(value - k) <= 0.5 * 10**-places + 1e-9 for k in known):
            missing.append(number)
    return missing
