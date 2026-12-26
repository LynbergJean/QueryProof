import pytest

from queryproof.api.repositories.tables import TableRepository
from queryproof.semantic import Guide

pytestmark = pytest.mark.anyio


@pytest.fixture
def repository():
    return TableRepository(Guide())


async def test_finds_one_table(repository):
    table = await repository.find("airlines")
    assert (table.name, table.rows) == ("airlines", 14)
    assert table.meaning == "One row per airline that operates flights."
    assert [column.name for column in table.columns] == ["carrier_code", "airline_name"]
    assert table.columns[0].type == "VARCHAR2(3)"


async def test_finds_the_joins_of_a_table(repository):
    table = await repository.find("airlines")
    assert "flights.carrier_code = airlines.carrier_code" in table.joins
    assert all("airlines." in join for join in table.joins)


async def test_returns_none_for_an_unknown_table(repository):
    assert await repository.find("passwords") is None


async def test_finds_every_table(repository):
    tables = await repository.find_all()
    assert len(tables) == 21
    assert all(table.meaning and table.rows and table.columns for table in tables)
