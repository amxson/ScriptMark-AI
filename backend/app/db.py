"""Database setup. SQLite by default; set SCRIPTMARK_DB for another SQLAlchemy URL."""
import os
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

DATA_DIR = Path(os.environ.get("SCRIPTMARK_DATA", Path(__file__).resolve().parents[2] / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_URL = os.environ.get("SCRIPTMARK_DB", f"sqlite:///{(DATA_DIR / 'scriptmark.db').as_posix()}")

engine = create_engine(DB_URL, connect_args={"check_same_thread": False, "timeout": 30} if DB_URL.startswith("sqlite") else {})

if DB_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _pragmas(conn, _):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from . import models  # noqa: F401  (registers tables)
    Base.metadata.create_all(engine)
    # create_all does not add columns to an existing table; keep older local databases usable.
    if "page_texts" not in {c["name"] for c in inspect(engine).get_columns("answers")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE answers ADD COLUMN page_texts JSON"))
