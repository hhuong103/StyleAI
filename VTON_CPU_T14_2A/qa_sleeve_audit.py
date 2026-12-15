"""Matched, camera-space sleeve audit on controlled fixtures."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

import articulated as engine
import cv2
import numpy as np
import qa_coverage as qa
from qa_pipeline import digest, holes
from qa_stability import save_layers
from sleeve_mesh import FACES, REFERENCE
from web_server import RACK, rack_assets

ROOT = Path(__file__).resolve().parents[1] / ".local/qa2"
base = qa.fixture
cases = [
    0,
    15,
    30,
    45,
    60,
    90,
    120,
    150,
    180,
    "bent",
    "fold",
    "hips",
    "front",
    "turn",
    "out",
    90,
    "lost",
    0,
    "invalid",
]


def fixture(case):
    p, v, z, c, rgb = base(
        90 if case == "out" else 0 if case in ("fold", "lost", "invalid") else case
    )
    if case == "lost":
        v[23:25] = 0
    if case == "invalid":
        p[14] = p[12]
    if case in ("fold", "out"):
        if case == "fold":
            p[[14, 16]] = [[114, 239], [118, 164]]
        else:
            p[16, 0] = -20
            v[14] = 1
        mask = np.zeros(rgb.shape[:2], np.uint8)
        cv2.polylines(mask, [p[[12, 14, 16]].astype(np.int32)], False, 1, 34)
        c[mask > 0] = [0, 0, 0, 0, 1, 0]
        rgb[mask > 0] = [38, 89, 192]
    return p, v, z, c, rgb


def audit(folder):
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in [RACK / "navy-puffer.png", *qa.GARMENTS]:
        g = rack_assets(path, [np.empty((335, 313, 4))])
        src = [FACES, REFERENCE, g.body, *g.sleeves, *g.anchors]
        signature = digest(src)
        motion = engine.Motion()
        previous = {}
        for i, case in enumerate(cases):
            fid = (i + 1) * 167
            p, v, z, conf, rgb = fixture(case)
            with patch.object(qa, "fixture", fixture):
                _, d = qa.replay(
                    engine,
                    case,
                    g,
                    fid,
                    motion=motion,
                    session=(path.stem, "sweep"),
                    allow_reject=True,
                )
            row = {
                "product": path.stem,
                "case": case,
                "fid": fid,
                "reason": d["reason"],
                "input": digest([p, v, z, conf, rgb]),
                "mutation": digest(src) != signature,
                "mismatch": d["frame_id"] != fid or d["garment_id"] != path.stem,
            }
            rows.append(row)
            if "layers" not in d:
                previous.clear()
                continue
            l = d["layers"]
            row["overlap"] = int(np.count_nonzero(l["alpha"][l["protection"]]))
            row["holes"] = sum(
                int(holes(l[k + "_raw"]).sum()) for k in ("left", "right")
            )
            row["hem"] = int(d["body"].nonzero()[0].max() + d["roi"][1])
            row["background_spill"] = int(
                ((l["alpha"] >= 0.5) & (conf[:, :, 0] > 0.8)).sum()
            )
            for k, s in (("left", 11), ("right", 12)):
                a = d["summary"]["arms"][k]
                joints = p[[s, s + 2, s + 4]].copy()
                if g.short:
                    joints[1] = joints[0] + 0.62 * (joints[1] - joints[0])
                    joints = joints[:2]
                expected = np.zeros(rgb.shape[:2], np.uint8)
                cv2.polylines(
                    expected, [np.rint(joints).astype(np.int32)], False, 1, 34
                )
                y, x = np.indices(expected.shape)
                tip = joints[-1]
                axis = tip - joints[-2]
                # Flat cuff. Body owns the central chest unless a forearm crosses it.
                inner = (x - tip[0]) * axis[0] + (y - tip[1]) * axis[1] <= 0
                outer = (x - 216) * (1 if s == 11 else -1) >= 44
                ref = (
                    (expected > 0)
                    & inner
                    & outer
                    & (conf[:, :, 4] > 0.43)
                    & ~l["protection"]
                )
                final = l[k + "_final"] >= 0.5
                l[k + "_raw"]
                pixels = a["pixels"]
                strips = np.array(a["target_xy"])

                def err(point, target):
                    return float(np.linalg.norm(point - target))

                origin = np.array(d["roi"][:2])
                shoulder = p[s] - origin
                local = np.zeros(d["body"].shape, np.uint8)
                cv2.circle(local, tuple(np.rint(shoulder).astype(int)), 12, 1, -1)
                gap = (local > 0) & ~(d["arms"] | d["body"])
                row[k] = {
                    "expected": int(ref.sum()),
                    "hit": int((ref & final).sum()),
                    "miss": int((ref & ~final).sum()),
                    "uncovered": int((ref & (l["alpha"] < 0.5)).sum()),
                    "raw": pixels["raw"],
                    "final": pixels["final"],
                    "roi": pixels["raw"] - pixels["roi"],
                    "protection": pixels["foreground"] - pixels["protection"],
                    "occlusion": pixels["edge"] - pixels["occlusion"],
                    "edge": pixels["roi"] - pixels["edge"],
                    "mode": a["mode"],
                    "reasons": a["reasons"],
                    "switch": int(k in previous and previous[k] != a["mode"]),
                    "flip": sum(t["flipped"] for t in a["triangle_checks"]),
                    "deg": sum(t["degenerate"] for t in a["triangle_checks"]),
                    "stretch": max(
                        [
                            r
                            for reason, r in d["reports"][k]
                            if reason in ("ok", "stretch")
                        ],
                        default=0,
                    ),
                    "elbow": err(strips[0, 4], p[s + 2])
                    if len(strips) and not g.short
                    else None,
                    "wrist": err(strips[-1, 4], p[s + 4]) if len(strips) == 2 else None,
                    "gap": int(gap.sum()),
                    "stages": pixels,
                }
                previous[k] = a["mode"]
                l[k + "_expected"] = ref
                l[k + "_missing"] = ref & ~final
            if path.stem == "lilac-puffer" and case in (
                0,
                90,
                180,
                "fold",
                "hips",
                "out",
                "front",
            ):
                save_layers(folder / f"{i}-{case}", d)
    (folder / "rows.json").write_text(json.dumps(rows, indent=1))
    print(
        "frames",
        len(rows),
        sum(r["reason"] == "RENDERED" for r in rows),
        "sweep",
        qa.sweep(),
    )
    for k in ("left", "right"):
        arms = [r[k] for r in rows if k in r]
        print(
            k,
            {
                m: sum(a[m] for a in arms)
                for m in (
                    "expected",
                    "hit",
                    "miss",
                    "uncovered",
                    "raw",
                    "final",
                    "roi",
                    "protection",
                    "occlusion",
                    "edge",
                    "switch",
                    "flip",
                    "deg",
                    "gap",
                )
            },
            {m: max(a[m] or 0 for a in arms) for m in ("elbow", "wrist", "stretch")},
        )
    print(
        "holes spill overlap mutation mismatch",
        [
            sum(r.get(k, 0) for r in rows)
            for k in ("holes", "background_spill", "overlap", "mutation", "mismatch")
        ],
    )


if __name__ == "__main__":
    audit(ROOT / sys.argv[1])
