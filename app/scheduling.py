from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from threading import Lock
import logging
from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy import select
from app.database import create_session_factory
from app.models import Setting, Digest, DigestArticle, JobRun
from app.news_api import collection_lock
from app.services.collector import seed_sources, collect, make_client
from app.services.delivery import select_stories, send_email, email_config
from app.services.intelligence import summarize

log = logging.getLogger(__name__)
INTERVAL = timedelta(hours=2)

def execute_cycle(engine, sender=send_email):
    if not collection_lock.acquire(blocking=False):
        return {"status": "busy"}
    try:
        with create_session_factory(engine)() as session, make_client() as client:
            seed_sources(session)
            run = collect(session, client, trigger="scheduled")
            rows = select_stories(session)
            if not rows:
                return {"status": "empty", "run_id": run.id}
            if not all(email_config().get(k) for k in ("SMTP_HOST", "EMAIL_FROM", "EMAIL_TO")):
                return {"status": "email_unconfigured", "run_id": run.id, "count": len(rows)}
            for article, _ in rows:
                if article.summary_method != "openai":
                    article.summary, article.summary_method = summarize(article.title, article.description or "")
            digest = Digest(job_run_id=run.id, article_count=len(rows), status="pending")
            session.add(digest)
            session.flush()
            for i, (article, _) in enumerate(rows):
                session.add(DigestArticle(digest_id=digest.id, article_id=article.id, position=i))
            session.commit()
            try:
                sender(rows)
                digest.status = "sent"
            except Exception as exc:
                digest.status = "failed"
                log.warning("Email delivery failed (%s)", type(exc).__name__)
            session.commit()
            return {"status": digest.status, "run_id": run.id, "count": len(rows)}
    finally:
        collection_lock.release()

def read_setting(session, key, default=None):
    row = session.get(Setting, key)
    return row.value if row else default

def write_setting(session, key, value):
    row = session.get(Setting, key)
    if row:
        row.value = value
    else:
        session.add(Setting(key=key, value=value))
    session.commit()

class RelayScheduler:
    def __init__(self, engine):
        self.engine = engine
        self.scheduler = BackgroundScheduler(timezone="UTC")

    def tick(self):
        now = datetime.now(timezone.utc)
        with create_session_factory(self.engine)() as session:
            write_setting(session, "next_run_at", (now + INTERVAL).isoformat())
        try:
            result = execute_cycle(self.engine)
            log.info("Relay cycle: %s", result["status"])
        except Exception:
            log.exception("Relay cycle failed")

    def start(self):
        with create_session_factory(self.engine)() as session:
            # The single local worker may have been stopped mid-collection.
            for run in session.scalars(select(JobRun).where(JobRun.status == "running")):
                run.status = "interrupted"
                run.finished_at = datetime.now(timezone.utc)
                run.error_summary = "Worker stopped before completion"
            session.commit()
            if read_setting(session, "scheduler_enabled", "true") == "false":
                self.scheduler.start()
                return
            value = read_setting(session, "next_run_at")
            try:
                due = datetime.fromisoformat(value) if value else datetime.now(timezone.utc)
            except ValueError:
                due = datetime.now(timezone.utc)
        due = max(due, datetime.now(timezone.utc))
        self.scheduler.add_job(self.tick, "interval", seconds=INTERVAL.total_seconds(), next_run_time=due,
                               id="relay", max_instances=1, coalesce=True)
        self.scheduler.start()

    def stop(self):
        if self.scheduler.running:
            self.scheduler.shutdown(wait=True)

    def status(self):
        job = self.scheduler.get_job("relay") if self.scheduler.running else None
        return {"active": bool(job and job.next_run_time), "interval_hours": 2,
                "next_run_at": job.next_run_time if job else None}
