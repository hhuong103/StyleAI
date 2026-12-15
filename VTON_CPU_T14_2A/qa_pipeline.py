"""Run with an output directory on each revision. Only repository media are saved."""

import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import articulated as engine
import cv2
import numpy as np
from qa_coverage import GARMENTS
from qa_sleeve_video import VIDEO
from qa_stability import save_layers
from sleeve_mesh import FACES, REFERENCE
from web_server import portable, rack_assets

ARMS = ("left", "right")


def digest(arrays):
    h = hashlib.sha256()
    for a in arrays:
        h.update(a.tobytes())
    return h.hexdigest()


def holes(mask):
    n, labels, stats, _ = cv2.connectedComponentsWithStats(
        (~mask).astype("uint8"), connectivity=4
    )
    inside = np.zeros(n, bool)
    for j, (x, y, w, h, a) in enumerate(stats[1:], 1):
        inside[j] = bool(x and y and x + w < mask.shape[1] and y + h < mask.shape[0])
    return inside[labels]


def distance(a, b):
    return (
        float(np.linalg.norm(a - b, axis=-1).mean())
        if a.shape == b.shape and a.size
        else None
    )


def evaluate(folder, renderer, detector, segmenter, mp, assets, save, side):
    folder.mkdir(exist_ok=True, parents=True)
    stamp = 0
    results = {}
    long, short = [rack_assets(path, assets) for path in GARMENTS[-2:]]
    clip = cv2.VideoCapture(str(VIDEO / "presenting.webm"))
    seq = []
    for i in range(30):
        ok, frame = clip.read()
        assert ok
        seq.append(frame)
    clip.release()
    fixed = seq[0]
    cache = {}
    detect, segment, blend = (
        detector.detect_for_video,
        renderer.segment_roi,
        cv2.blendLinear,
    )

    def freeze_pose(image, t):
        if "pose" not in cache:
            cache["pose"] = detect(image, t)
        return cache["pose"]

    def freeze_conf(*args):
        if "conf" not in cache:
            cache["conf"] = segment(*args)
        assert cache["conf"][0].shape[:2] == args[2].shape[:2]
        return cache["conf"]

    def capture(*args):
        cache["blend"] = tuple(a.copy() for a in args)
        return blend(*args)

    def run(name, frames, garment, tracker, warm=0):
        nonlocal stamp
        history = engine.Motion(enabled="--off" not in sys.argv)
        product = "tshirt" if garment.short else "hanging-rose-boucle"
        src = [FACES, REFERENCE, garment.body, *garment.sleeves, *garment.anchors]
        initial = digest(src)
        rows = []
        last = None
        for i, frame in enumerate(frames):
            stamp += 167
            d = {}
            out, row = engine.render_garment(
                renderer,
                tracker,
                segmenter,
                mp,
                garment,
                frame,
                stamp,
                side,
                history,
                (product, name),
                diagnostics=d,
                frame_id=i + 1,
                capture_ms=stamp - 100,
            )
            assert row["rendered"], (name, i, row)
            s, layers = d["summary"], d["layers"]
            assert not layers["alpha"][layers["protection"]].any()
            assert np.array_equal(layers["composite"], out[:, :, ::-1])
            assert np.array_equal(layers["rgb"], renderer.resize_frame(frame, side))
            missing = holes(layers["alpha"] >= 0.5)
            x, y, right, bottom = d["roi"]
            local = missing[y:bottom, x:right] & ~d["protection"]
            losses = [int(local.sum())]
            for stage in (d["body"] | d["arms"], d["foreground"], d["visible"]):
                local = local & stage
                losses.append(int(local.sum()))
            if i in (10, 59) or (
                missing.any() and not (folder / name / "hole").exists()
            ):
                save_layers(folder / name / str(i), d)
                if missing.any():
                    save_layers(folder / name / "hole", d)
                    cv2.imwrite(
                        str(folder / name / "hole" / "missing.png"),
                        np.uint8(missing) * 255,
                    )
            arms = s["arms"]
            checks = [c for arm in arms.values() for c in arm["triangle_checks"]]
            mesh = np.array(
                [p for k in ARMS for strip in arms[k]["target_xy"] for p in strip]
            )
            pose = np.array(s["xy"])[[11, 12, 13, 14, 15, 16, 23, 24]]
            alpha = layers["alpha"] >= 0.5
            modes = [(a["mode"], a["reasons"]) for a in arms.values()]
            r = {
                "frame_id": i + 1,
                "timestamp_ms": stamp,
                "input_sha": digest([frame]),
                "source_sha": digest(src),
                "mismatch": not (
                    i + 1 == row["frame_id"] == s["frame_id"]
                    and stamp == row["timestamp_ms"] == s["timestamp_ms"]
                    and stamp - 100 == row["capture_ms"] == s["capture_ms"]
                    and product == row["garment_id"] == s["garment_id"]
                    and name == row["session_id"] == s["session_id"]
                ),
                "mutation": digest(src) != initial,
                "modes": modes,
                "roi": s["roi"],
                "raw_holes": [int(holes(layers[k + "_raw"]).sum()) for k in ARMS],
                "union_holes": int(holes(d["body"] | d["arms"]).sum()),
                "final_holes": int(missing.sum()),
                "protected_holes": int((missing & layers["protection"]).sum()),
                "remaining_after_geometry_foreground_connected": losses,
                "background_holes": int(
                    (missing & ~layers["protection"] & (layers["semantic"] == 0)).sum()
                ),
                "measured": d["input_pose"].tolist(),
                "filtered": s["xy"],
                "temporal_ms": row["temporal_ms"],
                "flipped": sum(c["flipped"] for c in checks),
                "degenerate": sum(c["degenerate"] for c in checks),
                "pixels": [arms[k]["pixels"] for k in ARMS],
            }
            if i == warm:
                first = mesh.copy()
            if i > warm:
                p, m, a, o, mode = last
                r.update(
                    landmark_jitter_px=distance(p, pose),
                    mesh_vertex_jitter_px=distance(m, mesh),
                    mesh_drift_px=distance(first, mesh),
                    static_alpha_iou=float((a & alpha).sum() / (a | alpha).sum()),
                    static_rgb_difference=float(cv2.absdiff(o, out).mean()),
                    switch=sum(u != v for u, v in zip(mode, modes)),
                )
            rows.append(r)
            last = pose, mesh, alpha, out, modes
        (folder / (name + ".json")).write_text(json.dumps(rows))
        metrics = {
            key: sum(r.get(key, 0) for r in rows)
            for key in (
                "mutation",
                "mismatch",
                "flipped",
                "degenerate",
                "switch",
                "union_holes",
                "final_holes",
                "protected_holes",
                "background_holes",
            )
        }
        metrics["raw_holes"] = sum(sum(r["raw_holes"]) for r in rows)
        for key in (
            "landmark_jitter_px",
            "mesh_vertex_jitter_px",
            "mesh_drift_px",
            "static_alpha_iou",
            "static_rgb_difference",
        ):
            values = [r[key] for r in rows if r.get(key) is not None]
            metrics[key] = [
                float(np.mean(values)),
                float(max(values)),
                float(values[-1]),
            ]
        for j, k in enumerate(ARMS):
            metrics[k + "_sleeve_coverage"] = sum(
                r["pixels"][j]["final"] for r in rows
            ) / sum(r["pixels"][j]["raw"] for r in rows)
        results[name] = metrics
        print(name, metrics, flush=True)

    run("A", [fixed] * 60, long, detector, 10)
    with (
        patch.object(renderer, "segment_roi", freeze_conf),
        patch.object(cv2, "blendLinear", capture),
    ):
        run("B", [fixed] * 60, long, SimpleNamespace(detect_for_video=freeze_pose))
    frozen = cache["blend"]
    ref = blend(*frozen)
    results["C"] = max(int(cv2.absdiff(ref, blend(*frozen)).max()) for _ in range(60))
    for name, garment in (("E-long", long), ("E-short", short)):
        run(name, seq, garment, detector)
    (folder / "metrics.json").write_text(json.dumps(results, indent=2))
    assert results["C"] == 0
    for case in ("A", "B", "E-long", "E-short"):
        m = results[case]
        assert not any(
            m[k] for k in ("mutation", "mismatch", "flipped", "degenerate", "switch")
        )
        if case == "B" or (case == "A" and "--off" not in sys.argv):
            assert m["mesh_drift_px"][1] <= 1e-4
            assert m["static_rgb_difference"][1] == 0 and m["static_alpha_iou"][0] == 1
    return {}


if __name__ == "__main__":

    def callback(*args):
        return evaluate(Path(sys.argv[1]), *args)

    print(
        portable.run_bundle(Path(__file__).resolve().parent, None, 512, callback)[
            "bundle_files_unchanged"
        ]
    )
