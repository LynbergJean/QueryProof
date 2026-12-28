"""The grader must accept right answers in any form and reject near misses."""

from datetime import datetime
from decimal import Decimal

import pytest

from evals.golden import load
from evals.grade import result_matches, unsupported_numbers
from queryproof.database import Database, Result
from queryproof.guard import check
from queryproof.semantic import SCOPES, Guide

EVERY_CASE = {case.id: case for scope in SCOPES for case in load(scope=scope)}.values()


def table(columns, *rows):
    return Result(columns.split(), list(rows), False, 0.0)


AIRLINE = table("CARRIER_CODE AIRLINE_NAME PCT", ("HA", "Hawaiian Airlines Inc.", 81.9452))
EITHER = ("carrier_code", "airline_name")


@pytest.mark.parametrize(
    ("right", "given", "options"),
    [
        (table("N", (5,)), table("TOTAL", (5,)), {}),
        (table("PCT", (21.16,)), table("P", (21.2,)), {}),
        (table("PCT", (21.16,)), table("P", (Decimal("21.16"),)), {}),
        (table("PCT", (34.974,)), table("P", (35,)), {}),
        (table("M", (10.9514,)), table("M", (Decimal("11"),)), {}),
        (AIRLINE, table("CODE RATE", ("HA", 81.9)), {"either": EITHER}),
        (AIRLINE, table("RATE NAME", (81.95, "hawaiian airlines inc.")), {"either": EITHER}),
        (table("N", (5,)), table("NAME N", ("x", 5)), {}),
        (table("A N", ("x", 1), ("y", 2)), table("N A", (2, "y"), (1, "x")), {}),
        (table("A", ("x",)), table("A", ("x",), ("y",)), {"best": True}),
        (table("DAY", ("MON",)), table("D", ("Monday   ",)), {}),
        (table("MONTH", (datetime(2025, 7, 1),)), table("M", ("2025-07",)), {}),
        (table("MONTH", (datetime(2025, 7, 1),)), table("M", ("July     ",)), {}),
        (table("MONTH", (datetime(2025, 7, 1),)), table("M", (7,)), {}),
        (table("CAUSE", ("late_aircraft_delay",)), table("C", ("Late aircraft delay",)), {}),
    ],
)
def test_accepts(right, given, options):
    assert result_matches(right, given, **options)


@pytest.mark.parametrize(
    ("right", "given", "options"),
    [
        (table("N", (7001619,)), table("N", (7001620,)), {}),
        (table("PCT", (21.16,)), table("P", (21.3,)), {}),
        (table("PCT", (21.16,)), table("P", (21,)), {}),
        (table("PCT", (34.9,)), table("P", (35,)), {}),
        (table("RATE", (0.42,)), table("R", (0,)), {}),
        (table("PCT", (21.16,)), table("P", (0.2116,)), {}),
        (AIRLINE, table("CODE RATE", ("DL", 81.9)), {"either": EITHER}),
        (table("A N", ("x", 1), ("y", 2)), table("A N", ("x", 2), ("y", 1)), {}),
        (table("A", ("x",), ("y",)), table("A", ("y",), ("x",)), {"ordered": True}),
        (table("A", ("x",)), table("A", ("y",), ("x",)), {"best": True}),
        (table("A", ("x",)), table("A", ("x",), ("y",)), {}),
        (table("MONTH", (datetime(2025, 7, 1),)), table("M", ("2025-08",)), {}),
        (table("N", (5,)), table("N"), {}),
    ],
)
def test_rejects(right, given, options):
    assert not result_matches(right, given, **options)


def test_finds_numbers_the_data_does_not_support():
    result = table("ORIGIN DEST DISTANCE", ("BOS", "HNL", 5095))
    text = "The longest route is 5,095 miles, flown by N495HA in about 11.5 hours."
    assert unsupported_numbers(text, "What is the longest route?", result) == ["11.5"]


@pytest.mark.parametrize("scope", SCOPES)
def test_golden_dataset_is_well_formed(scope):
    cases, guide = load(scope=scope), Guide(scope)
    topics = {topic.name for topic in guide.topics}
    assert len({case.id for case in cases}) == len(cases)
    for case in cases:
        for sql in case.right_queries:
            check(sql, guide.tables)
        assert case.split in ("dev", "test"), case.id
        assert (case.expect == "answered") == bool(case.sql and case.topics), case.id
        assert set(case.topics) <= topics, case.id


@pytest.mark.db
@pytest.mark.parametrize("case", [c for c in EVERY_CASE if c.sql], ids=lambda case: case.id)
def test_golden_queries_run_and_match_themselves(case, database):
    for sql in case.right_queries:
        result = database.run(sql)
        assert result_matches(result, result, case.either, case.ordered, case.best)


@pytest.fixture(scope="module")
def database():
    database = Database(Guide().tables)
    yield database
    database.close()
