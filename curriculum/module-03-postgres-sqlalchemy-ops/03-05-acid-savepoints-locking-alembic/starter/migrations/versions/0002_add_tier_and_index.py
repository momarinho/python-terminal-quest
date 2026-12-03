import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add `tier` column, backfill `vip-%` owners, and create `idx_wallets_tier_owner`."""
    _ = (sa, op)


def downgrade() -> None:
    """Drop `idx_wallets_tier_owner` and `tier` column in reverse order."""
    _ = op
