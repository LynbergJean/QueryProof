"""The guide must match the database and be findable."""

import oracledb
import pytest

from queryproof.config import ORACLE_DSN, READER, secret
from queryproof.retrieval import Retriever, words
from queryproof.semantic import Guide, read_schema


@pytest.fixture(scope="module")
def guide():
    return Guide()


@pytest.mark.db
def test_guide_matches_database(guide):
    with (
        oracledb.connect(
            user=READER, password=secret("QP_READER_PASSWORD"), dsn=ORACLE_DSN
        ) as connection,
        connection.cursor() as cursor,
    ):
        assert guide.problems(read_schema(cursor)) == []


def test_guide_reports_a_new_column(guide):
    schema = {
        table: {column: fact["type"] for column, fact in entry["columns"].items()}
        for table, entry in guide.profile.items()
    }
    assert guide.problems(schema) == []
    schema["flights"]["gate"] = "VARCHAR2(4)"
    assert "model.yaml does not explain flights.gate" in guide.problems(schema)


def test_word_endings_match():
    assert words("cancelled") == words("cancel") == words("cancellation") == words("cancels")


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("Which airline cancelled the most flights?", "cancellations"),
        ("Which airline has the oldest planes?", "planes"),
        ("How long do planes taxi before takeoff at JFK?", "durations"),
        ("Do snowy days have more late arrivals?", "weather"),
    ],
)
def test_finds_the_right_topic(guide, question, topic):
    assert topic in [found.name for found in Retriever(guide).search(question)]
