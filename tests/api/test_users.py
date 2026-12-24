import logging
from uuid import uuid4

import pytest

from conftest import PASSWORD, SECRET
from queryproof.api.errors import BadRequest, Conflict, NotFound, Unauthorized
from queryproof.api.security import Tokens

pytestmark = [pytest.mark.anyio, pytest.mark.app_db]


async def test_repository_creates_and_finds(users):
    created = await users.create("a@example.com", "hash")
    assert (created.email, created.role) == ("a@example.com", "viewer")
    assert await users.find_by_id(created.id) == created
    assert await users.find_by_email("a@example.com") == created


async def test_repository_returns_none_when_missing(users):
    assert await users.find_by_id(uuid4()) is None
    assert await users.find_by_email("nobody@example.com") is None


async def test_repository_refuses_a_second_account(users):
    await users.create("a@example.com", "hash")
    with pytest.raises(Conflict):
        await users.create("a@example.com", "hash")


async def test_repository_treats_input_as_data(users):
    await users.create("a@example.com", "hash")
    assert await users.find_by_email("' or '1'='1") is None


async def test_repository_lists_in_pages(users):
    for name in "abc":
        await users.create(f"{name}@example.com", "hash")
    pages = [await users.find_all(2, 0), await users.find_all(2, 2)]
    assert [len(page) for page in pages] == [2, 1]
    assert {user.email[0] for page in pages for user in page} == set("abc")


async def test_repository_sets_a_role(users):
    user = await users.create("a@example.com", "hash")
    assert (await users.set_role(user.id, "developer")).role == "developer"
    assert await users.set_role(uuid4(), "developer") is None


async def test_repository_deletes(users):
    user = await users.create("a@example.com", "hash")
    assert await users.delete(user.id) is True
    assert await users.delete(user.id) is False


async def test_register_makes_a_viewer_with_a_hashed_password(user_service):
    user = await user_service.register("Ana@Example.com", PASSWORD)
    assert (user.email, user.role) == ("ana@example.com", "viewer")
    assert PASSWORD not in user.password_hash


async def test_log_in_returns_a_token_for_that_user(user_service):
    user = await user_service.register("ana@example.com", PASSWORD)
    token = await user_service.log_in("ANA@example.com", PASSWORD)
    assert Tokens(SECRET, 30).read(token) == user.id


async def test_failed_log_ins_look_the_same_and_are_logged(user_service, caplog):
    await user_service.register("ana@example.com", PASSWORD)
    messages = []
    for email, password in [("ana@example.com", "wrong password"), ("bo@example.com", PASSWORD)]:
        caplog.clear()
        with pytest.raises(Unauthorized) as caught:
            await user_service.log_in(email, password)
        messages.append(str(caught.value))
        assert any(record.levelno == logging.WARNING for record in caplog.records)
        assert password not in caplog.text
    assert messages[0] == messages[1]


async def test_admins_change_roles_but_not_their_own(user_service, users):
    admin = await users.create("admin@example.com", "hash", "admin")
    user = await users.create("a@example.com", "hash")
    assert (await user_service.change_role(admin, user.id, "developer")).role == "developer"
    with pytest.raises(BadRequest):
        await user_service.change_role(admin, admin.id, "viewer")
    with pytest.raises(NotFound):
        await user_service.change_role(admin, uuid4(), "viewer")


async def test_admins_delete_users_but_not_themselves(user_service, users):
    admin = await users.create("admin@example.com", "hash", "admin")
    user = await users.create("a@example.com", "hash")
    await user_service.delete_user(admin, user.id)
    assert await users.find_by_id(user.id) is None
    with pytest.raises(NotFound):
        await user_service.delete_user(admin, user.id)
    with pytest.raises(BadRequest):
        await user_service.delete_user(admin, admin.id)


def test_register_log_in_and_me(client):
    account = {"email": "ana@example.com", "password": PASSWORD}
    created = client.post("/auth/register", json=account)
    assert created.status_code == 201 and "password" not in created.text
    assert client.post("/auth/register", json=account).status_code == 409
    token = client.post("/auth/login", json=account).json()["access_token"]
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json() == created.json()


def test_only_admins_manage_users(client, add_user):
    admin, developer, viewer = add_user("admin"), add_user("developer"), add_user("viewer")
    assert client.get("/users").status_code == 401
    assert client.get("/users", headers=viewer["headers"]).status_code == 403
    assert client.get("/users", headers=developer["headers"]).status_code == 403
    listed = client.get("/users", headers=admin["headers"])
    assert len(listed.json()) == 3 and "password" not in listed.text


def test_admin_changes_and_deletes(client, add_user):
    admin, viewer = add_user("admin"), add_user("viewer")
    path = f"/users/{viewer['id']}"
    changed = client.patch(path, json={"role": "developer"}, headers=admin["headers"])
    assert (changed.status_code, changed.json()["role"]) == (200, "developer")
    assert client.patch(path, json={"role": "king"}, headers=admin["headers"]).status_code == 422
    assert client.delete(path, headers=admin["headers"]).status_code == 204
    assert client.get("/auth/me", headers=viewer["headers"]).status_code == 401
