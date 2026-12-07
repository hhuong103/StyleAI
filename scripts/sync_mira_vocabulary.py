"""Copy Mira's canonical API vocabulary into the standalone web build context."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    for name in ("occasion-vocabulary.json", "occasion-examples.json"):
        source = ROOT / "apps/api/app/modules/vell" / name
        target = ROOT / "apps/web/src/components/vell/assistant" / name
        target.write_bytes(source.read_bytes())
        print(f"Synced {target.relative_to(ROOT)}")
