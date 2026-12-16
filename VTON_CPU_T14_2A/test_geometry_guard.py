"""Reproduce loss / collapsed shoulders / recovery with the CPU compositor."""
import os
import unittest
from unittest.mock import patch

import numpy as np
import articulated
import qa_coverage as qa
from web_server import RACK, rack_assets


class GeometryTests(unittest.TestCase):
    garment = rack_assets(RACK / "teal-tweed-jacket.png", [np.empty((335, 313, 4))])

    def frame(self, data, fid, motion, enabled=True):
        with patch.dict(os.environ, VTON_TORSO_GUARD=str(int(enabled))), patch.object(
            qa, "fixture", return_value=data
        ):
            return qa.replay(articulated, 0, self.garment, fid, motion=motion, allow_reject=True)

    def test_recovery(self):
        motion = articulated.Motion()
        good = qa.fixture(30)
        missing = qa.fixture(30)
        missing[1][23:25] = 0
        collapsed = qa.fixture(30)
        collapsed[0][11:13] = [[174, 190], [173, 190]]
        collapsed[0][23:25] = [[184, 243], [164, 243]]
        _, old = self.frame(collapsed, 120, articulated.Motion(), False)
        self.assertEqual(old["reason"], "RENDERED")
        ref, _ = self.frame(good, 40, motion)
        self.assertEqual(self.frame(missing, 80, motion)[1]["reason"], "low_landmark_visibility")
        out, d = self.frame(collapsed, 120, motion)
        self.assertEqual(d["reason"], "invalid_torso")
        self.assertIsNone(motion.previous)
        np.testing.assert_array_equal(out, collapsed[4][:,:,::-1])
        recovered, d = self.frame(qa.fixture(30), 160, motion)
        self.assertEqual(d["reason"], "RENDERED")
        np.testing.assert_array_equal(ref, recovered)

    def test_approach_and_side_view(self):
        motion = articulated.Motion()
        for fid, scale in enumerate([1, 1.15, 1.3], 1):
            data = qa.fixture(30)
            data[0][:] = (data[0]-[216,185])*scale+[216,185]
            self.assertEqual(self.frame(data, fid*40, motion)[1]["reason"], "RENDERED")
        data = qa.fixture("turn")
        data[0][11:13] = [[220,185],[212,185]]
        self.assertEqual(self.frame(data, 160, motion)[1]["reason"], "RENDERED")

    def test_horizontal_independent(self):
        import json
        for side, opposite in (("left",16), ("right",15)):
            reference = None
            for outside in (False, True):
                data = qa.fixture(90)
                data[1][:] = 1
                if outside:
                    data[0][opposite,0] = -20 if opposite==16 else 452
                trace = {}
                with patch.object(qa, "fixture", return_value=data):
                    _, d = qa.replay(articulated, 90, self.garment, 42, runtime_trace=trace)
                g = trace["geometry"]
                self.assertLess(len(json.dumps(trace, allow_nan=False)), 3200)
                self.assertEqual(g["layer_id"], trace["pose_frame_id"])
                self.assertEqual(g["layer_id"], trace["mask_frame_id"])
                self.assertEqual(g["protected_overlap"], 0)
                arm = g[side]
                self.assertEqual(arm["mode"], "long")
                self.assertLess(arm["angle_error"], 0.1)
                self.assertAlmostEqual(arm["ratio"], self.garment.forearm_fraction, places=2)
                self.assertGreater(arm["pixels"]["final"], 0)
                if reference:
                    self.assertEqual(reference, arm)
                reference = arm

    def test_reacquisition_scale_from_clip(self):
        # Raw span, torso and elapsed capture times for frames 31-33,41,43.
        def sample(span, length):
            data = qa.fixture(30)
            data[0][11:13, 0] = [216 + span/2, 216 - span/2]
            data[0][23:25, 1] = 185 + length
            return data

        motion = articulated.Motion()
        self.assertEqual(self.frame(sample(64.06,99.57),2172,motion)[1]["reason"], "RENDERED")
        lost = sample(64,100)
        lost[1][23:25] = 0
        self.frame(lost,2219,motion)
        for t, span, length in [(2329,45.44,70.79), (2704,43.79,45.49)]:
            self.assertEqual(self.frame(sample(span,length),t,motion)[1]["reason"], "invalid_torso")
            self.assertIsNone(motion.previous)
        self.assertEqual(self.frame(sample(51.61,96.16),2797,motion)[1]["reason"], "RENDERED")
        self.frame(lost,2850,motion)
        self.assertEqual(self.frame(sample(35,70),3700,motion)[1]["reason"], "RENDERED")

    def test_one_horizontal_one_down(self):
        for side, start, half in (("left",11,slice(216,None)), ("right",12,slice(None,216))):
            data = qa.fixture(0)
            horizontal = qa.fixture(90)
            data[0][start:start+5:2] = horizontal[0][start:start+5:2]
            for idx in (3,4):
                data[idx][:,half] = horizontal[idx][:,half]
            trace = {}
            with patch.object(qa, "fixture", return_value=data):
                _, d = qa.replay(articulated, 0, self.garment, 1, runtime_trace=trace)
            for name in ("left", "right"):
                arm = trace["geometry"][name]
                self.assertEqual(arm["mode"], "long")
                self.assertLess(arm["angle_error"], .1)
                self.assertEqual(arm["pixels"]["roi_loss"], 0)
            self.assertEqual(trace["geometry"]["protected_overlap"], 0)
