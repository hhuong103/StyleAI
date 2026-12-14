"""Per-frame comparison. Only repository fixtures are written to disk."""

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from unittest.mock import patch

import articulated
import cv2
import numpy as np
import qa_coverage as qa
from qa_sleeve_video import VIDEO
from sleeve_trace import STAGES
from web_server import RACK, portable, rack_assets

FIXTURE = qa.fixture


def cases(case):
    base = {
        "down_weak": 0,
        "horizontal_weak": 90,
        "raised_weak": 180,
        "invalid": 0,
    }.get(case, case)
    p, v, z, c, rgb = FIXTURE(base)
    if case in ("down_weak", "horizontal_weak", "raised_weak"):
        v[14] = 0.2
        y, x = np.ogrid[:388, :432]
        hand = (x - p[16, 0]) ** 2 + (y - p[16, 1]) ** 2 <= 17**2
        c[hand] = [0, 0, 1, 0, 0, 0]
        rgb[hand] = [219, 163, 138]
    if case == "hips":
        p[[18, 20, 22]] = [[186, 276], [188, 282], [184, 285]]
        c[274:289, 170:190] = [0, 0, 0.25, 0, 0.75, 0]
        rgb[274:289, 170:190] = [219, 163, 138]
    if case == "front":
        p[[13, 15]] = [[292, 246], [224, 244]]
        z[[13, 15]] = -0.18
        cv2.line(rgb, (292, 246), (224, 244), (38, 89, 192), 30)
        c[(rgb == [38, 89, 192]).all(axis=2)] = [0, 0, 0, 0, 1, 0]
    if case == "invalid":
        p[14] = p[12]
    return p, v, z, c, rgb


def load_previous(folder):
    modules = {}
    with patch.dict(sys.modules):
        for name in ("sleeve_mesh", "sleeve_trace", "articulated"):
            spec = importlib.util.spec_from_file_location(name, folder / (name + ".py"))
            module = importlib.util.module_from_spec(spec)
            sys.modules[name] = module
            spec.loader.exec_module(module)
            modules[name] = module
    return modules["articulated"]


def save_layers(folder, d):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "trace.json").write_text(json.dumps(d["summary"], indent=2))
    for key, a in d["layers"].items():
        if a.ndim == 3:
            image = cv2.cvtColor(
                a, cv2.COLOR_RGB2BGR if a.shape[2] == 3 else cv2.COLOR_RGBA2BGRA
            )
        elif key == "semantic":
            image = a * 45
        else:
            image = np.rint(a * 255).astype(np.uint8)
        assert cv2.imwrite(str(folder / (key + ".png")), image)


def compare(folder, case, path, pair, save=False):
    before, after = pair
    assert np.array_equal(before["original"], after["original"])
    assert before["frame_id"] == after["frame_id"]
    for d in pair:
        assert d["reason"] == "RENDERED"
        assert all(a.shape[:2] == d["original"].shape[:2] for a in d["layers"].values())
        assert not d["layers"]["alpha"][d["layers"]["protection"]].any()
        for arm in d["summary"]["arms"].values():
            n = [arm["pixels"][k] for k in STAGES]
            assert n == sorted(n, reverse=True)
    if save:
        rows = []
        for version, d in zip(("before", "after"), pair, strict=True):
            save_layers(folder / case / version, d)
            tiles = []
            for key in ("composite", "right_mesh", "right_raw", "right_final"):
                a = d["layers"][key]
                if a.ndim == 2:
                    a = cv2.cvtColor(np.uint8(a * 255), cv2.COLOR_GRAY2RGB)
                tile = cv2.copyMakeBorder(
                    a, 32, 0, 0, 0, cv2.BORDER_CONSTANT, value=(28, 38, 48)
                )
                cv2.putText(
                    tile,
                    f"{version}  #{d['frame_id']}  {key}",
                    (10, 22),
                    0,
                    0.55,
                    (255, 255, 255),
                    1,
                    cv2.LINE_AA,
                )
                tiles.append(tile)
            rows.append(np.hstack(tiles))
        assert cv2.imwrite(
            str(folder / (case + ".png")),
            cv2.cvtColor(np.vstack(rows), cv2.COLOR_RGB2BGR),
        )
    return {
        "case": case,
        "garment": path.stem,
        "before": before["summary"],
        "after": after["summary"],
    }


