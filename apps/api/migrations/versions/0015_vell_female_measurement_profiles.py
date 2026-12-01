"""Align every female model with the approved height and weight profiles."""

import sqlalchemy as sa
from alembic import op

from app.modules.vell.model_measurements import illustrative_measurements

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, name FROM vell_model_presets WHERE presentation='FEMALE'")
    ).mappings()
    for row in rows:
        height, weight = illustrative_measurements(row["name"], "FEMALE")
        connection.execute(
            sa.text(
                "UPDATE vell_model_presets SET height_cm=:height, weight_kg=:weight "
                "WHERE id=:id"
            ),
            {"height": height, "weight": weight, "id": row["id"]},
        )
    op.create_check_constraint(
        "ck_vell_female_measurement_profile",
        "vell_model_presets",
        "presentation != 'FEMALE' OR ("
        "(height_cm=170 AND weight_kg BETWEEN 49 AND 53) OR "
        "(height_cm=173 AND weight_kg BETWEEN 52 AND 55) OR "
        "(height_cm=175 AND weight_kg BETWEEN 53 AND 56) OR "
        "(height_cm=178 AND weight_kg BETWEEN 54 AND 58) OR "
        "(height_cm=180 AND weight_kg BETWEEN 55 AND 59) OR "
        "(height_cm=183 AND weight_kg BETWEEN 57 AND 61))",
    )


def downgrade():
    op.drop_constraint(
        "ck_vell_female_measurement_profile", "vell_model_presets", type_="check"
    )
