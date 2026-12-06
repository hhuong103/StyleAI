"""Install existing, licensed fictional model assets. Never imports merchant products."""

import hashlib
import shutil
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from app.core.config import settings
from app.db.session import SessionLocal
from app.modules.vell.domain_models import ModelPreset, WardrobeLook
from app.modules.vell.roster_looks import roster_looks
from app.modules.vell.wardrobe import install_looks

ASIAN_ROSTER = (
    ("Nam Phan", "MALE", 25),
    ("Jiho Park", "MALE", 26),
    ("Ren Sato", "MALE", 27),
    ("Paolo Reyes", "MALE", 28),
    ("Kiet Suriya", "MALE", 29),
    ("Huy Tran", "MALE", 30),
    ("Junwoo Kim", "MALE", 32),
    ("Daichi Mori", "MALE", 35),
    ("Enzo Cruz", "MALE", 40),
    ("Niran Chai", "MALE", 43),
    ("Mai Pham", "FEMALE", 25),
    ("Yuna Choi", "FEMALE", 26),
    ("Aoi Tanaka", "FEMALE", 27),
    ("Lia Santos", "FEMALE", 28),
    ("Mali Arun", "FEMALE", 30),
    ("Trang Le", "FEMALE", 32),
    ("Jiwon Han", "FEMALE", 35),
    ("Naomi Ito", "FEMALE", 38),
    ("Isabel Flores", "FEMALE", 42),
    ("Suda Prasert", "FEMALE", 43),
)


def install_models():
    assets = Path(__file__).resolve().parents[3] / "assets"
    with SessionLocal() as db:
        for slug, name, presentation, display_age, filename in (
            ("seo-yeon", "Han Seo-yeon", "FEMALE", 23, "vell-model.png"),
            ("utility", "VELL Utility", "MALE", 29, "vell-male.png"),
            ("minh", "Minh", "MALE", 26, "vell-minh.png"),
            ("marcus", "Marcus", "MALE", 30, "vell-marcus.png"),
            ("alex", "Alex", "MALE", 35, "vell-alex.png"),
            ("linh", "Linh", "FEMALE", 24, "vell-linh.png"),
            ("amara", "Amara", "FEMALE", 27, "vell-amara.png"),
            ("sofia", "Sofia", "FEMALE", 28, "vell-sofia.png"),
            *(
                (
                    f"asian-{gender.lower()}-{age}",
                    name,
                    gender,
                    age,
                    f"asian-roster/{gender.lower()}-{age}.png",
                )
                for name, gender, age in ASIAN_ROSTER
            ),
        ):
            source = assets / filename
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            roster = filename.startswith("asian-roster/")
            folder = "asian-roster/" if roster else ""
            key = f"uploads/vell-models/{folder}{digest}.png"
            target = settings.media_root / key
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            model_id = str(uuid5(NAMESPACE_URL, f"vell:model:{slug}:{digest}"))
            if db.get(ModelPreset, model_id) is None:
                db.add(
                    ModelPreset(
                        id=model_id,
                        name=name,
                        presentation=presentation,
                        display_age=display_age,
                        asset_key=key,
                        asset_hash=digest,
                        license_note="Fictional adult model generated for this project with OpenAI ImageGen; see VELL asset provenance.",
                    )
                )
            else:
                db.get(ModelPreset, model_id).display_age = display_age
            db.flush()
            from app.modules.vell.model_measurements import illustrative_measurements

            preset = db.get(ModelPreset, model_id)
            height, weight = illustrative_measurements(name, presentation)
            if preset.height_cm is None:
                preset.height_cm = height
            if preset.weight_kg is None:
                preset.weight_kg = weight
            install_looks(db, model_id, name)
            if roster:
                for look in roster_looks(db.get(ModelPreset, model_id)):
                    if db.get(WardrobeLook, (model_id, look["id"])) is None:
                        db.add(
                            WardrobeLook(
                                model_id=model_id,
                                look_id=look["id"],
                                label=look["label"],
                                categories=look["categories"],
                                garments=look["garments"],
                            )
                        )
                look_id = f"model-{model_id}"
                if db.get(WardrobeLook, (model_id, look_id)) is None:
                    db.add(
                        WardrobeLook(
                            model_id=model_id,
                            look_id=look_id,
                            label="Everyday studio look",
                            categories=["everyday"],
                            garments=[],
                        )
                    )
            print(f"{presentation}: {model_id}")
        db.commit()


if __name__ == "__main__":
    install_models()
