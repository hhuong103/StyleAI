import unittest
from unittest.mock import patch

import articulated
import numpy as np
import qa_coverage as qa
from web_server import rack_assets

fixture = qa.fixture


def sample(case):
    pose, vis, depth, conf, rgb = fixture(
        case if isinstance(case, int) or case in ("bent", "hips") else 0
    )
    if case == "weak":
        vis[16] = 0
    if case == "lost":
        vis[23:25] = 0
    return pose, vis, depth, conf, rgb


class TemporalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.products = [
            rack_assets(p, [np.empty((335, 313, 4))]) for p in qa.GARMENTS[-2:]
        ]

    def setUp(self):
        self.motion = articulated.Motion()

    def frame(self, case, t, product=0, session="cam"):
        with patch.object(qa, "fixture", sample):
            _, d = qa.replay(
                articulated,
                case,
                self.products[product],
                t,
                motion=self.motion,
                session=(product, session),
                allow_reject=True,
            )
        if d["reason"] == "RENDERED":
            self.assertFalse(d["alpha"][d["protection"]].any())
            for arm in d["summary"]["arms"].values():
                self.assertEqual(arm["state"]["mode"], arm["mode"])
                for check in arm["triangle_checks"]:
                    self.assertEqual(check["flipped"] + check["degenerate"], 0)
        return d

    def test_weak_raised_wrist_uses_current_limb(self):
        for i, angle in enumerate((90, 120, 150, 180)):
            d = self.frame(angle, 167 * (i + 1))
        self.assertEqual(d["states"]["left"]["mode"], "long")
        self.assertIn("wrist_supported", d["summary"]["arms"]["left"]["reasons"])
        self.assertGreater(d["layers"]["left_final"][65, 266], 0.99)

    @patch.dict("os.environ", VTON_CONFIRMED_ARM="0")
    def test_independent_recovery(self):
        self.check_recovery(["long"] + ["upper_only"] * 5 + ["long"])

    @patch.dict("os.environ", VTON_CONFIRMED_ARM="1")
    def test_confirmed_recovery(self):
        self.check_recovery(["long","upper_only","upper_only","long","upper_only","long","long"])

    def check_recovery(self, expected):
        modes = []
        for i, case in enumerate([0, "weak", "weak", 0, "weak", 0, 0]):
            d = self.frame(case, 100 + i * 167)
            self.assertEqual(d["states"]["left"]["mode"], "long")
            modes.append(tuple(d["states"]["right"].values()))
        self.assertEqual(
            [s for s, m in modes],
            ["VALID", "UNCERTAIN", "LOST", "RECOVERING", "LOST", "RECOVERING", "VALID"],
        )
        self.assertEqual(
            [m for s, m in modes], expected
        )

    def test_session_resolution_and_loss(self):
        self.frame("weak", 100)
        self.frame("weak", 267)
        self.assertEqual(self.frame(0, 434, 1)["states"]["right"]["mode"], "short")
        self.frame("weak", 601)
        self.frame("weak", 768)
        self.assertEqual(
            self.frame(0, 935, session="other")["states"]["right"]["mode"], "long"
        )
        self.assertEqual(self.frame("lost", 1102)["reason"], "low_landmark_visibility")
        self.assertIsNone(self.motion.previous)
        self.assertEqual(self.frame(0, 1269)["reason"], "RENDERED")
        self.assertEqual(self.frame(0, 1269)["reason"], "stale_frame")
        self.assertEqual(self.frame(0, 1200)["reason"], "stale_frame")
        self.assertEqual(self.motion.frame_id, 1269)
        p, v, *_ = fixture(0)
        for t, shape in [(1400, (480, 640)), (2000, (480, 640))]:
            p += 1
            np.testing.assert_allclose(
                self.motion.update(p, v, shape, t, (0, "cam")), p, atol=0.0001
            )

    def test_moving_both_lengths(self):
        for product in range(2):
            for i, angle in enumerate(
                [*range(0, 91, 5), 135, 180, 90, 0, "bent", "hips"]
            ):
                d = self.frame(angle, 100 + i * 167, product)
                self.assertEqual(d["reason"], "RENDERED")
                for arm in d["summary"]["arms"].values():
                    self.assertTrue(arm["mesh_valid"])
                    self.assertGreater(arm["pixels"]["final"], 0)
