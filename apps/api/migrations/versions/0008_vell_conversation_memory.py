"""Persist VELL conversation memory without changing legacy collection data."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vell_conversations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "studio_session_id",
            sa.String(36),
            sa.ForeignKey("vell_sessions.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "fashion_preferences", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False
        ),
        sa.Column(
            "recommended_outfits", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False
        ),
        sa.Column(
            "selected_reference", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=True
        ),
        sa.Column(
            "conversation_state", sa.JSON().with_variant(JSONB(), "postgresql"), nullable=False
        ),
        sa.CheckConstraint("version >= 1", name="ck_vell_conversation_version"),
    )
    op.create_index("ix_vell_conversations_user_id", "vell_conversations", ["user_id"])


def downgrade():
    op.drop_index("ix_vell_conversations_user_id", table_name="vell_conversations")
    op.drop_table("vell_conversations")
