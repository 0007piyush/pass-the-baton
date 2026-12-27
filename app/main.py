from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.database import create_database_engine
from app.config import DEFAULT_DATABASE_URL
from app.news_api import news_router

def create_app(database_url: str = DEFAULT_DATABASE_URL):
    engine = create_database_engine(database_url)
    application = FastAPI(title="AI News Relay", version="0.1.0")
    application.state.engine = engine
    application.include_router(news_router(engine))

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    def home():
        return "<html><head><title>AI News Relay</title></head><body><h1>AI News Relay</h1><p>Foundation is running.</p><a href='/docs'>API documentation</a></body></html>"

    @application.get("/api/v1/health")
    def health():
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
                connection.execute(text("SELECT 1 FROM sources LIMIT 1"))
            return {"status": "ok", "database": "connected"}
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="Database unavailable or not initialized") from exc

    return application

app = create_app()
