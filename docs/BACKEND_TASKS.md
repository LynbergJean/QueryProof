# Backend functions to write

The skeleton is in place. These functions are the ones to write, in this order. Each one holds
`raise NotImplementedError` until then. The function's first line already gives its inputs and
output, and [WALKTHROUGH.md](WALKTHROUGH.md) explains the files around them.

Run one group of tests with `uv run pytest tests/api/test_tables.py -rs`. The `-rs` lists the
skipped tests and the function each one is waiting for.

Rules that apply everywhere:
- Only repositories contain SQL. Pass values separately, as in
  `execute("select * from users where id = %s", (user_id,))`. Never build SQL by joining text.
- Repositories return `None` or `False` when something is missing. Services decide that this is
  an error and raise one from `errors.py`.
- Log with `logger = logging.getLogger(__name__)`. Never log a password, a token or an email
  address. A user's ID is enough.

## 1. Tables

No database or login needed, so start here.

**`repositories/tables.py`** reads the guide, which is already loaded in `self.guide`.
- `find(name)`: return a `Table`, or `None` if it isn't in `self.guide.tables`.
  - `self.guide.model["tables"][name]` is its meaning.
  - `self.guide.profile[name]` has its `rows` and `columns`. Each column has a `type` and an
    `empty_percent`.
  - `self.guide.model["joins"]` is a list of sentences. Keep the ones that contain the name
    followed by a dot.
- `find_all()`: return every table.

**`services/tables.py`**
- `list_tables()`: return every table.
- `get_table(name)`: ignore capitals. Raise `NotFound`, naming the table, if it doesn't exist.

**`controllers/tables.py`**
- `list_tables()`: turn each `Table` into a `TableSummary`.
- `get_table(name)`: turn the `Table` into a `TableDetail`.

## 2. Users and logins

**`repositories/users.py`** talks to Postgres. `async with self.pool.connection() as connection`
borrows a connection and saves the changes at the end. psycopg's `class_row(User)` turns a row
into a `User`.
- `create(email, password_hash, role)`: insert and return the user. If the email is taken,
  psycopg raises `UniqueViolation`. Catch it and raise `Conflict`.
- `find_by_id(user_id)` and `find_by_email(email)`: return the user or `None`.
- `find_all(limit, offset)`: return one page, in a fixed order.
- `set_role(user_id, role)`: return the changed user, or `None` if there isn't one.
- `delete(user_id)`: return whether a user was deleted.

**`services/users.py`**
- `register(email, password)`: save the email in lower case with a hashed password. Everyone
  starts as a viewer. Log it.
- `log_in(email, password)`: return a token from `self.tokens`. For an unknown email and for a
  wrong password, raise `Unauthorized` with the same message, or a stranger could find out who
  has an account. Log each failure as a warning.
- `list_users(limit, offset)`: return one page.
- `change_role(admin, user_id, role)`: raise `BadRequest` if admins try to change their own
  role, and `NotFound` if there is no such user. Log who changed whom.
- `delete_user(admin, user_id)`: the same two checks. Log it.

**`controllers/users.py`**
- Each function calls the service and returns a `UserOut`, except `log_in`, which returns a
  `TokenOut`, and `delete_user`, which returns nothing. `me` needs no service call.

## 3. Queries

**`repositories/queries.py`**
- `create(user_id, kind, text)`: insert and return the query. It starts as `queued`.
- `find(query_id)`: return it or `None`.
- `find_for_user(user_id, limit, offset)`: return one page, newest first.
- `count_active(user_id)`: count the user's queued and running queries.
- `delete(query_id)`: return whether one was deleted.
- `claim_next()`: pick the oldest queued query, mark it `running`, set `started_at` and return
  it, or return `None`. Also pick up one that has been running for more than 15 minutes, because
  its worker must have died. Do it in one `update ... returning` statement whose subquery uses
  `for update skip locked`, so that two workers never take the same query. This is the most
  interesting SQL in the backend.
- `finish(query_id, result)` and `fail(query_id, error)`: save the outcome, the status and
  `finished_at`. Wrap `result` in psycopg's `Jsonb`.

**`services/queries.py`**
- `submit_sql(user, sql)`: run the guard's `check(sql, self.tables)` first. If it raises
  `UnsafeQuery`, raise `BadRequest` with its message. If the user already has `self.max_active`
  unfinished queries, raise `TooManyRequests`. Otherwise save it.
- `submit_question(user, question)`: the same limit, without the guard. The agent checks its
  own SQL later.
- `list_queries(user, limit, offset)`: return the user's own queries.
- `get_query(user, query_id)`: allow the owner and admins. For anyone else raise `NotFound`, not
  `Forbidden`, so that nobody learns the query exists.
- `delete_query(user, query_id)`: the same rule.

**`controllers/queries.py`**
- Return a `QuerySummary` for submitting and listing, and a `QueryDetail` for one query.
