from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import os
import smtplib
from sqlalchemy import select
from app.models import Article, Source, Digest, DigestArticle

def email_config():
    return {k: os.environ.get("RELAY_" + k, "") for k in
            ("SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_FROM", "EMAIL_TO")}

def select_stories(session, now=None, limit=5):
    now = now or datetime.now(timezone.utc)
    sent = session.execute(select(Article.id, Article.story_group_id)
        .join(DigestArticle, DigestArticle.article_id == Article.id)
        .join(Digest, Digest.id == DigestArticle.digest_id).where(Digest.status == "sent")).all()
    seen = {group or article_id for article_id, group in sent}
    rows = session.execute(select(Article, Source.name).join(Source, Source.id == Article.source_id)
        .where(Article.published_at >= now - timedelta(hours=24), Article.published_at <= now)
        .order_by(Article.relevance_score.desc(), Article.published_at.desc(), Article.id.desc()))
    result = []
    for article, source in rows:
        group = article.story_group_id or article.id
        if group in seen:
            continue
        seen.add(group)
        result.append((article, source))
        if len(result) >= limit:
            break
    return result

def format_digest(rows):
    lines = ["AI News Relay — Top stories", ""]
    for i, (article, source) in enumerate(rows, 1):
        label = "AI summary" if article.summary_method == "openai" else "Publisher excerpt"
        lines.extend([f"{i}. {article.title}", f"{source} | Relevance {article.relevance_score}/100",
                      f"{label}: {article.summary or article.description or article.title}", article.url, ""])
    return "\n".join(lines)

def send_email(rows, config=None, smtp_factory=smtplib.SMTP):
    config = config or email_config()
    if not all(config.get(k) for k in ("SMTP_HOST", "EMAIL_FROM", "EMAIL_TO")):
        raise ValueError("Email settings are incomplete")
    message = EmailMessage()
    message["Subject"] = "AI News Relay — Top stories"
    message["From"] = config["EMAIL_FROM"]
    message["To"] = config["EMAIL_TO"]
    message.set_content(format_digest(rows))
    with smtp_factory(config["SMTP_HOST"], int(config.get("SMTP_PORT") or 587), timeout=20) as smtp:
        smtp.starttls()
        if config.get("SMTP_USER"):
            smtp.login(config["SMTP_USER"], config.get("SMTP_PASSWORD", ""))
        smtp.send_message(message)

def deliver(session, sender=send_email, now=None):
    now = now or datetime.now(timezone.utc)
    rows = select_stories(session, now)
    if not rows:
        return {"status": "empty", "count": 0}
    # Associate the digest with the collection run in the scheduler.
    return {"status": "ready", "count": len(rows), "rows": rows}
