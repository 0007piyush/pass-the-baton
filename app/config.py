from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATABASE_URL = f"sqlite:///{(ROOT / 'data' / 'news_relay.db').as_posix()}"
