"""Temporal replay using numeric camera measurements and controlled movements."""

import json
import sys
import time
from pathlib import Path

import numpy as np
from articulated import Motion
from qa_coverage import fixture

ROOT = Path(__file__).resolve().parents[1] / ".local/qa1c3"
IDS = [11, 12, 13, 14, 15, 16, 23, 24]


def measure(name, t, points, shape, mode):
    motion = Motion(enabled=mode == "on")
    out = []
    cost = []
    for stamp, p in zip(t, points, strict=True):
        raw = p[:, :2].astype(np.float32)
        v = p[:, 2].copy()
        start = time.perf_counter_ns()
        out.append(motion.update(raw, v, shape, int(stamp), ("rose", name)))
        cost.append((time.perf_counter_ns() - start) * 1e-6)
    raw = points[:, IDS, :2]
    f = np.array(out)[:, IDS]
    valid = points[:, IDS, 2] >= 0.55
    good = valid[1:] & valid[:-1] & (np.diff(t)[:, None] < 350)
    good[:9] = False

    def jitter(a):
        return np.linalg.norm(np.diff(a, axis=0), axis=2)[good].mean()

    width = np.linalg.norm(raw[:, 0] - raw[:, 1], axis=1).mean()
    result = {
        "samples": len(t),
        "hip_pass": int((points[:, [23, 24], 2].max(1) >= 0.35).sum()),
        "pairs": int(good.sum()),
        "raw": jitter(raw),
        "filtered": jitter(f),
        "normalized": jitter(f) / width,
        "reduction": 100 * (1 - jitter(f) / jitter(raw)),
        "shoulder_raw": float(
            np.abs(np.diff(np.linalg.norm(raw[:, 0] - raw[:, 1], axis=1)))[9:].mean()
        ),
        "shoulder_filtered": float(
            np.abs(np.diff(np.linalg.norm(f[:, 0] - f[:, 1], axis=1)))[9:].mean()
        ),
        "ms": float(np.median(cost)),
    }
    if name in ("slow", "fast"):
        distance = np.linalg.norm(np.diff(raw[:, 5], axis=0), axis=1)
        lag = np.linalg.norm((f - raw)[1:, 5], axis=1)
        result["lag_ms"] = float(np.median(lag / distance * np.diff(t)))
    return {k: round(float(v), 6) for k, v in result.items()}


def sequences():
    for index, path in enumerate(sorted(ROOT.glob("camera-*.npz"))):
        with np.load(path) as s:
            yield "cam" + str(index), s["t"], s["p"], tuple(s["shape"])
    for name, angles in (
        ("slow", np.arange(0, 121, 3)),
        ("fast", np.tile([0, 45, 90, 135, 180, 135, 90, 45], 4)),
        ("noise", np.zeros(60)),
    ):
        rng = np.random.default_rng(53)
        points = []
        for angle in angles:
            pose, v, *_ = fixture(int(angle))
            if name == "noise":
                pose += rng.normal(0, 1, pose.shape)
            points.append(np.column_stack((pose, v)))
        yield name, np.arange(len(points)) * 167, np.array(points), (388, 432)


if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    for mode in sys.argv[1:] or ("off", "on"):
        if mode not in ("off", "on"):
            raise SystemExit("Choose off or on")
        results = {
            name: measure(name, t, p, shape, mode) for name, t, p, shape in sequences()
        }
        (ROOT / (mode + ".json")).write_text(json.dumps(results, indent=2))
        for name, r in results.items():
            print(
                mode,
                name,
                r["hip_pass"],
                r["pairs"],
                r["raw"],
                r["filtered"],
                r["reduction"],
                r.get("lag_ms"),
                r["ms"],
            )
