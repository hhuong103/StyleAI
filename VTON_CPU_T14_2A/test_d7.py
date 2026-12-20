"""Recorded D6 joint coordinates with controlled RGB and semantic evidence."""
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from test_d4 import engine, qa, sample, ROSE


def replay_jump(background=True, texture=True, secondary=True, torso=False, flip=False):
    motion = engine.Motion()
    # Screen right, D6 IDs 18817/18818. Hip points and masks are fixtures.
    up = np.float32([[118.94,141.38],[86.67,124],[72.94,99.93]])
    down = np.float32([[119.35,142.14],[92.32,185.98],[90.83,244.66]])
    if torso:
        down[1:] = [(141,184),(143,227)]
    for fid in (1,2):
        data,check = sample(False,False,flip=flip)
        pose,vis,_,conf,rgb = data
        s = 11 if flip else 12
        ids = [s,s+2,s+4]
        pose[ids] = up if fid==1 else down
        if flip:
            pose[ids,0] = 383-pose[ids,0]
        vis[s+4] = .78
        mask = np.zeros(rgb.shape[:2],np.uint8)
        cv2.rectangle(mask,(56 if background else 118,142),(185,255),4,-1)
        cv2.polylines(mask,[np.int32(up)],False,4,19)
        if not background:
            cv2.polylines(mask,[np.int32(down)],False,4,19)
        conf[:] = np.eye(6)[mask[:,::-1] if flip else mask]
        if texture:
            rgb[:] = np.random.default_rng(7).integers(0,255,rgb.shape,dtype=np.uint8)
        for k,(x,y) in zip(ids,up):
            check[0][k].x = (383-x if flip else x)/384
            check[0][k].y = y/288
        trace = {"continuity":True}
        opts = dict(capture_ms=210*fid,verify_pose=lambda _:check if secondary else [])
        with patch.object(qa,"fixture",return_value=data):
            qa.replay(engine,0,ROSE,fid,motion=motion,runtime_trace=trace,options=opts)
    return trace["geometry"],motion.direction.get(s)


class ArmEvidence(unittest.TestCase):
    def test_broad_cloth_is_not_an_arm(self):
        for flip in (False,True):
            g,_ = replay_jump(flip=flip)
            side = "left" if flip else "right"
            self.assertLess(g[side]["cuff"][1],120)
            self.assertEqual(g["protected_overlap"],0)

    def test_torso_overlap(self):
        g,_ = replay_jump(torso=True)
        self.assertLess(g["right"]["cuff"][1],120)

    def test_distinct_lowered_arm(self):
        g,_ = replay_jump(background=False)
        self.assertGreater(g["right"]["cuff"][1],230)

    def test_no_single_source_override(self):
        for opts in (dict(texture=False),dict(secondary=False)):
            g,_ = replay_jump(**opts)
            self.assertGreater(g["right"]["cuff"][1],230)
            if "texture" in opts:
                self.assertEqual(g["direction_check"]["right"],"ambiguous_panel")
                self.assertEqual(g["direction_reference_age_ms"]["right"],210)

    def test_low_hips_clear_history_and_recover(self):
        motion = engine.Motion()
        for fid in (1,2,3):
            data,_ = sample(False,False)
            if fid==2:
                data[1][23:25] = .3499
            trace = {"continuity":True}
            with patch.object(qa,"fixture",return_value=data):
                _,debug = qa.replay(engine,0,ROSE,fid,motion=motion,runtime_trace=trace,
                                    allow_reject=True,options=dict(capture_ms=150*fid))
            if fid==2:
                self.assertEqual(debug["reason"],"low_landmark_visibility")
                self.assertTrue(trace["geometry"]["visibility_loss"]["hips"])
                self.assertIsNone(motion.previous)
            else:
                self.assertEqual(debug["reason"],"RENDERED")

    def test_arm_specific_trace(self):
        g,_ = replay_jump(torso=True)
        evidence = g["arm_evidence"]["right"]
        self.assertGreaterEqual(evidence["primary"]["lower"]["torso"],12)
        self.assertEqual(evidence["alternate"]["lower"]["torso"],0)
        self.assertTrue(evidence["flow_agrees"])

    def test_missing_flank_at_border_is_not_background(self):
        pose = sample(False,False)[0][0]
        arm = np.float32([[20,140],[4,90],[4,30]])
        support = np.zeros((288,384),bool)
        support[:,:9] = True
        counts = engine.arm_evidence(arm,support,pose,np.zeros(2),70)
        self.assertEqual(counts["lower"]["isolated"],0)

    def test_two_tone_gap(self):
        # A broad dark section dominates the whole-arm median.
        rgb = np.full((12,80,3),50,np.uint8)
        rgb[:,50:] = 165
        conf = np.zeros((12,80,6),np.float32)
        conf[:,:,4] = .85
        conf[:,58:65,4] = .16
        person = np.ones((12,80),np.float32)
        person[:,58:65] = .46
        blocked = np.zeros_like(person,bool)
        def run():
            fg = conf[:,:,4]>.5
            return engine.bridge_forearm(rgb,conf,person,np.ones_like(fg),fg,
                                         blocked,np.array([[0,6],[79,6]]),70)
        self.assertEqual(run(),84)
        blocked[:,61] = True
        self.assertEqual(run(),0)
        blocked[:] = False
        rgb[:,65:] = 75
        self.assertEqual(run(),0)

    def test_transverse_person_support(self):
        from test_d6 import RaisedStrip
        f = RaisedStrip()
        f.setUp()
        f.person[:,54:67] = 0
        self.assertIsNone(f.fit())
        f.person[:,54:67] = .9
        f.person[:,58:61] = 0
        self.assertIsNotNone(f.fit())
        f.person.fill(0)
        f.person[20:45,54:57] = .45
        self.assertIsNotNone(f.fit())
        f.person[:,55] = 0
        self.assertIsNone(f.fit())
