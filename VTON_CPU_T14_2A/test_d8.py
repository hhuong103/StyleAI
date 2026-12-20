"""D7 trace coordinates, synthetic current-frame appearance and masks."""
import unittest
from unittest.mock import patch
import numpy as np
import cv2
from test_d4 import engine, qa, sample, ROSE


class D8(unittest.TestCase):
    def panel_jump(self, stripe=False):
        # d9fa39bd, 8011/8012. Both hypotheses have broad person support.
        up = np.float32([[104.28,146.38],[106.02,126.63],[141.14,84.08]])
        down = np.float32([[100.29,146.97],[80.2,183.53],[96.14,196.53]])
        motion = engine.Motion()
        for fid,arm in enumerate((up,down),1):
            data,check = sample(False,False)
            data[0][[12,14,16]] = arm
            data[3][:] = [0,0,0,0,1,0]
            if stripe:
                cv2.polylines(data[-1],[up.astype(np.int32)],False,(160,160,160),17)
                data[-1][:] += np.random.default_rng(42).integers(0,10,data[-1].shape,dtype=np.uint8)
            for k,(x,y) in zip((12,14,16),up):
                check[0][k].x,check[0][k].y = x/384,y/288
            trace = {"continuity":True}
            with patch.object(qa,"fixture",return_value=data):
                qa.replay(engine,0,ROSE,fid,motion=motion,runtime_trace=trace,
                          options=dict(capture_ms=170*fid,verify_pose=lambda _:check))
        return trace["geometry"]

    def test_panel_jump(self):
        g = self.panel_jump()
        self.assertEqual(g["direction_check"]["right"],"ambiguous_panel")
        self.assertEqual(g["direction_reference_age_ms"]["right"],170)
        self.assertEqual(g["protected_overlap"],0)

    def test_panel_with_distinct_current_arm(self):
        g = self.panel_jump(True)
        self.assertTrue(g["arm_evidence"]["right"]["flow_agrees"])
        self.assertLess(g["right"]["cuff"][1],100)
        self.assertEqual(g["protected_overlap"],0)

    def test_slanted_break(self):
        y,x = np.indices((20,80))
        gap = (x-y>=30)&(x-y<36)
        conf = np.zeros((20,80,6),np.float32)
        conf[:,:,4] = np.where(gap,.16,.85)
        person = np.where(gap,.46,1.)
        rgb = np.full((20,80,3),90,np.uint8)
        blocked = np.zeros_like(gap)
        def run():
            fg = ~gap
            engine.bridge_forearm(rgb,conf,person,np.ones_like(gap),fg,blocked,
                                  np.array([[0,10],[79,10]]),70)
            self.assertFalse((fg & blocked).any())
            return fg
        self.assertTrue(run().all())
        blocked[:] = x-y==33
        np.testing.assert_array_equal(run(),~gap)
        blocked.fill(False)
        rgb[gap] = 200
        np.testing.assert_array_equal(run(),~gap)

    def test_cuff_two_colours(self):
        pose = np.zeros((33,2))
        pose[[14,16,18,20,22]] = [(20,50),(75,50),(88,45),(88,55),(85,50)]
        core = np.zeros((100,100),np.int8)
        core[42:59,20:76] = 2
        conf = np.zeros((100,100,6),np.float32)
        conf[:,:,4] = .9
        conf[:,65:,4] = .25
        rgb = np.full((100,100,3),50,np.uint8)
        rgb[:,61:] = 160
        blocked = core<0
        def run():
            mask = np.zeros_like(blocked)
            mask[engine.wrist_boundary(pose,pose,np.ones(33),16,60,core,rgb,conf,
                                       np.ones_like(core),blocked)] = True
            self.assertFalse(mask[:,73:].any())
            return mask[50,69]
        self.assertTrue(run())
        blocked[:,67] = True
        self.assertFalse(run())
