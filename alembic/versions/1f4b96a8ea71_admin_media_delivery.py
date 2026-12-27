"""Track protected media delivery separately from text alerts."""

from alembic import op
import sqlalchemy as sa

revision = "1f4b96a8ea71"
down_revision = "9c2a6f17d430"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("notify_admin_media", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("activity_events", sa.Column("admin_media_state", sa.String(16)))


def downgrade() -> None:
    op.drop_column("activity_events", "admin_media_state")
    op.drop_column("jobs", "notify_admin_media")
