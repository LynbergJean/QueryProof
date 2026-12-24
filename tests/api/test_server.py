import logging
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from queryproof.api.errors import Conflict, Unauthorized
from queryproof.api.main import create_app
from queryproof.api.security import Tokens, hash_password, password_matches
from queryproof.api.settings import Settings

from conftest import SECRET


@pytest.fixture
def app(offline_settings):
    app = create_app(offline_settings)

    @app.get("/test/conflict")
    async def conflict():
        raise Conflict("Already there.")

    @app.get("/test/crash")
    async def crash():
        raise RuntimeError("private detail")

    @app.get("/test/unwritten")
    async def unwritten():
        raise NotImplementedError

    return app


@pytest.fixture
def client(app):
    return TestClient(app)


def test_health(client):
    response = client.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/nope", 404, "not_found"),
        ("/test/conflict", 409, "conflict"),
        ("/test/crash", 500, "internal_error"),
        ("/test/unwritten", 501, "not_written"),
        ("/auth/me", 401, "unauthorized"),
    ],
)
def test_every_error_has_the_same_shape(client, path, status, code):
    response = client.get(path)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_crashes_are_logged_but_not_shown(client, caplog):
    response = client.get("/test/crash")
    assert "private detail" not in response.text
    assert "private detail" in caplog.text


def test_invalid_input_does_not_repeat_the_password(client):
    response = client.post("/auth/register", json={"email": "a@example.com", "password": "short1"})
    assert response.status_code == 422
    assert "password" in response.text and "short1" not in response.text


def test_requests_are_logged(client, caplog):
    with caplog.at_level(logging.INFO, logger="queryproof"):
        client.get("/health")
    assert "GET /health 200" in caplog.text


def test_short_secrets_are_refused():
    with pytest.raises(SystemExit, match="at least 32"):
        Settings("url", "password", "short")


def test_settings_do_not_print_secrets(offline_settings):
    assert SECRET not in repr(offline_settings)


def test_tokens_name_the_user():
    tokens, user_id = Tokens(SECRET, 30), uuid4()
    assert tokens.read(tokens.create(user_id)) == user_id


@pytest.mark.parametrize(
    "token",
    ["nonsense", Tokens(SECRET, -1).create(uuid4()), Tokens("x" * 40, 30).create(uuid4())],
)
def test_bad_tokens_are_refused(token):
    with pytest.raises(Unauthorized):
        Tokens(SECRET, 30).read(token)


@pytest.mark.anyio
async def test_passwords_are_hashed():
    hashed = await hash_password("correct horse battery")
    assert "correct" not in hashed
    assert await password_matches("correct horse battery", hashed)
    assert not await password_matches("wrong", hashed)
