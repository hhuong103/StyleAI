"""Loopback bridge for browser webcam frames; frozen bundle stays unchanged."""

import argparse
import io
import json
import os
import re
import time
from collections import OrderedDict
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

import cv2
import numpy as np
import T14_2_portable_cpu as portable
from articulated import DEBUG_MODES as CROP_MODES
from articulated import TRACE_MODES, Motion, render_garment, split_garment
from live_frame import live_frame
from PIL import Image

RACK = Path(__file__).resolve().parents[1] / "apps/web/public/images/try-on/hanging"
DEBUG_MODES = CROP_MODES + TRACE_MODES


class FrameVerifier:
    """Independent IMAGE inference with the same weights, only on suspect frames."""
    def __init__(self, mp):
        self.mp = mp
        self.detector = None

    def recover(self, image):
        try:
            if self.detector is None:
                vision = self.mp.tasks.vision
                model = Path(__file__).parent/"replay/models/pose_landmarker_lite.task"
                self.detector = vision.PoseLandmarker.create_from_options(
                    vision.PoseLandmarkerOptions(
                        base_options=self.mp.tasks.BaseOptions(model_asset_path=str(model)),
                        running_mode=vision.RunningMode.IMAGE,output_segmentation_masks=True))
            return self.detector.detect(image)
        except (RuntimeError, ValueError, OSError):
            return None

    def __call__(self, image):
        result = self.recover(image)
        return result.pose_landmarks if result is not None else []

    def close(self):
        if self.detector is not None:
            self.detector.close()
            self.detector = None


