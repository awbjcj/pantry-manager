import sqlite3
from pathlib import Path

from sqlalchemy import Engine, event
from sqlmodel import Session, create_engine


def begin_immediate(session: Session) -> None:
    """Reserve SQLite's writer before a read/check/write operation.

    The caller owns commit or rollback. A session may have read an identity
    before SQLite started a transaction, so refresh cached rows under the lock.
    """
    connection = session.connection()
    dbapi = connection.connection.driver_connection
    if isinstance(dbapi, sqlite3.Connection) and not dbapi.in_transaction:
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        session.flush()
        session.expire_all()


def make_engine(database_path: str) -> Engine:
    Path(database_path).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        f"sqlite:///{database_path}",
        echo=False,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_pragmas(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def make_session_factory(engine: Engine):
    def factory() -> Session:
        return Session(engine)

    return factory
