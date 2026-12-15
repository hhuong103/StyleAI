"""Exercise the running loopback bridge with a fixture, including duplicate frames."""

import uuid
from http.client import HTTPConnection
from pathlib import Path

import cv2


def verify():
    image = Path(__file__).resolve().parents[1] / ".local/qa1c/verified/A/10/rgb.png"
    ok, data = cv2.imencode(".jpg", cv2.imread(str(image)))
    assert ok
    sessions = [uuid.uuid4().hex for _ in range(2)]
    for index, name, fid, stamp, expected in (
        (0, "rose-boucle", 2, 300, 200),
        (0, "rose-boucle", 1, 330, 409),
        (0, "rose-boucle", 2, 350, 409),
        (0, "rose-boucle", 3, 200, 409),
        (1, "rose-boucle", 1, 100, 200),
        (1, "emerald-long-dress", 1, 100, 200),
    ):
        key = "hanging-" + name
        headers = {
            "X-Vton-Frame-Id": str(fid),
            "X-Vton-Capture": str(stamp),
            "X-Vton-Session": sessions[index],
        }
        conn = HTTPConnection("127.0.0.1", 8765, timeout=25)
        try:
            conn.request(
                "POST",
                "/frame/" + key,
                data.tobytes(),
                {
                    **headers,
                    "Origin": "http://127.0.0.1:3002",
                    "Content-Type": "image/jpeg",
                    "Accept": "image/jpeg",
                },
            )
            res = conn.getresponse()
            print(index, key, fid, stamp, res.status)
            assert res.status == expected
            if expected == 200:
                assert all(res.getheader(k) == v for k, v in headers.items())
                assert (
                    res.getheader("X-Vton-Garment") == key
                    and res.getheader("X-Vton-Rendered") == "true"
                )
                assert res.read().startswith(b"\xff\xd8")
        finally:
            conn.close()


if __name__ == "__main__":
    verify()
