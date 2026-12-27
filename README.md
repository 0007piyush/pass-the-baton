# AI News Relay

Phase 2 adds public RSS/Atom collection, topic matching, URL deduplication and a rolling 24-hour publication filter. Scheduling and the dashboard are planned for later phases.

## Windows setup

From this directory, create a virtual environment with `python -m venv .venv` and install with `.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`.

Initialize or upgrade the database with `.\.venv\Scripts\python.exe -m alembic upgrade head`.

Start the API with `.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`.

Open http://127.0.0.1:8000/docs for the API documentation.

Run tests with `.\.venv\Scripts\python.exe -m pytest -q`.

## Collect news

From the project directory run ` .\.venv\Scripts\python.exe -m app.collect` (omit the leading space). This seeds the source and topic registry and stores qualifying articles. A partial run records individual source failures.

With the API running, use POST /api/v1/collect to collect, GET /api/v1/articles for the last 24 hours, GET /api/v1/sources for source status, and GET /api/v1/runs for history. GET /api/v1/runs/{id}/sources gives per-source results. API documentation is at http://127.0.0.1:8000/docs.

Publication timestamps are required. Missing dates, future articles, unrelated items and duplicate URLs are skipped. Summaries currently use publisher descriptions. The collector does not guarantee that each source publishes within 24 hours.

Run tests with `.\.venv\Scripts\python.exe -m pytest -q`.

## Phase 3 â€” Article intelligence

New articles receive an explainable relevance score, conservative headline-based story grouping and a summary. Query GET /api/v1/articles?ranked=true&unique_stories=true for ranked, grouped results. Individual source links remain available with unique_stories=false.

Without an API key, summaries use publisher excerpts and are labeled extractive. To opt into OpenAI summaries, set OPENAI_API_KEY in your environment before starting collection. This sends article titles and up to 1,000 characters of publisher description to OpenAI and may incur API charges. RELAY_SUMMARY_MODEL optionally overrides the default gpt-4o-mini. Failed requests fall back to excerpts.

Run python -m alembic upgrade head after updating. To reprocess existing articles locally, run python -m app.enrich. Add --ai to allow configured AI summarization. Use the project virtual environment Python for these commands.

## Phase 4 — Scheduled email digests

The Windows task AI News Relay launches the local service at login. The installed background launcher uses http://127.0.0.1:8765. The service collects every two hours, selects up to five distinct recent stories and records delivery outcomes. It runs while the laptop is awake and signed in. Logs are in data/relay.log.

Set these environment variables for the account running the task before restarting it

- RELAY_SMTP_HOST and optionally RELAY_SMTP_PORT (default 587)
- RELAY_SMTP_USER and RELAY_SMTP_PASSWORD for your mail provider
- RELAY_EMAIL_FROM and RELAY_EMAIL_TO
- OPENAI_API_KEY for AI summaries

The SMTP sender uses STARTTLS. Without email settings, delivery is skipped. Without an AI key, excerpts are labeled accordingly. Configure credentials locally and avoid committing them. Changes to account environment variables may require signing out and back in before the task sees them.

For a fresh checkout, initialize the database with Alembic, then run install-task.ps1 to register the login task. The installer refuses to replace an existing task. Scheduler status is available at /api/v1/scheduler/status.
