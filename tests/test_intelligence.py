from datetime import datetime, timezone, timedelta
import httpx
from sqlalchemy import select
from app.database import Base, create_database_engine, create_session_factory
from app.models import Article, Source
from app.services.intelligence import same_story, rank, summarize, enrich

def test_story_matching():
    assert same_story("Google Gemini context transfer tools arrive", "Google Gemini context transfer tools launch")
    assert not same_story("Google Gemini context transfer tools", "Google Gemini pricing changes")
    assert not same_story("OpenAI GPT 5 context tools", "OpenAI GPT 6 context tools")

def test_ranking_prioritizes_project_fit():
    direct, reason = rank("ChatGPT context transfer", "", ["Context transfer"], 8, 1)
    broad, _ = rank("General technology news", "", [], 3, 20)
    assert direct > broad
    assert "project fit" in reason

def test_extractive_without_key():
    result, method = summarize("Title", "First sentence. Second sentence. Third sentence.", api_key="")
    assert result == "First sentence. Second sentence."
    assert method == "extractive"

def test_ai_response_and_fallback():
    def good(request):
        assert request.url.host == "api.openai.com"
        return httpx.Response(200, json={"choices": [{"message": {"content": "A factual summary."}}]})
    with httpx.Client(transport=httpx.MockTransport(good)) as client:
        assert summarize("Title", "Source text.", client, "test-key") == ("A factual summary.", "openai")
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(429))) as client:
        assert summarize("Title", "Source text.", client, "test-key") == ("Source text.", "extractive")

def test_enrichment_groups_related_articles(tmp_path):
    engine = create_database_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    Base.metadata.create_all(engine)
    now = datetime.now(timezone.utc)
    with create_session_factory(engine)() as session:
        source = Source(name="Test", feed_url="https://example.com/feed")
        session.add(source)
        session.flush()
        a = Article(source_id=source.id, title="Google Gemini context transfer tools arrive", url="https://example.com/a", normalized_url="https://example.com/a", published_at=now)
        b = Article(source_id=source.id, title="Google Gemini context transfer tools launch", url="https://example.com/b", normalized_url="https://example.com/b", published_at=now)
        session.add_all([a,b])
        session.flush()
        enrich(session, a, ["Context transfer"], now=now, use_ai=False)
        enrich(session, b, ["Context transfer"], now=now, use_ai=False)
        session.commit()
        assert a.story_group_id == b.story_group_id == a.id
        assert a.ranking_reason and a.summary_method == "extractive"
    engine.dispose()
