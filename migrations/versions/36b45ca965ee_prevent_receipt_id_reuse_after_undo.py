"""Prevent receipt ID reuse after undo

Revision ID: 36b45ca965ee
Revises: 94083f6eac9f
Create Date: 2026-12-12 09:14:42.151378
"""
from alembic import op

revision = "36b45ca965ee"
down_revision = "94083f6eac9f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Do not reset the sequence on a second upgrade after a code rollback.
    ddl = op.get_bind().exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'receipt'"
    ).scalar_one()
    if "AUTOINCREMENT" not in ddl.upper():
        # SQLite requires a rebuild to change the primary key's allocation policy.
        with op.batch_alter_table(
            "receipt", recreate="always", table_kwargs={"sqlite_autoincrement": True}
        ):
            pass
    # Every scan that issued an Undo button created at least one lot. Even
    # when Undo deleted the receipt before this upgrade, its lots remain.
    op.execute("""
        UPDATE sqlite_sequence
        SET seq = max(seq, (SELECT coalesce(max(id), 0) FROM pantryitem))
        WHERE name = 'receipt'
    """)


def downgrade() -> None:
    # Older code accepts AUTOINCREMENT. Rebuilding without it would let a
    # still-visible Undo button target a different receipt after rollback.
    pass
