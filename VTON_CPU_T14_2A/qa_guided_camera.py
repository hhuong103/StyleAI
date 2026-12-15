"""One guided camera session. Only aggregate counters leave memory."""

import json
import time
from collections import Counter
from types import SimpleNamespace

import articulated
import cv2
from qa_sleeve_audit import ROOT
from qa_stability import load_previous
from web_server import RACK, portable, rack_assets


def run(renderer, detector, segmenter, mp, assets, save, side):
    old = load_previous(ROOT / "A")
    engines = [old, articulated]
    products = [engine.Motion() for engine in engines]
    g = rack_assets(RACK / "lilac-puffer.png", assets)
    totals = [Counter(), Counter()]
    cam = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        assert cam.isOpened()
        start = time.monotonic()
        last = 0
        while time.monotonic() - start < 20:
            ok, bgr = cam.read()
            if not ok:
                break
            t = max(last + 1, int((time.monotonic() - start) * 1000))
            last = t
            rgb = renderer.resize_frame(bgr, side)
            result = detector.detect_for_video(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), t
            )

            def reuse(image, stamp, t=t, result=result):
                assert stamp == t
                return result

            for engine, motion, counter in zip(engines, products, totals, strict=True):
                d = {}
                shown, row = engine.render_garment(
                    renderer,
                    SimpleNamespace(detect_for_video=reuse),
                    segmenter,
                    mp,
                    g,
                    bgr,
                    t,
                    side,
                    motion,
                    ("lilac-puffer", "camera"),
                    diagnostics=d,
                )
                counter[row["reason"]] += 1
                if row["rendered"]:
                    for label, a in d["summary"]["arms"].items():
                        counter[label + "_" + a["mode"]] += 1
                        counter[label + "_final"] += a["pixels"]["final"]
                    counter["overlap"] += int((d["alpha"][d["protection"]] > 0).sum())
            title = "STEP BACK - SHOW HIPS AND WRISTS"
            if row["rendered"]:
                title = ["ARMS DOWN", "ARMS SIDEWAYS", "RAISE ARMS", "BEND ELBOWS"][
                    min(3, t // 5000)
                ]
            view = cv2.resize(cv2.flip(shown, 1), (800, 600))
            cv2.putText(
                view,
                f"{max(0, 20 - t // 1000)}s {title}",
                (15, 35),
                0,
                0.85,
                (0, 255, 255),
                2,
            )
            cv2.imshow("VTON QA - ESC to stop", view)
            if cv2.waitKey(1) == 27:
                break
    finally:
        cam.release()
        cv2.destroyAllWindows()
    print(totals)
    (ROOT / "camera.json").write_text(json.dumps(totals, indent=2))
    return {}


if __name__ == "__main__":
    from pathlib import Path

    portable.run_bundle(Path(__file__).resolve().parent, None, 512, run)
