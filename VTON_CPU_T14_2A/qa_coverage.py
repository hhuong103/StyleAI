"""Replay deterministic camera-coordinate poses through the showroom ROI and compositor."""

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import articulated
import cv2
import numpy as np
from sleeve_mesh import build_strips
from web_server import RACK, rack_assets

CASES = (0, 30, 45, 60, 90, 120, 150, 180, "bent", "hips", "front", "turn")
GARMENTS = [
    RACK / (name + ".png") for name in ("cream-blazer", "lilac-puffer", "rose-boucle")
] + [RACK.parent.parent / "ar-dataset/v1/tshirt.png"]


def fixture(case):
    pose = np.zeros((33, 2), np.float32)
    pose[[12, 11, 24, 23]] = [(166, 185), (266, 185), (188, 315), (244, 315)]
    angle = np.radians(case if isinstance(case, int) else 0)
    delta = np.array([-np.sin(angle), np.cos(angle)]) * 75
    pose[14] = pose[12] + delta
    pose[16] = pose[14] + delta
    if case == "bent":
        pose[[14, 16]] = [(100, 216), (128, 148)]
    if case == "hips":
        pose[[14, 16]] = [(104, 230), (166, 282)]
    if case == "turn":
        pose[[12, 11, 24, 23, 14, 16]] = [
            (176, 174),
            (256, 196),
            (191, 315),
            (241, 315),
            (151, 242),
            (156, 318),
        ]
    pose[[13, 15]] = pose[[14, 16]] * [-1, 1] + [432, 0]
    depth = np.zeros(33)
    if case == "front":
        pose[[14, 16]] = [(140, 245), (216, 222)]
        depth[[14, 16]] = -0.2
    vis = np.ones(33)
    # Controlled single-joint uncertainty, identical inputs in both versions.
    if case == 90:
        vis[14] = 0.20
    if case == 180:
        vis[15] = 0.20
    mask = np.zeros((388, 432), np.uint8)
    cv2.rectangle(mask, (158, 171), (274, 340), 4, -1)
    for s in (11, 12):
        cv2.polylines(mask, [pose[[s, s + 2, s + 4]].astype(np.int32)], False, 4, 34)
        cv2.circle(mask, tuple(pose[s + 4].astype(int)), 10, 2, -1)
    cv2.circle(mask, (216, 134), 32, 1, -1)
    cv2.circle(mask, (216, 140), 25, 3, -1)
    conf = np.eye(6, dtype=np.float32)[mask]
    conf[287:289, 180:182] = [0.71, 0, 0, 0, 0.29, 0]
    rgb = np.uint8(
        [[232, 237, 241], [52, 44, 40], [219, 163, 138], [219, 163, 138], [38, 89, 192]]
    )[mask]
    return pose, vis, depth, conf, rgb


def replay(
    engine, case, garment, fid, *, motion=None, session="fixture", allow_reject=False, runtime_trace=None, options=None
):
    pose, vis, depth, conf, rgb = fixture(case)
    if case == "clipped":
        pose, vis, depth, conf, rgb = fixture(90)
        vis[14] = 1
        pose[16, 0] = -20
    if case == "unsupported":
        pose, vis, depth, conf, rgb = fixture(90)
        conf[:, :144] = [1, 0, 0, 0, 0, 0]
    h, w = rgb.shape[:2]
    landmarks = [
        SimpleNamespace(x=x / w, y=y / h, z=z, visibility=v)
        for (x, y), z, v in zip(pose, depth, vis)
    ]

    def detect(image, stamp):
        assert stamp == fid
        return SimpleNamespace(pose_landmarks=[landmarks])

    def segment(_, mp, crop, box):
        offset = crop.ctypes.data - rgb.ctypes.data
        y, x = divmod(offset, rgb.strides[0])
        x //= 3
        return conf[y : y + crop.shape[0], x : x + crop.shape[1]], None

    renderer = SimpleNamespace(resize_frame=lambda *_: rgb, segment_roi=segment)
    mp = SimpleNamespace(Image=lambda **kw: None, ImageFormat=SimpleNamespace(SRGB=0))
    debug = {}
    args = (
        renderer,
        SimpleNamespace(detect_for_video=detect),
        None,
        mp,
        garment,
        rgb,
        fid,
        512,
        motion if motion is not None else engine.Motion(),
        session,
    )
    if engine is articulated:
        out, row = engine.render_garment(*args, diagnostics=debug, runtime_trace=runtime_trace, **(options or {}))
        assert debug["frame_id"] == row["frame_id"] == fid
    else:
        out, row = engine.render_garment(*args)
    if not allow_reject:
        assert row["rendered"], row
    return out, debug


