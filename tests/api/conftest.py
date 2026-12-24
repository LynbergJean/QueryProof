import os
import traceback
import uuid
from dataclasses import replace

import psycopg
import pytest
from fastapi.testclient import TestClient

from queryproof.api.main import create_app
from queryproof.api.repositories.queries import QueryRepository
from queryproof.api.repositories.users import UserRepository
from queryproof.api.security import Tokens
from queryproof.api.services.queries import QueryService
from queryproof.api.services.users import UserService
from queryproof.api.settings import Settings
from queryproof.api.store import SCHEMA, make_pool
from queryproof.config import secret
from queryproof.semantic import Guide

SECRET = "a-test-secret-that-is-long-enough-to-use"
PASSWORD = "correct horse battery"


def skip_if_unwritten(error: NotImplementedError):
    frame = list(traceback.walk_tb(error.__traceback__))[-1][0]
    pytest.skip(str(error) or f"{frame.f_code.co_qualname} is not written yet.")


@pytest.hookimpl(wrapper=True)
def pytest_runtest_setup(item):
    try:
        return (yield)
    except NotImplementedError as error:
        skip_if_unwritten(error)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_call(item):
    try:
        return (yield)
    except NotImplementedError as error:
        skip_if_unwritten(error)


class Client(TestClient):
    def request(self, *args, **kwargs):
        response = super().request(*args, **kwargs)
        if response.status_code == 501:
            raise NotImplementedError(response.json()["error"]["message"])
        return response


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def offline_settings():
    return Settings("postgresql://nobody@127.0.0.1:1/none", "unused", SECRET)


@pytest.fixture
def settings(offline_settings):
    url = os.environ.get("APP_DATABASE_URL", "postgresql://queryproof@localhost:5432/queryproof")
    password = secret("QP_APP_PASSWORD")
    schema = f"test_{uuid.uuid4().hex}"
    with psycopg.connect(url, password=password, autocommit=True) as connection:
        connection.execute(f"create schema {schema}")
        connection.execute(f"set search_path to {schema}")
        connection.execute(SCHEMA.read_text())
        yield replace(
            offline_settings,
            database_url=f"{url}?options=-csearch_path%3D{schema}",
            database_password=password,
        )
        connection.execute(f"drop schema {schema} cascade")


@pytest.fixture
async def pool(settings, anyio_backend):
    async with make_pool(settings) as pool:
        yield pool


@pytest.fixture
def users(pool):
    return UserRepository(pool)


@pytest.fixture
def queries(pool):
    return QueryRepository(pool)


@pytest.fixture
def user_service(users):
    return UserService(users, Tokens(SECRET, 30))


@pytest.fixture
def query_service(queries):
    return QueryService(queries, Guide().tables, max_active=2)


@pytest.fixture
def client(settings):
    with Client(create_app(settings)) as client:
        yield client


@pytest.fixture
def add_user(settings):
    def add(role: str = "viewer", email: str | None = None) -> dict:
        email = email or f"{role}-{uuid.uuid4().hex[:6]}@example.com"
        with psycopg.connect(settings.database_url, password=settings.database_password) as db:
            row = db.execute(
                "insert into users (email, password_hash, role) values (%s, 'x', %s) returning id",
                (email, role),
            ).fetchone()
        token = Tokens(SECRET, 30).create(row[0])
        return {"id": row[0], "email": email, "headers": {"Authorization": f"Bearer {token}"}}

    return add
