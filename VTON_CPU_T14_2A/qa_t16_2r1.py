"""Opt-in local capture and matched-frame sleeve diagnostics for the live renderer."""

import argparse
from contextlib import ExitStack
import hashlib
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import articulated
import cv2
import numpy as np
from qa_stability import save_layers
from sleeve_mesh import FACES
from web_server import RACK, portable, rack_assets

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qa.t16_sleeve_audit import audit_arm, direction, triangle_check


def measure_frame(d, garment):
    """Only measured layers; no output-derived reference region is fabricated."""
    layers = d["layers"]
    arms = {}
    for index, label in enumerate(("right", "left")):
        profile = d["summary"]["arms"][label]
        stage_names = ("raw", "roi", "edge", "torso", "occlusion",
                       "foreground", "protection", "connected", "final")
        stages = {name: layers[label + "_" + name] for name in stage_names}
        report = audit_arm(
            frame_id=d["frame_id"], side=label, stages=stages,
            guards={"hand": layers["hands"], "hard": layers["protection"]},
            original=layers["rgb"], output=layers["composite"],
        )
        joints = np.asarray(d["summary"]["xy"])[[12 - index, 14 - index, 16 - index]]
        cuff = profile["target_cuff_xy"]
        report["axis"] = (direction(joints[1], joints[2], cuff)
                          if cuff is not None and np.isfinite(joints).all() else None)
        report["mesh"] = []
        for points, uv in zip(d["meshes"][label], d["uv"][label], strict=True):
            source = uv * [garment.sleeves[index].shape[1] - 1,
                           garment.sleeves[index].shape[0] - 1]
            target = points + d["roi"][:2]
            report["mesh"].append(triangle_check(
                source, target, FACES, mirrored=(label == "left")))
        report["render_mode"] = profile["mode"]
        report["fallback_reasons"] = profile["reasons"]
        report["roi_outside_px"] = profile["roi_outside_px"]
        arms[label] = report
    return arms


def record(path, seconds, device):
    """Only an explicit --record invocation opens a camera or saves its frames."""
    path.parent.mkdir(parents=True, exist_ok=True)
    camera = cv2.VideoCapture(device, cv2.CAP_DSHOW)
    if not camera.isOpened():
        raise RuntimeError("Cannot open the requested camera")
    writer = None
    start = time.monotonic()
    timestamps = []
    try:
        while time.monotonic() - start < seconds:
            ok, frame = camera.read()
            if not ok:
                break
            if writer is None:
                height, width = frame.shape[:2]
                fps = camera.get(cv2.CAP_PROP_FPS)
                fps = fps if 1 <= fps <= 120 else 15
                writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps,
                                         (width, height))
                if not writer.isOpened():
                    raise RuntimeError("Cannot create local recording")
            writer.write(frame)
            captured = round((time.monotonic() - start) * 1000)
            timestamps.append(max(captured, timestamps[-1] + 1 if timestamps else captured))
            cv2.imshow("Local sleeve QA recording - ESC to stop", frame)
            if cv2.waitKey(1) == 27:
                break
    finally:
        camera.release()
        if writer is not None:
            writer.release()
            path.with_suffix(path.suffix + ".timestamps.json").write_text(
                json.dumps(timestamps), encoding="utf-8")
        cv2.destroyAllWindows()


