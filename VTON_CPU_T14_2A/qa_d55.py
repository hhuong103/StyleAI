"""Local HTTP replay. Only numeric metrics and status labels are written."""
import json
import time
import uuid
from collections import Counter
from http.client import HTTPConnection
from pathlib import Path

import cv2
import numpy as np


def replay(garment, debug, video, stamps, *, details=False, port=3002):
    run = str(uuid.uuid4())
    client = HTTPConnection("127.0.0.1", port, timeout=30)
    clip = cv2.VideoCapture(str(video))
    try:
        for fid, stamp in enumerate(stamps, 1):
            ok, frame = clip.read()
            assert ok, fid
            if fid % 3 != 2:
                continue
            start = time.perf_counter()
            ok, jpg = cv2.imencode(".jpg", cv2.resize(frame, (384,288)),
                                   [cv2.IMWRITE_JPEG_QUALITY,85])
            assert ok
            identity = {"Session":run,"Frame-Id":str(fid),"Capture":str(int(stamp)),
                        "Garment":"hanging-"+garment}
            headers = {"Origin":f"http://127.0.0.1:{port}","Content-Type":"image/jpeg",
                       "Accept":"image/jpeg", **{"X-Vton-"+k:v for k,v in identity.items()}}
            if debug:
                headers["X-Vton-Debug"] = run
            client.request("POST","/vton/frame/"+identity["Garment"],jpg.tobytes(),headers)
            res = client.getresponse()
            data = res.read()
            assert res.status in (200,204), (fid,res.status,data[:100])
            assert all(res.getheader("X-Vton-"+k)==v for k,v in identity.items()), fid
            shown = res.getheader("X-Vton-Rendered")=="true"
            assert shown == (res.status==200)
            if shown:
                assert cv2.imdecode(np.frombuffer(data,np.uint8),1) is not None
            row = dict(id=fid,capture=stamp,shown=shown,reason=res.getheader("X-Vton-Reason"),
                       compute=int(res.getheader("X-Vton-Ms")),
                       elapsed=round(1000*(time.perf_counter()-start),2))
            if debug and shown:
                trace = json.loads(res.getheader("X-Vton-Trace"))
                g = trace["geometry"]
                assert g["frame_id"]==g["layer_id"]==trace["mask_frame_id"]==fid
                assert g["protected_overlap"]==0
                row["checks"] = g.get("direction_check",{})
                if details:
                    row["geometry"] = g
                for side in ("left","right"):
                    arm = g[side]
                    b = arm["bridge"]
                    row[side] = ("unmeasured" if not b else b["excluded"] or
                                 ("broken" if b["broken"] else "connected"))
                    row[side+"_mode"] = arm["mode"]
            yield row
        assert not clip.read()[0]
    finally:
        client.close()
        clip.release()


if __name__ == "__main__":
    video = Path(".local/qa2r1/raw-webcam.avi")
    stamps = json.loads(Path(str(video)+".timestamps.json").read_text())
    out = Path(".local/qa-fabric")
    out.mkdir(parents=True,exist_ok=True)
    for product in ("rose-boucle","cream-blazer","lilac-puffer","teal-tweed-jacket"):
        for debug in ([False,True] if product=="rose-boucle" else [True]):
            key = product+("-debug" if debug else "-normal")
            rows = list(replay(product,debug,video,stamps))
            (out/("d55-"+key+".json")).write_text(json.dumps(rows,indent=2))
            ms = [r["elapsed"] for r in rows[1:]]
            print(key,Counter(r["reason"] for r in rows), "cold",rows[0]["elapsed"],
                  "warm fps",round(1000/np.mean(ms),2),"p50/p95",np.percentile(ms,[50,95]),
                  "compute p50",np.median([r["compute"] for r in rows[1:]]),
                  Counter(r.get("right") for r in rows),flush=True)
