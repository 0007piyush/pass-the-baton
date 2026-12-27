from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
import calendar
import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import feedparser
import httpx
from sqlalchemy import select
from app.models import Article, ArticleTopic, JobRun, Source, SourceRun, Topic
from app.services.sources import DEFAULT_SOURCES, TOPIC_KEYWORDS
from app.services.intelligence import enrich

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
    def handle_data(self, data):
        self.parts.append(data)

def plain_text(value: str) -> str:
    parser = TextExtractor()
    parser.feed(value or "")
    return re.sub(r"\s+", " ", " ".join(parser.parts)).strip()

def normalize_url(value: str) -> str | None:
    try:
        p = urlsplit(value.strip())
        if p.scheme.lower() not in ("http", "https") or not p.hostname or p.username or p.password:
            return None
        host = p.hostname.lower()
        if ":" in host:
            host = f"[{host}]"
        port = p.port
        if port and not (p.scheme.lower() == "https" and port == 443 or p.scheme.lower() == "http" and port == 80):
            host += f":{port}"
        query = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                 if not k.lower().startswith("utm_") and k.lower() not in {"fbclid", "gclid"}]
        return urlunsplit((p.scheme.lower(), host, p.path or "/", urlencode(query), ""))
    except (ValueError, TypeError):
        return None

def publication_time(entry) -> datetime | None:
    # Only publication dates qualify. An updated timestamp can make old news look new.
    entry = dict(entry)  # Avoid feedparser aliases from updated to published.
    parsed = entry.get("published_parsed")
    if parsed:
        try:
            return datetime.fromtimestamp(calendar.timegm(parsed), timezone.utc)
        except (ValueError, OverflowError, TypeError):
            return None
    raw = entry.get("published")
    if raw:
        try:
            date = parsedate_to_datetime(raw)
            return date.replace(tzinfo=date.tzinfo or timezone.utc).astimezone(timezone.utc)
        except (ValueError, TypeError, OverflowError):
            try:
                date = datetime.fromisoformat(raw.replace("Z", "+00:00"))
                return date.replace(tzinfo=date.tzinfo or timezone.utc).astimezone(timezone.utc)
            except (ValueError, TypeError):
                pass
    return None

def classify(title: str, description: str, keywords=None) -> list[str]:
    text = (title + " " + description).lower()
    return [topic for topic, words in (keywords if keywords is not None else TOPIC_KEYWORDS).items() if any(word.lower() in text for word in words if word)]

def seed_sources(session):
    for name, url, category in DEFAULT_SOURCES:
        if not session.scalar(select(Source).where(Source.feed_url == url)):
            session.add(Source(name=name, feed_url=url, category=category))
    for name, words in TOPIC_KEYWORDS.items():
        if not session.scalar(select(Topic).where(Topic.name == name)):
            session.add(Topic(name=name, keywords=words))
    session.commit()

def fetch_feed(client, url):
    try:
        response = client.get(url)
        response.raise_for_status()
        feed = feedparser.parse(response.content)
        if not feed.get("version") and not feed.entries:
            raise ValueError("Response is not a readable feed")
        return feed, None
    except (httpx.HTTPError, ValueError) as exc:
        return None, exc

def collect(session, client: httpx.Client, now: datetime | None = None, trigger: str = "manual"):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError("now must include a timezone")
    now = now.astimezone(timezone.utc)
    cutoff = now - timedelta(hours=24)
    run = JobRun(trigger_type=trigger, status="running", started_at=now)
    session.add(run)
    session.commit()
    sources = list(session.scalars(select(Source).where(Source.enabled.is_(True)).order_by(Source.id)))
    topics = {t.name: (t.id, t.keywords) for t in session.scalars(select(Topic).where(Topic.enabled.is_(True)))}
    keywords = {name: data[1] for name, data in topics.items()}
    errors = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        fetched = list(pool.map(lambda source: fetch_feed(client, source.feed_url), sources))
    for source, (feed, failure) in zip(sources, fetched):
        run.sources_checked += 1
        source.last_checked_at = now
        try:
            if failure is not None:
                raise failure
        except (httpx.HTTPError, ValueError) as exc:
            message = f"{type(exc).__name__}: {exc}"[:500]
            errors.append(source.name + ": " + message)
            session.add(SourceRun(job_run_id=run.id, source_id=source.id, status="failed", error_message=message, checked_at=now))
            session.commit()
            continue
        count = 0
        for entry in feed.entries:
            run.articles_found += 1
            published = publication_time(entry)
            if published is None or not cutoff <= published <= now:
                continue
            original = entry.get("link", "")
            normalized = normalize_url(original)
            title = plain_text(entry.get("title", ""))
            description = plain_text(entry.get("summary", ""))[:1000]
            if not normalized or not title:
                continue
            matched = [name for name in classify(title, description, keywords) if name in topics]
            if not matched:
                continue
            if session.scalar(select(Article.id).where(Article.normalized_url == normalized)):
                continue
            article = Article(source_id=source.id, title=title, url=normalized, normalized_url=normalized,
                              description=description, summary=description or None,
                              published_at=published, discovered_at=now,
                              relevance_score=min(100, 50 + 15 * len(matched)),
                              relevance_reason=", ".join(matched))
            session.add(article)
            session.flush()
            enrich(session, article, matched, source.priority, now)
            for name in matched:
                session.add(ArticleTopic(article_id=article.id, topic_id=topics[name][0]))
            count += 1
        run.articles_selected += count
        source.last_success_at = now
        session.add(SourceRun(job_run_id=run.id, source_id=source.id, status="completed", article_count=count, checked_at=now))
        session.commit()
    run.status = "failed" if errors and len(errors) == len(sources) else "partial" if errors else "completed"
    run.error_summary = "\n".join(errors) or None
    run.finished_at = datetime.now(timezone.utc) if trigger == "manual" and abs((datetime.now(timezone.utc) - now).total_seconds()) < 60 else now
    session.commit()
    return run

def make_client():
    return httpx.Client(timeout=12, follow_redirects=True, headers={"User-Agent": "AI-News-Relay/0.2 RSS reader"})