def replay(input_path, output_dir, garment_name, selected, side, experiment=False, sleeve_recovery=False, mirror=False, guard_ab=False, elbow_ab=False, arm_ab=False, continuity=False):
    arm_ab = arm_ab or continuity
    elbow_ab = elbow_ab or arm_ab
    guard_ab = guard_ab or elbow_ab
    if guard_ab and (selected or mirror or experiment):
        raise ValueError("Guard A/B is metrics-only and requires matching model options")
    garment_path = RACK / (garment_name + ".png")
    if not garment_path.is_file():
        raise FileNotFoundError(garment_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    def run(renderer, detector, segmenter, mp, assets, save, max_side):
        garment = rack_assets(garment_path, assets)
        video = cv2.VideoCapture(str(input_path))
        if not video.isOpened():
            raise RuntimeError(f"Cannot read {input_path}")
        fps = video.get(cv2.CAP_PROP_FPS)
        fps = fps if 1 <= fps <= 120 else 15
        times_path = input_path.with_suffix(input_path.suffix + ".timestamps.json")
        timestamps = json.loads(times_path.read_text(encoding="utf-8")) if times_path.is_file() else None
        plain = articulated.Motion()
        traced = articulated.Motion()
        rows = []
        corrected_timestamps = 0
        index = 0
        with ExitStack() as resources:
            resources.callback(video.release)
            if sleeve_recovery:
                vision = mp.tasks.vision
                options = vision.PoseLandmarkerOptions(
                    base_options=mp.tasks.BaseOptions(model_asset_path=str(
                        Path(__file__).parent / "replay/models/pose_landmarker_lite.task")),
                    running_mode=vision.RunningMode.VIDEO, output_segmentation_masks=True)
                detector = resources.enter_context(vision.PoseLandmarker.create_from_options(options))
            mirror_detector = None
            if mirror:
                vision = mp.tasks.vision
                mirror_detector = resources.enter_context(vision.PoseLandmarker.create_from_options(
                    vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(
                        Path(__file__).parent / "replay/models/pose_landmarker_lite.task")),
                        running_mode=vision.RunningMode.VIDEO)))
            writer = None
            while True:
                ok, bgr = video.read()
                if not ok:
                    break
                index += 1
                if timestamps is not None:
                    if index > len(timestamps):
                        raise ValueError("Timestamp sidecar is shorter than the clip")
                    measured = int(timestamps[index - 1])
                    stamp = max(measured, rows[-1]["timestamp_ms"] + 1 if rows else measured)
                    corrected_timestamps += stamp != measured
                else:
                    stamp = round(index * 1000 / fps)
                if rows and stamp <= rows[-1]["timestamp_ms"]:
                    raise ValueError(f"Nonmonotonic capture timestamp at frame {index}")
                cache = []

                def detect(image, timestamp):
                    assert timestamp == stamp
                    if not cache:
                        cache.append(detector.detect_for_video(image, timestamp))
                    return cache[0]

                proxy = SimpleNamespace(detect_for_video=detect)
                baseline, before = articulated.render_garment(
                    renderer, proxy, segmenter, mp, garment, bgr, stamp, max_side,
                    plain, (garment_name, "local-replay"), frame_id=index,
                    torso_guard=elbow_ab if guard_ab else None,
                    elbow_retry=arm_ab if guard_ab else None,
                    confirmed_arm=continuity if guard_ab else None,
                    runtime_trace={} if guard_ab else None,
                    use_person_mask=guard_ab and sleeve_recovery,
                )
                diagnostics = {} if index in selected else None
                observed, after = articulated.render_garment(
                    renderer, proxy, segmenter, mp, garment, bgr, stamp, max_side,
                    traced, (garment_name, "local-replay"), diagnostics=diagnostics,
                    torso_guard=True if guard_ab else None,
                    elbow_retry=elbow_ab if guard_ab else None,
                    confirmed_arm=arm_ab if guard_ab else None,
                    runtime_trace={"continuity":True} if continuity else ({} if guard_ab else None),
                    frame_id=index, experimental_sleeve_context=experiment,
                    use_person_mask=sleeve_recovery, mirror_detector=mirror_detector,
                )
                identical = before["reason"] == after["reason"] and np.array_equal(baseline, observed)
                if not (experiment or sleeve_recovery or mirror or guard_ab) and not identical:
                    raise AssertionError(f"Debug changed rendered output at frame {index}")
                row = {"frame_id": index, "timestamp_ms": stamp,
                       "input_sha256": hashlib.sha256(bgr.tobytes()).hexdigest(),
                       "reason": after["reason"], "debug_off_identical": identical, "baseline_reason": before["reason"]}
                if guard_ab:
                    row["trace"] = after["runtime_trace"]
                    row["baseline_trace"] = before["runtime_trace"]
                    row["ab_identical"] = row.pop("debug_off_identical")
                if diagnostics is not None:
                    row["summary"] = diagnostics.get("summary")
                    if "layers" in diagnostics:
                        row["audit"] = measure_frame(diagnostics, garment)
                        save_layers(output_dir / f"frame-{index:04d}", diagnostics)
                if sleeve_recovery and not guard_ab:
                    if writer is None:
                        playback_fps = fps
                        if timestamps and len(timestamps) > 1 and timestamps[-1] > timestamps[0]:
                            playback_fps = 1000 * (len(timestamps) - 1) / (timestamps[-1] - timestamps[0])
                        h, w = observed.shape[:2]
                        writer = cv2.VideoWriter(str(output_dir / "comparison.avi"),
                                                 cv2.VideoWriter_fourcc(*"MJPG"), playback_fps, (2*w, h))
                        resources.callback(writer.release)
                        if not writer.isOpened():
                            raise RuntimeError("Cannot write comparison.avi")
                    writer.write(np.hstack((baseline, observed)))
                rows.append(row)
        if not rows:
            raise RuntimeError("Input clip has no decodable frames")
        if timestamps is not None and len(timestamps) != len(rows):
            raise ValueError("Timestamp sidecar length does not match decoded clip")
        report = {"input": str(input_path.resolve()), "garment": garment_name,
                  "frame_count": len(rows), "fps_from_clip": fps,
                  "time_source": "capture_sidecar" if timestamps is not None else "clip_fps_estimate",
                  "duplicate_capture_times_corrected": corrected_timestamps,
                  "camera_mirror": False,
                  "preview_mirror": True, "selected": sorted(selected), "rows": rows}
        (output_dir / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"report": str(output_dir / "report.json")}

    return portable.run_bundle(Path(__file__).resolve().parent, input_path, side, run)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--record", type=Path, help="local .avi path; starts webcam explicitly")
    group.add_argument("--replay", type=Path, help="local clip; processes every frame in order")
    parser.add_argument("--seconds", type=float, default=20)
    parser.add_argument("--device", type=int, default=0)
    parser.add_argument("--garment", default="denim-jacket")
    parser.add_argument("--frames", type=int, nargs="+", default=[],
                        help="1-based clip frame indices to save; screenshot numbers are not frame IDs")
    parser.add_argument("--output", type=Path, default=Path(".local/qa2r1"))
    parser.add_argument("--side", type=int, default=512)
    parser.add_argument("--experimental-sleeve-context", action="store_true")
    parser.add_argument("--sleeve-recovery", action="store_true")
    parser.add_argument("--mirror-arm-check", action="store_true")
    parser.add_argument("--guard-ab", action="store_true")
    parser.add_argument("--elbow-ab", action="store_true")
    parser.add_argument("--arm-ab", action="store_true")
    parser.add_argument("--continuity", action="store_true")
    args = parser.parse_args()
    if args.record:
        record(args.record, args.seconds, args.device)
    else:
        result = replay(args.replay, args.output, args.garment, set(args.frames), args.side, args.experimental_sleeve_context, args.sleeve_recovery, args.mirror_arm_check, args.guard_ab, args.elbow_ab, args.arm_ab, args.continuity)
        print(json.dumps({"report": result["report"],
                          "bundle_files_unchanged": result["bundle_files_unchanged"]}))


if __name__ == "__main__":
    main()
