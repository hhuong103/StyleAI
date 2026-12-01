"""Store the declared age of each fictional VELL model."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None

AGES = {
    "Han Seo-yeon": 23,
    "VELL Utility": 29,
    "Minh": 26,
    "Marcus": 30,
    "Alex": 35,
    "Linh": 24,
    "Amara": 27,
    "Sofia": 28,
}


def upgrade():
    op.add_column("vell_model_presets", sa.Column("display_age", sa.Integer(), nullable=True))
    op.create_check_constraint(
        "ck_vell_model_display_age",
        "vell_model_presets",
        "display_age IS NULL OR display_age BETWEEN 18 AND 100",
    )
    table = sa.table(
        "vell_model_presets",
        sa.column("name", sa.String()),
        sa.column("display_age", sa.Integer()),
    )
    for name, age in AGES.items():
        op.execute(table.update().where(table.c.name == name).values(display_age=age))


def downgrade():
    op.drop_constraint("ck_vell_model_display_age", "vell_model_presets", type_="check")
    op.drop_column("vell_model_presets", "display_age")
