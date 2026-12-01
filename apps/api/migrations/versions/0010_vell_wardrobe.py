"""Register existing pre-styled looks against their model identity."""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    looks = op.create_table(
        "vell_wardrobe_looks",
        sa.Column(
            "model_id", sa.String(36), sa.ForeignKey("vell_model_presets.id"), primary_key=True
        ),
        sa.Column("look_id", sa.String(80), primary_key=True),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("categories", sa.JSON(), nullable=False),
        sa.Column("garments", sa.JSON(), nullable=False),
    )
    manifest = json.loads(
        (Path(__file__).resolve().parents[2] / "app/modules/vell/wardrobe-v1.json").read_text(
            encoding="utf8"
        )
    )
    for model_id, name in op.get_bind().execute(sa.text("SELECT id, name FROM vell_model_presets")):
        rows = [dict(model_id=model_id, **entry) for entry in manifest.get(name, [])]
        if rows:
            op.bulk_insert(looks, rows)


def downgrade():
    op.drop_table("vell_wardrobe_looks")
