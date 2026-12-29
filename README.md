# QueryProof

Ask a question about US air travel in plain English. An AI agent writes the Oracle SQL,
checks it, runs it read-only and answers. An eval suite measures how often the answer
is right.

```mermaid
flowchart LR
    Q[Question] --> R[Search the guide]
    G[(Semantic layer)] --> R
    R --> A[Agent]
    A -- SQL --> C{Guard}
    C -- refused, with the reason --> A
    C -- safe --> D[(Oracle, read-only)]
    D -- rows or error --> A
    A --> P[Answer, with its SQL]
```

- **Data:** 21 tables and about 24 million rows of real government data for 2025: every
  flight, ticket prices, passengers, fuel, airline finances, staff, fleets, lost bags and
  daily weather. 3.1 GB in Oracle AI Database Free, which allows 12 GB.
  [Every table's source is listed](docs/DATA_SOURCES.md).
- **Semantic layer:** a saved guide to what the data means, so the agent doesn't have
  to rediscover the schema for each question.
- **Safety:** model-written SQL is untrusted. It is parsed and checked against an
  allow-list, then run by an account that Oracle holds to reading only.
- **Two sizes:** the same agent runs on all 21 tables or on a core of five, so the evals can
  show what a bigger, messier database costs in accuracy.
- **Evals:** 140 golden questions, including vague, unanswerable and hostile ones.
  Answers are graded by comparing data, and scores come with error ranges.

## Scores

How many of the guide topics a question needs does the search find?

| Database | Topics in the guide | Questions | Topics found |
| --- | --- | --- | --- |
| Core, 5 tables | 10 | 58 | 94.3% |
| Full, 21 tables | 29 | 109 | 93.0% |

The saved runs are `evals/runs/*_retrieval_core_all.json` and
`evals/runs/*_retrieval_all_all.json`.

## Run it

You need [Docker](https://docs.docker.com/get-docker/) and
[uv](https://docs.astral.sh/uv/). The download is about 550 MB.

```sh
cp .env.example .env                        # then choose your own passwords
docker compose up --detach --wait
uv sync
uv run python scripts/download_flights.py
uv run python scripts/load_database.py      # a few minutes
uv run pytest
```

To ask questions, get a [Gemini API key](https://aistudio.google.com/apikey) and set
`GEMINI_API_KEY` in `.env`. Gemini has a free tier, and Google may use what you send on it
to improve its products.

```sh
uv run queryproof "Which airline cancelled the most flights?"
```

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
uv run python -m evals.run --requests-per-minute 5   # for a free account
uv run python -m evals.run --scope core           # only the first five tables
uv run python -m evals.compare evals/runs/BEFORE.json evals/runs/AFTER.json
```

If the free daily limit runs out partway, the answers so far are kept. Run the same command
the next day and it carries on.

[docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) explains every file in plain English.

## Data sources

[docs/DATA_SOURCES.md](docs/DATA_SOURCES.md) links every table to its official source.

| Data | Source | Terms |
| --- | --- | --- |
| Flights, tickets, traffic, finances, staff, fleets and bags | [US Bureau of Transportation Statistics](https://www.transtats.bts.gov/) | US government work |
| Aircraft | [FAA registry](https://www.faa.gov/licenses_certificates/aircraft_certification/aircraft_registry/releasable_aircraft_download) | US government data |
| Weather | [NOAA GHCN-Daily](https://registry.opendata.aws/noaa-ghcn/), with units converted | CC0; NOAA asks to be credited |
| Airports and runways | [OurAirports](https://ourairports.com/data/) | Public domain |
