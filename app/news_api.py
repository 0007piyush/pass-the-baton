from datetime import datetime, timedelta, timezone
from threading import Lock
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select
from app.database import create_session_factory
from app.models import Article, JobRun, Source, SourceRun
from app.services.collector import collect, make_client, seed_sources

collection_lock = Lock()

def news_router(engine):
    router = APIRouter(prefix="/api/v1")
    Session = create_session_factory(engine)

    @router.post("/collect")
    def run_collection():
        if not collection_lock.acquire(blocking=False):
            raise HTTPException(409, "Collection already running")
        try:
            with Session() as session, make_client() as client:
                seed_sources(session)
                run = collect(session, client)
                return {"id": run.id, "status": run.status, "sources_checked": run.sources_checked,
                        "articles_found": run.articles_found, "articles_stored": run.articles_selected,
                        "errors": run.error_summary}
        finally:
            collection_lock.release()

    @router.get("/articles")
    def list_articles(hours: int = Query(24, ge=1, le=8760), limit: int = Query(50, ge=1, le=200),
                      offset: int = Query(0, ge=0), ranked: bool = False, unique_stories: bool = False):
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        with Session() as session:
            query = select(Article, Source.name).join(Source, Article.source_id == Source.id).where(
                Article.published_at >= cutoff, Article.published_at <= datetime.now(timezone.utc))
            if ranked:
                query = query.order_by(Article.relevance_score.desc())
            query = query.order_by(Article.published_at.desc(), Article.id.desc())
            if unique_stories:
                seen = set()
                rows = []
                for article, name in session.execute(query):
                    group = article.story_group_id or article.id
                    if group not in seen:
                        seen.add(group)
                        rows.append((article, name))
                rows = rows[offset:offset + limit]
            else:
                rows = session.execute(query.offset(offset).limit(limit)).all()
            return [{"id": a.id, "title": a.title, "url": a.url, "source": name,
                     "published_at": a.published_at.replace(tzinfo=timezone.utc).isoformat(),
                     "summary": a.summary, "summary_method": a.summary_method,
                     "story_group_id": a.story_group_id, "ranking_reason": a.ranking_reason, "relevance_score": a.relevance_score,
                     "topics": (a.relevance_reason or "").split(", ") if a.relevance_reason else []}
                    for a, name in rows]

    @router.get("/sources")
    def list_sources():
        with Session() as session:
            return [{"id": s.id, "name": s.name, "feed_url": s.feed_url, "enabled": s.enabled,
                     "last_checked_at": s.last_checked_at, "last_success_at": s.last_success_at}
                    for s in session.scalars(select(Source).order_by(Source.id))]

    @router.get("/runs")
    def list_runs(limit: int = Query(20, ge=1, le=100)):
        with Session() as session:
            runs = session.scalars(select(JobRun).order_by(JobRun.id.desc()).limit(limit))
            return [{"id": r.id, "status": r.status, "started_at": r.started_at,
                     "finished_at": r.finished_at, "sources_checked": r.sources_checked,
                     "articles_found": r.articles_found, "articles_stored": r.articles_selected,
                     "errors": r.error_summary} for r in runs]

    @router.get("/runs/{run_id}/sources")
    def run_sources(run_id: int):
        with Session() as session:
            if session.get(JobRun, run_id) is None:
                raise HTTPException(404, "Run not found")
            rows = session.execute(select(SourceRun, Source.name).join(Source, SourceRun.source_id == Source.id)
                                   .where(SourceRun.job_run_id == run_id))
            return [{"source": name, "status": r.status, "articles_stored": r.article_count,
                     "error": r.error_message} for r, name in rows]

    return router