def sweep():
    total = 0
    for angle in range(181):
        for side in (-1, 1):
            for short in (False, True):
                theta = np.radians(angle)
                delta = np.float32([-side * np.sin(theta), np.cos(theta)]) * 75
                report = []
                strips = build_strips(
                    np.float32([[0, 0], delta, 2 * delta]),
                    side,
                    100,
                    130,
                    short,
                    report,
                )
                assert len(strips) == (1 if short else 2), (angle, report)
                total += 4 * len(strips)
    return total


def sheet(folder, fid, case, old, out, d):
    x, y, x1, y1 = d["roi"]
    tiles = []
    for title, frame in [
        ("Before", old),
        ("After", out),
        *[(k, None) for k in ("sleeve_raw", "protection", "occlusion", "sleeve_alpha")],
    ]:
        if frame is None:
            frame = np.zeros_like(out)
            frame[y:y1, x:x1] = (d[title] * 255).astype(np.uint8)[:, :, None]
        tile = cv2.copyMakeBorder(
            frame, 32, 0, 0, 0, cv2.BORDER_CONSTANT, value=(45, 40, 33)
        )
        cv2.putText(
            tile,
            f"#{fid}  {case} deg  {title}",
            (12, 22),
            0,
            0.58,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        tiles.append(tile)
    assert cv2.imwrite(
        str(folder / f"{case}.png"),
        np.vstack([np.hstack(tiles[:3]), np.hstack(tiles[3:])]),
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    args.folder.mkdir(exist_ok=True, parents=True)
    if args.baseline:
        spec = importlib.util.spec_from_file_location("old_art", args.baseline)
        old = importlib.util.module_from_spec(spec)
        mesh_spec = importlib.util.spec_from_file_location(
            "old_mesh", args.baseline.with_name("sleeve_mesh.py")
        )
        mesh = importlib.util.module_from_spec(mesh_spec)
        mesh_spec.loader.exec_module(mesh)
        with patch.dict(sys.modules, {"sleeve_mesh": mesh}):
            spec.loader.exec_module(old)
    print("triangles", sweep())
    probe = rack_assets(GARMENTS[0], [np.empty((335, 313, 4))])
    _, clipped = replay(articulated, "clipped", probe, 901)
    assert clipped["sleeve_alpha"][:, 0].max() > 0.9
    _, blocked = replay(articulated, "unsupported", probe, 902)
    assert not blocked["meshes"]["right"] and len(blocked["meshes"]["left"]) == 2
    assert not blocked["alpha"][:, :144].any()
    records = []
    for path in GARMENTS:
        garment = rack_assets(path, [np.empty((335, 313, 4))])
        for case in CASES:
            fid = 1000 + len(records)
            out, d = replay(articulated, case, garment, fid)
            assert not np.any(d["alpha"][d["protection"]])
            assert all(
                len(m) == (1 if garment.short else 2) for m in d["meshes"].values()
            )
            assert not any(c["roi_loss"] for c in d["counts"].values())
            record = {
                "frame_id": fid,
                "case": case,
                "garment": path.stem,
                "roi": d["roi"],
                "counts": d["counts"],
                "reports": d["reports"],
            }
            if args.baseline:
                before, _ = replay(old, case, garment, fid)
                _, _, _, conf, rgb = fixture(case)
                region = conf[:, :, 4] > 0.2
                for key, frame in (("before", before), ("after", out)):
                    record[key] = int(
                        ((frame[:, :, ::-1] == rgb).all(axis=2) & region).sum()
                    )
                if path.stem == "lilac-puffer" and case in (90, 180):
                    sheet(args.folder, fid, case, before, out, d)
            records.append(record)
    (args.folder / "metrics.json").write_text(json.dumps(records, indent=2))
    for short in (False, True):
        counts = [
            c
            for r in records
            if (r["garment"] == "tshirt") == short
            for c in r["counts"].values()
        ]
        print(
            "short", short, {k: round(sum(c[k] for c in counts), 2) for k in counts[0]}
        )


if __name__ == "__main__":
    main()
