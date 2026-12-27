import pytest

from queryproof.database import AccessDenied, Database
from queryproof.guard import UnsafeQuery
from queryproof.semantic import Guide

pytestmark = pytest.mark.db

USERS = {
    "flights only": ["flights"],
    "airlines only": ["airlines"],
    "fares analyst": ["ticket_fares", "airports"],
    "nobody": [],
}


@pytest.fixture(scope="module")
def database():
    database = Database(Guide("all").tables)
    yield database
    database.close()


@pytest.fixture
def as_user(database):
    return lambda name: database.limited_to(USERS[name])


DENIED = [
    ("flights only", "select * from airlines", ["AIRLINES"]),
    ("flights only", "select * from AIRLINES", ["AIRLINES"]),
    ("flights only", 'select * from "AIRLINES"', ["AIRLINES"]),
    ("flights only", "select * from /* flights */ airlines", ["AIRLINES"]),
    ("flights only", "select * from flights, airlines", ["AIRLINES"]),
    (
        "flights only",
        "select f.flight_id from flights f join airlines a on a.carrier_code = f.carrier_code",
        ["AIRLINES"],
    ),
    (
        "flights only",
        "select f.flight_id from flights f left join airports a on a.airport_code = f.origin",
        ["AIRPORTS"],
    ),
    (
        "flights only",
        "select count(*) from flights where carrier_code in (select carrier_code from airlines)",
        ["AIRLINES"],
    ),
    (
        "flights only",
        "select count(*) from flights f where exists (select 1 from airports a where a.airport_code = f.origin)",
        ["AIRPORTS"],
    ),
    ("flights only", "select (select count(*) from ticket_fares) n from flights", ["TICKET_FARES"]),
    ("flights only", "with a as (select * from airlines) select * from a", ["AIRLINES"]),
    (
        "flights only",
        "with flights as (select * from ticket_fares) select * from flights",
        ["TICKET_FARES"],
    ),
    (
        "flights only",
        "select origin from flights union select airport_code from airports",
        ["AIRPORTS"],
    ),
    ("flights only", "select * from (select * from airlines) x", ["AIRLINES"]),
    (
        "flights only",
        "select f.origin, a.airport_name, t.passengers from flights f join airports a on a.airport_code = f.origin "
        "join ticket_fares t on t.origin = f.origin",
        ["AIRPORTS", "TICKET_FARES"],
    ),
    ("airlines only", "select count(*) from flights", ["FLIGHTS"]),
    (
        "airlines only",
        "select * from airlines a join flights f on f.carrier_code = a.carrier_code",
        ["FLIGHTS"],
    ),
    ("fares analyst", "select * from flights", ["FLIGHTS"]),
    (
        "fares analyst",
        "select * from ticket_fares t join airlines a on a.carrier_code = t.carrier_code",
        ["AIRLINES"],
    ),
    ("nobody", "select count(*) from flights", ["FLIGHTS"]),
    ("nobody", "select * from airports", ["AIRPORTS"]),
]


@pytest.mark.parametrize("user, sql, tables", DENIED)
def test_a_table_the_user_lacks_is_access_denied(as_user, user, sql, tables):
    with pytest.raises(AccessDenied, match=f"can't read {', '.join(tables)}\\."):
        as_user(user).run(sql)


@pytest.mark.parametrize("sql", sorted({sql for _, sql, _ in DENIED}))
def test_each_denied_query_is_fine_for_someone_with_every_table(database, sql):
    database.check_query(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "select * from queryproof.airlines",
        "select * from airlines@elsewhere",
        "select airlines.name from flights",
        "select * from all_users",
        "select * from sys.user$",
        "delete from airlines",
    ],
)
def test_other_tricks_are_still_refused(as_user, sql):
    with pytest.raises(UnsafeQuery):
        as_user("flights only").run(sql)


def test_the_message_lists_what_the_user_can_read(as_user):
    with pytest.raises(AccessDenied, match="It can read AIRPORTS, TICKET_FARES\\."):
        as_user("fares analyst").run("select * from flights")
    with pytest.raises(AccessDenied, match="It can read no tables\\."):
        as_user("nobody").run("select * from flights")


def test_a_table_that_does_not_exist_is_not_called_access_denied(as_user):
    with pytest.raises(UnsafeQuery, match="There is no table salaries") as refused:
        as_user("flights only").run("select * from salaries")
    assert not isinstance(refused.value, AccessDenied)


@pytest.mark.parametrize(
    "user, sql",
    [
        ("flights only", "select count(*) from flights where rownum <= 1"),
        (
            "flights only",
            "with airlines as (select * from flights where rownum <= 1) select count(*) from airlines",
        ),
        ("airlines only", "select count(*) from airlines"),
        (
            "fares analyst",
            "select count(*) from ticket_fares t join airports a on a.airport_code = t.origin where rownum <= 1",
        ),
    ],
)
def test_the_tables_a_user_has_still_work(as_user, user, sql):
    assert as_user(user).run(sql).rows


def test_limiting_twice_keeps_both_limits(database):
    narrower = database.limited_to(["flights", "airlines"]).limited_to(["flights"])
    with pytest.raises(AccessDenied, match="can't read AIRLINES"):
        narrower.run("select * from airlines")
    with pytest.raises(AccessDenied, match="can't read TICKET_FARES"):
        narrower.run("select * from ticket_fares")
