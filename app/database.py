from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.config import DEFAULT_DATABASE_URL

class Base(DeclarativeBase):
    pass

def create_database_engine(url: str = DEFAULT_DATABASE_URL):
    engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite:") else {})
    if url.startswith("sqlite:"):
        @event.listens_for(engine, "connect")
        def enable_foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
    return engine

def create_session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False)
