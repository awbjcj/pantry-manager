"""Shared test infrastructure; database contents remain isolated per test."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from shutil import copyfile

import pytest
from alembic.config import Config
from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, create_engine

from app.db import make_engine, make_session_factory
from app.models import Household, User


@pytest.fixture(scope="session")
def _empty_sqlite_schema(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build only the schema once per process, never sharing seeded data."""
    path = tmp_path_factory.mktemp("sqlite-schema") / "empty.db"
    engine = create_engine(f"sqlite:///{path.as_posix()}")
    try:
        SQLModel.metadata.create_all(engine)
    finally:
        # Close all connections before copying, including on Windows. This
        # template uses SQLite's default rollback journal, not a WAL sidecar.
        engine.dispose()
    return path


@pytest.fixture
def sqlite_db_path(_empty_sqlite_schema: Path, tmp_path: Path) -> Path:
    """A fresh on-disk database with real commits and independent connections.

    Copying a closed, empty schema avoids repeating dozens of CREATE TABLE /
    CREATE INDEX disk writes per test. Each test still owns a separate file,
    and its usual engine factory controls connection pragmas and pooling.
    Migration tests must start with an empty path instead of using this fixture.
    """
    path = tmp_path / "test.db"
    copyfile(_empty_sqlite_schema, path)
    return path


@pytest.fixture
def memory_engine(_empty_sqlite_schema: Path) -> Iterator[Engine]:
    """Copy the schema into a private in-memory database for this test."""
    engine = create_engine("sqlite:///:memory:")
    try:
        with closing(sqlite3.connect(_empty_sqlite_schema)) as template, engine.connect() as db:
            connection = db.connection.driver_connection
            assert isinstance(connection, sqlite3.Connection)
            template.backup(connection)
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def session(memory_engine: Engine) -> Iterator[Session]:
    with Session(memory_engine) as db:
        yield db


@pytest.fixture
def household_id(session: Session) -> int:
    household = Household(created_at=datetime.now(UTC))
    session.add(household)
    session.commit()
    assert household.id is not None
    return household.id


@pytest.fixture
def user_chat_id() -> int:
    return 1


def _seed_user(engine: Engine, user_chat_id: int) -> None:
    """Seed Telegram user 1 and their household in the test's own database."""
    with Session(engine) as db:
        now = datetime.now(UTC)
        household = Household(created_at=now)
        db.add(household)
        db.flush()
        assert household.id is not None
        db.add(User(telegram_id=1, chat_id=user_chat_id, household_id=household.id, created_at=now))
        db.commit()


@pytest.fixture
def user_engine(memory_engine: Engine, user_chat_id: int) -> Engine:
    _seed_user(memory_engine, user_chat_id)
    return memory_engine


@pytest.fixture
def disk_user_engine(sqlite_db_path: Path, user_chat_id: int) -> Iterator[Engine]:
    """Use production SQLite settings for handlers that yield to another writer."""
    engine = make_engine(str(sqlite_db_path))
    try:
        _seed_user(engine, user_chat_id)
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def check_sqlite_writer(sqlite_db_path: Path):
    def check():
        with closing(sqlite3.connect(sqlite_db_path, timeout=0.05)) as other:
            other.execute("BEGIN IMMEDIATE")
            other.rollback()

    return check


@pytest.fixture
def session_factory(user_engine: Engine):
    """Independent sessions for handlers acting on the seeded user."""
    return make_session_factory(user_engine)


@pytest.fixture
def migration_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "migration.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    return path


@pytest.fixture
def migration_config(migration_db: Path) -> Config:
    # Historical revisions run on a fresh file. Avoid loading alembic.ini's
    # process-wide logging configuration into pytest.
    config = Config()
    config.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
    return config
