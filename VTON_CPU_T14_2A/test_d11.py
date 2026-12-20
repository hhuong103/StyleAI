"""Lilac 0ee0225b landmarks, with controlled RGB and segmentation."""
import unittest
import numpy as np
import cv2
from test_d4 import engine, sample
from web_server import RACK, rack_assets
from sleeve_mesh import build_strips, check_strip


LILAC = rack_assets(RACK/"lilac-puffer.png",[np.empty((335,313,4))])
ARMS = {
    1831: (65.62,104.52,[[117.65,113.13],[81.01,108.53],[87.97,94.97]]),
    1832: (66.18,104.71,[[117.57,113.13],[81.89,110.31],[89.23,95.11]]),
    1833: (66.49,105.48,[[117.54,113.25],[84.95,100.15],[109.71,90.46]]),
    1943: (56.05,97.9,[[159.28,117.45],[185.6,152.43],[192.72,147.9]]),
    1944: (55.29,96.75,[[158.39,117.11],[182.30,151.65],[186.86,144.79]]),
    2004: (68.45,102.54,[[108.89,116.98],[86.10,176.46],[72.28,159.81]]),
}


class D11(unittest.TestCase):
    def test_joint(self):
        for fid,(width,torso,points) in ARMS.items():
            for side in (-1,1):
                recorded_side = -1 if fid in (1943,1944) else 1
                arm = np.float32(points)*np.float32([side*recorded_side,1])
                log = []
                strips = build_strips(arm,side,width,torso,False,log,cuff_at_wrist=True,retry_joint=True)
                self.assertEqual(len(strips),2,(fid,log))
                np.testing.assert_allclose(strips[1][0][4],arm[2])
                if fid in (1831,1832,2004):
                    np.testing.assert_allclose(strips[0][0][3:],strips[1][0][:3],atol=.001)
                for vertices,_ in strips:
                    self.assertEqual(check_strip(vertices,side,max(width,.68*torso))[0],"ok")

    def frame(self,fid,flip=False,weak=False,lost=False,person_ok=True,uncertain=False,
              confirm=True):
        width,torso,points = ARMS[fid]
        pose,vis,z,conf,rgb = sample(False,False,flip)[0]
        arm = np.float32(points)
        s,label = (11,"left") if flip else (12,"right")
        if flip:
            arm[:,0] = 383-arm[:,0]
        pose[[s,s+2,s+4]] = arm
        vis[s+4] = .54 if weak else .9
        conf[:] = [0,0,0,0,1,0]
        # The classifier sees skin near the wrist, fabric on either side.
        mask = np.zeros(rgb.shape[:2],np.uint8)
        cv2.circle(mask,tuple(np.rint(arm[2]).astype(int)),11 if fid==1833 else 7,1,-1)
        conf[mask>0] = [0,0,1,0,0,0]
        states = {k:engine.SleeveState() for k in ("left","right")}
        if lost:
            states[label].status = "LOST"
        d = {"continuity":True}
        out = engine.dress(rgb,conf,pose,vis,z,LILAC,width,torso,d,
              sleeves=states,elbow_retry=True,confirmed_arm=confirm,measured_pose=pose.copy(),
              person_mask=np.full(mask.shape,float(person_ok),np.float32),fabric_guard=True,
              uncertain_axes={s} if uncertain else set())
        np.testing.assert_array_equal(out[d["protection"]],rgb[d["protection"]])
        self.assertTrue(d["protection"][mask>0].all())
        if states[label].mode=="long":
            self.assertTrue((d["traces"][label]["lower"] & d["visible"] & ~d["protection"]).any())
        return states[label].mode

    def test_short_projection(self):
        for flip in (False,True):
            for fid in (1831,1832):
                self.assertEqual(self.frame(fid,flip),"long")
                for case in (dict(weak=True),dict(person_ok=False),dict(uncertain=True)):
                    self.assertNotEqual(self.frame(fid,flip,**case),"long")

    def test_immediate_recovery(self):
        for flip in (False,True):
            self.assertEqual(self.frame(1831,flip,lost=True),"long")
            self.assertEqual(self.frame(1831,flip,lost=True,weak=True),"upper_only")
            self.assertEqual(self.frame(1831,flip,lost=True,confirm=False),"upper_only")

    def test_recovery_without_mesh_retry(self):
        # 1833 has a valid mesh after two incomplete frames.
        for flip in (False,True):
            self.assertEqual(self.frame(1833,flip,lost=True),"long")
            self.assertEqual(self.frame(1833,flip,lost=True,person_ok=False),"upper_only")

    def test_mixed_cut(self):
        y,x = np.indices((18,100))
        gap = ((x>=20)&(x<25)) | ((x-y>=60)&(x-y<65))
        conf = np.zeros((18,100,6),np.float32)
        conf[:,:,4] = np.where(gap,.16,.85)
        person = np.where(gap,.46,1.)
        rgb = np.full((18,100,3),110,np.uint8)
        for barrier in (False,True):
            blocked = (x-y==62) & barrier
            fg = ~gap
            count = engine.bridge_forearm(rgb,conf,person,np.ones_like(gap),fg,blocked,
                                          np.array([[0,9],[99,9]]),70)
            self.assertFalse((fg & blocked).any())
            self.assertEqual(count,90 if barrier else 180)
