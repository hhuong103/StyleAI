"""Regression fixtures for the web renderer, without a camera or model downloads."""

import unittest

import cv2
import numpy as np
from articulated import Garment, Motion, dress


class FittingTests(unittest.TestCase):
    def setUp(self):
        self.pose = np.zeros((33, 2), np.float32)
        self.pose[11:17] = [
            (160, 40),
            (80, 40),
            (200, 100),
            (40, 100),
            (150, 115),
            (90, 115),
        ]
        self.pose[23:25] = [(150, 160), (90, 160)]
        self.vis = np.ones(33, np.float32)
        self.rgb = np.full((220, 240, 3), (20, 40, 210), np.uint8)
        self.conf = np.zeros((220, 240, 6), np.float32)
        self.conf[:, :, 4] = 1
        cloth = np.full((48, 48, 3), (210, 100, 30), np.uint8)
        self.garment = Garment(cloth, (cloth, cloth), 1)

    def render(self, width=80):
        result = dress(
            self.rgb,
            self.conf,
            self.pose,
            self.vis,
            np.zeros(33),
            self.garment,
            width,
            120,
        )
        self.assertIsNotNone(result)
        return result

    def test_bent_sleeves_cover_blue_through_elbow(self):
        mask = np.zeros(self.rgb.shape[:2], np.uint8)
        for s in (11, 12):
            cv2.polylines(
                mask, [self.pose[[s, s + 2, s + 4]].astype(np.int32)], False, 1, 14
            )
        self.assertTrue(np.all(self.render()[mask > 0, 2] < 50))

    def test_context_restores_only_supported_sleeve_fabric(self):
        context = self.conf.copy()
        self.conf[71:82, 50:65] = [1, 0, 0, 0, 0, 0]
        self.conf[75, 59] = [0, 0, 0, 1, 0, 0]
        baseline = self.render()
        output = dress(self.rgb, self.conf, self.pose, self.vis, np.zeros(33),
                       self.garment, 80, 120, sleeve_context=context)
        np.testing.assert_array_equal(baseline[76, 57], self.rgb[76, 57])
        self.assertLess(output[76, 57, 2], 50)
        np.testing.assert_array_equal(output[75, 59], self.rgb[75, 59])

    def test_preserve_hand_over_chest(self):
        self.conf[110:120, 145:155] = [0, 0, 1, 0, 0, 0]
        np.testing.assert_array_equal(self.render()[115, 150], self.rgb[115, 150])

    def test_current_palm_over_clothing(self):
        observed = self.pose.copy()
        observed[[15, 17, 19, 21]] = [[130, 110], [110, 90], [110, 128], [105, 112]]
        out = dress(
            self.rgb,
            self.conf,
            self.pose,
            self.vis,
            np.zeros(33),
            self.garment,
            80,
            120,
            measured_pose=observed,
        )
        np.testing.assert_array_equal(out[110, 115], self.rgb[110, 115])

    def test_detached_cloth_island(self):
        self.conf[130:160, 145:180] = [1, 0, 0, 0, 0, 0]
        self.conf[135:155, 150:170] = [0, 0, 0, 0, 1, 0]
        np.testing.assert_array_equal(self.render()[145, 160], self.rgb[145, 160])

    def test_turn_with_one_hidden_arm(self):
        self.pose[11:13] = [(124, 40), (116, 40)]
        self.vis[[12, 14, 16]] = 0
        self.assertLess(self.render(55)[90, 120, 2], 50)

    def test_hem_stops_at_contrasting_trousers(self):
        self.rgb[178:] = (80, 80, 80)
        result = self.render()
        self.assertLess(result[175, 120, 2], 50)
        np.testing.assert_array_equal(result[182, 120], self.rgb[182, 120])

    def test_matching_trousers_are_not_a_long_shirt(self):
        np.testing.assert_array_equal(self.render()[185, 120], self.rgb[185, 120])

    def test_prediction_is_not_a_measurement(self):
        motion = Motion()
        motion.update(self.pose, self.vis, self.rgb.shape[:2], 1, "a")
        weak = self.vis.copy()
        weak[15] = 0.30
        motion.update(self.pose, weak, self.rgb.shape[:2], 101, "a")
        self.assertEqual(motion.predicted, {15})
        fresh = self.pose.copy()
        fresh[15, 0] += 1
        pose = motion.update(fresh, self.vis, self.rgb.shape[:2], 201, "a")
        np.testing.assert_allclose(pose[15], fresh[15], atol=1e-4)
        self.assertFalse(motion.predicted)

    def test_tracking_lag_occlusion_and_session_reset(self):
        motion = Motion()

        def update(offset, t, session="a"):
            return motion.update(self.pose + offset, self.vis, (220, 240), t, session)

        update(0, 1)
        self.assertLess(update(1, 100)[11, 0], 161)
        np.testing.assert_allclose(update(20, 200), self.pose + 20, atol=0.001)
        self.vis[15] = 0
        self.pose[15] = 0
        np.testing.assert_allclose(update(30, 300)[15], [180, 145], atol=0.001)
        np.testing.assert_allclose(update(31, 400, "b"), self.pose + 31, atol=0.001)


if __name__ == "__main__":
    unittest.main()
