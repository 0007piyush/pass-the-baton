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
