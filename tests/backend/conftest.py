import pytest
from httpx import ASGITransport, AsyncClient

from app.core.settings import settings
from app.db.mongo_db import create_client, get_db, prepare
from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(autouse=True)
def no_gap_between_questions(monkeypatch):
    monkeypatch.setattr(settings, "QUERY_MIN_GAP_SECONDS", 0)


@pytest.fixture
async def db():
    assert settings.MONGO_TEST_DB_NAME != settings.MONGO_MAIN_DB_NAME
    client = create_client()
    await client.drop_database(settings.MONGO_TEST_DB_NAME)
    database = client[settings.MONGO_TEST_DB_NAME]
    await prepare(database)
    yield database
    await client.drop_database(settings.MONGO_TEST_DB_NAME)
    await client.close()


@pytest.fixture
async def api(db):
    app.dependency_overrides[get_db] = lambda: db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def make_user(api, db):
    async def make(email: str, is_admin: bool = False) -> tuple[str, dict[str, str]]:
        password = "a long password"
        user_id = (
            await api.post(
                "/auth/register", json={"email": email, "full_name": "Test", "password": password}
            )
        ).json()["id"]
        if is_admin:
            await db.users.update_one({"email": email}, {"$set": {"is_admin": True}})
        token = (
            await api.post("/auth/login", data={"username": email, "password": password})
        ).json()["access_token"]
        return user_id, {"Authorization": f"Bearer {token}"}

    return make
