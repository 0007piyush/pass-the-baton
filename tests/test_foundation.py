import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from app.database import create_database_engine, create_session_factory
from app.main import create_app
from app.models import Source, Article, Topic

@pytest.fixture
def database_url(tmp_path):
    return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"

def migrate(url, revision="head"):
    config = Config("alembic.ini")
    config.attributes["database_url"] = url
    command.upgrade(config, revision)

def test_migration_creates_all_tables(database_url):
    migrate(database_url)
    engine = create_database_engine(database_url)
    assert set(inspect(engine).get_table_names()) == {
        "alembic_version", "sources", "articles", "topics", "article_topics",
        "job_runs", "digests", "digest_articles", "settings", "source_runs"
    }
    engine.dispose()

def test_migration_is_repeatable(database_url):
    migrate(database_url)
    migrate(database_url)

def test_article_persistence_and_unique_url(database_url):
    migrate(database_url)
    engine = create_database_engine(database_url)
    Session = create_session_factory(engine)
    with Session() as session:
        source = Source(name="Example", feed_url="https://example.com/feed")
        session.add(source)
        session.flush()
        session.add(Article(source_id=source.id, title="Example", url="https://example.com/a", normalized_url="https://example.com/a"))
        session.commit()
        session.add(Article(source_id=source.id, title="Duplicate", url="https://example.com/a", normalized_url="https://example.com/a"))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
    engine.dispose()

def test_foreign_keys_enforced(database_url):
    migrate(database_url)
    engine = create_database_engine(database_url)
    Session = create_session_factory(engine)
    with Session() as session:
        session.add(Article(source_id=999, title="Orphan", url="https://example.com/x", normalized_url="https://example.com/x"))
        with pytest.raises(IntegrityError):
            session.commit()
    engine.dispose()

def test_health_and_home(database_url):
    migrate(database_url)
    app = create_app(database_url)
    with TestClient(app) as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["database"] == "connected"
        assert client.get("/").status_code == 200
        assert client.get("/docs").status_code == 200
    app.state.engine.dispose()

def test_uninitialized_database_reports_unavailable(database_url):
    app = create_app(database_url)
    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 503
    app.state.engine.dispose()

def test_topic_json_roundtrip(database_url):
    migrate(database_url)
    engine = create_database_engine(database_url)
    Session = create_session_factory(engine)
    with Session() as session:
        session.add(Topic(name="Context", keywords=["handoff", "context transfer"]))
        session.commit()
        assert session.query(Topic).one().keywords == ["handoff", "context transfer"]
    engine.dispose()
