"""Engine and session factory (SQLite)."""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.db.migrate import migrate
from app.db.models import Base


def make_engine(database_url: str) -> Engine:
    # check_same_thread=False: FastAPI runs sync endpoints in a thread pool.
    engine = create_engine(database_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _enable_foreign_keys(dbapi_connection, _):  # pragma: no cover - trivial
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")  # needed for ON DELETE CASCADE in SQLite
        cursor.close()

    return engine


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    migrate(engine)  # columns/indexes added after a database was first created


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Yield a session and always close it. Used by the FastAPI dependency."""
    db = factory()
    try:
        yield db
    finally:
        db.close()
