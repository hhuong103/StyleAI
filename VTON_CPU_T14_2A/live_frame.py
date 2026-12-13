"""Full-frame tracking, then local rendering on the segmentation region."""

import time
from types import SimpleNamespace

import cv2
import numpy as np
import T14_2_portable_cpu as portable


def live_frame(
    renderer, detector, segmenter, mp, assets, bgr, fid, timestamp, max_side
):
    start = time.perf_counter()
    rgb = renderer.resize_frame(bgr, max_side)
    h, w = rgb.shape[:2]
    result = detector.detect_for_video(
        mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), timestamp
    )
    # Keep the frozen renderer's original gates, including visibility and orientation.
    x0, y0, x1, y1 = 0, 0, w, h
    if result.pose_landmarks:
        points = result.pose_landmarks[0]
        pose = np.array([[p.x * w, p.y * h] for p in points], np.float32)
        visibility = np.array([p.visibility or 0 for p in points], np.float32)
        world = (
            np.array(
                [[p.x, p.y, p.z] for p in result.pose_world_landmarks[0]], np.float32
            )
            if result.pose_world_landmarks
            else None
        )
        if renderer.gate(pose, visibility, world, h, w) is None:
            grid, _ = renderer.target_grid(assets[3], assets[4], pose)
            left, top, right, bottom = renderer.roi_box(pose, grid, h, w)
            # Retain a halo for mask operations. Even bounds avoid resize_frame resampling.
            x0, y0 = max(0, left - 16) & ~1, max(0, top - 16) & ~1
            x1, y1 = min(w, right + 17) & ~1, min(h, bottom + 17) & ~1
            result = SimpleNamespace(
                pose_world_landmarks=result.pose_world_landmarks,
                pose_landmarks=[
                    [
                        SimpleNamespace(
                            x=(float(x) - x0) / (x1 - x0),
                            y=(float(y) - y0) / (y1 - y0),
                            visibility=p.visibility,
                        )
                        for (x, y), p in zip(pose, points, strict=True)
                    ]
                ],
            )

    # Feed this frame's landmarks back once, without advancing the tracker twice.
    cached = SimpleNamespace(detect_for_video=lambda *_: result)
    full = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    region = full[y0:y1, x0:x1]
    _, shown, row = portable.direct_frame(
        renderer, cached, segmenter, mp, assets, None, region, fid, timestamp, max_side
    )
    if row["rendered"]:
        region[:] = shown
    row["compute_ms"] = (time.perf_counter() - start) * 1000
    return full, row
