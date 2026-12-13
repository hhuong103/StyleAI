"""Loopback bridge for browser webcam frames; frozen bundle stays unchanged."""

import argparse
import io
import json
import time
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

import cv2
import numpy as np
import T14_2_portable_cpu as portable
from live_frame import live_frame
from PIL import Image

RACK = Path(__file__).resolve().parents[1] / "apps/web/public/images/try-on/hanging"


def rack_assets(path, assets):
    """Fit a transparent showroom garment to the reference mesh at runtime."""
    reference, src, triangles, grid, pose = assets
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
    target = grid.copy()
    # Preserve the longer silhouette of coats below the shoulder line.
    length = {
        "camel-trench": 1.4,
        "olive-parka": 1.18,
        "cream-blazer": 1.1,
        "rose-boucle": 0.9,
        "lilac-puffer": 0.9,
    }.get(path.stem, 1.0)
    target[2:] = grid[1] + (grid[2:] - grid[1]) * length
    return tex, src, triangles, target, pose


def serve(port, origins):
    def callback(renderer, detector, segmenter, mp, assets, save, max_side):
        frame_id = 0
        timestamp = 0
        busy = Lock()
        garments = {"hanging-" + p.stem: p for p in RACK.glob("*.png")}

        @lru_cache(maxsize=12)
        def load_garment(key):
            return rack_assets(garments[key], assets)

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def reply(self, status, body, content_type="application/json", extra=None):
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
                self.wfile.write(body)

            def do_OPTIONS(self):
                if self.headers.get("Origin") not in origins:
                    return self.reply(403, b"{}")
                self.reply(
                    204,
                    b"",
                    extra={
                        "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
                        "Access-Control-Allow-Headers": "Content-Type",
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
                            "garments": sorted(garments),
                        }
                    ).encode(),
                )

            def do_POST(self):
                if self.headers.get("Origin") not in origins:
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
                    # One shared VIDEO tracker and one global render packet. Never
                    # queue older frames behind a slow render from another tab.
                    if not busy.acquire(blocking=False):
                        return self.reply(429, b"{}")
                    try:
                        shown, row = self.render(payload, key)
                    finally:
                        busy.release()
                    headers = {
                        "Access-Control-Expose-Headers": "X-VTON-Rendered, X-VTON-Reason, X-VTON-Ms",
                        "X-VTON-Rendered": str(row["rendered"]).lower(),
                        "X-VTON-Reason": row["reason"],
                        "X-VTON-Ms": round(row["compute_ms"]),
                    }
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
                except (BrokenPipeError, ConnectionResetError):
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

            def render(self, payload, key):
                nonlocal timestamp, frame_id
                bgr = cv2.imdecode(np.frombuffer(payload, np.uint8), cv2.IMREAD_COLOR)
                if bgr is None:
                    raise ValueError("Invalid JPEG")
                timestamp = max(timestamp + 1, time.monotonic_ns() // 1_000_000)
                try:
                    return live_frame(
                        renderer,
                        detector,
                        segmenter,
                        mp,
                        assets if self.path == "/frame" else load_garment(key),
                        bgr,
                        frame_id,
                        timestamp,
                        max_side,
                    )
                finally:
                    portable.PENDING = portable.PACKET = None
                    frame_id = (frame_id + 1) % len(portable.BASE.FRAMES)

        class LocalServer(ThreadingHTTPServer):
            def get_request(self):
                connection, address = super().get_request()
                connection.settimeout(10)
                return connection, address

        with LocalServer(("127.0.0.1", port), Handler) as server:
            print(f"VTON CPU ready: http://127.0.0.1:{port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
        return {}

    portable.run_bundle(Path(__file__).resolve().parent, None, 512, callback)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--origin", action="append", default=[])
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
    )
