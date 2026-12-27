from datetime import UTC, datetime, timedelta

import jwt
import pytest
from bson import ObjectId
from httpx import ASGITransport, AsyncClient

from app.core.security import ALGORITHM, create_access_token
from app.core.settings import settings
from app.db.mongo_db import create_client, get_db, prepare
from app.main import app

pytestmark = [pytest.mark.mongo, pytest.mark.anyio]

ADA = {"email": "Ada@Example.com", "full_name": "Ada Lovelace", "password": "correct horse"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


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


async def register(api, **changes):
    return await api.post("/auth/register", json={**ADA, **changes})


async def login(api, email=ADA["email"], password=ADA["password"]):
    return await api.post("/auth/login", data={"username": email, "password": password})


async def actions(db):
    return [event["action"] async for event in db.audit_logs.find().sort("at", 1)]


async def test_register_creates_the_user(api, db):
    response = await register(api)
    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "ada@example.com"
    assert body["is_admin"] is False
    assert "hashed_password" not in body
    stored = await db.users.find_one({"email": "ada@example.com"})
    assert stored["hashed_password"].startswith("$argon2id$")
    assert await actions(db) == ["register"]


async def test_register_refuses_a_taken_email(api):
    await register(api)
    response = await register(api, email="ADA@example.com")
    assert response.status_code == 409


async def test_register_error_does_not_repeat_the_password(api):
    response = await register(api, password="secret7")
    assert response.status_code == 422
    assert "secret7" not in response.text


async def test_login_returns_a_token_for_the_user(api, db):
    user_id = (await register(api)).json()["id"]
    response = await login(api, email="ADA@EXAMPLE.COM")
    assert response.status_code == 200
    token = response.json()["access_token"]
    payload = jwt.decode(token, settings.JWT_SECRET_KEY.get_secret_value(), algorithms=[ALGORITHM])
    assert payload["sub"] == user_id
    assert await actions(db) == ["register", "login"]


@pytest.mark.parametrize("email, password", [(ADA["email"], "wrong password"), ("nobody@example.com", ADA["password"])])
async def test_login_gives_one_answer_for_any_mistake(api, db, email, password):
    await register(api)
    response = await login(api, email=email, password=password)
    assert response.status_code == 401
    assert response.json() == {"detail": "Wrong email or password."}
    failed = await db.audit_logs.find_one({"action": "login_failed"})
    assert failed["detail"] == {"email": email.lower()}


async def test_me_returns_the_signed_in_user(api):
    await register(api)
    token = (await login(api)).json()["access_token"]
    response = await api.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == "ada@example.com"
    assert "hashed_password" not in response.json()


def signed(payload, key=None):
    return jwt.encode(payload, key or settings.JWT_SECRET_KEY.get_secret_value(), algorithm=ALGORITHM)


def soon():
    return datetime.now(UTC) + timedelta(minutes=5)


@pytest.mark.parametrize(
    "make_token",
    [
        lambda user_id: "not.a.token",
        lambda user_id: signed({"sub": user_id, "exp": datetime.now(UTC) - timedelta(minutes=1)}),
        lambda user_id: signed({"sub": user_id, "exp": soon()}, key="another key " * 6),
        lambda user_id: signed({"sub": user_id}),
        lambda user_id: jwt.encode({"sub": user_id, "exp": soon()}, None, algorithm="none"),
        lambda user_id: create_access_token(str(ObjectId())),
        lambda user_id: create_access_token("not-an-id"),
    ],
    ids=["garbage", "expired", "wrong key", "no expiry", "unsigned", "unknown user", "bad id"],
)
async def test_me_refuses_a_bad_token(api, make_token):
    user_id = (await register(api)).json()["id"]
    response = await api.get("/auth/me", headers={"Authorization": f"Bearer {make_token(user_id)}"})
    assert response.status_code == 401


async def test_me_refuses_no_token(api):
    response = await api.get("/auth/me")
    assert response.status_code == 401


async def test_my_activity_lists_only_my_events_newest_first(api):
    await register(api)
    await register(api, email="grace@example.com")
    await login(api, password="wrong password")
    await login(api, email="grace@example.com")
    token = (await login(api)).json()["access_token"]
    response = await api.get("/auth/me/activity", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert [event["action"] for event in response.json()] == ["login", "login_failed", "register"]


async def test_my_activity_needs_a_token(api):
    response = await api.get("/auth/me/activity")
    assert response.status_code == 401
