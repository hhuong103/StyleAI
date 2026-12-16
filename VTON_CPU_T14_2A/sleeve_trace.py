"""In-memory camera-space diagnostics. No webcam data is written by the bridge."""

import cv2
import numpy as np
from sleeve_mesh import FACES, paint_strip

STAGES = (
    "raw",
    "roi",
    "edge",
    "torso",
    "occlusion",
    "foreground",
    "protection",
    "connected",
    "final",
)


def preview(d, label):
    """One composite of a single frame, viewed through the mirrored web canvas."""
    layers = d["layers"]
    rows = []
    for keys in (
        ("rgb", "pose", label + "_source", label + "_mesh"),
        (label + "_rgba", label + "_raw", label + "_roi", "semantic"),
        ("hands", "protection", label + "_occlusion", label + "_foreground"),
        (label + "_protection", label + "_connected", label + "_final", "composite"),
    ):
        tiles = []
        for key in keys:
            a = layers[key]
            if a.ndim == 2:
                a = cv2.cvtColor(
                    np.uint8(a * (45 if key == "semantic" else 255)), cv2.COLOR_GRAY2RGB
                )
            tiles.append(a[:, :, :3])
        rows.append(np.hstack(tiles))
    arm = d["summary"]["arms"][label]
    status = f"{label} #{d['frame_id']} {arm['mode']} {arm['reasons']} {arm['pixels']['raw']} -> {arm['pixels']['final']}"
    bar = np.zeros((40, rows[0].shape[1], 3), np.uint8)
    cv2.putText(bar, status, (8, 25), 0, 0.65, (255, 255, 255), 1, cv2.LINE_AA)
    return np.vstack([cv2.flip(bar, 1), *rows])


def angle(a, b):
    if min(np.linalg.norm(a), np.linalg.norm(b)) < 1e-5:
        return None
    return float(np.degrees(np.arctan2(abs(a[0] * b[1] - a[1] * b[0]), a @ b)))


