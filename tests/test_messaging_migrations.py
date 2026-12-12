import sqlite3
from datetime import UTC, datetime

import pytest
from alembic import command
from sqlalchemy import text
from sqlmodel import Session

from app.db import make_engine
from app.models import Household, PaymentEvent, User


def test_identity_upgrade_preserves_ledger_and_guards_post_migration_writes(
    migration_db, migration_config
):
    command.upgrade(migration_config, "0023_pantry_outcome")
    engine = make_engine(str(migration_db))
    with Session(engine) as session:
        session.add(Household(id=1, created_at=datetime(2026, 10, 1, tzinfo=UTC)))
        session.commit()
        session.execute(
            text("""INSERT INTO user (telegram_id,chat_id,household_id,tz,digest_hour,llm_provider,lang,role,banned,created_at)
            VALUES (42,42,1,'UTC',8,'anthropic','zh','owner',0,'2026-10-01 00:00:00')""")
        )
        session.add(
            PaymentEvent(
                household_id=1,
                telegram_charge_id="original-charge",
                kind="topup",
                sku="receipt-pack",
                stars=42,
                payer_telegram_id=42,
                payload_json='{"unaltered":"historical"}',
                created_at=datetime(2026, 10, 1, tzinfo=UTC),
            )
        )
        session.commit()
    with sqlite3.connect(migration_db) as db:
        ledger_before = db.execute("SELECT * FROM paymentevent").fetchall()
    command.upgrade(migration_config, "head")
    with sqlite3.connect(migration_db) as db:
        assert db.execute(
            "SELECT id,telegram_id,chat_id,lang FROM user"
        ).fetchall() == [(42, 42, 42, "zh")]
        assert db.execute(
            "SELECT connection_id,external_user_id,user_id FROM externalidentity"
        ).fetchall() == [("legacy-telegram", "42", 42)]
        assert db.execute(
            "SELECT user_id,external_conversation_id,opted_in FROM notificationdestination"
        ).fetchall() == [(42, "42", 1)]
        assert db.execute("SELECT * FROM paymentevent").fetchall() == ledger_before
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    command.downgrade(migration_config, "0023_pantry_outcome")
    command.upgrade(migration_config, "head")
    with Session(engine) as session:
        session.add(
            User(
                household_id=1,
                role="member",
                created_at=datetime(2026, 10, 1, tzinfo=UTC),
            )
        )
        session.commit()
    with pytest.raises(RuntimeError, match="restore database and application together"):
        command.downgrade(migration_config, "0023_pantry_outcome")
    with sqlite3.connect(migration_db) as db:
        assert db.execute("SELECT count(*) FROM user").fetchone()[0] == 2
        assert db.execute(
            "SELECT name FROM sqlite_master WHERE name='messagingmessage'"
        ).fetchone()
        assert db.execute("SELECT * FROM paymentevent").fetchall() == ledger_before
    engine.dispose()


@pytest.mark.parametrize("revision", ["385cb579c777", "a5b28e451343"])
def test_downgrade_preserves_configured_connections_before_first_message(
    migration_db, migration_config, revision
):
    command.upgrade(migration_config, revision)
    with sqlite3.connect(migration_db) as db:
        db.execute("""
            INSERT INTO messagingconnection
            (id, provider, label, settings_json, credential_source, enabled, state,
             revision, inbound_verified, created_at)
            VALUES ('managed', 'slack', 'Team', '{}', 'managed', 0, 'unconfigured',
                    1, 0, CURRENT_TIMESTAMP)
        """)
    with pytest.raises(RuntimeError, match="Cannot downgrade"):
        command.downgrade(migration_config, "0023_pantry_outcome")
    with sqlite3.connect(migration_db) as db:
        assert db.execute("SELECT version_num FROM alembic_version").fetchone() == (revision,)
        assert db.execute(
            "SELECT label FROM messagingconnection WHERE id='managed'"
        ).fetchone() == ("Team",)
