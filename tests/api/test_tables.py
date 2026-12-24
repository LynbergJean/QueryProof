import pytest
from fastapi.testclient import TestClient

from conftest import Client
from queryproof.api.errors import NotFound
from queryproof.api.main import create_app
from queryproof.api.repositories.tables import TableRepository
from queryproof.api.services.tables import TableService
from queryproof.semantic import Guide

pytestmark = pytest.mark.anyio


@pytest.fixture
def repository():
    return TableRepository(Guide())


@pytest.fixture
def client(offline_settings) -> TestClient:
    return Client(create_app(offline_settings))


async def test_repository_finds_every_table(repository):
    tables = await repository.find_all()
    assert len(tables) == 21
    assert all(table.meaning and table.rows and table.columns for table in tables)


async def test_repository_finds_one_table(repository):
    table = await repository.find("airlines")
    assert (table.name, table.rows) == ("airlines", 14)
    assert [column.name for column in table.columns] == ["carrier_code", "airline_name"]
    assert table.columns[0].type == "VARCHAR2(3)"
    assert "flights.carrier_code = airlines.carrier_code" in table.joins
    assert all("airlines." in join for join in table.joins)


async def test_repository_returns_none_for_an_unknown_table(repository):
    assert await repository.find("passwords") is None


async def test_service_ignores_capitals(repository):
    assert (await TableService(repository).get_table("AIRLINES")).name == "airlines"


async def test_service_refuses_an_unknown_table(repository):
    with pytest.raises(NotFound, match="passwords"):
        await TableService(repository).get_table("passwords")


def test_get_tables(client):
    response = client.get("/tables")
    assert response.status_code == 200
    airlines = next(table for table in response.json() if table["name"] == "airlines")
    assert (airlines["rows"], airlines["column_count"]) == (14, 2)


def test_get_one_table(client):
    response = client.get("/tables/airlines")
    assert response.status_code == 200
    assert response.json()["columns"][0] == {
        "name": "carrier_code", "type": "VARCHAR2(3)", "empty_percent": 0.0,
    }


def test_get_an_unknown_table(client):
    response = client.get("/tables/passwords")
    assert (response.status_code, response.json()["error"]["code"]) == (404, "not_found")
