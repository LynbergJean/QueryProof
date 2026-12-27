import pytest
from bson import ObjectId

pytestmark = [pytest.mark.mongo, pytest.mark.anyio]


@pytest.fixture
async def admin(make_user):
    return await make_user("admin@example.com", is_admin=True)


@pytest.fixture
async def user(make_user):
    return await make_user("user@example.com")


def tables_url(user_id):
    return f"/admin/users/{user_id}/tables"


async def test_a_new_user_has_no_tables(api, admin, user):
    _, admin_headers = admin
    user_id, _ = user
    response = await api.get(tables_url(user_id), headers=admin_headers)
    assert response.status_code == 200
    assert response.json() == {"tables": [], "user_id": user_id}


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
    assert await db.permissions.count_documents({}) == 1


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
