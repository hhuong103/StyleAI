"""Local numeric pose samples only. Never persist camera images."""

import time
from pathlib import Path

import cv2
import numpy as np
from web_server import portable

ROOT = Path(__file__).resolve().parent
OUT = ROOT.parent / ".local/qa1c3"


def sample(renderer, detector, segmenter, mp, assets, save, side):
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    samples = []
    try:
        assert cam.isOpened(), "Camera unavailable"
        start = time.monotonic()
        last = -200
        while time.monotonic() - start < 15:
            ok, frame = cam.read()
            if not ok:
                break
            stamp = int((time.monotonic() - start) * 1000)
            if stamp - last < 150:
                continue
            last = stamp
            rgb = renderer.resize_frame(frame, side)
            h, w = rgb.shape[:2]
            result = detector.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), stamp
            )
            if result.pose_landmarks:
                pts = result.pose_landmarks[0]
                samples.append(
                    (stamp, [(p.x * w, p.y * h, p.visibility or 0) for p in pts])
                )
    finally:
        cam.release()
    print("samples", len(samples))
    if samples:
        t, p = zip(*samples)
        OUT.mkdir(parents=True, exist_ok=True)
        np.savez(OUT / f"camera-{time.time_ns()}.npz", t=t, p=p, shape=(h, w))
        print(
            "median visibility",
            np.median(np.array(p)[:, [11, 12, 13, 14, 15, 16, 23, 24], 2], axis=0),
        )
    return {}


if __name__ == "__main__":
    portable.run_bundle(ROOT, None, 512, sample)
