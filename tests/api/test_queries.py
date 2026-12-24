from uuid import uuid4

import pytest

from queryproof.api.errors import BadRequest, NotFound, TooManyRequests

pytestmark = [pytest.mark.anyio, pytest.mark.app_db]
SQL = "select count(*) from flights"


@pytest.fixture
async def ana(users):
    return await users.create("ana@example.com", "hash", "developer")


@pytest.fixture
async def bo(users):
    return await users.create("bo@example.com", "hash", "developer")


@pytest.fixture
async def admin(users):
    return await users.create("admin@example.com", "hash", "admin")


async def make_old(pool, query, minutes):
    async with pool.connection() as connection:
        await connection.execute(
            "update queries set started_at = now() - %s * interval '1 minute' where id = %s",
            (minutes, query.id),
        )


async def test_repository_creates_and_finds(queries, ana):
    created = await queries.create(ana.id, "sql", SQL)
    assert (created.status, created.text, created.result) == ("queued", SQL, None)
    assert await queries.find(created.id) == created
    assert await queries.find(uuid4()) is None


async def test_repository_lists_one_users_queries_newest_first(queries, ana, bo):
    made = [await queries.create(ana.id, "sql", f"{SQL} -- {n}") for n in range(3)]
    await queries.create(bo.id, "sql", SQL)
    assert await queries.find_for_user(ana.id, 2, 0) == [made[2], made[1]]
    assert await queries.find_for_user(ana.id, 2, 2) == [made[0]]


async def test_repository_deletes(queries, ana):
    query = await queries.create(ana.id, "sql", SQL)
    assert await queries.delete(query.id) is True
    assert await queries.delete(query.id) is False


async def test_claims_the_oldest_and_never_twice(queries, ana):
    first = await queries.create(ana.id, "sql", SQL)
    second = await queries.create(ana.id, "sql", SQL)
    claimed = [await queries.claim_next() for _ in range(3)]
    assert [query and query.id for query in claimed] == [first.id, second.id, None]
    assert claimed[0].status == "running" and claimed[0].started_at


async def test_two_workers_never_claim_the_same_query(pool, queries, ana):
    first = await queries.create(ana.id, "sql", SQL)
    second = await queries.create(ana.id, "sql", SQL)
    async with pool.connection() as connection, connection.transaction():
        await connection.execute("select 1 from queries where id = %s for update", (first.id,))
        assert (await queries.claim_next()).id == second.id


async def test_claims_a_query_its_worker_abandoned(pool, queries, ana):
    query = await queries.create(ana.id, "sql", SQL)
    await queries.claim_next()
    await make_old(pool, query, 14)
    assert await queries.claim_next() is None
    await make_old(pool, query, 16)
    assert (await queries.claim_next()).id == query.id


async def test_finish_and_fail(queries, ana):
    good = await queries.create(ana.id, "sql", SQL)
    bad = await queries.create(ana.id, "sql", SQL)
    assert await queries.count_active(ana.id) == 2
    await queries.claim_next()
    assert await queries.count_active(ana.id) == 2
    await queries.claim_next()
    await queries.finish(good.id, {"rows": [[1]]})
    await queries.fail(bad.id, "ORA-00904")
    good, bad = await queries.find(good.id), await queries.find(bad.id)
    assert (good.status, good.result) == ("done", {"rows": [[1]]}) and good.finished_at
    assert (bad.status, bad.error) == ("failed", "ORA-00904") and bad.finished_at
    assert await queries.count_active(ana.id) == 0


async def test_finishing_a_deleted_query_does_nothing(queries, ana):
    query = await queries.create(ana.id, "sql", SQL)
    await queries.claim_next()
    await queries.delete(query.id)
    await queries.finish(query.id, {})
    assert await queries.find(query.id) is None


async def test_unsafe_sql_is_refused_before_it_is_saved(query_service, queries, ana):
    with pytest.raises(BadRequest, match="Only SELECT"):
        await query_service.submit_sql(ana, "drop table flights")
    assert await queries.count_active(ana.id) == 0


async def test_submitting_saves_the_right_kind(query_service, ana):
    assert (await query_service.submit_sql(ana, SQL)).kind == "sql"
    assert (await query_service.submit_question(ana, "How many flights?")).kind == "question"


async def test_too_many_at_once_is_refused(query_service, ana, bo):
    for _ in range(2):
        await query_service.submit_question(ana, "How many flights?")
    with pytest.raises(TooManyRequests):
        await query_service.submit_sql(ana, SQL)
    with pytest.raises(TooManyRequests):
        await query_service.submit_question(ana, "How many flights?")
    await query_service.submit_sql(bo, SQL)


async def test_only_the_owner_and_admins_can_see_or_delete(query_service, ana, bo, admin):
    query = await query_service.submit_sql(ana, SQL)
    assert await query_service.list_queries(bo, 50, 0) == []
    for action in (query_service.get_query, query_service.delete_query):
        with pytest.raises(NotFound):
            await action(bo, query.id)
    assert await query_service.get_query(ana, query.id) == query
    assert await query_service.get_query(admin, query.id) == query
    await query_service.delete_query(admin, query.id)
    with pytest.raises(NotFound):
        await query_service.get_query(ana, query.id)


def test_viewers_ask_questions_but_do_not_run_sql(client, add_user):
    viewer = add_user("viewer")["headers"]
    assert client.post("/queries", json={"sql": SQL}, headers=viewer).status_code == 403
    asked = client.post("/questions", json={"question": "How many flights?"}, headers=viewer)
    assert (asked.status_code, asked.json()["status"]) == (202, "queued")


def test_submit_check_and_delete(client, add_user):
    developer = add_user("developer")["headers"]
    sent = client.post("/queries", json={"sql": SQL}, headers=developer)
    assert sent.status_code == 202
    path = sent.headers["Location"]
    assert client.get(path, headers=developer).json()["result"] is None
    assert [q["id"] for q in client.get("/queries", headers=developer).json()] == [sent.json()["id"]]
    assert client.get(path, headers=add_user("developer")["headers"]).status_code == 404
    assert client.delete(path, headers=developer).status_code == 204
    assert client.get(path, headers=developer).status_code == 404


def test_page_sizes_are_limited(client, add_user):
    viewer = add_user("viewer")["headers"]
    assert client.get("/queries?limit=101", headers=viewer).status_code == 422
