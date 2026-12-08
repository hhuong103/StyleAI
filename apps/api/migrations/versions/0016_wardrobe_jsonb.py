"""Align wardrobe JSON columns with the PostgreSQL ORM mapping."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for column in ("categories", "garments"):
        op.alter_column(
            "vell_wardrobe_looks",
            column,
            existing_type=sa.JSON(),
            type_=postgresql.JSONB(),
            existing_nullable=False,
            postgresql_using=f"{column}::jsonb",
        )


def downgrade():
    if op.get_bind().dialect.name != "postgresql":
        return
    for column in ("categories", "garments"):
        op.alter_column(
            "vell_wardrobe_looks",
            column,
            existing_type=postgresql.JSONB(),
            type_=sa.JSON(),
            existing_nullable=False,
            postgresql_using=f"{column}::json",
        )
