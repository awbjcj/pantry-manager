import sqlite3
import subprocess

import pytest
from alembic import command


def test_alembic_upgrade_creates_current_schema(migration_db):
    result = subprocess.run(
        ["uv", "run", "alembic", "upgrade", "head"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr

    con = sqlite3.connect(migration_db)
    cur = con.cursor()
    tables = {
        row[0]
        for row in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    assert {
        "household",
        "user",
        "receipt",
        "pantryitem",
        "shelflifecache",
        "pendingcorrection",
        "groupbinding",
        "cooksession",
        "shoppinglist",
        "savedrecipe",
        "pantrybatch",
    }.issubset(tables)

    def columns(table):
        return {row[1] for row in cur.execute(f"PRAGMA table_info('{table}')")}

    user_columns = columns("user")
    assert "llm_provider" in user_columns
    assert {"diet", "profile_note"}.isdisjoint(user_columns)
    assert {"diet", "exclusions_json", "preferred_cuisines_json", "max_cook_minutes",
            "household_size", "profile_note"} <= columns("household")
    assert {"feedback", "feedback_at"} <= columns("cooksession")
    assert "store_name" in columns("receipt")
    pantry_columns = columns("pantryitem")
    assert {"storage", "stored_on"} <= pantry_columns
    assert "frozen_on" not in pantry_columns

    group_foreign_keys = {
        (row[3], row[2], row[4])
        for row in cur.execute("PRAGMA foreign_key_list('groupbinding')").fetchall()
    }
    assert ("household_id", "household", "id") in group_foreign_keys
    assert ("bound_by_user_id", "user", "id") in group_foreign_keys

    indexes = {
        row[1]: bool(row[2])
        for row in cur.execute("PRAGMA index_list('receipt')").fetchall()
    }
    unique_columns = {
        tuple(row[2] for row in cur.execute(f"PRAGMA index_info('{name}')").fetchall())
        for name, is_unique in indexes.items()
        if is_unique
    }
    assert ("household_id", "photo_file_id") in unique_columns

    pantry_indexes = {
        row[0]
        for row in cur.execute(
            "SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='pantryitem'"
        ).fetchall()
    }
    assert "ix_pantry_household_status_expires" in pantry_indexes
    assert "ix_pantry_household_status_category_expires" in pantry_indexes
    assert "ix_pantry_source_receipt" in pantry_indexes

    pending_indexes = {
        row[0]
        for row in cur.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='index' AND tbl_name='pendingcorrection'"
        ).fetchall()
    }
    assert "ix_pending_household_status_created" in pending_indexes
    assert "ix_pending_item" in pending_indexes
    con.close()


def test_subscription_upgrade_preserves_legacy_terms_and_protects_new_links(
    migration_db, migration_config
):
    command.upgrade(migration_config, "a5b28e451343")
    with sqlite3.connect(migration_db) as db:
        db.execute("INSERT INTO household (id, created_at) VALUES (42, '2026-06-01')")
        db.execute("""INSERT INTO subscription
            (household_id, tier, status, telegram_charge_id, period_start, period_end,
             created_at, updated_at)
            VALUES (42, 'family', 'active', 'first', '2026-07-01', '2026-07-31',
                    '2026-06-01', '2026-07-01')""")
    command.upgrade(migration_config, "head")
    with sqlite3.connect(migration_db) as db:
        assert db.execute(
            "SELECT tier, telegram_charge_id, period_charge_id FROM subscription"
        ).fetchall() == [("family", "first", None)]
        db.execute("UPDATE subscription SET period_charge_id = 'renewal'")
    with pytest.raises(RuntimeError, match="Cannot downgrade"):
        command.downgrade(migration_config, "a5b28e451343")
    with sqlite3.connect(migration_db) as db:
        assert db.execute("SELECT period_charge_id FROM subscription").fetchone() == ("renewal",)


def test_store_batch_upgrade_preserves_existing_receipt_and_downgrades(
    migration_db, migration_config
):
    command.upgrade(migration_config, "0021_group_binding")
    with sqlite3.connect(migration_db) as con:
        con.execute("""INSERT INTO receipt
            (id, household_id, photo_file_id, purchase_date, purchase_date_source, scanned_at)
            VALUES (1, 1, 'old-receipt', '2026-09-22', 'receipt', '2026-09-23 12:00:00')""")
    command.upgrade(migration_config, "head")
    with sqlite3.connect(migration_db) as con:
        assert con.execute("SELECT photo_file_id, purchase_date, store_name FROM receipt").fetchone() == (
            "old-receipt", "2026-09-22", None)
        assert con.execute("SELECT count(*) FROM pantrybatch").fetchone() == (0,)
        for table in ("pantrybatch", "receipt"):
            assert "AUTOINCREMENT" in con.execute(
                "SELECT sql FROM sqlite_master WHERE name=?", (table,)
            ).fetchone()[0]
    command.downgrade(migration_config, "0021_group_binding")
    with sqlite3.connect(migration_db) as con:
        assert con.execute("SELECT photo_file_id, purchase_date FROM receipt").fetchone() == (
            "old-receipt", "2026-09-22")
        assert "store_name" not in {row[1] for row in con.execute("PRAGMA table_info('receipt')")}
    command.upgrade(migration_config, "head")


def test_receipt_upgrade_keeps_lot_links_and_skips_undone_ids(migration_db, migration_config):
    command.upgrade(migration_config, "94083f6eac9f")
    insert = """INSERT INTO receipt
        (household_id, photo_file_id, purchase_date, purchase_date_source, scanned_at)
        VALUES (1, ?, '2026-12-12', 'receipt', '2026-12-12 12:00:00')"""
    with sqlite3.connect(migration_db) as db:
        db.execute("INSERT INTO household (id, created_at) VALUES (1, '2026-12-12')")
        kept = db.execute(insert, ("kept",)).lastrowid
        undone = db.execute(insert, ("undone",)).lastrowid
        assert kept is not None and undone is not None
        db.executemany("""INSERT INTO pantryitem
            (household_id, raw_name, normalized_name, qty, purchased_on, shelf_life_days,
             shelf_life_source, ingest_shelf_life_source, expires_on, status, storage,
             created_via, source_receipt_id, created_at)
            VALUES (1, 'Milk', 'milk', 1, '2026-12-12', 1, 'llm', 'llm', '2026-12-13', ?,
                    'default', 'receipt', ?, '2026-12-12')""", [("active", kept), ("removed", None)])
        db.execute("DELETE FROM receipt WHERE id = ?", (undone,))

    command.upgrade(migration_config, "head")
    with sqlite3.connect(migration_db) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        new = db.execute(insert, ("new",)).lastrowid
        assert new is not None and new > undone
        db.execute("DELETE FROM receipt WHERE photo_file_id = 'new'")
        later = db.execute(insert, ("later",)).lastrowid
        assert later is not None and later > new
        db.execute("DELETE FROM receipt WHERE id = ?", (later,))
    command.downgrade(migration_config, "94083f6eac9f")
    with sqlite3.connect(migration_db) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert db.execute(
            "SELECT photo_file_id FROM pantryitem JOIN receipt ON receipt.id = source_receipt_id"
        ).fetchall() == [("kept",)]
        rolled_back = db.execute(insert, ("rolled-back",)).lastrowid
        assert rolled_back is not None and rolled_back > later
        db.execute("DELETE FROM receipt WHERE id = ?", (rolled_back,))
    command.upgrade(migration_config, "head")
    with sqlite3.connect(migration_db) as db:
        restored = db.execute(insert, ("restored",)).lastrowid
        assert restored is not None and restored > rolled_back


def test_preference_migration_preserves_undated_history_and_reverses(migration_db, migration_config):
    from datetime import UTC, date, datetime

    from sqlalchemy import text
    from sqlmodel import Session, select

    from app.db import make_engine
    from app.models import Household, PantryItem, PantryOutcome
    from app.pantry_service import mark_eaten

    command.upgrade(migration_config, "0022_receipt_store_batch")
    engine = make_engine(str(migration_db))
    with Session(engine) as db:
        now = datetime(2026, 10, 1, tzinfo=UTC)
        db.add(Household(id=1, created_at=now))
        db.commit()
        # Populate the historical schema, independently of today's User model.
        db.execute(text("""INSERT INTO user
            (telegram_id, chat_id, household_id, tz, digest_hour, llm_provider,
             lang, role, banned, created_at)
            VALUES (1, 1, 1, 'UTC', 8, 'anthropic', 'en', 'owner', 0, :now)"""),
            {"now": now.replace(tzinfo=None).isoformat(" ")})
        for item_id, status in ((1, "eaten"), (2, "tossed"), (3, "active")):
            db.add(PantryItem(
                id=item_id, household_id=1, raw_name="apple", normalized_name="apple",
                purchased_on=date(2026, 10, 1), shelf_life_days=10,
                shelf_life_source="llm", ingest_shelf_life_source="llm",
                expires_on=date(2026, 10, 11), status=status,
                created_via="manual", created_at=now,
            ))
        db.commit()
    command.upgrade(migration_config, "head")
    with Session(engine) as db:
        assert db.exec(select(PantryOutcome)).all() == []
        items = [db.get(PantryItem, n) for n in (1, 2, 3)]
        assert all(item is not None for item in items)
        assert [item.status for item in items if item is not None] == ["eaten", "tossed", "active"]
        mark_eaten(db, household_id=1, item_id=3, today=date(2026, 10, 2), user_id=1)
        outcome = db.get(PantryOutcome, 3)
        assert outcome is not None and outcome.user_id == 1
    command.downgrade(migration_config, "0022_receipt_store_batch")
    with sqlite3.connect(migration_db) as con:
        assert "pantryoutcome" not in {row[0] for row in con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert con.execute("SELECT status FROM pantryitem ORDER BY id").fetchall() == [
            ("eaten",), ("tossed",), ("eaten",)]
    command.upgrade(migration_config, "head")
    with Session(engine) as db:
        assert db.exec(select(PantryOutcome)).all() == []
    engine.dispose()
