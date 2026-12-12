"""Track current subscription charge

Revision ID: 94083f6eac9f
Revises: a5b28e451343
Create Date: 2026-12-12 08:10:53.782046
"""
import sqlalchemy as sa
from alembic import op

revision = "94083f6eac9f"
down_revision = "a5b28e451343"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Historical events lack Telegram's term expiry. The cancellation reference
    # can be many renewals old, so leave existing terms explicitly unlinked.
    op.add_column("subscription", sa.Column("period_charge_id", sa.String(), nullable=True))


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text("SELECT 1 FROM subscription WHERE period_charge_id IS NOT NULL LIMIT 1")
    ):
        raise RuntimeError(
            "Cannot downgrade after recording subscription term charges. "
            "Restore the database and application together."
        )
    with op.batch_alter_table("subscription") as batch_op:
        batch_op.drop_column("period_charge_id")
