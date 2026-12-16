"""Tests for opt-in, anatomical-arm trace attribution."""

import unittest

import articulated
import numpy as np
from qa_coverage import replay
from sleeve_trace import STAGES
from web_server import RACK, rack_assets


class TraceTests(unittest.TestCase):
    def test_frame_space_and_arm_attribution(self):
        garment = rack_assets(RACK / "denim-jacket.png", [np.empty((335, 313, 4))])
        for frame_id, case in ((17, 0), (5, 45), (6, 90), (15, 150)):
            _, debug = replay(articulated, case, garment, frame_id)
            summary = debug["summary"]
            self.assertEqual(summary["frame_id"], frame_id)
            self.assertEqual(summary["protected_rgb_changed_px"], 0)
            self.assertTrue(all(a.shape[:2] == debug["original"].shape[:2]
                                for a in debug["layers"].values()))
            self.assertTrue(np.array_equal(debug["layers"]["rgb"], debug["original"]))
            for label, arm in summary["arms"].items():
                counts = arm["pixels"]
                self.assertEqual(set(counts), set(STAGES))
                self.assertEqual(arm["protected_sleeve_positive_px"], 0)
                self.assertEqual(counts["final"], int(np.count_nonzero(
                    debug["layers"][label + "_final"] >= 0.5)))
                self.assertIsNotNone(arm["target_cuff_xy"])


if __name__ == "__main__":
    unittest.main()
