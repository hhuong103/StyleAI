"""Populate fictional model profile measurements."""

import sqlalchemy as sa
from alembic import op

from app.modules.vell.model_measurements import illustrative_measurements

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    for row in connection.execute(
        sa.text("SELECT id, name, presentation FROM vell_model_presets")
    ).mappings():
        height, weight = illustrative_measurements(row["name"], row["presentation"])
        connection.execute(
            sa.text(
                "UPDATE vell_model_presets SET height_cm=COALESCE(height_cm,:height), "
                "weight_kg=COALESCE(weight_kg,:weight) WHERE id=:id"
            ),
            {"height": height, "weight": weight, "id": row["id"]},
        )


def downgrade():
    # Preserve profile data because later edits may have replaced defaults.
    pass