def run(folder, old):
    records = []
    fid = 10000
    for engine in (old, articulated):
        motion = engine.Motion()
        for t, case in enumerate((0, 180)):
            p, v, _, _, rgb = FIXTURE(case)
            filtered = motion.update(p, v, rgb.shape[:2], 100 + t * 180, "sequence")
        print(engine.__file__, "wrist error", np.linalg.norm(filtered[15] - p[15]))
        if engine is articulated:
            np.testing.assert_allclose(filtered[15], p[15], atol=0.001)
    for path in [RACK / "navy-puffer.png", *qa.GARMENTS]:
        garment = rack_assets(path, [np.empty((335, 313, 4))])
        with patch("web_server.split_garment", old.split_garment):
            previous = rack_assets(path, [np.empty((335, 313, 4))])
        for case in (
            *qa.CASES,
            "down_weak",
            "horizontal_weak",
            "raised_weak",
            "invalid",
        ):
            fid += 1
            pair = []
            for engine in (old, articulated):
                with (
                    patch.object(qa, "fixture", cases),
                    patch.object(qa, "articulated", engine),
                ):
                    _, d = qa.replay(
                        engine, case, previous if engine is old else garment, fid
                    )
                pair.append(d)
            save = path.stem == "lilac-puffer" and case in (
                "down_weak",
                "horizontal_weak",
                "raised_weak",
                "hips",
                "turn",
            )
            records.append(compare(folder, str(case), path, pair, save))
            arms = d["summary"]["arms"]
            assert arms["left"]["mesh_valid"]
            assert arms["right"]["mesh_valid"] == (case != "invalid")
            if case in ("down_weak", "horizontal_weak", "raised_weak"):
                assert arms["right"]["pixels"]["final"] > 0
                assert arms["right"]["mode"] == ("short" if garment.short else "long")
                assert pair[0]["summary"]["arms"]["right"]["pixels"]["final"] == 0
            if case == "invalid":
                assert arms["left"]["pixels"]["final"] > 0
                assert arms["right"]["pixels"]["final"] == 0
            if case == "hips":
                assert d["layers"]["alpha"][280, 181] == 0
    (folder / "synthetic.json").write_text(json.dumps(records))

    def video(renderer, detector, segmenter, mp, assets, save, side):
        results = []
        path = RACK / "rose-boucle.png"
        garment = rack_assets(path, assets)
        with patch("web_server.split_garment", old.split_garment):
            previous = rack_assets(path, assets)
        stamp = 20000
        for clip in ("presenting", "greeting", "walk-right"):
            cap = cv2.VideoCapture(str(VIDEO / (clip + ".webm")))
            motions = [old.Motion(), articulated.Motion()]
            try:
                for i in range(10):
                    cap.set(1, int(cap.get(7) * i / 10))
                    ok, bgr = cap.read()
                    assert ok
                    stamp += 200
                    pair = []
                    detected = []

                    def detect(image, t, detected=detected):
                        if not detected:
                            detected.append(detector.detect_for_video(image, t))
                        return detected[0]

                    from types import SimpleNamespace

                    for engine, motion in zip((old, articulated), motions, strict=True):
                        d = {}
                        engine.render_garment(
                            renderer,
                            SimpleNamespace(detect_for_video=detect),
                            segmenter,
                            mp,
                            previous if engine is old else garment,
                            bgr,
                            stamp,
                            side,
                            motion,
                            clip,
                            diagnostics=d,
                        )
                        pair.append(d)
                    results.append(compare(folder, clip + str(i), path, pair, i == 4))
            finally:
                cap.release()
        (folder / "video.json").write_text(json.dumps(results))
        print("video", len(results))
        return {}

    print("synthetic", len(records))
    print(
        "bundle",
        portable.run_bundle(Path(__file__).resolve().parent, None, 512, video)[
            "bundle_files_unchanged"
        ],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    run(args.folder, load_previous(args.folder / "baseline"))
