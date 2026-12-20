"""Numeric-only D2 checks. Never read a camera or save images."""
import argparse
import json
from pathlib import Path

import cv2

import articulated
from web_server import RACK, portable, rack_assets


def replay(path, garment_name="cream-blazer", *, verify=False):
    stamps = json.loads(Path(str(path)+".timestamps.json").read_text(encoding="utf8"))
    rows = []

    def run(renderer, detector, segmenter, mp, assets, save, max_side):
        garment = rack_assets(RACK/(garment_name+".png"),assets)
        motion = articulated.Motion()
        vision = mp.tasks.vision
        model = Path(__file__).parent/"replay/models/pose_landmarker_lite.task"
        options = vision.PoseLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
            running_mode=vision.RunningMode.VIDEO, output_segmentation_masks=True)
        from web_server import FrameVerifier
        verifier = FrameVerifier(mp) if verify else None
        video = cv2.VideoCapture(str(path))
        try:
            with vision.PoseLandmarker.create_from_options(options) as tracker:
                prev = -1
                for fid,ts in enumerate(stamps,1):
                    ok,bgr = video.read()
                    if not ok or int(ts)<=prev:
                        raise ValueError(f"Bad frame or timestamp at {fid}")
                    prev = int(ts)
                    trace = {"continuity":True}
                    _,row = articulated.render_garment(renderer,tracker,segmenter,mp,
                        garment,bgr,prev,max_side,motion,(garment_name,"D2"),
                        frame_id=fid,capture_ms=prev,torso_guard=True,elbow_retry=True,
                        confirmed_arm=True,use_person_mask=True,runtime_trace=trace,verify_pose=verifier)
                    rows.append(dict(id=fid,t=prev,status=row["reason"],trace=trace))
                if video.read()[0]:
                    raise ValueError("Missing timestamps")
        finally:
            video.release()
            if verifier is not None:
                verifier.close()
        return {"count":len(rows)}

    portable.run_bundle(Path(__file__).parent.resolve(),path,512,run)
    return rows


def sweep_roi():
    from test_d2 import sweep, reflect, frame, D2Geometry
    test = D2Geometry()
    count = 0
    for pose in sweep():
        for view in (pose,reflect(pose[::-1])):
            count += 1
            test.check_frame(frame(view,count*80,articulated.Motion(enabled=False)))
    print("Neutral ROI frames",count)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--replay",type=Path)
    parser.add_argument("--fixture",action="store_true")
    args = parser.parse_args()
    if args.fixture:
        from test_d2 import frame,A,B,C
        folder = Path(".local/qa2r2d2")
        folder.mkdir(parents=True,exist_ok=True)
        cases = [dict(frame(view,i*80,articulated.Motion(enabled=False)),
                      axisTest=True, d2=name)
                 for i,(name,view) in enumerate(zip("ABC",(A,B,C)),1)]
        (folder/"fixture.json").write_text(json.dumps(cases),encoding="utf8")
    elif args.replay:
        if not args.replay.is_file():
            parser.error("An existing local clip with timestamps is required")
        result = replay(args.replay.resolve())
        folder = Path(".local/qa2r2d2")
        folder.mkdir(parents=True,exist_ok=True)
        (folder/"metrics.json").write_text(json.dumps(result,allow_nan=False),encoding="utf8")
        print("Frames",len(result))
    else:
        sweep_roi()
