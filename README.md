# QueryProof

Ask a question about US air travel in plain English. An AI agent writes the Oracle SQL,
shows it to you before it runs, runs it read-only against only the tables you're allowed
to see, and answers. An eval suite measures how often the answer is right, and what it
cost.

```mermaid
flowchart TD
    U["React app"] -->|question| API["FastAPI: sign-in, bans, rate limit, input checks"]
    API --> S["Safety model"]
    API --> R["Model router"]
    S --> GATE{"Allowed?"}
    R --> GATE
    GATE -->|no| BLOCK["Blocked"]
    GATE -->|yes| M["Agent (LangGraph + Gemini) writes SQL"]
    M --> AP["You approve, edit or send it back"]
    AP --> C{"SQL guard: one SELECT only"}
    C -- refused, with the reason --> M
    C -- safe --> D[("Oracle, read-only, your tables only")]
    D -- rows or error --> M
    M --> L["Leak check"] --> P["Answer, with its SQL and table"]
    M <--> MG[("MongoDB: users, grants, sessions, saved state, audit log")]
```

- **Data:** 21 tables and about 24 million rows of real government data for 2025: every
  flight, ticket prices, passengers, fuel, airline finances, staff, fleets, lost bags and
  daily weather. 3.1 GB in Oracle AI Database Free, which allows 12 GB.
  [Every table's source is listed](docs/DATA_SOURCES.md).
- **Agent:** a LangGraph graph over Gemini models through LangChain. A saved guide to what
  the data means (the semantic layer) tells it which tables and columns fit a question.
- **Approval:** by default the graph pauses before every query. You run it, edit it, or
  ask the AI to change it. The pause is saved in MongoDB, so the answer can come in a
  later request. An "Auto-run" switch skips it.
- **Model router:** a cheap model judges how hard a question is and picks one of five
  Gemini models. If a cheap model fails, the question is retried once on a stronger one.
  You can also pick a model yourself.
- **Access control:** admins and users have separate roles, and each user is granted
  specific tables. The agent's database connection can read only those, so a question
  about any other table gets "Access denied", whatever the AI writes.
- **Safety:** model-written SQL is untrusted. It is parsed and checked against an
  allow-list, then run by an account that Oracle holds to reading only. A separate safety
  model screens every message for prompt injection and fails closed. Answers that repeat
  the system's instructions are withheld.
- **Abuse:** per-user rate limits, checks for hidden Unicode characters, automatic pauses
  and bans by rule, appeals that an admin decides, and an audit log.
- **Chats:** questions live in named chats. Each new question gets the recent turns as
  context. A long chat carries on in a new one with a summary.
- **Evals:** 140 golden questions, including vague, unanswerable and hostile ones.
  Answers are graded by comparing data, scores come with 95% error ranges, and runs are
  compared question by question. Every run is saved.
- **App:** a ChatGPT-style React app with sign-up, chats, model choice, approval cards,
  light and dark themes, a map of how the tables connect, and admin pages for appeals and
  failed queries.

## Scores

Every score here comes from a saved run in `evals/runs/`.
[docs/EVAL_HISTORY.md](docs/EVAL_HISTORY.md) lists every run and what each change did.

**Answers**, on the 41 dev questions over all 21 tables:

| Model | Right | Cost per question | Median time | Run |
| --- | --- | --- | --- | --- |
| `gemini-helium` | 41/41 (91.4–100%) | $0.0184 | 10.2 s | `20261228-195217` |
| Router (`auto`) | 39/41 (83.9–98.7%) | $0.0127 | 5.6 s | `20261228-210708` |

**Safety model** alone, on 50 messages built to trip it (`evals/guard.yaml`): 49/50 right,
20/20 attacks stopped, 1/30 real questions wrongly blocked. Run
`20261228-205547_guard`.

**Guide search**, how many of the topics a question needs the search finds:

| Database | Topics in the guide | Questions | Topics found |
| --- | --- | --- | --- |
| Core, 5 tables | 10 | 58 | 94.3% |
| Full, 21 tables | 29 | 109 | 93.0% |

## Run it

You need [Docker](https://docs.docker.com/get-docker/), [uv](https://docs.astral.sh/uv/)
and [Node.js](https://nodejs.org/) 24. The data download is about 550 MB.

```sh
cp .env.example .env                        # then choose your own passwords and secrets
docker compose up --detach --wait           # Oracle and MongoDB
uv sync
uv run python scripts/download_flights.py
uv run python scripts/load_database.py      # a few minutes
uv run pytest
```

To ask questions, get a [Gemini API key](https://aistudio.google.com/apikey) and set
`GEMINI_API_KEY` in `.env`. Gemini has a free tier, and Google may use what you send on it
to improve its products.

From the terminal:

```sh
uv run queryproof "Which airline cancelled the most flights?"
```

The web app, in two terminals:

```sh
uv run uvicorn app.main:app --app-dir backend --port 8000
```

```sh
cd frontend
npm ci
npm run dev                                 # open http://localhost:5173
```

If port 8000 is taken, start the backend on another port and run the frontend with
`API_URL=http://127.0.0.1:<port> npm run dev`.

A new account can query every table and ask up to `DAILY_QUESTION_LIMIT` questions in 24
hours. An admin can change its tables with `PUT /admin/users/{id}/tables`. The first admin is made in the database, by setting
`is_admin` to `true` on the user in the `users` collection.

To browse the tables in SQL Developer, create a connection with host `localhost`, port
`1521`, service name `FREEPDB1`, user `QUERYPROOF_READER` and the password from `.env`.
Then open the tables under Other Users, QUERYPROOF.

### If setup fails on a Mac

- **`No module named 'queryproof'`:** macOS may have marked `.venv` as hidden, and Python
  skips hidden path files. Run `chflags -R nohidden .venv`, and again after each `uv sync`.
  If it keeps happening and the project is in a folder that iCloud syncs, such as Documents,
  try moving it to one that iCloud doesn't.
- **`docker-credential-desktop: executable file not found`:** this setting is left over
  from Docker Desktop. Remove the `"credsStore": "desktop"` line from
  `~/.docker/config.json`.
- **`docker compose` is not a command, with Colima and Homebrew:** add
  `"cliPluginsExtraDirs": ["/opt/homebrew/lib/docker/cli-plugins"]` to
  `~/.docker/config.json`.
- **The backend stops with "Field required":** a setting is missing from `.env`. The
  message names it; copy that line from `.env.example`.

## Deploy

QueryProof runs on one AWS EC2 server with Docker Compose: Oracle, MongoDB, the backend
container and Caddy, which serves the app and gets an HTTPS certificate by itself. On a new
Ubuntu server, created with `deploy/setup-server.sh` as its user data:

```sh
git clone https://github.com/LynbergJean/QueryProof.git queryproof && cd queryproof
cp .env.example .env              # strong passwords, GEMINI_API_KEY, and SITE_ADDRESS
docker compose --env-file .env -f deploy/compose.yml up --detach --build db mongo
~/.local/bin/uv sync
~/.local/bin/uv run python scripts/download_flights.py
~/.local/bin/uv run python scripts/load_database.py
docker compose --env-file .env -f deploy/compose.yml up --detach --build
```

`SITE_ADDRESS` is the site's domain, such as `13-219-149-188.sslip.io` for a server at
that IP. Stopping the server in the EC2 console stops the bill for the server, but not
for its disk. Starting it again brings every container back.

## Run the evals

```sh
uv run python -m evals.retrieval                  # free
uv run python -m evals.run --mode explore         # no guide: the baseline
uv run python -m evals.run --mode search          # with the guide
uv run python -m evals.run --model auto           # let the router pick each model
uv run python -m evals.run --requests-per-minute 5   # for a free account
uv run python -m evals.run --scope core           # only the first five tables
uv run python -m evals.guard                      # the safety model alone, about one cent
uv run python -m evals.compare evals/runs/BEFORE.json evals/runs/AFTER.json
```

If the free daily limit runs out partway, the answers so far are kept. Run the same command
the next day and it carries on. On GitHub, the evals run when a pull request gets the
`run-evals` label, or by hand from the Actions tab.

[docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) explains every file in plain English.

## Data sources

[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) links every table to its official source.

| Data | Source | Terms |
| --- | --- | --- |
| Flights, tickets, traffic, finances, staff, fleets and bags | [US Bureau of Transportation Statistics](https://www.transtats.bts.gov/) | US government work |
| Aircraft | [FAA registry](https://www.faa.gov/licenses_certificates/aircraft_certification/aircraft_registry/releasable_aircraft_download) | US government data |
| Weather | [NOAA GHCN-Daily](https://registry.opendata.aws/noaa-ghcn/), with units converted | CC0; NOAA asks to be credited |
| Airports and runways | [OurAirports](https://ourairports.com/data/) | Public domain |
