"""Optional declared measurements for illustrative models."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("vell_model_presets", sa.Column("height_cm", sa.Integer(), nullable=True))
    op.add_column("vell_model_presets", sa.Column("weight_kg", sa.Integer(), nullable=True))


def downgrade():
    op.drop_column("vell_model_presets", "weight_kg")
    op.drop_column("vell_model_presets", "height_cm")
