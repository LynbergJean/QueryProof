# QueryProof

Ask a question about US flights in plain English. An AI agent writes the Oracle SQL,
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

- **Data:** 7,001,619 US flights from 2025, joined to airlines, airports, aircraft and
  daily weather. 1.7 GB in Oracle AI Database Free, which allows 12 GB.
- **Semantic layer:** a saved guide to what the data means, so the agent doesn't have
  to rediscover the schema for each question.
- **Safety:** model-written SQL is untrusted. It is parsed and checked against an
  allow-list, then run by an account that Oracle holds to reading only.
- **Evals:** 75 golden questions, including vague, unanswerable and hostile ones.
  Answers are graded by comparing data, and scores come with error ranges.

## Scores

The guide search finds 94.3% of the topics a question needs, measured on 58 questions
(`evals/runs/*_retrieval_all.json`).

## Run it

You need [Docker](https://docs.docker.com/get-docker/) and
[uv](https://docs.astral.sh/uv/). The download is about 350 MB.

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
to improve its products. Claude models work too, with a paid `ANTHROPIC_API_KEY` and
`--model claude-opus-5-6`.

```sh
uv run queryproof "Which airline cancelled the most flights?"
```

To browse the tables in SQL Developer, create a connection with host `localhost`, port
`1521`, service name `FREEPDB1`, user `QUERYPROOF_READER` and the password from `.env`.
Then open the tables under Other Users, QUERYPROOF.

### If setup fails on a Mac

- **`No module named 'queryproof'`:** macOS may have marked `.venv` as hidden, and Python
  skips hidden path files. Run `chflags -R nohidden .venv`.
- **`docker-credential-desktop: executable file not found`:** this setting is left over
  from Docker Desktop. Remove the `"credsStore": "desktop"` line from
  `~/.docker/config.json`.
- **`docker compose` is not a command, with Colima and Homebrew:** add
  `"cliPluginsExtraDirs": ["/opt/homebrew/lib/docker/cli-plugins"]` to
  `~/.docker/config.json`.

## Run the evals

```sh
uv run python -m evals.retrieval                  # free
uv run python -m evals.run --mode explore         # no guide: the baseline
uv run python -m evals.run --mode search          # with the guide
uv run python -m evals.run --requests-per-minute 5   # for a free account
uv run python -m evals.compare evals/runs/BEFORE.json evals/runs/AFTER.json
```

If the free daily limit runs out partway, the answers so far are kept. Run the same command
the next day and it carries on.

[docs/WALKTHROUGH.md](docs/WALKTHROUGH.md) explains every file in plain English.

## Data sources

| Data | Source | Terms |
| --- | --- | --- |
| Flights | [US Bureau of Transportation Statistics](https://www.transtats.bts.gov/Tables.asp?QO_VQ=EFD) | US government work |
| Aircraft | [FAA registry](https://www.faa.gov/licenses_certificates/aircraft_certification/aircraft_registry/releasable_aircraft_download) | US government data |
| Weather | [NOAA GHCN-Daily](https://registry.opendata.aws/noaa-ghcn/), with units converted | CC0; NOAA asks to be credited |
| Airports | [OurAirports](https://ourairports.com/data/) | Public domain |
