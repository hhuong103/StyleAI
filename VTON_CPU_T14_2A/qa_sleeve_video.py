"""Run T16-QA-1B on repository fixtures with the frozen models, without a camera."""

from collections import Counter
from pathlib import Path
from unittest.mock import patch

import articulated
import cv2
import numpy as np
from web_server import DEBUG_MODES, RACK, Motion, portable, rack_assets

VIDEO = RACK.parents[1] / "vell-assistant/mira-video"


def verify(renderer, detector, segmenter, mp, assets, save, side):
    garment = rack_assets(RACK / "rose-boucle.png", assets)
    motion = Motion()
    statuses = Counter()
    original = articulated.dress

    def inspect(*args, **kwargs):
        debug = {}
        out = original(*args[:-1], debug, **kwargs)
        if out is not None:
            assert not np.any(debug["alpha"][debug["protection"]])
            for reports in debug["reports"].values():
                statuses.update(reason for reason, _ in reports)
        return out

    stamp = 0
    with patch.object(articulated, "dress", inspect):
        for name in ("presenting", "greeting", "walk-right"):
            video = cv2.VideoCapture(str(VIDEO / (name + ".webm")))
            reasons = Counter()
            try:
                count = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
                assert count >= 10, (name, count)
                for i in range(10):
                    video.set(cv2.CAP_PROP_POS_FRAMES, count * i // 10)
                    success, bgr = video.read()
                    assert success, (name, i)
                    stamp += 200
                    _, row = articulated.render_garment(
                        renderer,
                        detector,
                        segmenter,
                        mp,
                        garment,
                        bgr,
                        stamp,
                        side,
                        motion,
                        name,
                    )
                    reasons.update([row["reason"]])
            finally:
                video.release()
            print(name, reasons)
            assert reasons["RENDERED"] == 10
    print("strips", statuses)
    assert statuses == {"ok": 120}
    for mode in DEBUG_MODES:
        stamp += 200
        _, row = articulated.render_garment(
            renderer,
            detector,
            segmenter,
            mp,
            garment,
            bgr,
            stamp,
            side,
            motion,
            name,
            mode,
        )
        print(mode, row["reason"])
        assert row["rendered"]
    return {}


if __name__ == "__main__":
    result = portable.run_bundle(Path(__file__).resolve().parent, None, 512, verify)
    print("bundle_files_unchanged", result["bundle_files_unchanged"])
