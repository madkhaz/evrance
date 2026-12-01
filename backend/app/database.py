import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Default: SQLite file fyp595.db inside the backend folder (no server needed).
# Docker / PostgreSQL: set DATABASE_URL, as docker-compose.yml already does.
_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite:///" + os.path.join(_BACKEND_DIR, "fyp595.db").replace("\\", "/"),
)

# SQLite + FastAPI: the same connection is used from different threads
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
