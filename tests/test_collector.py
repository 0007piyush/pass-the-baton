from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
import httpx
import pytest
from sqlalchemy import select, func
from app.database import create_database_engine, create_session_factory, Base
from app.models import Article, Source, SourceRun, Topic
from app.services.collector import collect, normalize_url, publication_time, seed_sources, classify

NOW = datetime(2026, 12, 27, 12, tzinfo=timezone.utc)

@pytest.fixture
def session(tmp_path):
    engine = create_database_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    with create_session_factory(engine)() as session:
        session.add(Source(name="Test", feed_url="https://example.com/feed"))
        session.add(Topic(name="Context transfer", keywords=["chat handoff"]))
        session.commit()
        yield session
    engine.dispose()

def feed(items):
    entries = []
    for title, url, date in items:
        published = f"<pubDate>{format_datetime(date)}</pubDate>" if date else ""
        entries.append(f"<item><title>{title}</title><link>{url}</link>{published}<description>News</description></item>")
    return ("<?xml version='1.0'?><rss version='2.0'><channel><title>Test</title><link>https://example.com</link><description>Test</description>" + "".join(entries) + "</channel></rss>").encode()

def test_24_hour_window_and_duplicates(session):
    body = feed([
        ("Chat handoff today", "https://example.com/a?utm_source=test", NOW - timedelta(hours=1)),
        ("Chat handoff duplicate", "https://example.com/a", NOW - timedelta(hours=1)),
        ("Chat handoff boundary", "https://example.com/b", NOW - timedelta(hours=24)),
        ("Chat handoff old", "https://example.com/c", NOW - timedelta(hours=24, seconds=1)),
        ("Chat handoff future", "https://example.com/d", NOW + timedelta(seconds=1)),
        ("Chat handoff missing date", "https://example.com/e", None),
        ("Unrelated", "https://example.com/f", NOW),
    ])
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=body))) as client:
        run = collect(session, client, NOW)
        assert run.status == "completed"
        assert run.articles_selected == 2
        assert {a.url for a in session.scalars(select(Article))} == {"https://example.com/a", "https://example.com/b"}
        assert collect(session, client, NOW).articles_selected == 0

def test_failed_source_does_not_stop_others(session):
    session.add(Source(name="Broken", feed_url="https://broken.example/feed"))
    session.commit()
    body = feed([("Chat handoff", "https://example.com/a", NOW)])
    def respond(request):
        return httpx.Response(503) if request.url.host == "broken.example" else httpx.Response(200, content=body)
    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        run = collect(session, client, NOW)
        assert run.status == "partial"
        assert run.articles_selected == 1
        assert len(list(session.scalars(select(SourceRun)))) == 2

def test_invalid_feed_failure(session):
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, text="<html>Not a feed</html>"))) as client:
        run = collect(session, client, NOW)
        assert run.status == "failed"

def test_urls_and_dates():
    assert normalize_url("HTTPS://Example.com:443/a?utm_source=x&x=1#fragment") == "https://example.com/a?x=1"
    assert normalize_url("javascript:alert(1)") is None
    assert publication_time({"updated": "2026-12-27T12:00:00Z"}) is None
    assert publication_time({"published": "2026-12-27T12:00:00Z"}) == NOW

def test_seed_is_idempotent(session):
    seed_sources(session)
    first = session.scalar(select(func.count()).select_from(Source))
    seed_sources(session)
    assert session.scalar(select(func.count()).select_from(Source)) == first

def test_custom_topic_keywords(session):
    body = feed([("Chat handoff", "https://example.com/a", NOW)])
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, content=body))) as client:
        assert collect(session, client, NOW).articles_selected == 1

def test_naive_clock_rejected(session):
    with httpx.Client() as client, pytest.raises(ValueError):
        collect(session, client, NOW.replace(tzinfo=None))