def rack_assets(path, assets):
    """Prepare the body panel and two sleeves once per showroom garment."""
    reference = assets[0]
    with Image.open(path) as image:
        rgba = np.asarray(image.convert("RGBA"))
    visible = rgba[:, :, 3] > 128
    # The hook and hanger neck are narrower than the collar on these cutouts.
    top = np.flatnonzero(visible.sum(axis=1) > visible.shape[1] * 0.12)[0]
    y, x = np.nonzero(visible[top:])
    crop = rgba[top : top + y.max() + 1, x.min() : x.max() + 1]
    height, width = reference.shape[:2]
    tex = (
        cv2.resize(crop, (width, height), interpolation=cv2.INTER_AREA).astype(
            np.float32
        )
        / 255
    )
    # Mask the exposed center of the hanger inside the neckline.
    cv2.ellipse(
        tex,
        (width // 2, 0),
        (round(width * 0.135), round(height * 0.094)),
        0,
        0,
        180,
        (0, 0, 0, 0),
        -1,
    )
    tex[:, :, :3] *= tex[:, :, 3:4]

    # Preserve the longer silhouette of coats below the shoulder line.
    length = {
        "camel-trench": 1.4,
        "olive-parka": 1.18,
        "cream-blazer": 1.1,
        "rose-boucle": 0.9,
        "lilac-puffer": 0.9,
        "ivory-wool-coat": 1.6,
        "teal-tweed-jacket": 0.95,
        "burgundy-maxi-dress": 2.5,
        "emerald-long-dress": 2.5,
        "mint-tweed-jacket": 0.95,
        "butter-yellow-blazer": 1.1,
        "peach-maxi-dress": 2.5,
        "sky-blue-maxi-dress": 2.5,
    }.get(path.stem, 1.0)
    return split_garment(tex, path.stem, length)


def serve(port, origins, debug_mode=None, temporal=True, host="127.0.0.1", sleeve_recovery=False, mirror_arm_check=False):
    def callback(renderer, detector, segmenter, mp, assets, save, max_side):
        frame_id = 0
        timestamp = 0
        busy = Lock()
        motion = Motion(enabled=temporal)
        verifier = FrameVerifier(mp) if os.getenv("VTON_DIRECTION_CHECK") == "1" else None
        tracker = None
        mirror_tracker = None
        active = None
        last_finished = 0
        latest = OrderedDict()
        garments = {"hanging-" + p.stem: p for p in RACK.glob("*.png")}

        @lru_cache(maxsize=20)
        def load_garment(key):
            return rack_assets(garments[key], assets)

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def allowed_origin(self):
                origin = self.headers.get("Origin", "")
                if origin in origins:
                    return True
                # Same-origin requests arrive through the local reverse proxy.
                # The bridge is only reachable on the private Compose network.
                parsed = urlsplit(origin)
                return bool(
                    host != "127.0.0.1"
                    and parsed.scheme in ("http", "https")
                    and parsed.netloc == self.headers.get("Host")
                )

            def log_message(self, *_):
                pass

            def trace_stage(self, stage, **values):
                if getattr(self, "trace_key", None):
                    print(json.dumps(dict(run_id=self.trace_key[0], frame_id=self.trace_key[1],
                                          stage=stage, monotonic_ms=time.monotonic_ns()/1e6,
                                          **values)), flush=True)

            def reply(self, status, body, content_type="application/json", extra=None):
                key = getattr(self, "trace_key", None)
                if key:
                    extra = dict(extra or {})
                    extra.update({"X-Vton-Run": key[0], "X-Vton-Server-Ms":
                                  round((time.monotonic_ns()-self.trace_start)/1e6, 2)})
                    self.trace_stage("response_ready", http=status, server_ms=extra["X-Vton-Server-Ms"])
                self.send_response(status)
                origin = self.headers.get("Origin")
                if origin in origins:
                    self.send_header("Access-Control-Allow-Origin", origin)
                    self.send_header("Vary", "Origin")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Type", content_type)
                if status != 204:
                    self.send_header("Content-Length", str(len(body)))
                if status >= 400:
                    # Error paths can reject a request before reading its body.
                    self.send_header("Connection", "close")
                for key, value in (extra or {}).items():
                    self.send_header(key, str(value))
                self.end_headers()
                try:
                    self.wfile.write(body)
                    self.trace_stage("sent", http=status)
                finally:
                    self.trace_key = None

            def do_OPTIONS(self):
                if not self.allowed_origin():
                    return self.reply(403, b"{}")
                self.reply(
                    204,
                    b"",
                    extra={
                        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                        "Access-Control-Allow-Headers": "Content-Type, X-Vton-Session, X-Vton-Frame-Id, X-Vton-Capture, X-Vton-Debug, X-Vton-View",
                        "Access-Control-Max-Age": "600",
                        "Access-Control-Allow-Private-Network": "true",
                    },
                )

            def do_GET(self):
                if self.path != "/health":
                    return self.reply(404, b"{}")
                self.reply(
                    200,
                    json.dumps(
                        {
                            "ready": True,
                            "engine": "T13-2 CPU",
                            "rack_renderer": "articulated",
                            "temporal": temporal,
                            "sleeve_recovery": sleeve_recovery,
                            "mirror_arm_check": mirror_arm_check,
                            "debug": debug_mode,
                            "garments": sorted(garments),
                        }
                    ).encode(),
                )

            def do_POST(self):
                self.trace_key = None
                run = self.headers.get("X-Vton-Debug", "")
                fid = self.headers.get("X-Vton-Frame-Id", "")
                if re.fullmatch(r"[0-9a-f-]{36}", run) and re.fullmatch(r"[1-9][0-9]{0,14}", fid):
                    self.trace_key = (run, int(fid))
                    self.trace_start = time.monotonic_ns()
                    self.trace_stage("received")
                if not self.allowed_origin():
                    return self.reply(403, b"{}")
                key = self.path.removeprefix("/frame/")
                if self.path != "/frame" and (
                    not self.path.startswith("/frame/") or key not in garments
                ):
                    return self.reply(404, b"{}")
                if self.headers.get("Content-Type") != "image/jpeg":
                    return self.reply(415, b"{}")
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 1_000_000:
                        return self.reply(413, b"{}")
                    self.connection.settimeout(10)
                    payload = self.rfile.read(size)
                    with Image.open(io.BytesIO(payload)) as picture:
                        if picture.format != "JPEG" or max(picture.size) > 1024:
                            return self.reply(400, b"{}")
                    session = self.headers.get("X-Vton-Session", "")
                    fid = self.headers.get("X-Vton-Frame-Id")
                    capture = self.headers.get("X-Vton-Capture")
                    if (
                        not re.fullmatch(r"[a-zA-Z0-9_-]{0,64}", session)
                        or (fid is not None or capture is not None)
                        and not (
                            session
                            and re.fullmatch(r"[1-9][0-9]{0,14}", fid or "")
                            and re.fullmatch(r"[0-9]{1,15}", capture or "")
                        )
                    ):
                        return self.reply(400, b"{}")
                    # One shared VIDEO tracker and one global render packet. Never
                    # queue older frames behind a slow render from another tab.
                    if not busy.acquire(blocking=False):
                        return self.reply(429, b"{}")
                    try:
                        identity = (key, session)
                        if fid:
                            last_id, last_time = latest.get(identity, (0, -1))
                            if int(fid) <= last_id or int(capture) <= last_time:
                                return self.reply(409, b"{}")
                            latest[identity] = (int(fid), int(capture))
                            latest.move_to_end(identity)
                            if len(latest) > 64:
                                latest.popitem(last=False)
                        self.trace_stage("compute_start")
                        shown, row = self.render(payload, identity, fid, capture)
                        self.trace_stage("compute_end", reason=row["reason"], compute_ms=row["compute_ms"])
                    finally:
                        busy.release()
                    headers = {
                        "Access-Control-Expose-Headers": "X-VTON-Rendered, X-VTON-Reason, X-VTON-Ms, X-VTON-Frame-Id, X-Vton-Session, X-Vton-Capture, X-Vton-Garment",
                        "X-Vton-Session": session,
                        "X-Vton-Garment": key,
                        "X-Vton-Capture": capture or row.get("timestamp_ms", 0),
                        "X-VTON-Rendered": str(row["rendered"]).lower(),
                        "X-VTON-Reason": row["reason"],
                        "X-VTON-Ms": round(row["compute_ms"]),
                    }
                    if row.get("runtime_trace") is not None:
                        headers["X-Vton-Trace"] = json.dumps(row["runtime_trace"], separators=(",", ":"))
                        headers["Access-Control-Expose-Headers"] += ", X-Vton-Trace, X-Vton-Server-Ms, X-Vton-Run"
                    if "frame_id" in row:
                        headers["X-VTON-Frame-Id"] = row["frame_id"]
                    # The browser already has the original video.
                    if (
                        not row["rendered"]
                        and self.headers.get("Accept") == "image/jpeg"
                    ):
                        return self.reply(204, b"", extra=headers)
                    ok, encoded = cv2.imencode(
                        ".jpg", shown, [cv2.IMWRITE_JPEG_QUALITY, 85]
                    )
                    if not ok:
                        raise RuntimeError("JPEG encoding failed")
                    self.reply(200, encoded.tobytes(), "image/jpeg", headers)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass
                except (
                    ValueError,
                    OSError,
                    RuntimeError,
                    AssertionError,
                    cv2.error,
                ) as error:
                    print(f"Frame failed: {type(error).__name__}: {error}", flush=True)
                    self.reply(500, b'{"error":"Frame processing failed"}')

            def render(self, payload, identity, fid, capture):
                nonlocal timestamp, frame_id, tracker, mirror_tracker, active, last_finished
                key, _session = identity
                bgr = cv2.imdecode(np.frombuffer(payload, np.uint8), cv2.IMREAD_COLOR)
                if bgr is None:
                    raise ValueError("Invalid JPEG")
                timestamp = max(timestamp + 1, time.monotonic_ns() // 1_000_000)
                try:
                    if self.path != "/frame":
                        # Exclude inference and model startup from idle time.
                        # Adaptive web resizing preserves normalized VIDEO coordinates.
                        h, w = bgr.shape[:2]
                        aspect = w / h
                        if (
                            tracker is None
                            or active is None
                            or active[0] != identity
                            or abs(active[1] - aspect) > (1 + aspect) / h
                            or timestamp - last_finished >= 350
                        ):
                            if tracker is not None:
                                tracker.close()
                                tracker = None
                            if mirror_tracker is not None:
                                mirror_tracker.close()
                                mirror_tracker = None
                            motion.reset()
                            # VIDEO tracking has its own history beyond Motion.
                            vision = mp.tasks.vision
                            model = (
                                Path(__file__).parent
                                / "replay/models/pose_landmarker_lite.task"
                            )
                            tracker = vision.PoseLandmarker.create_from_options(
                                vision.PoseLandmarkerOptions(
                                    base_options=mp.tasks.BaseOptions(
                                        model_asset_path=str(model)
                                    ),
                                    running_mode=vision.RunningMode.VIDEO,
                                    min_pose_detection_confidence=0.5,
                                    min_pose_presence_confidence=0.5,
                                    min_tracking_confidence=0.5,
                                    output_segmentation_masks=sleeve_recovery,
                                )
                            )
                            if mirror_arm_check:
                                mirror_tracker = vision.PoseLandmarker.create_from_options(
                                    vision.PoseLandmarkerOptions(
                                        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
                                        running_mode=vision.RunningMode.VIDEO))
                            active = (identity, aspect)
                        return render_garment(
                            renderer,
                            tracker,
                            segmenter,
                            mp,
                            load_garment(key),
                            bgr,
                            timestamp,
                            max_side,
                            motion,
                            identity,
                            debug_mode,
                            runtime_trace={"continuity": True, "view": self.headers.get("X-Vton-View")
                                           if self.headers.get("X-Vton-View") in ("axes","body","left","right")
                                           else "off"} if self.trace_key else None,
                            mirror_detector=mirror_tracker, verify_pose=verifier,
                            use_person_mask=sleeve_recovery,
                            frame_id=int(fid) if fid else timestamp,
                            capture_ms=int(capture) if capture else timestamp,
                        )
                    return live_frame(
                        renderer,
                        detector,
                        segmenter,
                        mp,
                        assets,
                        bgr,
                        frame_id,
                        timestamp,
                        max_side,
                    )
                finally:
                    last_finished = time.monotonic_ns() // 1_000_000
                    portable.PENDING = portable.PACKET = None
                    frame_id = (frame_id + 1) % len(portable.BASE.FRAMES)

        class LocalServer(ThreadingHTTPServer):
            def get_request(self):
                connection, address = super().get_request()
                connection.settimeout(10)
                return connection, address

        with LocalServer((host, port), Handler) as server:
            print(f"VTON CPU ready: http://{host}:{port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                if verifier is not None:
                    verifier.close()
                if mirror_tracker is not None:
                    mirror_tracker.close()
                if tracker is not None:
                    tracker.close()
        return {}

    portable.run_bundle(Path(__file__).resolve().parent, None, 512, callback)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument(
        "--no-temporal",
        action="store_true",
        help="Disable adaptive landmark smoothing for replay",
    )
    parser.add_argument("--origin", action="append", default=[])
    parser.add_argument(
        "--debug",
        choices=DEBUG_MODES,
        help="Show one diagnostic instead of the fitted image",
    )
    parser.add_argument("--sleeve-recovery", action="store_true",
                        default=os.environ.get("VTON_SLEEVE_RECOVERY") == "1")
    parser.add_argument("--mirror-arm-check", action="store_true",
                        default=os.environ.get("VTON_MIRROR_ARM_CHECK") == "1")
    args = parser.parse_args()
    serve(
        args.port,
        set(
            args.origin
            or [
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:3002",
                "http://127.0.0.1:3002",
            ]
        ),
        args.debug,
        temporal=not args.no_temporal,
        host=args.host,
        sleeve_recovery=args.sleeve_recovery,
        mirror_arm_check=args.mirror_arm_check,
    )
