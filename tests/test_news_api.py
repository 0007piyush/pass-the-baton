from datetime import datetime, timezone
from email.utils import format_datetime
import httpx
from fastapi.testclient import TestClient
from app.database import create_database_engine, Base
from app.main import create_app
from app.services.collector import publication_time

def test_updated_only_is_not_publication():
    import feedparser
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Test</title><entry>
    <title>ChatGPT</title><id>1</id><updated>2026-12-27T12:00:00Z</updated>
    <link href="https://example.com/article"/></entry></feed>"""
    entry = feedparser.parse(atom).entries[0]
    assert publication_time(entry) is None

def test_collection_and_read_api(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'api.db').as_posix()}"
    engine = create_database_engine(url)
    Base.metadata.create_all(engine)
    engine.dispose()
    date = format_datetime(datetime.now(timezone.utc))
    xml = f"""<rss version="2.0"><channel><title>Test</title><link>https://example.com</link>
    <description>Test</description><item><title>ChatGPT context transfer</title>
    <link>https://example.com/story</link><pubDate>{date}</pubDate>
    <description>AI assistant update</description></item></channel></rss>"""
    def mock_client():
        return httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, text=xml)))
    monkeypatch.setattr("app.news_api.make_client", mock_client)
    app = create_app(url)
    with TestClient(app) as client:
        response = client.post("/api/v1/collect")
        assert response.status_code == 200
        assert response.json()["articles_stored"] == 1
        articles = client.get("/api/v1/articles").json()
        assert len(articles) == 1
        assert articles[0]["url"] == "https://example.com/story"
        assert client.post("/api/v1/collect").json()["articles_stored"] == 0
        assert len(client.get("/api/v1/runs").json()) == 2
        assert len(client.get("/api/v1/sources").json()) >= 8
        assert client.get("/api/v1/runs/99999/sources").status_code == 404
    app.state.engine.dispose()
