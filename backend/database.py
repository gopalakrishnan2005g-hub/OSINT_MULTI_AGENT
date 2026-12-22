
import os
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

# Use Render persistent storage when DATABASE_PATH is configured.
# Otherwise, store the database inside the backend directory.
DEFAULT_DATABASE_PATH = Path(__file__).resolve().parent / "osint.db"
DATABASE_PATH = Path(
    os.getenv("DATABASE_PATH", str(DEFAULT_DATABASE_PATH))
)

# Ensure the database directory exists.
DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

# SQLite connection.
engine = create_engine(
    f"sqlite:///{DATABASE_PATH.as_posix()}",
    connect_args={"check_same_thread": False},
)

# Database sessions.
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)

# Base class for SQLAlchemy models.
Base = declarative_base()
