from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from copy import deepcopy
from collections import Counter
import articulated
import qa_d2

def main():
    render = articulated.render_garment
    counts = Counter()
    def wrapped(*args,**kwargs):
        motion = deepcopy(args[8])
        before = dict(kwargs, runtime_trace={"continuity":True},verify_pose=None)
        detector = args[1]
        results = []
        def cached(*a):
            if not results:
                results.append(detector.detect_for_video(*a))
            return results[0]
        args = (args[0],SimpleNamespace(detect_for_video=cached),*args[2:])
        prior = deepcopy(motion)
        orig,row = render(*args[:8],motion,args[9],**before)
        out,after = render(*args,**kwargs)
        counts["unchanged"] += int((out==orig).all())
        counts["rendered"] += int(after["rendered"])
        g = after["runtime_trace"]["geometry"]
        counts.update(g.get("direction_check",{}).values())
        assert row["rendered"] == after["rendered"]
        assert not g.get("protected_overlap")
        # Exercise the real stateless detector on raised samples without
        # committing the injected error to the next frame.
        if row["rendered"] and kwargs["frame_id"]%5==0:
            for s,name in [(11,"left"),(12,"right")]:
                pts = g["raw"]["points"]
                if min(pts[i][2] for i in (s,s+2,s+4))<.55 or pts[s+4][1]>pts[s][1]-.7*g["width"]:
                    continue
                if s not in prior.direction:
                    continue
                state = deepcopy(prior)
                points = deepcopy(results[0].pose_landmarks[0])
                w,h = g["size"]
                for i in (1,2):
                    points[s+2*i].x = (pts[s][0]+(1 if s==11 else -1)*.43*g["width"])/w
                    points[s+2*i].y = (pts[s][1]+.75*i*g["width"])/h
                fake = SimpleNamespace(pose_landmarks=[points],segmentation_masks=results[0].segmentation_masks)
                alt = SimpleNamespace(detect_for_video=lambda *a: fake)
                cfg = dict(kwargs,runtime_trace={"continuity":True})
                _,check = render(args[0],alt,*args[2:8],state,args[9],**cfg)
                test = check["runtime_trace"]["geometry"]
                reason = test.get("direction_check",{}).get(name,"not_triggered")
                counts["injected_"+reason] += 1
                if reason.startswith("verified_"):
                    assert test[name]["cuff"][1]<pts[s][1] and not test["protected_overlap"]
        return out,after
    with patch.object(articulated,"render_garment",wrapped):
        rows=qa_d2.replay(Path(".local/qa2r1/raw-webcam.avi").resolve(),"rose-boucle",verify=True)
    print(len(rows),counts,flush=True)

if __name__=="__main__":
    main()
