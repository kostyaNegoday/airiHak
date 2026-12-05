"""Persist detection scenes and their media references."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261205_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scenes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("media_filename", sa.String(length=64), nullable=False),
        sa.CheckConstraint("status IN ('draft', 'saved')", name="ck_scenes_status"),
    )
    op.create_index("ix_scenes_saved_at_id", "scenes", ["saved_at", "id"])


def downgrade() -> None:
    op.drop_index("ix_scenes_saved_at_id", table_name="scenes")
    op.drop_table("scenes")
