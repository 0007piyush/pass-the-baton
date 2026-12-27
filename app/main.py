from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from app.database import create_database_engine
from app.config import DEFAULT_DATABASE_URL
from app.news_api import news_router
from app.scheduling import RelayScheduler, execute_cycle
from pathlib import Path

def create_app(database_url: str = DEFAULT_DATABASE_URL, enable_scheduler: bool = False):
    engine = create_database_engine(database_url)
    relay = RelayScheduler(engine)
    @asynccontextmanager
    async def lifespan(application):
        if enable_scheduler:
            relay.start()
        try:
            yield
        finally:
            relay.stop()
    application = FastAPI(title="AI News Relay", version="0.4.0", lifespan=lifespan)

    @application.post("/api/v1/scheduler/run")
    def run_scheduler():
        return execute_cycle(engine)

    @application.get("/api/v1/scheduler/status")
    def scheduler_status():
        return relay.status()
    application.state.engine = engine
    application.include_router(news_router(engine))

    @application.get("/", response_class=HTMLResponse, include_in_schema=False)
    def home():
        return (Path(__file__).parent / "dashboard.html").read_text(encoding="utf-8")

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

app = create_app(enable_scheduler=True)
