"""Paired CPU replay with a local control renderer. No images saved."""
import argparse
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
import importlib.util
import json
import sys

import cv2
import mediapipe as mp
import numpy as np

import articulated
from replay import T09A_RGB_Capture_Pilot as renderer
from web_server import FrameVerifier, rack_assets, RACK


def main():
    folder = Path(".local/qa-fabric")
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", choices=("d6","d7","d8","d9","d10"), default="d6")
    parser.add_argument("--simulate-loss", action="store_true",
                        help="Hide VIDEO detections on five Teal frames, keep the RGB unchanged")
    args = parser.parse_args()
    baseline = args.baseline
    source = f"d{int(baseline[1:])+1}_control_{baseline}.py"
    spec = importlib.util.spec_from_file_location(baseline,folder/source)
    old = importlib.util.module_from_spec(spec)
    sys.modules[baseline] = old
    spec.loader.exec_module(old)
    if baseline in ("d8","d9","d10"):
        # The renderer imports these directly. Isolate the pre-D9 mesh too.
        spec = importlib.util.spec_from_file_location("mesh_"+baseline,folder/source.replace("control","mesh"))
        mesh = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mesh)
        old.build_strips,old.paint_strip = mesh.build_strips,mesh.paint_strip
    models = Path(__file__).parent/"replay/models"
    def options(name):
        return mp.tasks.BaseOptions(model_asset_path=str(models/name))
    vision = mp.tasks.vision
    detector = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
        base_options=options("pose_landmarker_lite.task"),running_mode=vision.RunningMode.VIDEO,
        output_segmentation_masks=True))
    segmenter = vision.ImageSegmenter.create_from_options(vision.ImageSegmenterOptions(
        base_options=options("selfie_multiclass_256x256.tflite"),output_confidence_masks=True))
    verifier = FrameVerifier(mp)
    video = Path(".local/qa2r1/raw-webcam.avi")
    stamps = json.loads(Path(str(video)+".timestamps.json").read_text())
    clip = cv2.VideoCapture(str(video))
    products = {name:rack_assets(RACK/(name+".png"),[np.empty((335,313,4))])
                for name in ("rose-boucle","cream-blazer","lilac-puffer","teal-tweed-jacket")}
    if baseline in ("d8","d9","d10"):
        products["mint-tweed-jacket"] = rack_assets(RACK/"mint-tweed-jacket.png",[np.empty((335,313,4))])
    losses = {14,44,74,110,164} if args.simulate_loss else set()
    if losses:
        products = {"teal-tweed-jacket":products["teal-tweed-jacket"]}
    states = {(name,eng):eng.Motion() for name in products for eng in (old,articulated)}
    counts = Counter()
    changes = []
    try:
        for fid,ts in enumerate(stamps,1):
            ok,frame = clip.read()
            assert ok
            if fid%3!=2:
                continue
            jpg = cv2.imencode(".jpg",cv2.resize(frame,(384,288)),[1,85])[1]
            bgr = cv2.imdecode(jpg,1)
            cache = {}
            def detect(image,stamp):
                if "pose" not in cache:
                    cache["pose"] = detector.detect_for_video(image,stamp)
                if fid in losses:
                    return SimpleNamespace(pose_landmarks=[])
                return cache["pose"]
            def recover(image):
                if "recovery" not in cache:
                    cache["recovery"] = verifier.recover(image)
                return cache["recovery"]
            def verify(image):
                if "check" not in cache:
                    cache["check"] = verifier(image)
                return cache["check"]
            verify.recover = recover
            def segment(model,api,crop,box):
                key = (crop.shape,crop.tobytes())
                if key not in cache:
                    cache[key] = renderer.segment_roi(model,api,crop,box)
                return tuple(a.copy() for a in cache[key])
            proxy = SimpleNamespace(resize_frame=renderer.resize_frame,segment_roi=segment)
            for name,product in products.items():
                results = []
                for eng in (old,articulated):
                    trace = {"continuity":True}
                    image,row = eng.render_garment(proxy,SimpleNamespace(detect_for_video=detect),
                        segmenter,mp,product,bgr,int(ts),512,states[name,eng],(name,"paired"),
                        frame_id=fid,capture_ms=int(ts),torso_guard=True,elbow_retry=True,
                        confirmed_arm=True,fabric_guard=True,use_person_mask=True,
                        runtime_trace=trace,verify_pose=verify)
                    g = trace["geometry"]
                    assert not g.get("protected_overlap")
                    if row["reason"]=="RENDERED":
                        assert g["layer_id"]==trace["mask_frame_id"]==trace["pose_frame_id"]==fid
                    results.append((image,row["reason"],g))
                a,b = results
                if fid in losses:
                    print("simulated loss",fid,a[1],b[1],b[2].get("pose_retry"))
                elif not losses:
                    assert a[1]==b[1]
                counts[b[1]] += 1
                if not np.array_equal(a[0],b[0]):
                    changes.append((fid,name,int(np.any(a[0]!=b[0],axis=2).sum())))
                for side in ("left","right"):
                    def status(g):
                        band = g.get(side,{}).get("bridge")
                        return (band["excluded"] or ("broken" if band["broken"] else "connected")) if band else "unmeasured"
                    counts[side,status(a[2]),status(b[2])] += 1
        print(counts,changes)
    finally:
        clip.release()
        verifier.close()
        detector.close()
        segmenter.close()


if __name__=="__main__":
    main()
