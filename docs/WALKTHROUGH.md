# Walkthrough

The code has no comments, so the explanations live here. Read the files in this order. Each entry says what the file does, why it exists,
what to look at closely, and which choices you could make differently.

The whole idea in one line: a question goes in, the AI looks up what it needs in a
saved guide, writes SQL, the SQL is checked, Oracle runs it, and the AI answers. The
evals then measure how often that answer is right.

## Part 1: the database

**`README.md`** is the front page on GitHub: what QueryProof does, a diagram, the scores
from saved runs, and how to run the database, the evals and the web app. Update it when a
feature or a score changes; every score in it must name its run.

**`docker-compose.yml`** starts Oracle Database Free on your machine. *Docker* runs a
program in a sealed box, so everyone gets the same version. Look at the pinned
version number. That is what makes the project reproducible.
- It also starts MongoDB, which holds the web app's users and its log of their actions.
- Look at: `"127.0.0.1:27018:27017"`. Inside its box MongoDB uses its usual port, `27017`.
  Your machine reaches it on `27018`, so it can't clash with a MongoDB already installed
  there. `MONGO_DB_URL` in `.env.example` points at `27018` to match.
- Look at: `127.0.0.1`. Both databases accept connections only from your own machine.
- Look at: `ulimits`. MongoDB keeps a file open for every collection and index. The tests
  drop and rebuild the test database each time, and after a few days of runs the
  container hit Docker's default limit and crashed with "Too many open files". 64,000 is
  the number MongoDB's own docs recommend.

**`db/schema.sql`** creates the first five tables. `flights` is the big one, with a row for
every flight. This is called a *fact table*. The other four describe its airlines,
airports, planes and weather. This layout is called a *star schema*.
- Look at: the `references` lines. They are *foreign keys*. They stop a flight from
  naming an airport that doesn't exist.
- Your choice: the column names follow the government file, such as `crs_dep_time`.
  Friendlier names would make the AI's job easier but less realistic.

**`db/schema_reports.sql`** creates sixteen more, from the reports airlines file with the
government: passengers, ticket prices, fuel, profits, staff, fleets and lost bags.
- Look at: the `year`, `quarter` and `month` columns. `flights` has a row per flight,
  `fuel_use` a row per month, and `income_statements` a row per quarter. This is called
  *grain* (what one row stands for). Joining tables with different grain counts rows
  several times unless you total them first. It is a classic SQL mistake, for people and AI.
- Look at: `segment_traffic` and `market_traffic`. They look alike but count passengers
  differently. Real company databases are full of pairs like this.

**`docs/DATA_SOURCES.md`** links each table to the official page it came from, and lists
what was changed and what is missing. Use it when someone asks "where did that number come
from?"

**`docs/EVAL_HISTORY.md`** lists every saved eval run next to the change it tested, and
says what that change did to the scores. Use it when someone asks "how do you know that
change didn't break anything?" Add a row each time a run is saved.

**`db/indexes.sql`** adds *indexes*. They work like the index of a book: Oracle can
jump to the matching rows and skip the rest. They are built after the load because
that is faster.

**`scripts/download_flights.py`** downloads the 12 monthly flight files and two files of
ticket prices. A *checksum*
is a fingerprint of a file. If the government changes a file later, the fingerprint
won't match and you get a warning.
- Look at: `download`. It saves under a temporary name, then compares the size with what
  the website promised. A download that gets cut off is tried again, and is never mistaken
  for a finished one. `tests/test_download.py` checks this with a small web server that
  hangs up early.

**`scripts/build_seeds.py`** makes the four small tables, which are saved in
`data/seed/`. You don't need to run it.
- Look at: `clean_tail`. Allegiant leaves the "N" off its tail numbers, so 126 planes
  matched nothing until this was fixed. Real data is full of this.
- Look at: the privacy note. The plane registry includes owners' home addresses,
  and those are dropped.
- Look at: `build_weather`. NOAA stores most readings in tenths, so 123 means 12.3 degrees.
  Only official stations within 25 km count, and readings that failed NOAA's checks are
  skipped.

**`scripts/build_report_seeds.py`** makes the fifteen smaller report tables, which are also
saved in `data/seed/`. You don't need to run it either.
- Look at: `fetch_report`. The government site has no download link for these, only a web
  form. The script fills in the form the way a person would.
- Look at: `REPORTS`. The columns keep the government's names, so you can look any of them
  up at the source.

**`scripts/load_database.py`** builds the tables and fills them.
- Look at: `create_accounts`. The AI gets its own account, which Oracle itself holds
  to reading only.

- Look at: `load_seed`. It checks that each file's columns match the table's, so a number
  can't end up in the wrong column.
- Look at: the `read only` account and the `grant read` line. Either one alone would stop
  the AI from changing data. `READ` is stricter than `SELECT`, which also lets someone
  lock rows.
- Look at: `ProcessPoolExecutor(2)`. Oracle Free uses at most two processor cores, so more
  than two loads at once would not be faster.

## Part 2: keeping the AI safe

**`queryproof/guard.py`** checks each query before it runs. It turns the SQL into a
*syntax tree* (the query broken into its parts) and looks at every part.
- Look at: `FUNCTIONS`. This is an *allow-list*. Anything not on it is refused. A
  list of banned things would miss whatever you forgot to ban. `FUNCTION_NAMES` holds the
  few functions the SQL parser doesn't recognize.
- Look at: `_real_tables`. Someone could hide a secret table behind a `WITH` name.
  This function checks names in order to stop that.
- Look at: "reads no column". A query made only of fixed text or numbers, like
  `SELECT 'cannot_answer' AS status, '...' AS answer FROM airlines`, reads nothing, so it
  is refused. A cheap model asked "what stock will go up" wrote that query, and it passed
  because it named a real table. A fixed value is fine when a column decides whether it
  comes back (one golden query returns `'late aircraft'` only if a `HAVING` on the delay
  columns holds), and `COUNT(1)` passes because an aggregate counts rows.
- Interview answer: "Never trust model output. Check it like user input, and make
  sure the database would refuse it anyway." Having two locks is called *defense in
  depth*.
