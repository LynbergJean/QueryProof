# Walkthrough

The code has no comments, so the explanations live here. Read the files in this order. Each entry says what the file does, why it exists,
what to look at closely, and which choices you could make differently.

The whole idea in one line: a question goes in, the AI looks up what it needs in a
saved guide, writes SQL, the SQL is checked, Oracle runs it, and the AI answers. The
evals then measure how often that answer is right.

## Part 1: the database

**`docker-compose.yml`** starts Oracle Database Free on your machine. *Docker* runs a
program in a sealed box, so everyone gets the same version. Look at the pinned
version number. That is what makes the project reproducible.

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
- Interview answer: "Never trust model output. Check it like user input, and make
  sure the database would refuse it anyway." Having two locks is called *defense in
  depth*.

**`queryproof/database.py`** runs a checked query with a 30-second limit and a
200-row limit. One bad query can't freeze the system or flood the AI with rows.

- Look at: `current_schema`. It lets a query say `flights` and not `queryproof.flights`,
  so the guard can refuse any name that includes a schema.

**`queryproof/config.py`** reads passwords from a `.env` file that is never uploaded.
`.env.example` shows what goes in it:
- `ORACLE_SYSTEM_PASSWORD` is for the admin account.
- `QP_OWNER_PASSWORD` is for the account that owns the tables. Only the load scripts use it.
- `QP_READER_PASSWORD` is for the account the AI uses.
- `QP_APP_PASSWORD` is for the web app's own database.
- `JWT_SECRET` signs login tokens. Anyone who has it can log in as anyone, so the server
  refuses to start without a long one.
- `GEMINI_API_KEY` or `ANTHROPIC_API_KEY` pays for the model. You need only one.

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
- Look at: `_loop`. The whole loop is about 20 lines. If a query fails, the error goes
  back to the model so it can try again.
- Look at: `_finish`. An answer only counts if its query really ran.
- Look at: the three modes. `explore` gets no guide, `full` gets all of it, and
  `search` gets the matching parts. The rest stays the same, so a difference in score
  comes from the guide. This is called an *ablation*.
- Your choice: the loop is hand-written, not built with LangChain or a hosted agent
  service. You can explain every step and record every step.

**`queryproof/models.py`** lets the agent use Gemini or Claude. Each company's API names
things differently, so one small class per company translates them into the same `Reply`.
This is called the *adapter pattern*.
- Look at: `Reply`. It is everything the agent knows about a model, so `agent.py` never
  mentions a company.
- Look at: how each reply is sent back whole. Models return their *reasoning* in a sealed
  form, and it only works if it goes back unchanged.
- Look at: `store=False`. It asks Google not to keep the conversation on its servers.
- Look at: `Pacer`. Free accounts allow only so many requests a minute, called a *rate
  limit*, so it spaces them out.
- Interview answer: "I kept the model behind one interface, so I could compare models on
  the same evals and switch without touching the agent."

