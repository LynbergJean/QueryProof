import pytest
from bson import ObjectId

from app.core.tables import KNOWN_TABLES

pytestmark = [pytest.mark.mongo, pytest.mark.anyio]


@pytest.fixture
async def admin(make_user):
    return await make_user("admin@example.com", is_admin=True)


@pytest.fixture
async def user(make_user):
    return await make_user("user@example.com")


def tables_url(user_id):
    return f"/admin/users/{user_id}/tables"


async def test_a_new_user_has_every_table_and_is_not_an_admin(api, admin, user):
    _, admin_headers = admin
    user_id, headers = user
    response = await api.get(tables_url(user_id), headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == {"tables": sorted(KNOWN_TABLES), "user_id": user_id}
    assert (await api.get("/auth/me", headers=headers)).json()["is_admin"] is False
    assert (await api.get(tables_url(user_id), headers=headers)).status_code == 403


async def test_admin_sets_tables_cleaned_and_logged(api, db, admin, user):
    admin_id, admin_headers = admin
    user_id, _ = user
    response = await api.put(
        tables_url(user_id),
        json={"tables": [" flights", "AIRPORTS", "flights"]},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json() == {"tables": ["AIRPORTS", "FLIGHTS"], "user_id": user_id}
    assert (await api.get(tables_url(user_id), headers=admin_headers)).json()["tables"] == [
        "AIRPORTS",
        "FLIGHTS",
    ]
    event = await db.audit_logs.find_one({"action": "tables_changed"})
    assert str(event["user_id"]) == admin_id
    assert event["detail"] == {"for_user_id": user_id, "tables": "AIRPORTS,FLIGHTS"}


async def test_setting_tables_again_replaces_them(api, db, admin, user):
    _, admin_headers = admin
    user_id, _ = user
    await api.put(
        tables_url(user_id), json={"tables": ["flights", "airports"]}, headers=admin_headers
    )
    await api.put(tables_url(user_id), json={"tables": ["airlines"]}, headers=admin_headers)
    assert (await api.get(tables_url(user_id), headers=admin_headers)).json()["tables"] == [
        "AIRLINES"
    ]
    assert await db.permissions.count_documents({"user_id": ObjectId(user_id)}) == 1


async def test_unknown_tables_are_refused(api, admin, user):
    _, admin_headers = admin
    user_id, _ = user
    response = await api.put(
        tables_url(user_id), json={"tables": ["flights", "salaries"]}, headers=admin_headers
    )
    assert response.status_code == 422
    assert response.json() == {"detail": "These tables don't exist: SALARIES."}


async def test_a_blank_table_name_is_refused(api, admin, user):
    _, admin_headers = admin
    user_id, _ = user
    response = await api.put(tables_url(user_id), json={"tables": ["  "]}, headers=admin_headers)
    assert response.status_code == 422


@pytest.mark.parametrize("user_id", [str(ObjectId()), "not-an-id"])
async def test_an_unknown_user_is_404(api, admin, user_id):
    _, admin_headers = admin
    assert (await api.get(tables_url(user_id), headers=admin_headers)).status_code == 404
    assert (
        await api.put(tables_url(user_id), json={"tables": []}, headers=admin_headers)
    ).status_code == 404


async def test_a_regular_user_cannot_use_admin_routes(api, user):
    user_id, user_headers = user
    assert (await api.get(tables_url(user_id), headers=user_headers)).status_code == 403
    response = await api.put(
        tables_url(user_id), json={"tables": ["flights"]}, headers=user_headers
    )
    assert response.status_code == 403


async def test_admin_routes_need_a_token(api, user):
    user_id, _ = user
    assert (await api.get(tables_url(user_id))).status_code == 401


async def test_an_admin_can_ban_and_lift_it(api, db, make_user):
    _, admin = await make_user("admin@example.com", is_admin=True)
    user_id, headers = await make_user("user@example.com")
    url = f"/admin/users/{user_id}/ban"
    response = await api.post(url, json={"reason": "Spam."}, headers=admin)
    assert response.status_code == 201
    assert response.json()["kind"] == "ban" and response.json()["reason"] == "Spam."
    refused = await api.post("/queries", json={"question": "How many flights?"}, headers=headers)
    assert refused.status_code == 403
    assert refused.json()["detail"] == "This account is banned. Spam. Contact an admin."
    assert (await api.get("/auth/me", headers=headers)).status_code == 200
    assert (await api.delete(url, headers=admin)).status_code == 204
    assert (await api.delete(url, headers=admin)).status_code == 404
    history = (await api.get(f"/admin/users/{user_id}/restrictions", headers=admin)).json()
    assert len(history) == 1 and history[0]["lifted_at"] is not None
    actions = [e["action"] async for e in db.audit_logs.find({"action": {"$regex": "ban"}})]
    assert actions == ["user_banned", "user_unbanned"]


async def test_only_admins_can_ban(api, make_user):
    user_id, _ = await make_user("user@example.com")
    _, other = await make_user("other@example.com")
    response = await api.post(f"/admin/users/{user_id}/ban", json={"reason": "x"}, headers=other)
    assert response.status_code == 403


async def test_an_admin_cant_ban_themselves(api, make_user):
    admin_id, admin = await make_user("admin@example.com", is_admin=True)
    response = await api.post(f"/admin/users/{admin_id}/ban", json={"reason": "x"}, headers=admin)
    assert response.status_code == 422
