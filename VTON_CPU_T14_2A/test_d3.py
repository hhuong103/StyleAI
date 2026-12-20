"""D3 screen-space pose transitions through the web CPU renderer."""
import unittest
from unittest.mock import patch
import numpy as np
import articulated as engine
import qa_coverage as qa
from web_server import RACK, rack_assets

PRODUCT = rack_assets(RACK/"lilac-puffer.png",[np.empty((335,313,4))])
POSES = dict(D=((414,297),(428,378)), H=((476,215),(558,215)),
             V=((452,155),(508,95)), O=((416,134),(344,94)))


def transition(a,b,t):
    def bones(key):
        return np.diff(np.array([(392,215),*POSES[key]]),axis=0)
    x,y = bones(a),bones(b)
    start,end = [np.arctan2(q[:,1],q[:,0]) for q in (x,y)]
    angle = start+t*((end-start+np.pi)%(2*np.pi)-np.pi)
    length = (1-t)*np.linalg.norm(x,axis=1)+t*np.linalg.norm(y,axis=1)
    vectors = np.column_stack((np.cos(angle),np.sin(angle)))*length[:,None]
    return np.cumsum(np.vstack(([392,215],vectors)),axis=0)


def sequence(path,loss,view="off"):
    motion = engine.Motion()
    fid = 0
    for j,key in enumerate(path):
        for step in range(-5 if j else 0,12):
            fid += 1
            screen = transition(path[j-1],key,(step+6)/6 if step<0 else 1)
            pose,vis,z = qa.fixture(0)[:3]
            pose[[12,14,16]] = [639,0]+screen*[-1,1]
            pose[[11,13,15]] = screen-[1,0]
            pose[[24,23]] = [(279,402),(359,402)]
            if loss and key=="O" and step==6:
                vis[16] = 0
            rgb = np.full((480,640,3),90,np.uint8)
            conf = np.zeros((480,640,6),np.float32)
            conf[:,:,4] = 1
            trace = {"continuity":True,"view":"off" if view=="normal" else view} if view else None
            opts = dict(capture_ms=80*fid,torso_guard=True,elbow_retry=True,
                        confirmed_arm=True,fabric_guard=True)
            with patch.object(qa,"fixture",return_value=(pose,vis,z,conf,rgb)):
                out,d = qa.replay(engine,0,PRODUCT,fid,motion=motion,
                    session=("lilac-puffer","D3"),runtime_trace=trace,options=opts)
            if view=="normal":
                yield out,trace
                return
            if view!="off":
                yield out,trace
                return
            g = trace["geometry"]
            assert fid == trace["pose_frame_id"] == trace["mask_frame_id"] == g["layer_id"]
            yield key,step,g,d


class Transitions(unittest.TestCase):
    def test_d3_views(self):
        raw,_ = next(sequence("O",False,None))
        normal,_ = next(sequence("O",False,"normal"))
        np.testing.assert_array_equal(raw,normal)
        for view in ("axes","body","left","right"):
            out,trace = next(sequence("O",False,view))
            self.assertEqual(trace["geometry"]["view"],view)
            self.assertEqual(out.shape,raw.shape)
            self.assertTrue(np.any(out!=raw))
        g,d = next(sequence("O",False))[2:]
        self.assertEqual(g["right"]["used"],[[247,215],[223,134],[295,94]])

    def test_sequences(self):
        for path in ("O","DHVOVH"):
            for loss in (False,True):
                for key,step,g,d in sequence(path,loss):
                    if key!="O" or step<5:
                        continue
                    for side in ("left","right"):
                        arm = g[side]
                        if step in (5,6,7,11) and side=="right":
                            print(path,loss,g["frame_id"],step,arm["mode"],arm["flags"],arm.get("display_cuff"))
                        if loss and step==6 and side=="right" and "cuff" not in arm:
                            self.assertEqual(arm["branch"],"wrist_unreliable")
                            self.assertEqual(g["prediction_age_ms"],80)
                            continue
                        np.testing.assert_allclose(arm["display_cuff"],[344 if side=="right" else 296,94],atol=.5)
                        self.assertLess(arm["cuff"][1],215)
                        self.assertLess(g["filtered"]["points"][13 if side=="left" else 14][1],215)
                        ys = np.where(d["traces"][side]["painted"])[0]
                        self.assertTrue(ys.size and ys.max()+d["roi"][1]<300)


if __name__=="__main__":
    unittest.main()
