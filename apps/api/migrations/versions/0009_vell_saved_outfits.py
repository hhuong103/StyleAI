"""Save owned outfit selections separately from generated try-on images."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "vell_saved_outfits",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "model_id", sa.String(36), sa.ForeignKey("vell_model_presets.id"), nullable=False
        ),
        sa.Column("model_asset_version", sa.Integer(), nullable=False),
        sa.Column("outfit_id", sa.String(36), sa.ForeignKey("vell_compositions.id")),
        sa.Column("illustrative_id", sa.String(80)),
        sa.Column("name", sa.String(120), nullable=False),
        sa.CheckConstraint(
            "(outfit_id IS NULL) <> (illustrative_id IS NULL)", name="ck_vell_saved_outfit_source"
        ),
        sa.UniqueConstraint(
            "user_id", "model_id", "outfit_id", name="uq_vell_saved_catalog_outfit"
        ),
        sa.UniqueConstraint(
            "user_id", "model_id", "illustrative_id", name="uq_vell_saved_illustrative_outfit"
        ),
    )
    op.create_index("ix_vell_saved_outfits_user_id", "vell_saved_outfits", ["user_id"])


def downgrade():
    op.drop_index("ix_vell_saved_outfits_user_id", table_name="vell_saved_outfits")
    op.drop_table("vell_saved_outfits")