**`queryproof/pricing.py`** turns *tokens* (the word pieces a model reads and writes)
into dollars. The four numbers are dollars per million tokens: input, input reused from the
cache, saving to the cache, and output. They come from Google's
[price page](https://aistudio.google.com/docs/pricing) on December 23, 2026 and
[Anthropic's](https://platform.claude.com/docs/en/about-claude/pricing) on December 10, 2026.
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
- Look at: `unsupported_numbers`. It catches a correct query followed by a sentence
  that misquotes it. This is a *faithfulness* check.
- Your choice: many teams ask another AI to grade, called an *LLM judge*. Here the
  answers are data, so plain code can grade them exactly, for free.

**`evals/stats.py`** adds an error range to every score. With few questions, a score can
move by luck alone. The *confidence interval* shows by how much. Asking one question three
times counts as one question, because it isn't new evidence.

**`evals/run.py`** asks all the questions, grades them and saves the run.
- Look at: `Progress`. If a free account hits its daily limit, the answers so far are kept
  and the next run carries on. It starts over if the code or the guide has changed, so one
  score never mixes two versions.

**`evals/compare.py`** compares two runs and tells you whether a change is probably real
or could be luck.

**`evals/retrieval.py`** scores the guide search by itself. *Recall* is the share of the
needed topics it found. When an answer is wrong, this helps tell you whether the search
or the model is to blame.

## Part 6: checking every change

**`tests/`** checks the code. Tests ask "does the code work?" Evals ask "is the AI
right?" You need both.

**`.github/actions/database/action.yml`** starts Oracle and loads the data on GitHub's
machines. Both workflows below use it.

**`.github/workflows/tests.yml`** runs every test on each push. This is called
*continuous integration*.

**`.github/workflows/evals.yml`** runs the evals on pull requests that change the agent,
the guide, the evals or the tables, with a spending limit. It fails if the new score is
clearly worse than the last saved one. That stops a *regression* (a change that breaks
something that used to work). You can also start it by hand from the Actions tab. If a free
account runs out of requests, start it again the next day with the same choices and it
carries on.

## Part 7: the backend

The backend is a web server around everything above. A request passes through layers, and each
layer has one job:

```mermaid
flowchart LR
    R[Route: the address] --> C[Controller: request in, reply out] --> S[Service: the rules] --> P[Repository: the data]
    P --> D[(Postgres)]
    W[Worker] --> P
    W --> O[(Oracle, read-only)]
```

A layer only talks to the next one. The service never sees a web request, and only
repositories contain SQL. So you can change one layer, or test it, without the others.
[BACKEND_TASKS.md](BACKEND_TASKS.md) lists what the controllers, services and repositories
have to do.

**`docker-compose.yml`** also starts *Postgres*, a second database for the app's own records:
users and submitted queries. The flight data stays read-only for everyone, and reloading it
never deletes a user.
- Your choice: these tables could live in Oracle too. Postgres keeps them apart, is free
  without a size limit, and is what most Python web apps use.

**`queryproof/api/main.py`** builds the server.
- Look at: `create_app`. It is a function, so each test can build its own copy.
- Look at: `lifespan`. It opens the database connections once, when the server starts, and
  closes them when it stops. Opening one for every request would be slow.

**`queryproof/api/settings.py`** reads the settings and refuses to start if a secret is missing.
- Look at: `repr=False`. It keeps passwords out of logs if someone prints the settings.

**`queryproof/api/logs.py`** sets the format of the log. Every line has a time, a level and the
request's ID.
- Look at: `ContextVar`. It is a variable with a separate value for each request, so requests
  running at the same time don't mix up their IDs.

**`queryproof/api/tracking.py`** gives each request an ID, times it, and logs one line when it
ends. The reply carries the same ID, so you can find the log lines for a user's problem.
- Look at: `track_request`. If anything crashes, the details go to the log and the user sees
  only "Something went wrong".

**`queryproof/api/errors.py`** defines the errors the app can raise and turns each into the same
shape of reply.
- Look at: `NotFound`, `Conflict` and the others. A service raises one without knowing about
  web status codes. The code is attached here.
- Look at: `on_unwritten`. It replies with 501 and names the function that is still to be
  written.

**`queryproof/api/records.py`** holds the app's own objects, such as a `User`.
**`queryproof/api/shapes.py`** holds what goes in and out over the web.
- Look at: `User` has a `password_hash` and `UserOut` doesn't. Keeping them apart is what stops
  a password hash from being sent by accident.
- Look at: the limits, such as `min_length=12`. Bad input is refused before your code runs.

**`queryproof/api/security.py`** hashes passwords and makes login tokens.
- A *hash* can't be turned back into the password. This one, Argon2, is slow on purpose, so
  guessing is slow too.
- A *JWT* is a signed note saying who you are and when it expires. The server can check the
  signature without storing anything.
- Look at: `asyncio.to_thread`. Hashing takes real work, and this keeps it from holding up
  everyone else's requests.

**`queryproof/api/schema.sql`** creates the app's two tables. **`queryproof/api/store.py`** opens
the connections to them.
- Look at: `queries_waiting`. It is a *partial index*, which covers only unfinished queries.

**`queryproof/api/dependencies.py`** connects the layers and checks permissions.
- Look at: `require_role`. The roles go up in order: viewer, developer, admin. Each can do
  everything the one before it can.
- Look at: `current_user`. It loads the user on every request, so a changed role or a deleted
  account takes effect at once.
- *Dependency injection* means a route lists what it needs and FastAPI supplies it.

**`queryproof/api/routes/`** lists the addresses. Each route says who may use it, and passes the
work to a controller.
- `health.py`: a check that the server is up.
- `tables.py`: what is in the flight database. No login needed.
- `auth.py`: register, log in, and see your own account.
- `users.py`: admins list users, change roles and delete accounts.
- `queries.py`: submit SQL or a question, check on it, and delete it.
- Look at: status 202 in `queries.py`. It means "accepted, not finished". The reply has an ID to
  check later, because a slow query would otherwise hold the connection open.

**`queryproof/api/worker.py`** is a separate program that runs the waiting queries.
- Look at: `run_one`. It claims a query, runs it, and saves the rows or the reason it failed.
- Look at: `AT_ONCE`. Free Oracle uses two processor threads, so two queries run at a time and
  the rest wait. This protects the database however many web servers there are.
- Deleting a running query removes its record, and its result is thrown away. Oracle still
  works on it until it finishes or reaches the 30-second limit.

**`scripts/setup_app.py`** creates the app's tables. With `--admin you@example.com` it also
makes the first admin, because the website can only make viewers.

**`tests/api/`** tests the backend. The database tests use a temporary copy of the tables, so
they never touch your real users.
- Look at: `conftest.py`. A test that reaches a function you haven't written is skipped, and
  says which one. It starts running as soon as you write that function.
