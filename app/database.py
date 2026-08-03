"""
Sets up the connection to our SQLite database and gives the rest of the
app a way to talk to it through SQLAlchemy.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# Path to the SQLite database file. It will be created automatically
# in the project root the first time the app runs.
SQLALCHEMY_DATABASE_URL = "sqlite:///./recognition.db"

# `check_same_thread` is only needed for SQLite - it lets the same
# connection be used across the different threads FastAPI may use.
engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)

# SessionLocal is a factory that creates new database sessions
# (a session is basically a "conversation" with the database).
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base is the parent class every database model (table) will inherit from.
Base = declarative_base()


def get_db():
    """
    FastAPI dependency that opens a database session for a single
    request and always closes it afterwards, even if an error occurs.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