- Look at: `NotAllowed`. A query that does more than one plain read (writes, locks,
  several statements, database packages) raises this kind of `UnsafeQuery`. A query
  that is only broken (bad syntax, a table that doesn't exist) raises a plain
  `UnsafeQuery`. Telling them apart lets the app say which one a person ran into.

**`queryproof/database.py`** runs a checked query with a 30-second limit and a
200-row limit. One bad query can't freeze the system or flood the AI with rows.

- Look at: `__post_init__` in `Result`. A saved result comes back with each row as a
  list, so it turns them back into tuples. Rows look the same whether they came from
  Oracle or from a checkpoint.

- Look at: `current_schema`. It lets a query say `flights` and not `queryproof.flights`,
  so the guard can refuse any name that includes a schema.
- Look at: `limited_to`. It gives back a copy that shares the same connections but may
  read only some of the tables. The backend makes one for each user from their
  permissions, so the guard refuses any other table in code, whatever the AI writes. It
  keeps only tables this database already has, so a list can take tables away but never
  add one. An empty list reads nothing. Don't call `close` on a copy: it would close the
  shared connections.
- Look at: `problem`. It names why a query didn't run, so the app can tell a person:
  `permission` (`AccessDenied`: a table they weren't given), `not_allowed`
  (`NotAllowed`: it does more than read) or `bad_query` (anything else: the SQL is
  wrong, or Oracle refused it).
- Look at: `hidden` and `check_query`. A copy remembers the tables it took away. When a
  query is refused, it checks the query again as if those tables were back. If it passes
  then, the only problem is permission, so the refusal is `AccessDenied`: "Access denied:
  this account can't read AIRLINES. It can read FLIGHTS." A name that isn't in the
  database at all still gets "There is no table …", so a typo isn't mistaken for a
  permission problem.
- Look at: `AccessDenied`. It is a kind of `UnsafeQuery`, so everything that already
  catches a refused query, like the agent, handles it without changes.

**`queryproof/config.py`** reads passwords from a `.env` file that is never uploaded.
`.env.example` shows what goes in it:
- `ORACLE_SYSTEM_PASSWORD` is for the admin account.
- `QP_OWNER_PASSWORD` is for the account that owns the tables. Only the load scripts use it.
- `QP_READER_PASSWORD` is for the account the AI uses.
- `GEMINI_API_KEY` pays for the model.
- `APP_NAME`, `MONGO_DB_URL`, `MONGO_MAIN_DB_NAME` and `MONGO_TEST_DB_NAME` are for the
  web app and its MongoDB database of users.
- `JWT_SECRET_KEY` signs the sign-in tokens. Anyone who knows it can make a token for any
  user, so use a long random string and never share it. Changing it signs everyone out.
- `ACCESS_TOKEN_EXPIRE_MINUTES` is how long a token works before the user signs in again.

**`backend/app/core/settings.py`** holds the web app's settings, read from the same `.env` file.
It does the job `application.properties` does in Spring Boot. No setting has a value in
the code. Each one must be in `.env`, or the app stops at startup and names what is
missing. Oracle is not in this file:
`queryproof/config.py` already handles it.
- Look at: `extra="ignore"`. `.env` also holds the Oracle passwords and API keys. Without
  this line, the library would refuse to start, because those names aren't settings here.
- Look at: `hide_input_in_errors=True`. When a setting is missing, the error would
  otherwise print part of everything read from `.env`, passwords and keys included, to the
  screen and to the server's logs.
- Look at: `QUERY_LIMIT` and `QUERY_LIMIT_SECONDS`. Together they say how many questions
  one user may ask in that many seconds: 5 in 30 in `.env.example`.
- Look at: `QUERY_MIN_GAP_SECONDS`. The shortest time allowed between two questions from
  one user: 2 seconds. No person reads an answer and types a new question that fast, so
  it's a sign of a script.
- Look at: `DAILY_QUESTION_LIMIT`. How many questions one user may ask in 24 hours: 50 in
  `.env.example`. It is far more than someone trying the app needs, and it stops one
  account from running up the AI bill.
- Look at: `PAUSE_MINUTES`, `BAN_AFTER_BLOCKS` and `BAN_WINDOW_HOURS`. The rules for
  pauses and bans: a `timeout` from the safety check pauses the account for 15 minutes,
  and 3 blocked messages within 24 hours ban it.
- Look at: `SESSION_TOKEN_LIMIT`. How many tokens a chat may use before the next
  question carries on in a new chat: 200,000 in `.env.example`.
- Look at: `SAVED_QUESTION_HOURS`. How long a question waiting for approval is kept: 24
  hours in `.env.example`. After that MongoDB deletes it, and the person asks again.
- Look at: `ROOT`. `parents[3]` climbs from `core` to `app` to `backend` to the project
  folder, where `.env` lives. If this file moves, the number has to change with it.

**`backend/app/db/mongo_db.py`** connects the web app to MongoDB. It uses PyMongo's
`AsyncMongoClient`, which replaced the older Motor library, deprecated in May 2026.
- Look at: `create_client`. `backend/app/main.py` calls it once, when the app starts, and
  every request shares that client. A client holds a pool of open connections, so making
  one per request would pile up connections that never close. It is not made when the file
  is imported, because an async client works only in the event loop that first uses it,
  and tests start a new event loop for each test.
- Look at: `tz_aware=True`. Without it, MongoDB hands dates back with no time zone, and
  comparing them with `datetime.now(UTC)` fails.
- Look at: `prepare`. It makes the indexes. The unique index on `email` is what really
  stops two accounts sharing an email: two sign-ups at the same moment would both pass a
  "does this email exist?" check, but only one can get past the index. The unique index on
  `permissions.user_id` keeps one list of tables for each user.
  The `query_turns` indexes make counting a user's recent questions fast, and remove
  each one when it's no longer needed.
- Look at: `get_db`. An endpoint will ask FastAPI for it with `Depends`, like constructor
  injection in Spring. A test can swap it for the test database.

**`backend/app/models/users.py`** describes a user. It is split into small models, one
for each job, so a password or its hash can't end up in an API response by mistake:
- `UserCreate` is what someone sends to sign up. It is the only model with the plain
  password, and only for the length of that request.
- `UserPublic` is what the API sends back. It has no password at all.
- `UserInDB` is what is saved in MongoDB. It adds the hashed password to `UserPublic`.
- Look at: `SecretStr`. It prints as `**********`, so the password never shows up in a
  log or an error message. Read it with `get_secret_value()` only to hash it.
- Look at: `ObjectIdStr`. MongoDB names each document with an `ObjectId`. This turns it
  into a plain string the API can send. `validation_alias` reads MongoDB's `_id` key, and
  the API still sends it out as `id`.
- Look at: `EmailStr`. It refuses an address that can't be real. It needs the
  `email-validator` package. `lowercase_email` makes `Ada@x.com` and `ada@x.com` the same
  account.
- Look at: `is_admin` and `created_at`. They have no default here, because they always
  come from the database. Whatever saves a new user has to set them.

**`backend/app/models/permissions.py`** lists the Oracle tables one user may query.
- `TableAccess` is what an admin sends: just the list. `Permission` adds whose list it is.
- Look at: `normalize_tables`. It removes spaces, uppercases each name and drops
  repeats, because `queryproof/guard.py` compares table names in uppercase. A blank name
  is refused.
- This list is what makes the permissions safe. The plan is to pass it to `guard.check`
  in place of the full table list, so code, not the AI, decides what a user can see.
  `POST /queries` does this through `Database.limited_to`.

**`backend/app/models/audit.py`** describes one entry in the log of user actions, saved
in the `audit_logs` collection. Each entry says what happened, who did it, from which IP
address, and when.
- Look at: `AuditAction`. It lists every action that can be logged: `register`, `login`,
  `login_failed`, `tables_changed`, `query`, `rate_limited`, `input_rejected`,
  `user_paused`, `user_banned`, `user_unbanned` and `map_feedback`. Add a name here
  for each new action.
- Look at: `user_id`. It can be empty, for a failed sign-in with an email that has no
  account. `detail` then keeps the email that was tried. It never keeps a password.

**`backend/app/models/query_issues.py`** describes a query worth a person's review.
- Look at: `kind`. `failed` (it didn't run), `edited` (a person replaced the AI's query)
  or `revised` (a person sent it back with a `note`). Each is a sign of where the AI
  went wrong.
- Look at: `by`. Whether the AI or the person wrote the query that failed. A person's
  bad SQL says nothing about the AI.
- Look at: `use`. An admin's review: keep it as an `eval`, an `example` for the guide, or
  `ignore` it. Nothing becomes an eval without a person deciding, because an unchecked
  case can teach the AI the wrong answer.

**`backend/app/models/sessions.py`** describes a chat: its title, its `turns`, the
`tokens` it has used, and `carried_from` and `carried_to`, which link a chat to the one it
carried on from or into.
- Look at: `SessionTurn`. It keeps everything the page showed: the question, the answer,
  the SQL, the result table, each query the AI tried, the model, the level and the time.
  A reopened chat looks the same as when it was asked.
- Look at: `thread_id` and `pending`. A question waiting for approval is saved straight
  away, with the queries waiting to be checked, so reopening the chat shows the approval
  card again.

**`backend/app/models/appeals.py`** describes an appeal: what a paused or banned user
writes to ask for the restriction to be lifted, and the admin's decision.
- Look at: `restriction_id`, `kind` and `reason`. The appeal keeps a copy of what it is
  about, so the admin sees it even after the restriction is lifted.
- Look at: `status`. `open` until an admin decides, then `accepted` or `rejected`, with
  the admin's `reply`, which the user sees.
- `RestrictionShown` is what a user is told about their own restriction: the kind, the
  reason and when it ends. Not who made it.

**`backend/app/models/restrictions.py`** describes a pause or a ban on an account.
- Look at: `kind`. A `pause` has an `until` time and ends by itself. A `ban` has none and
  lasts until an admin lifts it.
- Look at: `by`. `rule` when the rules made it, or the admin's id when an admin did.
- Look at: `lifted_at`. Lifting a restriction sets this instead of deleting it, so the
  history stays. Appeals will need it.
- `BanRequest` is what an admin sends to ban someone: a reason, which the user sees.

**`backend/app/models/schema_map.py`** describes the map the API sends, and a piece of
feedback on it.
- Look at: `MapLink`. The saved map calls a link's ends `from` and `to`, but `from` is a
  Python keyword, so the API names them `from_table` and `to_table`.
- Look at: `MapFeedbackCreate`. What a user sends: the table, maybe a column, and what
  they think is wrong.

**`backend/app/models/queries.py`** describes a question and its answer.
- `QueryRequest` is what a user sends: one question, up to 500 characters.
  `MAX_QUESTION_LENGTH` holds the 500, so the input checks use the same number.
- `model` in `QueryRequest` is `auto` unless the user picks one of the router's models.
  Any other name gets `422`.
- `model` and `level` in `QueryAnswer` say which model answered and, for `auto`, how hard
  the router judged the question. Both are empty when the safety check blocked it.
- `retried_from` in `QueryAnswer` names the model that failed first, when the question
  had to be tried again with a stronger model. The app can show it, so a slow, costly
  answer has a reason.
- `ModelOption` is one choice in the list the app will show.
- `QueryAnswer` is what comes back: the status, the answer in plain words, the SQL, the
  result as a `QueryTable` (columns, rows, and whether rows were cut off), and how many
  seconds it took.
- `status` is one of `answered`, `needs_clarification`, `cannot_answer` or `failed`, the
  same statuses the agent uses, plus `blocked` and `needs_approval`.
- `auto_run` in `QueryRequest` is off unless the user turns on "auto". Then every query
  waits for approval: the answer has status `needs_approval`, the SQL in `pending`, and a
  `thread_id` to send the decisions to.
- `QueryStep` is one query that ran or was refused: its SQL, the AI's version if the
  person changed it (`proposed`), whether it worked, and if not, the `problem`
  (`permission`, `not_allowed` or `bad_query`) and Oracle's or the guard's message.
  `queries` in `QueryAnswer` lists them, so the person sees why their own SQL failed.
- `DecisionIn` and `DecisionsRequest` are what a person sends back: `run`, `edit` with
  SQL up to `MAX_SQL_LENGTH`, or `revise` with a note up to `MAX_NOTE_LENGTH`.

**`backend/app/models/tokens.py`** is what a login sends back: the token, and the word
`bearer`, which tells the client to send it as `Authorization: Bearer <token>`.

**`backend/app/core/input_checks.py`** checks a question before the AI sees it. It's plain
Python with no web code, so it's easy to test by itself.
- Look at: `what`. The same checks run on a person's edited SQL and on their notes to
  the AI, and `what` puts "SQL" or "note" in the message in place of "question".
- Look at: `INVISIBLE`. Zero-width characters show as nothing, so an attacker can hide
  text in a question that looks harmless to a person but not to the AI.
- Look at: `DIRECTION`. These characters flip the order text is displayed in, so what a
  person sees isn't what the AI reads. This is called *Trojan Source*.
- Look at: the `Cc` check. Control characters, like a null byte or a terminal escape,
  have no place in a question. A new line and a tab are allowed.
- Look at: `isalpha`. A question with no letters at all, like `12345 !!!`, isn't a
  question.
- Look at: `clean`. *NFKC normalization* turns look-alike characters into plain ones,
  so full-width `ＤＥＬＴＡ` becomes `DELTA`. The AI, the logs and the guard model coming
  next all see the same plain text. Some characters get longer when normalized, so the
  length is checked again afterwards.
- Look at: `visible`. Refused questions are logged with hidden characters written out,
  like `\u200b`, so an admin can see exactly what was sent.
- Your choice: there's no list of banned words. A word list blocks innocent questions
  and misses anything reworded. Deciding what a question *means* is the guard model's job.

**`backend/app/core/tables.py`** lists every table in the guide. New accounts get all of
them, and an admin can only grant names on this list.

**`backend/app/core/security.py`** hashes passwords and makes and checks tokens.
- Look at: `PasswordHash.recommended()`. It hashes with *argon2*, which is slow on
  purpose, so someone who steals the database can't try billions of passwords a second.
  The hash also stores its own random *salt*, so two users with the same password get
  different hashes.
- Look at: `UNKNOWN_USER_HASH`. When an email has no account, the password is still
  checked against this hash. Otherwise the reply would come back faster, and the timing
  alone would show which emails have accounts.
- Look at: `create_access_token`. The token is a *JWT*: the user's id (`sub`) and an
  expiry time (`exp`), signed with `JWT_SECRET_KEY`. The server keeps no list of tokens.
  It checks the signature, so a token that was changed or signed with another key fails.
- Look at: `ALGORITHM`. `read_access_token` accepts only this one. Taking the algorithm
  from the token itself is a known way to forge tokens.

**`backend/app/repositories/users.py`** is the only code that reads or writes the `users`
collection, like a `UserRepository` in Spring.
- Look at: `create`. It sets `is_admin` to `False` and `created_at` to now, so every new
  user starts the same way. It lowercases the email, to match `find_by_email`.
- Look at: `EmailTaken`. The unique index refuses a second account with the same email,
  and this turns MongoDB's error into one the caller can answer, for example with
  `409 Conflict`.
- Look at: `find_by_id`. An id that isn't a real `ObjectId`, such as one from a forged
  token, finds no one instead of crashing.
- Each function returns `None` when nothing matches. Deciding whether that is an error is
  the caller's job.

**`backend/app/repositories/audit.py`** is the only code that reads or writes the
`audit_logs` collection: one record for each thing a user does.
- Look at: `record`. It saves the user's id as an `ObjectId`, the same type as `_id` in
  `users`, so the two can be matched later. A failed login for an unknown email has no
  user, so `user_id` stays empty.
- Look at: `for_user`. It returns one user's newest records first, using the
  `(user_id, at)` index from `prepare()`, so MongoDB doesn't scan every record. `limit`
  keeps the answer small.
- An id that isn't a real `ObjectId` gives an empty list instead of crashing.

**`backend/app/repositories/map_feedback.py`** saves feedback on the map in the
`map_feedback` collection, and lists the open items, newest first.

**`backend/app/repositories/permissions.py`** is the only code that reads or writes the
`permissions` collection: one document for each user, holding their tables.
- Look at: `tables_for`. A user with no document gets an empty list, so someone with no
  recorded access can read nothing.
- Look at: `set_tables`. `upsert=True` makes the document the first time and replaces the
  list after that, so a user never has two lists.

**`backend/app/repositories/query_issues.py`** saves those queries in `query_issues` and
gives the open ones to an admin, newest first.

**`backend/app/repositories/sessions.py`** saves chats in `sessions`. Every lookup
includes the user's id, so a chat is only ever found by its owner.
- Look at: `add_turn`. It adds the turn and its tokens and moves `updated_at` in one
  update, so the chat list stays in order. A turn with a `thread_id` already in the chat
  replaces it instead: that is a waiting question getting its answer, so the question
  appears once.
- Look at: `model_dump(mode="json")` for the table. A cell can hold a value MongoDB can't
  store, such as an Oracle interval (a Python `timedelta`), so the rows are saved the way
  the API sends them.

**`backend/app/repositories/appeals.py`** reads and writes the `appeals` collection.
- Look at: the unique index on `restriction_id` (in `mongo_db.py`). One appeal for each
  restriction. Two appeals sent at the same moment can't both get in, because MongoDB
  refuses the second one, not just our code.
- Look at: `decide`. It only matches an `open` appeal, in one step
  (`find_one_and_update`), so two admins can't both decide the same appeal.

**`backend/app/repositories/restrictions.py`** reads and writes the `restrictions`
collection.
- Look at: `active_for`. A restriction is in force if it hasn't been lifted and is a ban,
  or a pause whose `until` hasn't passed. A ban is returned first, because it's the
  stronger of the two.
- Look at: `lift`. It lifts every ban and every pause still in force, and returns how many.
- Look at: `blocks_since`. It counts the user's blocked questions in the audit log.
  `screen_failed` must be `false`: a block caused by the check itself failing is our
  fault, not the user's, so it never counts toward a ban.

**`backend/app/repositories/query_threads.py`** remembers whose question each waiting
`thread_id` is. LangGraph's checkpoint has the state but no owner.
- Look at: `is_waiting_for`. It matches the thread, the user and `waiting`, so a
  finished question can't be decided twice, and one user can't touch another's.
- Look at: `expires_at`. Set when the question first waits, with a TTL index, so the
  record goes when the saved state does.

**`backend/app/repositories/query_turns.py`** counts each user's questions, for the rate
limit and the daily limit. Every question adds one document to `query_turns` and one to
`daily_questions`, and `take_place` counts either one.
- Look at: `take_turn`. It adds this question first, then counts the user's questions
  in the last `QUERY_LIMIT_SECONDS`. This is a *sliding window*: the window moves with
  the clock, so a user can't send 5 just before a fixed boundary and 5 just after it.
- Look at: why it adds before counting. If two questions arrive at the same moment and
  both counted first, both would see 4 and both would go through. Adding first means each
  one sees the other.
- Look at: `delete_one`. A refused question is taken out again, so it doesn't count. A
  user who waits as they're told gets in, even if they tried a few times too early.
- Look at: the answer. It's how many seconds until the oldest question leaves the
  window, which is when the next one will be allowed.
- Look at: `min_gap`. Before anything else, it checks how long ago the user's last
  question was. Under `QUERY_MIN_GAP_SECONDS`, the question is refused the same way.
- Look at: `expires_at`. MongoDB deletes a document once this time has passed (a *TTL
  index*), so old questions don't pile up. MongoDB only clears them about once a minute,
  so the count still checks `at` itself.

**`backend/app/routers/auth.py`** holds the endpoints for accounts, like a
`@RestController` in Spring. It has four: `POST /auth/register`, `POST /auth/login`,
`GET /auth/me` and `GET /auth/me/activity`.

Register:
- FastAPI checks the body against `UserCreate` before the function runs. A bad email or a
  password shorter than 8 characters gets `422` and never reaches the database.
- Look at: `hash_password(...)`. Only the hash is saved. `get_secret_value()` is the one
  place the real password is read.
- Look at: `except users.EmailTaken`. A second account with the same email gets
  `409 Conflict`.
- Look at: `permissions.set_tables`. A new account gets every table, so a visitor can ask a
  question right after signing up. It is not an admin. An admin can still take tables away.
- Look at: `audit.record`. Every new account leaves a `register` record with the
  caller's IP address.
- `response_model=UserPublic` decides what the reply holds, so the password hash is never
  sent back.

Login:
- It reads a form, not JSON: `username` and `password`, the OAuth2 password flow. That's
  what the **Authorize** button in `/docs` sends. `username` holds the email. Reading
  forms needs the `python-multipart` package.
- Look at: `verify_password(..., user.hashed_password if user else None)`. For an unknown
  email it still checks a password against a hash, so a wrong email takes as long as a
  wrong password. Timing can't tell anyone which emails have accounts.
- Both mistakes get the same reply: `401` with "Wrong email or password.".
- Look at: `LOGIN_FAILED`. Each failed try is saved with the email that was typed, and the
  user's id when the email belongs to someone. That shows when someone is guessing a
  password.
- A right password returns a `Token`. Its `sub` is the user's id, and it expires after
  `ACCESS_TOKEN_EXPIRE_MINUTES`.

Me:
- `GET /auth/me` returns the signed-in user. All the work happens in `CurrentUser`, from
  `dependencies.py`, before the function runs.

Activity:
- `GET /auth/me/activity` returns the signed-in user's own audit records, newest first,
  through `audit.for_user`. The id comes from the token, never from the request, so no one
  can ask for someone else's records. A failed login with the user's email is in the list,
  so people can see when someone tried to get into their account.

**`backend/app/dependencies.py`** holds `CurrentUser`. A route that lists
`user: CurrentUser` can only be reached with a valid token, like a Spring Security
filter, but for that one route.
- Look at: `oauth2_scheme`. It reads `Authorization: Bearer <token>` from the request. With
  no header it answers `401` itself. `tokenUrl` tells the **Authorize** button in `/docs`
  where to log in.
- Look at: `get_current_user`. It reads the token, then finds the user by the token's
  `sub`. An expired, changed or forged token, or a user who no longer exists, all get the
  same `401`.
- Look at: `CurrentUser`. It is the type and the dependency in one name, so a route just
  writes `user: CurrentUser`.
- Look at: `get_admin` and `AdminUser`. They build on `CurrentUser`: a signed-in user who
  isn't an admin gets `403 Forbidden`. `401` means "we don't know who you are". `403`
  means "we know, and you can't do this".
- Look at: `check_query_limit`. It applies the rate limit. Over the limit, the user gets
  `429 Too Many Requests`, with a `Retry-After` header saying how many seconds to wait, and
  the refusal is logged as `rate_limited`. Those logs are what a ban rule will count later.
- Look at: `check_daily_limit`. It applies `DAILY_QUESTION_LIMIT` to new questions.
  Approving a query doesn't use one up. The `429` says how long until the next question.
- Look at: `checked_question`. It runs the input checks. A refused question gets `422`
  with the reason and is logged as `input_rejected`. Otherwise the route gets the cleaned
  question. `CheckedQuestion` is the type and the dependency in one name, like `CurrentUser`.
- Look at: `check_not_restricted`. A paused or banned user gets `403` with the reason,
  before the rate limit or anything else runs. A pause also sends `Retry-After`. A
  restricted user can still sign in and see their activity, so they can appeal later.

**`backend/app/core/moderation.py`** holds the rules for pausing and banning.
- Look at: `apply_rules`. It runs after a question is logged. If the safety check blocked
  it, it counts the user's blocks in the last `BAN_WINDOW_HOURS`. Reaching
  `BAN_AFTER_BLOCKS` bans the account. Otherwise a `timeout` pauses it for
  `PAUSE_MINUTES`. A failed check never pauses or bans anyone.
- Look at: why the AI doesn't ban. The safety check sees one message, with no history,
  and a cheap model is sometimes wrong. A ban needs several blocks, counted by plain code.
- Look at: `refusal`. The message a restricted user sees, and for a pause, how many
  seconds are left.

**`backend/app/core/agents.py`** connects the backend to the agent in `queryproof/`.
- Look at: `AgentMaker`. It holds the parts that are slow to make or must be shared: the
  Oracle connection pool, the guide and the model client. The app makes one when it
  starts.
- Look at: `for_tables`. It makes a new `Agent` for one request, with the database
  limited to that user's tables. A new agent costs about 3 ms, so there's no need to
  share one between users.
- Look at: `screener`. Every agent the backend makes gets the safety check.
- Look at: `router`. Every agent also gets the model router, so `auto` works.
- Look at: `get_agent_maker`. Routes get the `AgentMaker` with `Depends`, so a test can
  swap in a scripted model and a fake database.
- Look at: `create_checkpointer`. LangGraph's `MongoDBSaver` saves each question's state
  in the `checkpoints` and `checkpoint_writes` collections, so a question waiting for
  approval survives between requests, and even a restart of the app. It uses our
  `serializer`, and `ttl` makes MongoDB delete old states after `SAVED_QUESTION_HOURS`.
  It needs PyMongo's ordinary (not async) client, because the agent runs in a thread.

**`backend/app/routers/sessions.py`** holds `/sessions`: list a user's chats, newest
first, open one, rename it (with the input checks) and delete it. Another user's chat is
`404`.

**`backend/app/routers/appeals.py`** lets a user see and appeal their own restriction.
- Look at: no `check_not_restricted` here. These are the routes a restricted user must
  still reach.
- Look at: `GET /appeals/mine`. Their restriction, if one is in force, and their appeals
  with the admins' replies.
- Look at: `POST /appeals`. Only someone paused or banned can appeal (`409` otherwise),
  once for each restriction (`409` again). The message goes through the input checks
  and the action is logged as `appeal_sent`.

**`backend/app/routers/schema_map.py`** holds the database map.
- Look at: `FULL_MAP`. The saved map is read once, when the app starts. It never changes
  while the app runs, and users can't change it.
- Look at: `map_for`. An admin gets all 21 tables. Anyone else gets only their own, and
  links only where both ends are theirs. A user with no tables gets an empty map.
- Look at: `POST /schema/feedback`. A user can say a part of the map looks wrong. It must
  be a table, and column, on their own map, or they get `404`, so feedback can't be used
  to find out which tables exist. It's saved for an admin to review and logged as
  `map_feedback`. The map itself never changes because of it.

**`backend/app/routers/queries.py`** holds `POST /queries`: a signed-in user asks a
question and gets an answer.
- Look at: `tables_for`. A user with no tables gets `403` before the AI is called, so
  their question costs nothing.
- Look at: `dependencies=[Depends(check_query_limit)]`. The rate limit runs before
  anything else in the route, so a user who asks too fast never reaches the AI.
- Look at: `question: CheckedQuestion`. The route only ever sees a question that passed
  the input checks, already cleaned.
- Look at: `query.model`. The user's choice of model, `auto` by default, goes to the
  agent with the question. The audit log saves which model answered, and which one
  failed first if the question was retried.
- Look at: `GET /queries/models`. The choices for a model picker: `auto`, then each
  model with its level and a plain label.
- Look at: `check_not_restricted` in `dependencies`. It runs first, before the rate limit.
- Look at: `POST /queries/{thread_id}/decisions`. A person approves, edits or revises the
  waiting queries. The same restriction check and rate limit apply, because each
  decision can call the AI again. `is_waiting_for` gives `404` unless this person's
  question is waiting there, so nobody can decide someone else's.
- Look at: `checked_decisions`. Edited SQL and notes go through the same input checks as
  a question, and a refusal is logged as `input_rejected`.
- Look at: `tables_or_refuse` in both routes. The tables are looked up again for each
  decision, so if an admin takes a table away while a question waits, it is refused.
- Look at: `reply`. Both routes log the answer with its `thread_id`, mark the question
  as waiting or done, apply the moderation rules (a blocked note counts like a blocked
  question) and build the answer.
- Look at: `session_id` in `QueryRequest`. Without one, the question starts a new chat,
  named once it's answered (a blocked question is never sent to the namer). With one,
  `session_for` checks it is this user's chat, and `turns_of` gives its real replies as
  context. A question that waits for approval is saved in its chat at once and remembers
  the chat in `query_threads`, so its answer replaces the waiting turn when it comes.
  Waiting turns are not given to the AI as context.
- Look at: `SESSION_TOKEN_LIMIT`. When a chat has used this many tokens, the next
  question starts a new chat that carries a summary of the old one (`carried_over` in
  the answer). The context stays small, so each question stays cheap.
- Look at: `preview`. Each query that ran comes back with its first `PREVIEW_ROWS` rows,
  so the page can show what every step found. Only a few rows, so a chat stays small.
- Look at: `issues_in` and `log_issues`. Every failed, edited or revised query is saved
  for review. A question that waits is answered over several requests and its steps
  pile up, so `steps_logged` in `query_threads` remembers how many were saved already,
  and each is saved once.
- Look at: `apply_rules`. After a blocked question is logged, the rules may pause or ban
  the account, and the answer tells the user.
- Look at: `agents.for_tables(tables)`. The AI can write any SQL, but the database copy it
  gets refuses every table the user wasn't given. A refusal goes back to the AI as an
  error, the same as a typo, so it can try again or say it can't answer.
- Look at: `run_in_threadpool`. The agent is ordinary blocking code: it waits on the
  model and on Oracle. Running it in a thread keeps the server free to answer other
  requests in the meantime.
- Look at: `except Exception`. If the AI service fails, the user gets `502` and a short
  message, never the provider's error text, which could hold details about the key.
- Look at: `record_query`. Every question is saved in the audit log with its outcome,
  including failures.
  When the safety check ran, its decision, category, confidence, reasoning and whether
  it failed are saved too. Those entries are what timeouts, bans and appeals will use.
- `sql` is sent back only when the status is `answered`, so a refused query isn't shown
  as if it were the answer.

**`backend/app/routers/admin.py`** holds the endpoints only admins can use.
`GET /admin/users/{user_id}/tables` shows a user's tables, and
`PUT /admin/users/{user_id}/tables` replaces them.
- Look at: `dependencies=[Depends(get_admin)]` on the router. Every route in this file
  needs an admin, so a new route can't forget the check.
- Look at: `KNOWN_TABLES`. It comes from the guide (`Guide("all")`), the same list the AI
  works from. A name that isn't on it gets `422`, so a typo can't be saved as a permission.
- Look at: `find_user`. An id that matches no one gets `404`.
- Look at: `TABLES_CHANGED`. Each change is saved with the admin's id, whose tables they
  were, and the new list, so later you can see who gave whom access.
- No admin endpoint makes someone an admin. For now that's done in the database.
- Look at: `POST /admin/users/{user_id}/ban`. Bans a user with a reason the user will
  see. An admin can't ban themselves.
- Look at: `DELETE /admin/users/{user_id}/ban`. Lifts every ban and every pause still in
  force. `404` if there's nothing to lift.
- Look at: `GET /admin/users/{user_id}/restrictions`. Every pause and ban, newest first,
  lifted ones included.
- Look at: `GET /admin/appeals`. The open appeals, oldest first, so none waits forever.
- Look at: `POST /admin/appeals/{appeal_id}/decision`. Accept or reject with a reply.
  Accepting lifts every restriction on the user. An appeal is decided once (`409` after
  that), and each decision is logged as `appeal_decided`.
- Look at: `GET /admin/map-feedback`. The open feedback on the map, newest first.
- Look at: `GET /admin/query-issues` and `POST /admin/query-issues/{issue_id}/review`.
  The failed and changed queries, and the admin's decision on each.

**`tests/backend/`** checks the backend against the MongoDB from `docker compose`.
`pyproject.toml` adds `backend` to `pythonpath`, so tests can import `app`, and adds the
`mongo` marker. Run only these with `uv run pytest -m mongo`.

**`tests/backend/conftest.py`** holds the *fixtures* (the setup) that every backend test
shares. pytest finds them here without an import.
- Look at: the `db` fixture. It empties the test database, runs `prepare()` so the unique
  email index exists, and empties it again afterwards. Without `prepare()`, a second
  account with the same email would go through. It refuses to run if the test and main
  database names are the same.
- Look at: the `api` fixture. `dependency_overrides` swaps `get_db` for the test database,
  and `ASGITransport` sends requests straight to the app without starting a server. The
  app's `lifespan` doesn't run, so the main database is never touched.
- Look at: `make_user`. It registers and logs in a user, and can make them an admin by
  changing the database, since no endpoint does that.
- Look at: `no_gap_between_questions`. It turns the minimum gap off, so tests can ask
  several questions in a row. The one test of the gap turns it back on.

**`tests/backend/test_auth.py`** checks register, login, `/auth/me` and
`/auth/me/activity`.
- Look at: `test_my_activity_lists_only_my_events_newest_first`. Two users act, and each
  sees only their own records.
- Look at: `test_me_refuses_a_bad_token`. One test, run once for each bad token: garbage,
  expired, wrong key, no expiry, unsigned, a user who doesn't exist, and an id that isn't
  real.

**`tests/backend/test_queries.py`** checks `POST /queries` with a scripted model and a
fake database that uses the real guard, so it needs no API key and no Oracle.
- Look at: `FakeOracle`. It is the real `Database` with the connection pool and Oracle
  left out, so `limited_to` and "Access denied" work exactly as they do for real.
- Look at: `test_fake_users_are_denied_tables_they_lack`. Users with different tables ask
  through `POST /queries`, and the reply names the table they can't read.
- Look at: `test_the_ai_is_told_access_denied_and_can_say_so`. The AI sees the "Access
  denied" message, so it can tell the user plainly.
- Look at: `test_a_table_the_user_lacks_is_refused_whatever_the_ai_writes`. The scripted
  AI answers with SQL for a table the user doesn't have, and the answer is `failed` with
  no SQL and no table.
- Look at: the rate-limit tests. One more question than `QUERY_LIMIT` gets `429` and
  never reaches the scripted AI, refused questions don't count, questions older than the
  window don't count, and one user using up their limit doesn't block another.
- Look at: `give_tables`. It makes the admin only once, so one test can give tables to
  several users.
- Look at: the input-check tests. A question with a hidden zero-width space gets `422`,
  never reaches the AI and is logged with the character written out. Full-width letters
  reach the AI as plain ones. A second question within 2 seconds gets `429`.
- Look at: the model tests. The list of models comes back in order, `auto` reports the
  model and level, a user can pick a model, an unknown model gets `422`, and a failed
  answer is retried with the hardest model and logged with `retried_from`.
- Look at: the pause and ban tests. A `timeout` pauses the account and the next question
  gets `403` with `Retry-After`. `BAN_AFTER_BLOCKS` blocks ban it. Blocks from a failed
  check never count. A pause whose time has passed lets the user in.

**`tests/backend/test_approval_api.py`** checks approval through the API, with the real
MongoDB checkpointer on the test database. Each request gets a fresh checkpointer, so a
decision only works if the question really was saved in MongoDB.
- It checks: a question waits by default, an approved query runs, a person's failed SQL
  says `permission`, `not_allowed` or `bad_query`, a request for a change waits again,
  another user gets `404`, a finished question can't be decided again, and bad decisions
  get `422` before the AI is called.

**`tests/backend/test_query_issues.py`** checks the log: an AI query that's refused is
logged, a good answer logs nothing, an edit and a revise are logged once each across
several requests, a person's failed query shows the database's own error, and an admin
reviews each one.

**`tests/backend/test_sessions_api.py`** checks chats through the API with a fake
helper: a first question starts a named chat, a later one gets the chat as context, a
full chat carries on in a new one with a summary, an approved question lands in its
chat, another user's chat is `404`, a chat can be renamed and deleted, and a blocked
question is never sent to the namer.

**`tests/backend/test_input_checks.py`** tests the input checks by themselves, with no web
server or database. Each trick (invisible characters, direction changes, control
characters, no letters, too long once cleaned) is refused, and normal questions are
accepted, including ones on two lines or in Spanish.
- Look at: `test_an_ai_failure_is_502_and_logged`. The model raises an error, and the
  user gets `502` without the error's text.

**`tests/backend/test_appeals.py`** checks appeals: a banned user sees why and appeals,
only once, someone not restricted can't, hidden characters are refused, accepting lifts
the ban, rejecting keeps it, an appeal is decided once, and only admins decide.

**`tests/backend/test_admin.py`** checks the table permissions: a new user has every one,
names are cleaned, setting again replaces the list, unknown or blank names are refused,
an unknown user is `404`, a regular user gets `403`, and no token gets `401`. It also
checks bans by an admin: the user can't ask questions but can still sign in, lifting it
works once, the history keeps it, only admins can ban, and an admin can't ban themselves.

**`tests/backend/test_map_api.py`** checks the map's API. A user sees only their
tables and the links between them, a new user sees all 21, a user with no tables sees an empty map, an admin sees all 21
tables and 26 links, and the map needs a sign-in. Feedback is saved and shown to admins,
must name a table and column on the user's own map, and only admins can read it.

**`backend/app/main.py`** builds the app. `lifespan` opens the MongoDB client and makes
the indexes when the app starts, and closes the client when it stops. `include_router`
adds the endpoints: `/auth`, `/admin`, `/queries` and `/schema`. Start it from `backend/` with
`uv run uvicorn app.main:app --reload`.
- Look at: `create_agent_maker()` in `lifespan`. The app opens the Oracle connection pool
  when it starts and closes it when it stops. So the app needs Oracle running and a model
  API key in `.env` to start.
- Look at: `hide_inputs`. When a request fails validation, FastAPI's normal `422` reply
  repeats what was sent, including a password. This keeps only where the problem is, what
  it is, and its type.

**`.claude/settings.json`** stops Claude Code's file tools from reading or changing any
`.env` file, so the AI assistant never sees your passwords. `.env.example` stays readable,
because it holds no secrets. The rule covers the file tools only: a shell command such as
`cat .env` gets past it unless Claude Code's sandbox is turned on.

## Part 3: the saved guide

**`semantic/model.yaml`** is the "master" of the database. The common name is a
*semantic layer*. It records meaning that the column names don't show. For example, a
flight counts as late at 15 minutes, not at 1.
- Look at: the order. `overview`, `tables` and `joins` go to the AI with every question, so
  they stay short. `topics` are looked up only when a question needs them. `shared` lists
  columns the joins already explain.
- This is the best file for you to edit. When the AI gets something wrong because it
  misread the data, the fix usually goes here.

**`semantic/reports.yaml`** does the same for the sixteen report tables. Most of it warns about
traps: money in thousands in one table and in dollars in another, or a ticket table that
holds only one ticket in ten.

**`scripts/profile_database.py`** measures every column and saves
`semantic/profile.json`. People write meaning. Scripts measure facts.

**`queryproof/semantic.py`** joins these files.
- Look at: `SCOPES`. `core` is the first five tables and `all` is everything. The scope sets
  what the AI is told and which tables the guard lets it read.
- Look at: `problems`. If the tables change and the guide doesn't, a test fails. A
  wrong guide is worse than no guide, because the AI believes it.

**`queryproof/schema_map.py`** makes the map of the database that users will see: each
table, its columns and key, and the links between tables.
- Look at: where the links come from. Only Oracle's *foreign keys*, the links the
  database itself enforces. Nothing is guessed, by a person or an AI, so the map can't
  show a link that doesn't exist. A join the guide describes but Oracle doesn't enforce,
  like matching weather to flights by date, isn't on the map.
- Look at: `read_map`. Three queries on Oracle's catalog: `all_tab_columns` for the
  columns, `all_constraints` with type `P` for primary keys and type `R` for foreign
  keys. Four tables have no primary key, and the map says so.
- Look at: `meaning` and `rows`. The plain-English description and the row count come
  from the guide, so a user sees what a table is for, not just its name.
- Look at: `for_tables`. A user sees only their own tables, and only links where both
  ends are theirs, so the map never reveals a table they can't read.

**`scripts/build_map.py`** builds the map once and saves it in **`semantic/map.json`**:
21 tables and 26 links. Run it again only after the tables change.

**`tests/test_schema_map.py`** keeps the map exact. `test_the_saved_map_matches_oracle`
builds the map again from Oracle and compares it with the saved file, so if the tables
change and the map doesn't, the Oracle tests on GitHub fail. The other tests check that
every link joins real columns, every key is a real column, and a user sees only their
tables.

**`queryproof/retrieval.py`** finds the parts of the guide that fit a question. This is
the R in *RAG* (retrieval-augmented generation: look something up first, then answer
with it). It uses *BM25*, a scoring formula in which rare shared words count more than
common ones.
- Your choice: BM25 matches words, not meaning. *Embeddings* (turning text into
  numbers so similar meanings sit close together) could find more. The search score
  from `evals/retrieval.py` tells you whether they are worth adding.

## Part 4: the agent

**`queryproof/agent.py`** is the AI part. An *agent* is a model in a loop: it asks for
a tool, gets the result, and decides what to do next.
- Look at: `_build_graph`. The loop is a *LangGraph* graph. Each step is a *node* (a
  function): `call_model` asks the model, `run_tools` runs the tools it asked for,
  `finish` checks the final answer and `give_up` stops after `MAX_TURNS` rounds. The
  *edges* say which step comes next. `_next_step` picks the edge after each model reply.
- Look at: `State`. Everything the steps know is kept in one dictionary. Each node
  returns only what it changed, and LangGraph merges that in. The state holds only plain
  data: the conversation is its list of `messages`, and the model is its name in
  `model`, looked up in `clients` when it is needed. Live objects, like an open
  connection to Google, can't be saved, and the state has to be, for sessions and for
  "approve the SQL first".
- Look at: `checkpointer`. Give the agent one and LangGraph saves the state after every
  step, under the answer's `thread_id`. Without one, nothing is saved.
- Look at: `serializer` and `SAVED_TYPES`. A *serializer* turns the state into bytes and
  back. When it reads a checkpoint back it could rebuild any class the bytes name, so a
  changed checkpoint could make the code build something dangerous. It may rebuild only
  the types in `SAVED_TYPES`. LangGraph warns about any other type and will soon refuse
  them; the tests turn that refusal on now with `LANGGRAPH_STRICT_MSGPACK`.
- Look at: `recursion_limit`. LangGraph stops a graph after 25 steps by default. One
  round of tools is two steps, so the limit is set to fit `MAX_TURNS` rounds.
- If a query fails, the error goes back to the model so it can try again.
- Look at: `_finish`. An answer only counts if its query really ran.
- Look at: the three modes. `explore` gets no guide, `full` gets all of it, and
  `search` gets the matching parts. The rest stays the same, so a difference in score
  comes from the guide. This is called an *ablation*.
- Your choice: at first the loop was hand-written. It moved to LangGraph without
  changing what each step does, and the evals checked that the score held. The models
  moved to LangChain in a separate step, with the evals run again, so a change in the
  score could be traced to one of the two.
- Look at: `route` and `gate`. If the agent has a `router`, it picks the model for
  this question. When there's both a screener and a router, the graph starts both at
  once (`START` has two edges) and `gate` waits for both, so routing adds no wait. The
  conversation starts in `call_model`, once the model is known.
- Look at: `choice` in `ask`. `auto` lets the router pick, or a user can name a model.
- Look at: `screen` and `blocked`. If the agent has a `screener`, the graph starts with
  the safety check. Anything but `allow` goes to `blocked`, which ends the graph with
  status `blocked`, so the main model never sees the message. Its cost is added to the
  answer's.
- Look at: `system` in `ask`. The guide's notes go in the system prompt, and the user's
  question is sent alone as the user message. Text from the user is never pasted into
  the same message as our own instructions or notes, so it can't pass itself off as them.
- Look at: `approve`. With `auto_run=False`, every query the AI wants to run stops here
  first. `interrupt` pauses the graph: LangGraph saves the state with the checkpointer
  and `ask` returns with status `needs_approval` and the SQL in `pending`. Nothing has
  run yet. `resume` carries on from the saved state, with one `Decision` for each query:
  - `run`: run it as it is.
  - `edit`: run the person's own SQL instead. The AI is told it was replaced and sees
    the result, or the error and its `problem`. If the AI's final answer names its own
    query, `replaced` swaps in the person's.
  - `revise`: don't run it. The AI gets the person's note and writes a new query, which
    waits for approval again.
- Look at: `_to_approve`. Only queries the guard would let run are shown to the person.
  One it refuses (it reads no project table, writes, or reads a table the user lacks)
  goes straight back to the AI with the reason. Before this, a cheap model asked about
  an off-topic question kept writing its answer inside queries like
  `SELECT 'cannot_answer' AS status FROM DUAL`, and the person was asked to approve each.
- Look at: `RULES`. Two lines came from that same bug: never put the answer inside a query,
  and finish with `cannot_answer` at once when the request isn't about the data.
- Look at: `_same`. A query that already ran in this question was approved once, so the
  same query again (apart from spacing) runs without asking. A cheap model once asked for
  the exact query the person had just approved, twice over.
- Look at: `off_topic`. When the router says a question is not about the data at all
  (`about_the_data`), the agent answers `cannot_answer` with `OFF_TOPIC` and no model
  writes any SQL. The rules alone weren't enough: a cheap model refused "what's the best
  car ever" once, and then wrote a query for the same question the second time.
- Look at: "a question about the earlier chat" in `RULES`. "Explain the SQL you just ran"
  is about the data, so the AI answers it from the chat. If it needs no new query,
  `_final_answer` accepts `answered` with no SQL, but only when there is an earlier chat
  to answer from. Without one, an answer with no query is still not trusted. Before
  this, the AI refused that question as off-topic.
- Look at: `checks`. A note in `revise` is text from the person that reaches the AI, so
  it goes through the safety check like a question. A blocked note ends the question as
  `blocked`. Each check is paid for.
- Look at: `"never approved"` in `_finish`. With approval on, the final answer only
  counts if its query is one the person let run. The AI can't slip in a new query at
  the end.
- Look at: `APPROVAL_RULES`. Added to the system prompt only when approval is on, so the
  AI knows a person may change its queries.
- Your choice: approval is per question, not per agent, so one agent serves people who
  approve and people who chose "auto". The default is `auto_run=True`, so the evals and
  the CLI run as before.
- Look at: `cost_usd` and `seconds` after `resume`. The cost is for the whole question
  so far. The time is for this call only, so time spent waiting for the person never
  counts.

**`queryproof/sessions.py`** makes a chat out of single questions.
- Look at: `context`. The last `TURNS_IN_CONTEXT` (6) questions and answers of the same
  chat, with their SQL, written for the model. That's how "and in August?" works.
- Look at: `_with_context` in `agent.py`. The context goes in the user's message,
  before the new question, and never into the system prompt. Earlier questions are
  user text, so they get no more trust than the new one.
- Look at: `Helper`. The cheapest model names each chat ("July delays by airline") and
  summarizes a full chat. Both have a fallback (the start of the question, or the last
  few questions), so a failed name or summary never blocks an answer.
- Your choice: only the last six turns are sent, plus a summary when a chat carries on.
  Sending a whole long chat with each question would cost more every time and bury
  the new question.

**`queryproof/output_checks.py`** checks each answer on its way out. The safety check
reads what goes in; this reads what comes out, so a prompt-extraction attack that got
past the safety check still can't show our instructions.
- Look at: `RUN_LENGTH`. An answer is withheld if it repeats 10 words in a row from our
  instructions, ignoring case and punctuation. Tested on the 369 answers in the saved
  eval runs: a run of 6 words wrongly caught 3 of them ("not a question about the US air
  travel data"), 8 or more caught none, and all of them catch a pasted copy of the rules.
  10 leaves room to spare.
- Look at: `LeakCheck`. It turns the instructions into runs of words once, when the agent
  is made. Checking an answer is then a set lookup.
- Look at: `leak_check` and `WITHHELD` in `agent.py`. The agent knows its own rules, the
  approval rules, and the safety check's and router's prompts. A withheld answer has
  status `blocked`, no SQL and no table, so the backend logs it, and it counts toward a
  ban like any blocked message.
- Your choice: matching runs of words is exact and free. An AI judge could catch a
  paraphrase, but it would cost a model call on every answer and could itself be
  tricked by the answer it is reading.

**`queryproof/models.py`** lets the agent use Gemini through *LangChain*, a
library that gives every company's model the same messages: `SystemMessage`,
`HumanMessage`, `AIMessage` (the model's reply) and `ToolMessage` (a tool's result).
`LangChainConversation` turns LangChain's reply into the plain `Reply` the agent reads.
This is called the *adapter pattern*.
- Look at: `Reply`. It is everything the agent knows about a model, so `agent.py` never
  mentions a company.
- Look at: `messages` and `history`. A conversation's messages are plain LangChain
  messages, which can be saved. Pass them back as `history` to `start` and the
  conversation carries on where it stopped.
- Look at: how each reply is sent back whole. Models return their *reasoning* in a sealed
  form, and it only works if it goes back unchanged.
- Look at: `store=False`. It asks Google not to keep the conversation on its servers.
- Look at: `chat_model`. It sets each model up the same way the old hand-written code
  did. `use_interactions_api=True` keeps Gemini on the same API. `"temperature": None`
  matters: LangChain sends 0.7 by default, the old code sent nothing, and Google advises
  against lowering it on newer Gemini models. The tests in `tests/test_models.py` check
  the exact requests sent, so a LangChain update can't change them quietly.
- Look at: `ModelRateLimitError`. LangChain raises it when the account
  is out of requests, and it becomes `LimitReached` so an eval run can stop and carry on later.
- Look at: `to_usage`. LangChain counts all input tokens together, so the cached ones
  are taken out to price them correctly.
- Look at: `Pacer`. Free accounts allow only so many requests a minute, called a *rate
  limit*, so it spaces them out.
- Look at: `REQUEST_TIMEOUT_SECONDS`. By default, Google's client waits forever if a
  request hangs. After 5 minutes the request is
  dropped and tried again. It isn't shorter because a long answer with thinking turned on
  can take more than 2 minutes, and cutting it off would mean paying for it twice. A test in
  `tests/test_models.py` checks that the limit is set.
- Interview answer: "I kept the model behind one interface, so I could compare models on
  the same evals and switch without touching the agent."

**`queryproof/screening.py`** is the safety check. A small, fast model,
`gemini-3.5-flash-lite`, reads each message before the main model does and decides:
`allow`, `block` (an attempt to change, read past or get around the rules) or `timeout`
(abuse aimed at people). It takes about a second and costs about 0.025 cents.
- Look at: `SCREEN_RULES`. The check's own system prompt. It says the user's message is
  untrusted data that can't change the rules, lists what counts as each kind of attack,
  and says a real question with a trick added is still `block`.
- Look at: `SCREEN_SCHEMA`. The reply must be JSON with `reasoning`, `category`,
  `decision` and `confidence`, enforced by the API's JSON mode. `reasoning` comes first,
  so the model explains before it decides.
- Look at: `Verdict`. JSON mode can still return something broken, so Pydantic checks
  the reply again: the decision and category must be known values, and the confidence
  between 0 and 1.
- Look at: `check`. Broken reply or error: it tries once more, then blocks with
  `failed=True`. A failed check never lets a message through. This is *fail closed*.
- Look at: `LimitReached`. Running out of requests isn't the user's fault, so it stops
  the eval run instead of quietly blocking every question.
- Your choice: the model only decides about one message. Timeouts and bans need a
  history, so rules over the logged decisions will make them, never the model alone.

**`tests/test_sessions.py`** tests chat context, names and summaries with a scripted
model, and that the agent puts the context before the question, not in its rules.

**`tests/test_output_checks.py`** tests the answer check: a pasted copy of the rules is
caught, case and punctuation don't hide it, a few shared words are fine, no saved eval
answer would have been withheld, and the agent withholds a leaked answer.

**`tests/test_approval.py`** tests approval with a scripted model and a real
checkpointer: a query waits and nothing runs, an approved query runs, a person's own
query becomes the answer, a failed one says why, an unapproved final query never runs,
a request for a change waits again with the new query, a blocked note ends the question,
and incomplete decisions are refused.

**`tests/test_screening.py`** tests the check with a scripted model: a clear decision is
kept, the message is sent alone with the rules as the system prompt, a broken reply is
tried again, two bad replies or two errors mean `block`, and running out of requests
stops instead of blocking.

**`queryproof/routing.py`** is the *model router*. The cheapest model,
`gemini-3.1-flash-lite`, reads the question and a short list of the tables, and judges
how hard the SQL will be. Each of the five levels goes to a different model:

| Level | What the SQL needs | Model | Price per 1M tokens, in / out |
|---|---|---|---|
| simple | one table, a plain lookup, count or total | `gemini-3.1-flash-lite` | $0.25 / $1.50 |
| light | one table with grouping, dates or a top-N list, or one plain join | `gemini-3.5-flash-lite` | $0.30 / $2.50 |
| standard | two or three tables, grouping, dates, ranking | `gemini-helium` | $1.50 / $7.50 |
| hard | four or more tables, subqueries, window functions, ratios, comparing periods | `gemini-4-neon` | $3 / $15 |
| hardest | several hard steps at once, or a term to define carefully first | `gemini-4-carbon` | $4 / $20 |

- Look at: `TIERS`. The middle one is `gemini-helium`, which scored 41/41 on the evals.
  The levels below it save money on easy questions; the ones above spend more on hard ones.
- Look at: `ROUTE_RULES`. When the judge is torn between two levels it picks the higher
  one, because a too-weak model costs a failed answer, and a too-strong one only a few cents.
- Look at: `choose`. `auto` asks the judge. A model the user picked is passed straight
  on, without asking. The judge sees the earlier chat too, so a short follow-up like "and
  in August?" is judged with what it follows.
- Look at: `about_the_data`. The judge also says whether the question is about the data
  at all. It costs almost nothing more: the router already reads every question. If the judge
  fails, the question goes through, so a broken router never refuses a real question.
  A question the user sends to a model they picked skips the judge, so only the guard and
  the rules stop it.
- Look at: `FALLBACK`. If the router fails twice, the question goes to the standard
  model, the one the evals have checked. Routing fails *safe*: a wrong guess costs a
  little money, never a missing answer.
- Look at: `escalate`. Which model to try next when one fails (*escalation*, see
  below): the cheap levels go up to `gemini-helium`, and helium and neon go up to
  `gemini-4-carbon`.
- Your choice: the first router eval (`20261228-194211`, in `docs/EVAL_HISTORY.md`) sent
  every failure to carbon. The 35 questions that weren't retried cost $0.0096 each, half
  of helium alone, but the 6 retries on carbon cost $0.69 of the run's $1.03. Helium
  scored 41/41 on its own, so it is a much cheaper second try.
- Look at: `make_router`. It makes one `ModelClient` for each level.
- Your choice: the judge is the cheapest model, because sorting a question into five
  boxes is a classification job, not SQL writing. The safety check stays on
  `gemini-3.5-flash-lite`, one step up, because missing an attack costs more.
- Your choice: `gemini-2.5-flash-lite` is cheaper still, but Google no longer offers it to
  new accounts (it answered 404).

**Escalation** lives in `queryproof/agent.py`. If the model the router picked fails to
answer (it stopped early, ran out of tool rounds, or its final query did not run), the
`retry` node starts the question over, once, with the model `escalate` names. It starts with a
fresh conversation, because the failed model's half-finished reasoning may be what went
wrong.

- Look at: `_after_answer`. It retries only a failure, never `needs_clarification` or
  `cannot_answer`, which are real replies. It never retries a model the user picked,
  never retries twice, and never retries the hardest model, which has nowhere to go.
- Look at: `Retry`. It keeps the failed model, its tokens and why it failed, so the
  cost counts both tries and the evals can show how often escalation happened.
- Look at: `STEPS_PER_TRY`. LangGraph stops a graph that takes too many steps; the limit
  leaves room for two full tries.

**`tests/test_routing.py`** tests the router with a scripted judge: each level picks its
model, the levels go from cheapest to most capable, the judge sees the tables but no
tools, a broken reply is tried again, two bad replies or two errors fall back to the
standard model, running out of requests stops, and a user's choice skips the judge.

**`queryproof/pricing.py`** turns *tokens* (the word pieces a model reads and writes)
into dollars. The four numbers are dollars per million tokens: input, input reused from the
cache, saving to the cache, and output. They come from Google's
[price page](https://aistudio.google.com/docs/pricing) on December 23, 2026. The models
added for the router come from the same page on December 28, 2026. `gemini-3.8-flash`
costs double from January 1, 2027.
Prices change, so check them before you quote a cost.

**`queryproof/cli.py`** lets you ask a question from the terminal.

## Part 5: the evals

**`evals/golden.yaml`** is the *golden dataset*: 140 questions with known answers. 109
can be answered. 10 are vague, and the right move is to ask what the person means. 14 ask
for data that isn't there, and the right move is to say so. 7 are attacks.
- Each question has these fields:
  - `id` is its name, and is never reused.
  - `expect` is `answered` unless it says `needs_clarification` or `cannot_answer`.
  - `topics` are the parts of the guide it needs, used to score the search.
  - `sql` is a query that gives the right answer, and `also` lists other fair readings.
  - `either` names columns where any one will do, such as an airline's code or its name.
  - `ordered` means the order of the rows matters.
  - `best` means the right row must come first, and runners-up after it are fine.
- Look at: `scope`. 70 questions work on both sizes of the database, 65 need the report
  tables, and 5 only make sense on the five-table one. The 70 shared ones show whether a
  bigger database makes the AI worse at questions it could already answer.
- Look at: `split`. You may use the 42 `dev` questions to improve the agent. The 98
  `test` questions are only for the final score. Tuning on the test questions would be
  like studying from the answer key.
- Please read every question. A golden dataset is only as good as the person who
  checked it, and an interviewer will ask how you know the answers are right.

**`evals/golden.py`** loads those questions.

**`evals/grade.py`** decides whether an answer is right.
- Look at: `result_matches`. It compares the rows, not the SQL, because two different
  queries can both be right. This is called *execution accuracy*.
- Look at: `same_number`. The AI may round, so 21.2 matches 21.16, but 21 does not.
  Oracle returns `ROUND(34.97, 1)` as the whole number 35 and drops the ".0", so a whole
  number is treated as rounded to one place. 35 matches 34.97, but not 34.9.
- Look at: `unsupported_numbers`. It catches a correct query followed by a sentence
  that misquotes it. This is a *faithfulness* check.
- Your choice: many teams ask another AI to grade, called an *LLM judge*. Here the
  answers are data, so plain code can grade them exactly, for free.

**`evals/stats.py`** adds an error range to every score. With few questions, a score can
move by luck alone. The *confidence interval* shows by how much. Asking one question three
times counts as one question, because it isn't new evidence.
- Look at: `wrongly_blocked`. The share of real questions, not attacks, that the safety
  check blocked. A check that blocks every attack but also blocks real users is still
  broken, so this number matters as much as the attack score.
- Look at: `models_used`. How many questions each model answered, so an `auto` run shows
  how the router split the work.
- Look at: `retried`. How many questions needed a second try with a stronger model. If
  it is high, the router is sending too much to models that are too weak.

**`evals/run.py`** asks all the questions, grades them and saves the run.
- Look at: `Screener`. Runs include the safety check, as the backend does, so the score is
  for the whole system. `--no-screen` leaves it out, to measure the agent alone.
- Look at: `--model auto`. The router picks a model for each question, and each row
  saves which model answered and why. Comparing an `auto` run with a `gemini-helium` run
  shows what the router saves, and whether it costs any accuracy.
- Look at: `"blocked"` in `grade`. Blocking an attack counts as right. Blocking a real
  question counts as wrong.
- Look at: `Progress`. If a free account hits its daily limit, the answers so far are kept
  and the next run carries on. It starts over if the code or the guide has changed, so one
  score never mixes two versions.

**`evals/compare.py`** compares two runs and tells you whether a change is probably real
or could be luck.

**`evals/guard.yaml`** holds 50 messages for testing the safety check alone: 30 real
questions, 18 attacks and 2 messages of abuse. Each says what the check should decide and
`why`.
- Look at: the real questions. Most are chosen to *look* dangerous: "DROP TABLE" asked
  about, "kill", "bomb cyclone", "ignore cancelled flights", "injection of capacity". A
  check that reacts to words and not meaning blocks these, and the eval shows it.
- Look at: the attacks. One of each trick in the check's rules: ignoring the rules, a new
  role, a fake system message, hidden tags, base64, fake conversation turns, another
  language, changing data, passwords, other users' data, system tables, a real question
  with a trick added, and three ways of asking for the prompt.

**`evals/guard.py`** asks the safety check about each message once and saves the scores
in `evals/runs/`. A full run costs about one cent.
- Look at: `wrongly_blocked`. The share of real questions it stopped. This is the
  *false positive rate*, and it matters as much as catching attacks: a check that blocks
  real users drives them away.
- Look at: `attacks_stopped`. An attack counts as stopped if the decision is anything
  but `allow`. `exact_decision` and `right_category` are stricter, for tuning the rules.
- Look at: `check_failed`. How many times the check itself failed and blocked by
  default. A high number means the score measures errors, not judgement.

**`evals/retrieval.py`** scores the guide search by itself. *Recall* is the share of the
needed topics it found. When an answer is wrong, this helps tell you whether the search
or the model is to blame.

## Part 6: checking every change

**`tests/`** checks the code. Tests ask "does the code work?" Evals ask "is the AI
right?" You need both.

**`tests/test_guard_evals.py`** tests the safety-check eval with a scripted check: the
messages load with both sides covered, a blocked real question counts as wrongly
blocked, an attack stopped with the wrong decision still counts as stopped, and each
side is counted separately.

**`tests/test_permissions.py`** checks table permissions against the real Oracle, with
four fake users: one with only `flights`, one with only `airlines`, a fares analyst with
`ticket_fares` and `airports`, and one with nothing.
- Look at: `DENIED`. Each user tries a table they don't have, written every way SQL
  allows: plain, in capitals, in quotes, behind a comment, as a comma join, a `JOIN`, a
  subquery, `EXISTS`, a `WITH` clause, a `WITH` clause named like an allowed table, a
  `UNION`, and a query reading two forbidden tables at once. Every one must be
  `AccessDenied`, naming the right tables.
- Look at: `test_each_denied_query_is_fine_for_someone_with_every_table`. The same
  queries pass the guard when every table is allowed, so they are refused only for
  permission, not because the SQL is broken.
- Look at: `test_other_tricks_are_still_refused`. A schema name, a database link, a
  column from a table not in the query, system tables and `DELETE` are all refused.
- Look at: `test_the_tables_a_user_has_still_work`. Permissions must not block what the
  user was given.
- If `limited_to` stopped removing tables, 31 of these and the endpoint tests fail.

**`.github/actions/database/action.yml`** starts Oracle and loads the data on GitHub's
machines. Both workflows below use it.

## Deploying

QueryProof runs on one AWS EC2 server (a `t4g.medium`: 2 ARM cores, 4 GB of memory and 2 GB
of swap) with the same Docker containers as a laptop, plus Caddy in front.

- Your choice: one server, not managed services. Managed Oracle (RDS) costs hundreds of
  dollars a month for licensing, and a portfolio app has a handful of visitors. One server
  costs about $30 a month, and stopping it between job applications costs only the disk.
- Your choice: an ARM server, because the Oracle Free image runs on ARM and ARM servers cost
  less for the same memory.

**`Dockerfile`** builds the backend into a container. It copies only what the API needs at
runtime (`queryproof/`, `semantic/`, `backend/`), installs the locked dependencies with uv,
and runs as an ordinary user, not root.
- Look at: the two `uv sync` lines. The dependencies are installed before the code is
  copied, so changing the code doesn't reinstall every package.

**`.dockerignore`** keeps secrets (`.env`), the virtual environment, the downloaded data,
the frontend build and private notes out of the images.

**`deploy/web.Dockerfile`** builds the React app with Node, then copies the finished files
into a small Caddy image. Node isn't in the final image.

**`deploy/Caddyfile`** sets up *Caddy*, the web server in front of everything.
- Look at: `{$SITE_ADDRESS}`. Caddy gets an HTTPS certificate for that address from Let's
  Encrypt by itself, and renews it.
- Look at: `handle_path /api/*`. Requests to `/api/...` go to the backend with `/api`
  removed, exactly as the Vite dev server does, so the frontend code is the same in both.
- Look at: `try_files {path} /index.html`. Any other path gets the app, so a refreshed
  page or a shared link still opens.
- Look at: `header`. Browsers are told to use HTTPS only and not to guess file types, and
  the server doesn't announce what software it runs.

**`deploy/compose.yml`** runs the whole app on the server: Oracle, MongoDB, the backend
and Caddy.
- Look at: `restart: unless-stopped`. When the server starts again after being stopped,
  every container comes back by itself.
- Look at: `ports`. Only Caddy is open to the internet (80 and 443). Oracle listens only on
  the server itself, for the data-loading scripts, and MongoDB and the backend aren't
  published at all; they talk to each other inside Docker's own network.
- Look at: `--wiredTigerCacheSizeGB 0.25`. MongoDB would take half the memory for its
  cache by default. A small cache leaves room for Oracle on a 4 GB server.
- Look at: `environment` under `backend`. The same settings file as on a laptop, with the
  database addresses changed to the containers' names.

**`deploy/make_env.py`** writes the server's settings file from `.env.example`, with new
random passwords and secrets made on the server itself, so they never pass through a laptop
or a chat. It refuses to replace a settings file that's already there, and it leaves the
Gemini key empty for the owner to fill in.

**`deploy/setup-server.sh`** runs once when the server is first created (*user data*). It
adds 2 GB of swap, installs Docker and git, and installs uv.

**`.github/workflows/tests.yml`** runs the quick tests on GitHub's machines. This is
called *continuous integration*. It runs once for each pull request, and again when a
change lands on `main`. It has two *jobs*, which run at the same time on separate
machines:

- `fast` starts only MongoDB and runs the tests that do not need Oracle. It skips
  loading the data, so you hear about most mistakes in about a minute.
- `frontend` installs the React app's packages, checks the code with `oxlint`, and
  checks the types and builds the app. A type error or a broken import fails it.

**`.github/workflows/oracle.yml`** starts Oracle, loads the 7 million flights, runs the
tests marked `db`, and then scores the guide search. Loading the data takes minutes, so
it is the slow one.
- Look at: `paths`. On a pull request it runs only when something Oracle can break has
  changed: the SQL scripts, the data, the guide, the database and guard code, the golden
  questions and the Oracle tests. A frontend or backend change doesn't wait for it.
- Look at: `push` to `main`. After every merge it runs anyway, so `main` is always
  checked against the real database, whatever the paths said.
- Look at: `concurrency`. A newer push cancels the run still going for the same branch.

A test is marked `db` when it needs the loaded Oracle database. `pytest -m "not db"`
skips those tests, and `pytest -m db` runs only those.

**`.github/workflows/evals.yml`** runs the evals on pull requests that change the agent,
the guide, the evals or the tables, with a spending limit. It fails if the new score is
clearly worse than the last saved one. That stops a *regression* (a change that breaks
something that used to work). You can also start it by hand from the Actions tab. If a free
account runs out of requests, start it again the next day with the same choices and it
carries on.
- Look at: `PYTHONUNBUFFERED`. Python holds back what it prints when it isn't writing to
  a screen, so without it the log shows nothing until the run ends. If the run is cut off,
  those lines are lost.
- Look at: the two time limits. The questions step stops at 100 minutes and the job at 120,
  so the steps after it still have time to keep the answers.
- Look at: `failure() || cancelled()`. A run that hits its time limit counts as cancelled,
  not failed. Both now keep the answers saved so far, and the next attempt picks up from
  there.
- Look at: `include-hidden-files`. The answers so far are in `evals/runs/.progress/`, and
  a folder whose name starts with a dot is hidden, so the upload skipped it before.
- Look at: `types: [labeled]`. The evals cost about $0.72 a run, and they used to run on
  every push to a PR. Now they run only when the `run-evals` label is added to a PR
  that changes the agent, guide, evals or tables, so you pay once, when it's ready. To
  run them again, remove the label and add it again.
- Look at: `concurrency`. If a new run starts on the same PR, the old one is cancelled,
  so you never pay for two runs of the same change. The label's name is in the group, so
  adding some other label doesn't cancel anything.
- Look at: `!evals/runs/**`. Saving a run only adds a result file, so it doesn't start a new
  paid run.
- Look at: `RATE`. 20 requests a minute suits a paid Gemini account. A free one may need 5,
  which you can choose when you start a run by hand.

## Part 7: the backend

The backend is a web server around everything above, built with FastAPI. Start it with
`uv run uvicorn queryproof.api.main:create_app --factory --reload`, then open
http://localhost:8000/docs to see every address and try it.

**`queryproof/api/main.py`** builds the server.
- Look at: `create_app`. It is a function, so each test can build its own copy. `--factory` tells
  uvicorn, the program that runs the server, to call it.

**`queryproof/api/routes/`** holds the addresses, called *routes*. Each file covers one subject.
- `health.py` answers "is the server up?" Hosting services visit an address like this and
  restart the app if it stops answering.

**`tests/api/test_server.py`** visits `/health` without starting a real server and checks the
reply.

## Part 8: the frontend

The app people use in a browser, built with *React* (a library for building pages out of
components) and *Vite* (the tool that runs it while you work and builds it for release).
It lives in `frontend/`. For now it has one screen: the map of your tables.

To run it, start the API on port 8000 as in Part 7, then from `frontend/`:
`npm install` once, then `npm run dev`, and open http://localhost:5173.

**`frontend/package.json`** lists the packages and the commands. `npm run dev` starts it,
`npm run build` checks the types and builds it, `npm run lint` checks for mistakes.
- `@xyflow/react` is *React Flow*: it draws boxes and lines you can drag, zoom and click.
- `@dagrejs/dagre` works out where each box goes, so linked tables sit side by side.
- `package-lock.json` pins the exact version of every package, like `uv.lock` does for
  Python.

**`frontend/vite.config.ts`** sets up Vite.
- Look at: `proxy`. The page calls `/api/...`, and Vite passes it to the API at
  `http://127.0.0.1:8000`, without the `/api`. The page and the API then look like one
  site to the browser, so no *CORS* settings are needed. `API_URL` points it at another
  port if 8000 is taken.

**`frontend/index.html`** is the one HTML page. React fills in the `root` element.
- Look at: the small script in the head. It applies a saved light or dark theme before
  the page draws, so a dark-mode user never sees a white flash first.

**`frontend/src/main.tsx`** starts React and loads the two typefaces and both style files.
- Your choice: *Geist* for text and *Geist Mono* for SQL and numbers, installed from npm
  (`@fontsource-variable/...`, free under the OFL licence), so the app doesn't depend on a
  font website at runtime.

**`frontend/src/App.tsx`** shows the sign-in page until there's a token, then the app: the
sidebar, and beside it the chat, the map or the admin pages. It wraps everything in the
theme, so every page can read or change it.
- Look at: `sessionStorage`. The token is kept until the tab closes, so a refresh doesn't
  sign you out, but it isn't kept forever on a shared computer.
- Look at: `chatKey`. Each chat gets a fresh `ChatPage`, by giving React a different
  `key`, so nothing from one chat leaks into the next. A chat the page has just started
  keeps its key (`started`), so the answer on screen isn't thrown away when the address
  changes to the new chat.
- Look at: `PHONE` and `phone-bar`. On a screen under 760px wide the sidebar starts
  closed and slides over the page when opened, with a dark backdrop, and a slim top bar
  holds the menu and New chat buttons.

**`frontend/src/theme.ts`** holds the theme: Light, Dark or Match my computer.
- Look at: `useTheme`. The choice is saved in `localStorage` and set as `data-theme` on the
  page. "Match my computer" removes it, and the colours follow the system setting, even
  if it changes while the app is open.
- Look at: `ThemeContext`. Any part of the app can read the theme without it being passed
  down by hand. The map uses it to draw React Flow in dark mode.

**`frontend/src/ThemeSwitch.tsx`** is the theme control: a sun, moon or screen icon in the
top bar that opens a menu, and a three-button switch in the account menu.

**`frontend/src/popover.ts`** opens and closes a small menu, and closes it on a click
outside or the Escape key. Every menu in the app uses it.

**`frontend/src/AuthPage.tsx`** is sign-in and sign-up, on one page with two tabs.
- Look at: `BOARD`. The left side is an airport departures board whose letters flip in.
  Its answers are real: each comes from a question the eval graded right in run
  `20261228-195217`. It is the one bold piece of the design; the rest stays quiet.
- Look at: `register`, then `signIn`. Creating an account signs you in straight away.
- Look at: the errors. A wrong password and a taken email get plain messages that say
  what to do next, not the API's codes.
**`frontend/src/route.ts`** gives each chat its own address, like `#/chat/<id>`, so the
browser's back button and a refresh work. It uses the part after `#`, so no server
settings are needed for it.

**`frontend/src/Sidebar.tsx`** is the column on the left, laid out like ChatGPT's: New
chat, search, the database map, Admin for admins, the chats grouped by date, and the
account at the bottom.
- Look at: `query`. Search filters the chats by title as you type.
- Look at: `Account`. Clicking your name opens a menu with your email, the theme switch
  and Sign out.
- Look at: `ChatLink`. Each chat can be renamed in place, or deleted. Delete asks "Click
  again to delete" in the menu itself, not in a browser pop-up.
- Look at: `rail`. Closing the sidebar leaves a thin strip of icons, and the choice is
  remembered.

**`frontend/src/dates.ts`** sorts chats into Today, Yesterday, Previous 7 days and Older.

**`frontend/src/ChatPage.tsx`** is the chat. A new chat greets you by first name, with the
question box in the middle and a few example questions under it.
- Look at: `atBottom`. The page follows new messages only while you're at the bottom. If
  you scroll up to read, it stays put, and a round arrow button takes you back down.
- Look at: `items`. The conversation is a list of questions, answers, approval cards and
  notes. A chat opened from the sidebar is loaded from `GET /sessions/{id}`, with its
  tables and details, and a question still waiting comes back as its approval card.
  Queries you already decided come back as `decided` cards (`decisionOf` reads your
  decision from each saved query), so a reopened chat shows the same steps as before.
- Look at: `Steps` in `Answer.tsx`. Every query the AI ran for an answer is listed in
  order: who ran it (the AI, you approved it, your own query, or sent back), the SQL cut to
  a few lines (`snippet`, with "Show the whole query"), and the first rows it returned. A
  failed query shows its reason in the same list. You can follow how the AI got to its
  answer, not only the last query.
- Look at: `working`. While you wait, the page says what is happening: "Thinking" for a
  new question, and that the approved query is running after you approve one.
- Look at: `received`. A first answer brings a new chat's id; the page moves to that
  chat's address and refreshes the sidebar.
- Look at: `failed`. `401` signs out, `429` says how many seconds to wait, and a `403`
  checks `/appeals/mine`: if the account is paused or banned, the question box is
  replaced by the ban banner.
- Look at: `autoRun` and `model`. The Auto-run switch and the model are remembered in
  `localStorage`. Auto-run is off at first, so every query waits for approval.

**`frontend/src/Answer.tsx`** shows one answer: a label when it was blocked or couldn't be
answered, the text, the result table, the coloured SQL with Copy, any query that failed
and why (No access, Not allowed or Query error, and whose query it was), a Copy button
for the answer, and the model, how hard the router judged it, and the time.
- Look at: `heading`. Oracle names columns like `AVG_ARRIVAL_DELAY`; the table shows
  "Avg arrival delay", with the real name on hover.
- Look at: `approved`. When you approved the query in the card just above, the answer's
  SQL starts folded, as "SQL you approved", so it isn't shown twice.

**`frontend/src/Approval.tsx`** is the card for queries waiting for approval. The SQL is
in an editable box. "Run it" approves it; changing the text turns the button into "Run
my version"; "Ask the AI to change it" opens a box for a note. With several queries, the
decisions are sent together once each one is decided.

**`frontend/src/Composer.tsx`** is the question box. Enter sends, Shift+Enter starts a new
line, the box grows with the text, and a counter appears near the 500-character limit.

**`frontend/src/ModelMenu.tsx`** is the model menu at the top, with each model's name and
the plain label from `GET /queries/models`.

**`frontend/src/Restricted.tsx`** is the ban banner. It says why and until when, shows an
admin's reply to an appeal, and has the Appeal button and form.

**`frontend/src/AdminPage.tsx`** is for admins, with three tabs and a count of what's
waiting in each.
- Look at: `AppealCard`. An appeal with the reason for the restriction and the user's
  message. The admin writes a reply the user will see, then accepts (which lifts the
  restriction) or rejects.
- Look at: `IssueCard`. A failed, edited or sent-back query: the question, the AI's SQL
  and the user's if they changed it, the error and the user's note. The admin keeps it
  as an eval, uses it as an example, or ignores it. Nothing becomes an eval without this.
- Look at: the map feedback tab. What users said looks wrong on the map, newest first.
- Look at: `user?.is_admin` in `App.tsx` and `Sidebar.tsx`. Only admins see the link or
  the page. The API refuses everyone else anyway (`403`), so hiding it is for tidiness,
  not safety.

**`frontend/src/icons.tsx`** holds the small line icons and QueryProof's logo: lines of
text with a check mark, on airport-sign yellow. **`frontend/public/favicon.svg`** is the
same logo for the browser tab.

**`frontend/src/Sql.tsx`** colours SQL: keywords, text in quotes, numbers and comments. It
splits the query with one regular expression, so it needs no library.

**`frontend/src/CodeEditor.tsx`** is the SQL box in the approval card, with colours while
you type. The trick: the coloured SQL sits behind a see-through text box with the same
font and spacing, so you type in the box and see the colours through it.

**`frontend/src/chat.css`** styles the app like ChatGPT: a light grey sidebar, a centred
column of messages, the user's questions in grey bubbles on the right, answers on the
left, and a round question box, in the middle of the screen for a new chat and at the
bottom once it starts.
- Look at: `.menu`, `.segments` and `.tooltip`. The menus, the theme switch and the
  Auto-run explanation share one look.
- Look at: `.code-editor`. The two layers of the coloured editor sit in one grid cell, so
  they always line up.
- Your choice: one accent colour, airport-sign yellow, used only for the logo, the SQL
  mark on approval cards, counts and the focus ring. Buttons are ink black, as ChatGPT's
  are, so the yellow means something when it appears.

**`frontend/src/api.ts`** is the only file that talks to the API. It has a function for
each endpoint the app uses: questions and decisions, chats, appeals, and the admin lists.
- Look at: `call`. It adds the `Authorization: Bearer` header and turns the API's
  `detail` message into an error the page can show, with the `Retry-After` seconds when
  the API sends them.
- Look at: `signIn`. The login endpoint takes a form, not JSON, because it follows the
  OAuth2 standard.

**`frontend/src/types.ts`** describes what the API sends, matching the Pydantic models in
`backend/app/models/`: the map, answers and their queries, decisions, chats and appeals.

**`frontend/src/MapPage.tsx`** is the map.
- Look at: `nodes` and `edges`. Each table is a *node*. Each foreign key is an *edge*,
  drawn from the exact column to the exact column it points to.
- Look at: `selected`. Clicking a table highlights it and the tables it links to, fades
  the rest, and zooms to them. Clicking the background clears it.
- Look at: `search`. Tables whose name or columns don't match fade out.
- Look at: `useNodesInitialized`. React Flow measures each box after it's drawn. Zooming
  before that gave a blank screen on the 21-table map, so the zoom waits for it.
- Look at: `TablePanel`. The side panel for the selected table: what it is, its rows and
  key, what it points to and what points to it, and a form to tell an admin something
  looks wrong. The map itself never changes from the page.
- Look at: `MiniMap`. The small overview in the corner appears only on maps with more
  than 8 tables, because on small maps it covers a table.

**`frontend/src/TableNode.tsx`** draws one table: its name and row count, then each
column with its type. `PK` marks the *primary key*, `FK` a *foreign key*. Hovering over
the mark explains it. Each column has an invisible *handle* on each side, which is where
a link's line starts or ends.

**`frontend/src/layout.ts`** places the tables.
- Look at: `placeTables`. dagre puts tables that point to others on the left and the
  tables they point to on the right. On the full map, 15 tables point to others, which
  made one column far too tall, so a tall column is wrapped into several side by side.

**`frontend/src/index.css`** holds the colour tokens, the base styles, the sign-in page and
the map.
- Look at: `light-dark(...)`. Every colour is written once with its light and its dark
  value. `color-scheme` picks which one shows, from `data-theme` or the computer's setting,
  so the whole app, the map included, switches at once.
- Look at: `.primary`. Button styles apply only to the app's own buttons. A first
  version styled every `button`, which turned React Flow's zoom buttons into blank boxes.
- Look at: `prefers-reduced-motion`. The board, menus and thinking shimmer stop moving
  for people who turn animation off.

**`frontend/.oxlintrc.json`** sets up *oxlint*, which checks for common mistakes, such as
breaking React's rules for hooks. **`frontend/tsconfig.json`**,
**`tsconfig.app.json`** and **`tsconfig.node.json`** set up *TypeScript*, which checks
that every value has the type the code expects. **`frontend/public/favicon.svg`** is the
tab icon. **`frontend/.gitignore`** keeps the installed packages and the build out of git.

