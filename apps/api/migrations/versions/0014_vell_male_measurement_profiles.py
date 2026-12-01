"""Align every male model with the approved height and weight profiles."""

import sqlalchemy as sa
from alembic import op

from app.modules.vell.model_measurements import illustrative_measurements

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    connection = op.get_bind()
    rows = connection.execute(
        sa.text("SELECT id, name FROM vell_model_presets WHERE presentation='MALE'")
    ).mappings()
    for row in rows:
        height, weight = illustrative_measurements(row["name"], "MALE")
        connection.execute(
            sa.text(
                "UPDATE vell_model_presets SET height_cm=:height, weight_kg=:weight "
                "WHERE id=:id"
            ),
            {"height": height, "weight": weight, "id": row["id"]},
        )
    op.create_check_constraint(
        "ck_vell_male_measurement_profile",
        "vell_model_presets",
        "presentation != 'MALE' OR ("
        "(height_cm=180 AND weight_kg BETWEEN 70 AND 80) OR "
        "(height_cm=183 AND weight_kg BETWEEN 73 AND 83) OR "
        "(height_cm=185 AND weight_kg BETWEEN 75 AND 85) OR "
        "(height_cm=188 AND weight_kg BETWEEN 77 AND 87) OR "
        "(height_cm=190 AND weight_kg BETWEEN 79 AND 89) OR "
        "(height_cm=193 AND weight_kg BETWEEN 81 AND 91) OR "
        "(height_cm=195 AND weight_kg BETWEEN 83 AND 93))",
    )


def downgrade():
    op.drop_constraint(
        "ck_vell_male_measurement_profile", "vell_model_presets", type_="check"
    )
