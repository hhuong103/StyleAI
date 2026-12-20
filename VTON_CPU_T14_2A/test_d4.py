"""D4 uses D3 frame coordinates with controlled current-frame masks."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
import articulated as engine
import qa_coverage as qa
from web_server import rack_assets, RACK

ROSE = rack_assets(RACK/"rose-boucle.png",[np.empty((335,313,4))])


def sample(down, actual, flip=False, weak=False):
    pose = np.zeros((33,2),np.float32)
    pose[[11,13,15,23,24]] = [(181,154),(193,98),(178,48),(174,248),(121,248)]
    pose[[12,14,16]] = ([(107.8,157.06),(90.29,229.61),(89.94,281.74)] if down else
                         [(112.96,149.83),(108.7,136.68),(143.9,75.18)])
    check = pose.copy()
    check[[14,16]] = [(104,130),(140,78)]
    if flip:
        for p in (pose,check):
            p[:,0] = 383-p[:,0]
            p[11:25:2],p[12:25:2] = p[12:25:2].copy(),p[11:25:2].copy()
    mask = np.zeros((288,384),np.uint8)
    cv2.rectangle(mask,(114,146),(178,265),4,-1)
    for s in (11,12):
        arm = [s,s+2,s+4]
        visible = pose if actual else check
        cv2.polylines(mask,[visible[arm].astype(np.int32)],False,4,23)
    conf = np.eye(6,dtype=np.float32)[mask]
    vis = np.ones(33)
    vis[15 if flip else 16] = .831
    points = [SimpleNamespace(x=x/384,y=y/288,z=0.,visibility=.3 if weak else 1.)
              for x,y in check]
    return (pose,vis,np.zeros(33),conf,np.zeros((288,384,3),np.uint8)),[points]


def run_case(actual=False, flip=False, weak=False, enabled=True, texture=False, times=(100,266,433,600)):
    motion = engine.Motion()
    result = []
    for fid,stamp in enumerate(times,1):
        data,check = sample(fid in (2,3),actual,flip,weak)
        if texture:
            gray = np.random.default_rng(42).integers(0,255,(288,384),dtype=np.uint8)
            data[-1][:] = np.roll(gray,fid,axis=1)[:,:,None]
        trace = {"continuity":True}
        options = dict(capture_ms=stamp,torso_guard=True,elbow_retry=True)
        if enabled:
            options["verify_pose"] = lambda image: [] if texture else check
        with patch.object(qa,"fixture",return_value=data):
            _,debug = qa.replay(engine,0,ROSE,fid,motion=motion,runtime_trace=trace,options=options)
        result.append(trace["geometry"])
    return result


class Direction(unittest.TestCase):
    def test_jump(self):
        for flip in (False,True):
            side,other = ("left","right") if flip else ("right","left")
            baseline = run_case(flip=flip,enabled=False)
            self.assertGreater(baseline[1][side]["cuff"][1],200)
            fixed = run_case(flip=flip)
            for i in (1,2):
                self.assertLess(fixed[i][side]["cuff"][1],100)
                self.assertEqual(fixed[i][side]["branch"],"verified_current_frame")
                self.assertEqual(fixed[i][side]["axis"]["reference"],"used")
                self.assertEqual(fixed[i]["protected_overlap"],0)
                self.assertEqual(fixed[i][other]["cuff"],baseline[i][other]["cuff"])
            self.assertLess(fixed[3][side]["cuff"][1],100)

    def test_flow_only_once(self):
        frames = run_case(weak=True,texture=True)
        self.assertEqual(frames[1]["right"]["branch"],"verified_flow")
        self.assertAlmostEqual(frames[1]["right"]["cuff"][0],144.9,delta=.3)
        self.assertNotIn("direction_check",frames[2])
        self.assertGreater(run_case(actual=True,weak=True,texture=True)[1]["right"]["cuff"][1],200)

    def test_real_motion_or_weak_or_expired(self):
        for opts in (dict(actual=True),dict(weak=True),dict(times=(100,500))):
            self.assertGreater(run_case(**opts)[1]["right"]["cuff"][1],200)
