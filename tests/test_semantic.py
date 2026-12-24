"""The guide must match the database and be findable."""

import oracledb
import pytest

from queryproof.config import ORACLE_DSN, READER, secret
from queryproof.retrieval import Retriever, words
from queryproof.semantic import SCOPES, Guide, read_schema


@pytest.fixture(scope="module")
def guide():
    return Guide()


@pytest.mark.db
@pytest.mark.parametrize("scope", SCOPES)
def test_guide_matches_database(scope):
    with (
        oracledb.connect(
            user=READER, password=secret("QP_READER_PASSWORD"), dsn=ORACLE_DSN
        ) as connection,
        connection.cursor() as cursor,
    ):
        assert Guide(scope).problems(read_schema(cursor)) == []


def test_guide_reports_a_new_column(guide):
    schema = {
        table: {column: fact["type"] for column, fact in entry["columns"].items()}
        for table, entry in guide.profile.items()
    }
    assert guide.problems(schema) == []
    schema["flights"]["gate"] = "VARCHAR2(4)"
    assert "the guide does not explain flights.gate" in guide.problems(schema)


def test_word_endings_match():
    assert words("cancelled") == words("cancel") == words("cancellation") == words("cancels")


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("Which airline cancelled the most flights?", "cancellations"),
        ("Which airline has the oldest planes?", "planes"),
        ("How long do planes taxi before takeoff at JFK?", "durations"),
        ("Do snowy days have more late arrivals?", "weather"),
        ("Which airline lost the most money?", "profit_and_revenue"),
        ("What did a ticket from Boston to Miami cost?", "ticket_prices"),
    ],
)
def test_finds_the_right_topic(guide, question, topic):
    assert topic in [found.name for found in Retriever(guide).search(question)]


def test_core_scope_leaves_out_the_report_tables():
    core, everything = Guide("core"), Guide("all")
    assert core.tables == ["flights", "airlines", "airports", "aircraft", "airport_weather"]
    assert set(core.tables) < set(everything.tables)
    assert "ticket_fares" not in core.full_text