def collect(d, garment, composite):
    """Expand crop masks once. Raw raster uses identical triangles before ROI clipping."""
    frame = d["original"]
    shape = frame.shape[:2]
    x, y, r, b = d["roi"]
    region = np.s_[y:b, x:r]

    def expand(a):
        result = np.zeros(shape + a.shape[2:], a.dtype)
        result[region] = a
        return result

    pose = d["pose"] + [x, y]
    layers = {"rgb": frame, "composite": composite.copy(), "pose": frame.copy(),
              "pose_raw": frame.copy(), "pose_stabilized": frame.copy()}
    cv2.rectangle(layers["pose_stabilized"], (x, y), (r - 1, b - 1), (255, 255, 0), 1)
    for key in ("semantic", "hands", "protection", "alpha"):
        layers[key] = expand(d[key])
    layers["body_only"] = expand(d["body_only"])
    summary = {
        "frame_id": d["frame_id"],
        "timestamp_ms": d["timestamp_ms"],
        "coverage_profile": {
            "mode": garment.mode,
            "fit": garment.fit,
            "sleeve": "short"
            if garment.short
            else "long"
            if garment.forearm_fraction == 1
            else "partial",
            "forearm_fraction": garment.forearm_fraction,
            "length": garment.length,
        },
        **{k: d.get(k) for k in ("session_id", "garment_id", "capture_ms")},
        "roi": d["roi"],
        "xy": pose.tolist(),
        "measured_xy": np.where(
            np.isfinite(d["input_pose"]), d["input_pose"], None
        ).tolist(),
        "visibility": d["input_visibility"].tolist(),
        "arms": {},
        "protected_rgb_changed_px": int(np.count_nonzero(
            np.any(frame != composite, axis=2) & layers["protection"]
        )),
    }
    blank = np.zeros(shape, bool)
    for index, label in enumerate(("right", "left")):
        s = 12 - index
        ids = [s, s + 2, s + 4]
        joints = pose[ids]
        raw_joints = d["input_pose"][ids]
        color = (255, 165, 20) if index else (0, 240, 200)
        for canvas, points in ((layers["pose_raw"], raw_joints),
                               (layers["pose_stabilized"], joints)):
            if np.isfinite(points).all():
                cv2.polylines(canvas, [np.rint(points).astype(np.int32)], False, color, 2)
                for joint in points:
                    cv2.circle(canvas, tuple(np.rint(joint).astype(int)), 4, color, -1)
        cv2.polylines(
            layers["pose"],
            [np.rint(joints).astype(np.int32)],
            False,
            color,
            2,
        )
        trace = d["traces"].get(label)
        raw = np.zeros((*shape, 4), np.uint8)
        target = frame.copy()
        strips = d["meshes"][label]
        for points, uv in zip(strips, d["uv"][label], strict=True):
            camera = points + np.float32([x, y])
            paint_strip(
                raw, garment.sleeves[index], camera, uv, ~blank, blank, blank, 1, False
            )
            cv2.polylines(
                target,
                list(np.rint(camera[FACES]).astype(np.int32)),
                True,
                (255, 165, 20),
                1,
            )

        def mask(key, trace=trace):
            return expand(trace[key]) if trace else blank

        owned = expand(trace["owner"] == trace["side"]) if trace else blank
        raster = raw[:, :, 3] > 0
        clipped = mask("raw")
        # Match the exact ROI raster at subpixel rounding boundaries.
        raster[region] = clipped[region]
        raw[:, :, 3] = raster * 255
        fg = owned & expand(d["foreground"])
        safe = fg & ~layers["protection"]
        visible = safe & expand(d["visible"])
        final = (
            layers["alpha"] * visible
            if d["reason"] == "RENDERED"
            else np.zeros(shape, np.float32)
        )
        stages = [
            raster,
            clipped,
            mask("supported"),
            mask("painted"),
            owned,
            fg,
            safe,
            visible,
            final,
        ]
        counts = {}
        for key, a in zip(STAGES, stages, strict=True):
            counts[key] = int(np.count_nonzero(a >= 0.5))
            layers[label + "_" + key] = a
        losses = {f"{a}_to_{b}": int(np.count_nonzero(
            (stages[i] >= 0.5) & (stages[i + 1] < 0.5)))
            for i, (a, b) in enumerate(zip(STAGES, STAGES[1:]))}
        layers[label + "_rgba"] = raw
        layers[label + "_mesh"] = target
        cuff = np.mean(strips[-1][3:6], axis=0) + [x, y] if strips else None
        direction = None
        if cuff is not None and np.isfinite(joints).all():
            forearm = joints[2] - joints[1]
            rendered = cuff - joints[1]
            lengths = [float(np.linalg.norm(v)) for v in (forearm, rendered)]
            if min(lengths) >= 2:
                direction = {"angle_degrees": angle(forearm, rendered),
                             "dot": float(forearm @ rendered / (lengths[0] * lengths[1])),
                             "wrist_to_cuff_px": float(np.linalg.norm(joints[2] - cuff))}
            cv2.circle(target, tuple(np.rint(cuff).astype(int)), 5, (255, 0, 255), -1)
            cv2.line(target, tuple(np.rint(joints[1]).astype(int)),
                     tuple(np.rint(cuff).astype(int)), (255, 0, 255), 1)
        # Show the unwarped sleeve in its own UV coordinates on a camera-sized canvas.
        src = np.zeros_like(frame)
        sh, sw = shape
        fw = max(1, sh // 4)
        left = (sw - fw) // 2
        fw = min(fw, sw)
        left = max(0, left)
        src[:, left : left + fw] = cv2.resize(garment.sleeves[index], (fw, sh))
        for v0, v1 in [(0, 1)] if garment.short else [(0, 0.5), (0.5, 1)]:
            pts = np.int32(
                [
                    [left + u * (fw - 1), v * (sh - 1)]
                    for v in (v0, v1)
                    for u in (0, 0.5, 1)
                ]
            )
            cv2.polylines(src, list(pts[FACES]), True, (30, 255, 150), 1)
        layers[label + "_source"] = src
        reasons = [state for state, _ in d["reports"][label] if state != "ok"]
        source = []
        if garment.anchors:
            anchors = garment.anchors[index]
            for v0, v1 in [(0, 1)] if garment.short else [(0, 0.5), (0.5, 1)]:
                source.append(
                    [
                        anchors[
                            round(v * (len(anchors) - 1)),
                            round(u * (anchors.shape[1] - 1)),
                        ].tolist()
                        for v in (v0, v1)
                        for u in (0, 0.5, 1)
                    ]
                )
        summary["arms"][label] = {
            "state": d.get("states", {}).get(label),
            "visibility": d["input_visibility"][ids].tolist(),
            "valid": d["valid"][ids].tolist(),
            "elevation": angle(
                joints[1] - joints[0], pose[23:25].mean(0) - pose[11:13].mean(0)
            ),
            "elbow": angle(joints[0] - joints[1], joints[2] - joints[1]),
            "source_xy_texture": source,
            "uv": [a.tolist() for a in d["uv"][label]],
            "target_xy": [(a + [x, y]).tolist() for a in strips],
            "mesh_valid": len(strips) == (1 if garment.short else 2),
            "mode": ("short" if garment.short else "long")
            if len(strips) == (1 if garment.short else 2)
            else ("upper_only" if strips else "rejected"),
            "reasons": reasons,
            "triangle_checks": d["checks"][label],
            "pixels": counts,
            "lost_px": losses,
            "roi_outside_px": d["counts"].get(label, {}).get("roi_loss", 0),
            "raw_joint_outside_frame": [bool(not (0 <= px < shape[1] and 0 <= py < shape[0]))
                                        for px, py in raw_joints],
            "target_cuff_xy": cuff.tolist() if cuff is not None else None,
            "forearm_direction": direction,
            "protected_sleeve_positive_px": int(np.count_nonzero(
                (final >= 0.5) & layers["protection"])),
        }
    d.update(layers=layers, summary=summary)
