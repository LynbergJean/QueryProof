import pytest

pytestmark = [pytest.mark.mongo, pytest.mark.anyio]


async def give(api, admin, user_id, tables):
    url = f"/admin/users/{user_id}/tables"
    response = await api.put(url, json={"tables": tables}, headers=admin)
    assert response.status_code == 200


async def test_a_user_sees_only_their_tables_and_the_links_between_them(api, make_user):
    _, admin = await make_user("admin@example.com", is_admin=True)
    user_id, headers = await make_user("user@example.com")
    await give(api, admin, user_id, ["flights", "airports"])
    body = (await api.get("/schema/map", headers=headers)).json()
    assert [table["name"] for table in body["tables"]] == ["airports", "flights"]
    links = {(link["from_table"], link["columns"][0], link["to_table"]) for link in body["links"]}
    assert links == {
        ("flights", "dest", "airports"),
        ("flights", "origin", "airports"),
    }
    flights = body["tables"][1]
    assert flights["primary_key"] == ["flight_id"] and flights["rows"] > 0
    assert {"name": "origin", "type": "VARCHAR2(3)", "nullable": False} in flights["columns"]


async def test_a_new_user_sees_the_whole_map(api, make_user):
    _, headers = await make_user("user@example.com")
    body = (await api.get("/schema/map", headers=headers)).json()
    assert len(body["tables"]) == 21 and len(body["links"]) == 26


async def test_a_user_with_no_tables_sees_an_empty_map(api, make_user):
    _, admin = await make_user("admin@example.com", is_admin=True)
    user_id, headers = await make_user("user@example.com")
    await give(api, admin, user_id, [])
    assert (await api.get("/schema/map", headers=headers)).json() == {"tables": [], "links": []}


async def test_an_admin_sees_the_whole_map(api, make_user):
    _, admin = await make_user("admin@example.com", is_admin=True)
    body = (await api.get("/schema/map", headers=admin)).json()
    assert len(body["tables"]) == 21 and len(body["links"]) == 26


async def test_the_map_needs_a_sign_in(api):
    assert (await api.get("/schema/map")).status_code == 401


async def test_feedback_is_saved_for_admins_to_review(api, db, make_user):
    _, admin = await make_user("admin@example.com", is_admin=True)
    user_id, headers = await make_user("user@example.com")
    await give(api, admin, user_id, ["flights"])
    sent = {"table": "Flights", "column": "ORIGIN", "message": "Should this link to airports?"}
    response = await api.post("/schema/feedback", json=sent, headers=headers)
    assert response.status_code == 201
    assert response.json()["table"] == "flights" and response.json()["column"] == "origin"
    listed = (await api.get("/admin/map-feedback", headers=admin)).json()
    assert [(item["user_id"], item["message"], item["status"]) for item in listed] == [
        (user_id, "Should this link to airports?", "open")
    ]
    assert await db.audit_logs.count_documents({"action": "map_feedback"}) == 1


@pytest.mark.parametrize(
    ("sent", "detail"),
    [
        ({"table": "ticket_fares", "message": "x"}, "There's no table ticket_fares on your map."),
        (
            {"table": "flights", "column": "price", "message": "x"},
            "Table flights has no column price.",
        ),
    ],
)
async def test_feedback_only_on_what_the_user_can_see(api, make_user, sent, detail):
    _, admin = await make_user("admin@example.com", is_admin=True)
    user_id, headers = await make_user("user@example.com")
    await give(api, admin, user_id, ["flights"])
    response = await api.post("/schema/feedback", json=sent, headers=headers)
    assert response.status_code == 404 and response.json()["detail"] == detail


async def test_only_admins_read_feedback(api, make_user):
    _, headers = await make_user("user@example.com")
    assert (await api.get("/admin/map-feedback", headers=headers)).status_code == 403
