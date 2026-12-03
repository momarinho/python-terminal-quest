import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add `tier` column, backfill `vip-%` owners, and create `idx_wallets_tier_owner`."""
    op.add_column(
        "wallets",
        sa.Column("tier", sa.String(length=32), nullable=False, server_default="standard"),
    )
    op.execute("UPDATE wallets SET tier = 'vip' WHERE owner_name LIKE 'vip-%'")
    op.create_index("idx_wallets_tier_owner", "wallets", ["tier", "owner_name"])


def downgrade() -> None:
    """Drop `idx_wallets_tier_owner` and `tier` column in reverse order."""
    op.drop_index("idx_wallets_tier_owner", table_name="wallets")
    op.drop_column("wallets", "tier")
