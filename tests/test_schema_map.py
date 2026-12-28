"""The map must match the database exactly, and a user must see only their own tables."""

import oracledb
import pytest

from queryproof.config import ORACLE_DSN, READER, secret
from queryproof.schema_map import for_tables, load, read_map
from queryproof.semantic import Guide


@pytest.fixture(scope="module")
def saved():
    return load()


@pytest.mark.db
def test_the_saved_map_matches_oracle(saved):
    with (
        oracledb.connect(
            user=READER, password=secret("QP_READER_PASSWORD"), dsn=ORACLE_DSN
        ) as connection,
        connection.cursor() as cursor,
    ):
        assert read_map(cursor, Guide("all")) == saved


def test_the_map_has_every_table_in_the_guide(saved):
    assert sorted(table["name"] for table in saved["tables"]) == sorted(Guide("all").tables)


def test_every_link_joins_columns_that_exist(saved):
    columns = {t["name"]: {c["name"] for c in t["columns"]} for t in saved["tables"]}
    assert saved["links"]
    for link in saved["links"]:
        assert set(link["columns"]) <= columns[link["from"]]
        assert set(link["to_columns"]) <= columns[link["to"]]
        assert len(link["columns"]) == len(link["to_columns"])


def test_every_primary_key_is_a_real_column(saved):
    for table in saved["tables"]:
        assert set(table["primary_key"]) <= {column["name"] for column in table["columns"]}


def test_a_user_sees_only_their_tables_and_links_between_them(saved):
    part = for_tables(saved, ["FLIGHTS", "AIRPORTS"])
    assert [table["name"] for table in part["tables"]] == ["airports", "flights"]
    assert {(link["from"], tuple(link["columns"]), link["to"]) for link in part["links"]} == {
        ("flights", ("dest",), "airports"),
        ("flights", ("origin",), "airports"),
    }


def test_a_user_with_no_tables_sees_nothing(saved):
    assert for_tables(saved, []) == {"tables": [], "links": []}
