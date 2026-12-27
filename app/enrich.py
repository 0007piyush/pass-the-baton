import argparse
from sqlalchemy import select
from app.config import DEFAULT_DATABASE_URL
from app.database import create_database_engine, create_session_factory
from app.models import Article, Source
from app.services.intelligence import enrich

def main():
    parser = argparse.ArgumentParser(description="Reprocess stored articles")
    parser.add_argument("--ai", action="store_true", help="Allow configured OpenAI summarization")
    args = parser.parse_args()
    engine = create_database_engine(DEFAULT_DATABASE_URL)
    try:
        with create_session_factory(engine)() as session:
            rows = session.execute(select(Article, Source.priority).join(Source, Article.source_id == Source.id)
                                   .order_by(Article.id)).all()
            for article, _ in rows:
                article.story_group_id = None
            session.flush()
            for article, priority in rows:
                topics = (article.relevance_reason or "").split(", ")
                enrich(session, article, topics, priority, use_ai=args.ai)
            session.commit()
            print(f"Enriched {len(rows)} articles")
    finally:
        engine.dispose()

if __name__ == "__main__":
    main()
