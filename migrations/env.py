from alembic import context
from sqlalchemy import engine_from_config, pool
from app.config import DEFAULT_DATABASE_URL
from app.database import Base
import app.models

config = context.config
url = config.attributes.get("database_url", DEFAULT_DATABASE_URL)

def run_migrations_offline():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()

def run_migrations_online():
    from app.database import create_database_engine
    engine = create_database_engine(url)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()

if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
