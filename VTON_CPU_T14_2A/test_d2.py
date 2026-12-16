"""D2 geometry on recorded-screen estimates, not camera landmarks."""
import json
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import articulated
import qa_coverage as qa
from sleeve_mesh import build_strips
from web_server import RACK, rack_assets

DATA = json.loads(Path(__file__).with_name("d2_poses.json").read_text())
X,Y,W,H = DATA["visible_xywh_approx"]
A,B,C = [np.float32([c["screen_left"],c["screen_right"]])-[X,Y] for c in DATA["cases"]]
NAMES = ("left","right")
PRODUCT = rack_assets(RACK/"cream-blazer.png",[np.empty((335,313,4))])


def reflect(points):
    return points*[-1,1]+[W-1,0]


def sweep():
    for i in [*range(11),*range(9,-1,-1)]:
        yield A+(B-A)*i/10
    for side in range(2):
        e,w = B[side,1:]
        for angle in range(-20,21):
            t = np.radians(angle)
            pose = B.copy()
            pose[side,2] = e+np.linalg.norm(w-e)*np.array([np.sin(t),-np.cos(t)])
            yield pose


def frame(screen, fid, motion):
    pose = qa.fixture(90)[0]
    camera = reflect(screen)  # Undo the single CSS mirror before inference.
    for index, arm in enumerate(camera):
        pose[11+index:17:2] = arm
    # Align the reference hips to the new shoulder vector by similarity.
    dx,dy = pose[11]-pose[12]
    pose[23:25] = (pose[23:25]-[216,185]) @ np.array([[dx,dy],[-dy,dx]])/100 + pose[11:13].mean(0)
    conf = np.zeros((H,W,6),np.float32)
    conf[:,:,4] = 1  # neutral support only, no real segmentation
    data = pose,np.ones(33),np.zeros(33),conf,np.zeros((H,W,3),np.uint8)
    trace = {"continuity":True}
    with patch.object(qa,"fixture",return_value=data):
        qa.replay(articulated,90,PRODUCT,fid,motion=motion,
                  session=("cream-blazer","fixture"),runtime_trace=trace)
    g = trace["geometry"]
    assert trace["pose_frame_id"] == trace["mask_frame_id"] == g["layer_id"] == fid
    return g


class D2Geometry(unittest.TestCase):
    def test_unfiltered(self):
        self.assertTrue(PRODUCT.cuff_at_wrist)
        for screen in sweep():
            originals = []
            for mirror in (False,True):
                view = reflect(screen[::-1]) if mirror else screen
                width = np.linalg.norm(view[0,0]-view[1,0])
                for i,arm in enumerate(reflect(view)):
                    checks,events = [],[]
                    strips = build_strips(np.float32(arm),2*i-1,width,1.3*width,
                                          PRODUCT.short,events,checks,cuff_at_wrist=PRODUCT.cuff_at_wrist)
                    self.assertEqual([e[0] for e in events],["ok","ok"])
                    self.assertEqual(sum(c["triangles"] for c in checks),8)
                    self.assertFalse(any(c["flipped"] or c["degenerate"] for c in checks))
                    vertices = np.stack([s[0] for s in strips])
                    np.testing.assert_allclose(vertices[1,4],arm[2],atol=.0001)
                    if mirror:
                        np.testing.assert_allclose(vertices,reflect(originals[1-i]),atol=.0002)
                    else:
                        originals.append(vertices)

    def check_frame(self,g):
        for name in NAMES:
            arm = g[name]
            self.assertEqual(arm["mode"],"long")
            self.assertEqual(arm["pixels"]["roi_loss"],0)
            self.assertLessEqual(abs(arm["axis"]["lateral_px"]),.02)
            self.assertAlmostEqual(arm["axis"]["projection"],PRODUCT.forearm_fraction,places=3)
            for stage in ("warp","roi","alpha"):
                self.assertEqual(arm["bridge"]["stages"][stage][3],1)
            self.assertEqual(arm["flags"],["ok","ok"])
        self.assertEqual(g["protected_overlap"],0)

    def test_debug(self):
        from geometry_trace import axis_profile
        g = frame(B,80,articulated.Motion())
        self.assertIsNotNone(g["continuity"]["pocket"])
        for side in NAMES:
            self.assertEqual(g[side]["axis"]["lateral_px"],0)
        # Check signed offset independently of the zero-offset catalogue pose.
        for sign in (1,-1):
            g = dict(size=[666,496],width=140,raw={"points":{
                11:[230,160,1],13:[300,150,1],15:[300,50,1]}},
                left=dict(mode="long",cuff=[300+sign*4,70]))
            # Use the live profile with a real mesh and synthetic output masks.
            strips = build_strips(np.float32([[230,160],[300,150],[300+sign*4,70]]),
                                  -1,140,182,False,[],cuff_at_wrist=True)
            mask = np.ones((496,666),bool)
            trace = dict(lower=mask,lower_support=mask,lower_paint=mask,owner=mask,side=1)
            d = dict(traces={"left":trace},meshes={"left":[p for p,_ in strips]},
                     roi=(0,0,666,496),foreground=mask,protection=~mask,hands=~mask,visible=mask)
            g["fraction"] = 1
            axis_profile(g,d,"left",11,mask,mask,True)
            self.assertEqual(g["left"]["axis"]["projection"],.8)
            self.assertEqual(g["left"]["axis"]["lateral_px"],sign*4)

    def test_roi(self):
        for pose in (A,B,C):
            for view in (pose,reflect(pose[::-1])):
                self.check_frame(frame(view,80,articulated.Motion(enabled=False)))

    def test_still(self):
        for pose in (C,reflect(C[::-1])):
            for repeat in range(2):
                motion = articulated.Motion()
                first = frame(pose,80,motion)
                self.check_frame(first)
                for i in range(2,21):
                    g = frame(pose,80*i,motion)
                    self.check_frame(g)
                    for name in NAMES:
                        self.assertEqual(first[name],g[name])
