from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
from sqlalchemy import select
from app.database import Base, create_database_engine, create_session_factory
from app.models import Article, Source, Digest, DigestArticle, JobRun
from app.services.delivery import select_stories, format_digest, send_email
from app.scheduling import RelayScheduler, execute_cycle, INTERVAL
import pytest

@pytest.fixture
def engine(tmp_path):
    engine = create_database_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()

def seed(engine):
    now = datetime.now(timezone.utc)
    with create_session_factory(engine)() as s:
        source = Source(name="Publisher", feed_url="https://example.com/feed")
        s.add(source)
        s.flush()
        for i in range(8):
            s.add(Article(source_id=source.id, title=f"Story {i}", url=f"https://example.com/{i}",
                normalized_url=f"https://example.com/{i}", published_at=now - timedelta(hours=1),
                relevance_score=90-i, summary=f"Summary {i}", summary_method="openai",
                story_group_id=1 if i == 1 else None))
        s.commit()
    return now

def test_top_five_and_email_content(engine):
    now = seed(engine)
    with create_session_factory(engine)() as s:
        rows = select_stories(s, now)
        assert len(rows) == 5
        assert [a.title for a, _ in rows] == ["Story 0", "Story 2", "Story 3", "Story 4", "Story 5"]
        body = format_digest(rows)
        assert "AI summary: Summary 0" in body
        assert "https://example.com/0" in body
        smtp = MagicMock()
        factory = MagicMock(return_value=smtp)
        smtp.__enter__.return_value = smtp
        send_email(rows, {"SMTP_HOST":"mail.example", "EMAIL_FROM":"a@example.com",
                         "EMAIL_TO":"b@example.com"}, factory)
        smtp.send_message.assert_called_once()

def test_sent_stories_excluded(engine):
    now = seed(engine)
    with create_session_factory(engine)() as s:
        run = JobRun(trigger_type="test")
        s.add(run)
        s.flush()
        digest = Digest(job_run_id=run.id, status="sent", article_count=1)
        s.add(digest)
        s.flush()
        s.add(DigestArticle(digest_id=digest.id, article_id=1, position=0))
        s.commit()
        assert all(a.id not in (1, 2) for a, _ in select_stories(s, now))

def test_scheduler_interval_and_restart(engine):
    assert INTERVAL == timedelta(hours=2)
    relay = RelayScheduler(engine)
    relay.start()
    try:
        job = relay.scheduler.get_job("relay")
        assert job.trigger.interval == INTERVAL
        assert relay.status()["active"]
    finally:
        relay.stop()

def test_missing_email_configuration(engine, monkeypatch):
    seed(engine)
    monkeypatch.setattr("app.scheduling.seed_sources", lambda s: None)
    monkeypatch.setattr("app.scheduling.collect", lambda s,c,trigger: type("Run", (), {"id": 1})())
    monkeypatch.setattr("app.scheduling.email_config", lambda: {})
    sender = MagicMock()
    assert execute_cycle(engine, sender)["status"] == "email_unconfigured"
    sender.assert_not_called()

@pytest.mark.parametrize("fail", [False, True])
def test_delivery_record(engine, monkeypatch, fail):
    seed(engine)
    def collect(s, c, trigger):
        run = JobRun(trigger_type=trigger)
        s.add(run)
        s.commit()
        return run
    monkeypatch.setattr("app.scheduling.seed_sources", lambda s: None)
    monkeypatch.setattr("app.scheduling.collect", collect)
    monkeypatch.setattr("app.scheduling.email_config", lambda: {"SMTP_HOST":"test","EMAIL_FROM":"a","EMAIL_TO":"b"})
    sender = MagicMock(side_effect=RuntimeError("failed") if fail else None)
    result = execute_cycle(engine, sender)
    assert result["status"] == ("failed" if fail else "sent")
    with create_session_factory(engine)() as s:
        assert s.scalar(select(Digest)).status == result["status"]
        assert len(select_stories(s)) == (5 if fail else 2)

def test_missing_configuration_rejected():
    with pytest.raises(ValueError):
        send_email([], {})


def test_repeated_ticks_and_interrupted_recovery(engine, monkeypatch):
    from threading import Event
    from app.models import JobRun
    with create_session_factory(engine)() as s:
        s.add(JobRun(trigger_type="scheduled", status="running"))
        s.commit()
    monkeypatch.setattr("app.scheduling.INTERVAL", timedelta(seconds=1))
    relay = RelayScheduler(engine)
    repeated = Event()
    calls = []
    def tick():
        calls.append(1)
        if len(calls) >= 2:
            repeated.set()
    monkeypatch.setattr(relay, "tick", tick)
    relay.start()
    try:
        assert repeated.wait(5)
        with create_session_factory(engine)() as s:
            assert s.scalar(select(JobRun)).status == "interrupted"
    finally:
        relay.stop()

def test_dashboard_served(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    url = f"sqlite:///{(tmp_path / 'dashboard.db').as_posix()}"
    engine = create_database_engine(url)
    Base.metadata.create_all(engine)
    engine.dispose()
    app = create_app(url)
    with TestClient(app) as client:
        assert "Top stories" in client.get("/").text
        assert client.get("/api/v1/scheduler/status").status_code == 200
    app.state.engine.dispose()
