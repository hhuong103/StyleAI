"""Teal trace a57f99a3 anchors, synthetic same-frame masks."""
import unittest
from unittest.mock import patch
import cv2
from types import SimpleNamespace as NS
import numpy as np
from test_d4 import engine, sample, ROSE, qa


class D10(unittest.TestCase):
    def test_off_axis_confirmation(self):
        # Same-frame IMAGE axis misses a narrow raised sleeve beside a wide panel.
        for flip in (False,True):
            s = 11 if flip else 12
            label = "left" if flip else "right"
            motion = engine.Motion()
            up = np.float32([[110,145],[91,94],[78,42]])
            down = np.float32([[110,145],[92,188],[106,226]])
            for fid,arm in enumerate((up,down),1):
                data,check = sample(False,False,flip)
                mask = np.zeros((288,384),np.uint8)
                mask[141:260,45:185] = 4
                cv2.polylines(mask,[np.int32(up)],False,4,11)
                data[3][:] = np.eye(6)[mask[:,::-1] if flip else mask]
                data[4][:] = np.random.default_rng(7).integers(0,255,data[4].shape,dtype=np.uint8)
                for k,(x,y),(u,v) in zip((s,s+2,s+4),arm,up):
                    data[0][k] = (383-x if flip else x,y)
                    u += 10 if k!=s else 0
                    check[0][k].x,check[0][k].y = (383-u if flip else u)/384,v/288
                trace = {"continuity":True}
                with patch.object(qa,"fixture",return_value=data):
                    qa.replay(engine,0,ROSE,fid,motion=motion,runtime_trace=trace,
                              options=dict(capture_ms=170*fid,verify_pose=lambda _:check))
            g = trace["geometry"]
            self.assertLess(g[label]["cuff"][1],60)
            self.assertEqual(g["protected_overlap"],0)

    def test_short_projection(self):
        for flip in (False,True):
            pose,vis,z,conf,rgb = sample(False,False,flip)[0]
            arm = np.float32([[102.95,146.57],[51.06,157.43],[45.42,154.05]])
            if flip:
                arm[:,0] = 383-arm[:,0]
            pose[[11,13,15] if flip else [12,14,16]] = arm
            conf[:] = [0,0,0,0,1,0]
            for supported in (True,False):
                d = {"continuity":True}
                person = np.full(rgb.shape[:2],float(supported),np.float32)
                out = engine.dress(rgb,conf,pose,vis,z,ROSE,62.2,109.38,d,
                      measured_pose=pose.copy(),elbow_retry=True,person_mask=person,fabric_guard=True)
                side = "left" if flip else "right"
                self.assertEqual(len(d["meshes"][side]),2 if supported else 1)
                np.testing.assert_array_equal(out[d["protection"]],rgb[d["protection"]])

    def test_two_gaps(self):
        rgb = np.full((12,100,3),60,np.uint8)
        rgb[:,60:] = 165
        conf = np.zeros((12,100,6),np.float32)
        conf[:,:,4] = .9
        conf[:,20:26,4] = conf[:,75:81,4] = .16
        person = np.where(conf[:,:,4]>.5,1.,.46)
        for barrier in (True,False):
            fg = conf[:,:,4]>.5
            blocked = np.zeros_like(fg)
            blocked[:,78] = barrier
            engine.bridge_forearm(rgb,conf,person,np.ones_like(fg),fg,blocked,
                                  np.array([[0,6],[99,6]]),70)
            self.assertTrue(fg[:,20:26].all())
            self.assertEqual(fg[:,75:81].sum(),0 if barrier else 72)

    def test_reacquire(self):
        pose,vis,_,conf,rgb = sample(False,True)[0]
        def detection(scale):
            pts = [NS(x=x/384,y=y/288,z=0.,visibility=1.) for x,y in (pose-[150,150])*scale+[150,150]]
            return NS(pose_landmarks=[pts],segmentation_masks=[NS(numpy_view=lambda: np.ones(rgb.shape[:2]))])
        valid = detection(1)
        small = detection(.65)
        missing = NS(pose_landmarks=[])
        renderer = NS(resize_frame=lambda *_:rgb.copy(),segment_roi=lambda _,mp,crop,box:
                      (np.broadcast_to(np.float32([0,0,0,0,1,0]),(*crop.shape[:2],6)).copy(),None))
        mp = NS(Image=lambda **kw:None,ImageFormat=NS(SRGB=0))
        class Verify:
            def __call__(self,image):
                return []
            def recover(self,image):
                return retry
        motion = engine.Motion()
        for fid,(result,retry,reason) in enumerate([
                (valid,None,"RENDERED"),(missing,valid,"RENDERED"),
                (missing,None,"no_pose"),(small,small,"invalid_torso"),
                (small,valid,"RENDERED"),(missing,small,"invalid_torso")],1):
            trace = {"continuity":True}
            _,row = engine.render_garment(renderer,NS(detect_for_video=lambda *_:result),
                     None,mp,ROSE,rgb,100*fid,512,motion,"test",torso_guard=True,
                     use_person_mask=True,verify_pose=Verify(),runtime_trace=trace)
            self.assertEqual(row["reason"],reason,fid)
            if reason=="RENDERED":
                self.assertEqual(trace["mask_frame_id"],100*fid)
                self.assertEqual(trace["geometry"]["protected_overlap"],0)
            else:
                self.assertIsNone(motion.previous)
