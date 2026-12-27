from app.config import DEFAULT_DATABASE_URL
from app.database import create_database_engine, create_session_factory
from app.services.collector import seed_sources, collect, make_client

def main():
    engine = create_database_engine(DEFAULT_DATABASE_URL)
    try:
        with create_session_factory(engine)() as session, make_client() as client:
            seed_sources(session)
            run = collect(session, client)
            print(f"Run {run.id}: {run.status}; sources={run.sources_checked}, found={run.articles_found}, stored={run.articles_selected}")
            if run.error_summary:
                print(run.error_summary)
            return 1 if run.status == "failed" else 0
    finally:
        engine.dispose()

if __name__ == "__main__":
    raise SystemExit(main())
