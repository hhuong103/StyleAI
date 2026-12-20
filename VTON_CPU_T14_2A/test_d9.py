"""D8 measured anchors; RGB, visibility and masks in these tests are synthetic."""
import unittest
from unittest.mock import patch
import numpy as np
from test_d4 import engine, qa, sample, ROSE
from sleeve_mesh import build_strips, check_strip


class D9(unittest.TestCase):
    def test_reversal_after_unconfirmed_lift(self):
        # 5027-29: trusted axis is still down, previous measurement is up.
        for flip in (False,True):
            motion = engine.Motion()
            side = "left" if flip else "right"
            s = 11 if flip else 12
            up = np.float32([[118.61,146.59],[119.01,139.62],[140.56,107.65]])
            down = np.float32([[117.27,146.96],[104.37,199.94],[99.15,258.08]])
            if flip:
                for a in (up,down):
                    a[:,0] = 383-a[:,0]
            for fid,arm in enumerate((down,up,down),1):
                data,check = sample(False,False,flip=flip)
                data[0][[s,s+2,s+4]] = arm
                data[3][:] = [0,0,0,0,1,0]
                for k,(x,y) in zip((s,s+2,s+4),up):
                    check[0][k].x,check[0][k].y = x/384,y/288
                trace = {"continuity":True}
                with patch.object(qa,"fixture",return_value=data):
                    qa.replay(engine,0,ROSE,fid,motion=motion,runtime_trace=trace,
                              options=dict(capture_ms=165*fid,verify_pose=lambda _:check))
            g = trace["geometry"]
            # The independent upper arm is only 7 px. Check, but don't
            # promote it or the conflicting primary to trusted history.
            self.assertEqual(g.get("direction_check",{}).get(side),"invalid_lengths")
            self.assertEqual(g["direction_reference_age_ms"][side],330)

    def test_offset_seed(self):
        # Strong off-centre fabric spans the forearm but misses the centreline.
        for sign in (-1,1):
            mask = np.zeros((50,95),bool)
            mask[33:40,13:77] = True
            arm = np.float32([[10,25],[80,25]])
            if sign<0:
                arm = arm[::-1]
            def seed():
                return engine.forearm_seeds(mask,arm,90)
            self.assertTrue(seed().any())
            mask[:,44] = False
            self.assertFalse(seed().any())
            mask[:,55:] = False
            self.assertFalse(seed().any())

    def test_upper_fold_mirrored(self):
        # Axes 159 and normal 1676. Same scale on both sides.
        for points in ([[113.78,142.86],[94.52,164.27],[119.47,170.84]],
                       [[107.13,146.15],[90.54,173.08],[117.41,174.56]]):
            for side in (1,-1):
                arm = np.float32(points)
                arm[:,0] *= side
                report = []
                strips = build_strips(arm,side,75,100,False,report,
                                       cuff_at_wrist=True,retry_joint=True)
                self.assertEqual(len(strips),2,report)
                for vertices,uv in strips:
                    self.assertEqual(check_strip(vertices,side,75)[0],"ok")
                np.testing.assert_allclose(strips[1][0][4],arm[2])
                np.testing.assert_equal(strips[0][1][3:],strips[1][1][:3])

    def test_live_renderer_symmetry(self):
        for points in ([[113.78,142.86],[94.52,164.27],[119.47,170.84]],
                       [[107.13,146.15],[90.54,173.08],[117.41,174.56]]):
            counts = []
            for flip in (False,True):
                data,_ = sample(False,False,flip)
                arm = np.float32(points)
                if flip:
                    arm[:,0] = 383-arm[:,0]
                data[0][[11,13,15] if flip else [12,14,16]] = arm
                data[3][:] = [0,0,0,0,1,0]
                trace = {"continuity":True}
                with patch.object(qa,"fixture",return_value=data):
                    qa.replay(engine,0,ROSE,1,runtime_trace=trace,
                              options=dict(capture_ms=170,elbow_retry=True))
                g = trace["geometry"]
                self.assertEqual(g["protected_overlap"],0)
                a = g["left" if flip else "right"]
                self.assertEqual(a["mode"],"long")
                self.assertGreater(a["pixels"]["final"],0)
                counts.append(a["pixels"]["final"])
            self.assertAlmostEqual(*counts,delta=3)

    def test_angle_sweep(self):
        for angle in range(181):
            for bend in (0,60,90,110,135,165):
                theta = np.deg2rad([angle,angle+bend])
                directions = np.stack([np.sin(theta),np.cos(theta)],axis=1)
                for lengths in ((75,70),(27,26),(15,57),(65,19)):
                    offsets = directions*np.array(lengths)[:,None]
                    arm = np.vstack(([0.,0.],offsets)).cumsum(axis=0).astype(np.float32)
                    for side in (-1,1):
                        joints = arm*np.float32([side,1])
                        strips = build_strips(joints,side,75,105,False,[],
                                              cuff_at_wrist=True,retry_joint=True)
                        self.assertEqual(len(strips),2,(angle,bend,lengths,side))
                        for v,_ in strips:
                            self.assertEqual(check_strip(v,side,75)[0],"ok")

    def test_short_upper_needs_independent_pose(self):
        # Screen-right 3951. Reject if the second detector has no evidence.
        for found in (False,True):
            data,check = sample(False,False)
            data[0][[12,14,16]] = [(112.41,142.27),(111.07,143.48),(120.32,123.22)]
            data[3][:] = [0,0,0,0,1,0]
            for k,(x,y) in zip((12,14,16),[(112,142),(85,124),(120,123)]):
                check[0][k].x,check[0][k].y = x/384,y/288
            trace = {"continuity":True}
            with patch.object(qa,"fixture",return_value=data):
                qa.replay(engine,0,ROSE,1,runtime_trace=trace,
                          options=dict(capture_ms=170,verify_pose=lambda _:check if found else []))
            g = trace["geometry"]
            self.assertEqual(g["right"]["mode"],"long" if found else "rejected")
            self.assertEqual(g["protected_overlap"],0)

    def test_two_tone_slanted_gap(self):
        y,x = np.indices((18,100))
        gap = (x-y>=65)&(x-y<71)
        conf = np.zeros((18,100,6),np.float32)
        conf[:,:,4] = np.where(gap,.16,.85)
        person = np.where(gap,.46,1.)
        rgb = np.full((18,100,3),55,np.uint8)
        rgb[:,55:] = 180
        blocked = np.zeros_like(gap)
        def run():
            fg = ~gap
            engine.bridge_forearm(rgb,conf,person,np.ones_like(gap),fg,blocked,
                                  np.array([[0,9],[99,9]]),70)
            return fg
        self.assertTrue(run().all())
        blocked[:] = x-y==68
        np.testing.assert_array_equal(run(),~gap)
        blocked.fill(False)
        person[gap] = 0
        np.testing.assert_array_equal(run(),~gap)

    def test_fast_drop_over_panel(self):
        # An IMAGE candidate can be horizontal instead of fully raised.
        motion = engine.Motion()
        for fid in (1,2):
            data,check = sample(False,False)
            data[0][[12,14,16]] = ([(110,145),(94,140),(60,134)] if fid==1
                                  else [(110,145),(96,196),(109,254)])
            data[3][:] = [0,0,0,0,1,0]
            for k,(x,y) in zip((12,14,16),[(110,145),(87,140),(60,134)]):
                check[0][k].x,check[0][k].y = x/384,y/288
            trace = {"continuity":True}
            with patch.object(qa,"fixture",return_value=data):
                qa.replay(engine,0,ROSE,fid,motion=motion,runtime_trace=trace,
                          options=dict(capture_ms=165*fid,verify_pose=lambda _:check))
        g = trace["geometry"]
        self.assertEqual(g["direction_reference_age_ms"]["right"],165)
        self.assertEqual(g["direction_check"]["right"],"ambiguous_panel")
