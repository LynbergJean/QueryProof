"""A paused or banned user can appeal once, and an admin accepts or rejects it."""

import pytest

pytestmark = [pytest.mark.mongo, pytest.mark.anyio]


@pytest.fixture
async def banned(api, make_user):
    user_id, headers = await make_user("user@example.com")
    _, admin = await make_user("admin@example.com", is_admin=True)
    response = await api.post(
        f"/admin/users/{user_id}/ban", json={"reason": "Tried to break the AI."}, headers=admin
    )
    assert response.status_code == 201
    return user_id, headers, admin


async def appeal(api, headers, message="It was a real question about delays."):
    return await api.post("/appeals", json={"message": message}, headers=headers)


async def test_a_banned_user_sees_why_and_can_appeal(api, db, banned):
    user_id, headers, _ = banned
    status = (await api.get("/appeals/mine", headers=headers)).json()
    assert status["restriction"] == {
        "kind": "ban", "reason": "Tried to break the AI.", "until": None
    }
    response = await appeal(api, headers)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "open" and body["kind"] == "ban" and body["user_id"] == user_id
    assert (await db.audit_logs.find_one({"action": "appeal_sent"}))["detail"]["kind"] == "ban"


async def test_only_one_appeal_for_each_restriction(api, banned):
    _, headers, _ = banned
    await appeal(api, headers)
    again = await appeal(api, headers)
    assert again.status_code == 409 and "already appealed" in again.json()["detail"]


async def test_someone_who_isnt_restricted_cannot_appeal(api, make_user):
    _, headers = await make_user("fine@example.com")
    assert (await appeal(api, headers)).status_code == 409


async def test_an_appeal_with_hidden_characters_is_refused(api, db, banned):
    _, headers, _ = banned
    response = await appeal(api, headers, "It was\u200b fine")
    assert response.status_code == 422 and "appeal" in response.json()["detail"]
    assert await db.appeals.count_documents({}) == 0


async def test_accepting_an_appeal_lifts_the_ban(api, db, banned):
    user_id, headers, admin = banned
    appeal_id = (await appeal(api, headers)).json()["id"]
    waiting = (await api.get("/admin/appeals", headers=admin)).json()
    assert [item["id"] for item in waiting] == [appeal_id]
    response = await api.post(
        f"/admin/appeals/{appeal_id}/decision",
        json={"accept": True, "reply": "Sorry, the check was wrong."},
        headers=admin,
    )
    assert response.status_code == 200 and response.json()["status"] == "accepted"
    status = (await api.get("/appeals/mine", headers=headers)).json()
    assert status["restriction"] is None
    assert status["appeals"][0]["reply"] == "Sorry, the check was wrong."
    event = await db.audit_logs.find_one({"action": "appeal_decided"})
    assert event["detail"] == {"appeal_id": appeal_id, "for_user_id": user_id, "accepted": "true"}
    assert (await api.get("/admin/appeals", headers=admin)).json() == []


async def test_rejecting_an_appeal_keeps_the_ban(api, banned):
    _, headers, admin = banned
    appeal_id = (await appeal(api, headers)).json()["id"]
    await api.post(
        f"/admin/appeals/{appeal_id}/decision",
        json={"accept": False, "reply": "The messages were attacks."},
        headers=admin,
    )
    status = (await api.get("/appeals/mine", headers=headers)).json()
    assert status["restriction"]["kind"] == "ban"
    assert status["appeals"][0]["status"] == "rejected"


async def test_an_appeal_is_decided_only_once(api, banned):
    _, headers, admin = banned
    appeal_id = (await appeal(api, headers)).json()["id"]
    url = f"/admin/appeals/{appeal_id}/decision"
    await api.post(url, json={"accept": False, "reply": "No."}, headers=admin)
    again = await api.post(url, json={"accept": True, "reply": "Yes."}, headers=admin)
    assert again.status_code == 409


async def test_only_admins_decide_appeals(api, banned):
    _, headers, _ = banned
    appeal_id = (await appeal(api, headers)).json()["id"]
    assert (await api.get("/admin/appeals", headers=headers)).status_code == 403
    response = await api.post(
        f"/admin/appeals/{appeal_id}/decision", json={"accept": True, "reply": "Yes."},
        headers=headers,
    )
    assert response.status_code == 403


async def test_an_unknown_appeal_is_not_found(api, banned):
    _, _, admin = banned
    url = "/admin/appeals/not-an-id/decision"
    response = await api.post(url, json={"accept": True, "reply": "Yes."}, headers=admin)
    assert response.status_code == 404
