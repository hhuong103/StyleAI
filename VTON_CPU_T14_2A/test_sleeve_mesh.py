"""Deterministic pose fixtures and the actual catalog textures, no camera access."""

import unittest

import cv2
import numpy as np
from types import SimpleNamespace
from articulated import alternate_arms, DEBUG_MODES, Garment, debug_view, dress
from sleeve_mesh import REFERENCE, build_strips, check_strip
from web_server import RACK, rack_assets

# Anatomical right arm on image left. Reflect the landmarks, never the texture.
POSES = {
    "down": ((136, 228), (130, 302)),
    "diagonal": ((84, 113), (34, 58)),
    "horizontal": ((75, 170), (12, 170)),
    "bent": ((76, 215), (97, 144)),
    "hips": ((80, 219), (134, 274)),
    "up": ((140, 95), (140, 20)),
}


def scene(name, garment, width=100, depth=None):
    pose = np.zeros((33, 2), np.float32)
    pose[[12, 14, 16]] = [(140, 170), *POSES[name]]
    pose[[11, 13, 15]] = pose[[12, 14, 16]] * [-1, 1] + [380, 0]
    pose[[23, 24]] = [(216, 300), (164, 300)]
    rgb = np.full((360, 380, 3), (15, 30, 245), np.uint8)
    conf = np.zeros((*rgb.shape[:2], 6), np.float32)
    conf[:, :, 4] = 1
    conf[160:166, 130:135] = [0, 1, 0, 0, 0, 0]
    conf[165:169, 142:146] = [0, 0, 0, 1, 0, 0]
    if garment.short:
        for wrist in pose[15:17].astype(int):
            x, y = wrist
            conf[y - 3 : y + 4, x - 3 : x + 4] = [0, 0, 1, 0, 0, 0]
    if depth is None:
        depth = np.zeros(33)
    debug = {}
    out = dress(rgb, conf, pose, np.ones(33), depth, garment, width, 130, debug)
    return pose, rgb, out, debug


def marked(short=False):
    body = np.full((128, 128, 3), (60, 190, 50), np.uint8)
    body[:, 61:67] = 255
    right = np.full((96, 48, 3), (200, 30, 30), np.uint8)
    left = np.full_like(right, (30, 130, 150))
    right[:, :, 1] = np.linspace(10, 170, 48).astype(np.uint8)
    left[:, :, 0] = right[:, :, 1]
    return Garment(body, (right, left), 1, short)


class SleeveTests(unittest.TestCase):
    def test_mirror_fallback_is_anatomical_and_independent(self):
        pose = np.full((33,2), 150, np.float32)
        pose[[12,14,16]] = [(100,130),(90,150),(92,145)]
        pose[[11,13,15]] = [(200,130),(205,90),(210,50)]
        mirrored = [SimpleNamespace(x=0.5,y=0.5,visibility=0.0) for _ in pose]
        for i,(x,y) in zip((11,13,15), [(102,132),(90,100),(78,52)]):
            mirrored[i] = SimpleNamespace(x=1-x/320,y=y/240,visibility=0.9)
        arms = alternate_arms(pose, np.ones(33), [mirrored], (240,320), 100,130)
        self.assertEqual(set(arms), {12})
        np.testing.assert_allclose(arms[12][-1], [78,52], atol=0.001)
        mirrored[15].visibility = 0.1
        self.assertFalse(alternate_arms(pose, np.ones(33), [mirrored], (240,320), 100,130))

    def test_extended_cuff_across_horizontal(self):
        for side in (1, -1):
            for degrees in (-45, -5, 0, 5, 45):
                angle = np.deg2rad(degrees)
                axis = np.array([-side*np.cos(angle), -np.sin(angle)])
                joints = np.float32([np.array([190, 170]) + axis*n for n in (0, 65, 132)])
                strips = build_strips(joints, side, 100, 130, False, [], cuff_at_wrist=True)
                self.assertEqual(len(strips), 2)
                cuff = strips[-1][0][4]
                self.assertGreater((cuff - joints[1]) @ axis, 0)
                np.testing.assert_allclose(cuff, joints[2], atol=0.001)

    def test_pose_matrix(self):
        for short in (False, True):
            for name in POSES:
                with self.subTest(short=short, name=name):
                    pose, rgb, out, d = scene(name, marked(short))
                    self.assertIsNotNone(out)
                    self.assertFalse(d["arms"][175:260, 155:226].any())
                    self.assertTrue((out[180:260, 190] == 255).all())
                    for side, s in (("left", 11), ("right", 12)):
                        self.assertEqual(len(d["meshes"][side]), 1 if short else 2)
                        if not short:
                            a, b = d["meshes"][side]
                            if name == "bent":
                                # This fold exceeds 120 degrees. Both strips
                                # must contain the elbow instead of inverting.
                                elbow = tuple(map(float, pose[s + 2]))
                                for strip in (a, b):
                                    self.assertGreaterEqual(
                                        cv2.pointPolygonTest(
                                            strip[[0, 2, 5, 3]], elbow, False
                                        ),
                                        0,
                                    )
                            else:
                                np.testing.assert_allclose(a[3:], b[:3])
                        joints = pose[[s, s + 2, s + 4]]
                        mask = np.zeros(rgb.shape[:2], np.uint8)
                        if short:
                            joints[1] = joints[0] + 0.52 * (joints[1] - joints[0])
                            joints = joints[:2]
                            x, y = pose[s + 4].astype(int)
                            np.testing.assert_array_equal(out[y, x], rgb[y, x])
                        cv2.polylines(mask, [joints.astype(np.int32)], False, 1, 8)
                        sample = (mask > 0) & ~d["protection"]
                        # Only the one-pixel AA edge next to a protected region
                        # may be translucent. Interior samples must be opaque.
                        border = (
                            cv2.dilate(
                                d["protection"].astype(np.uint8),
                                np.ones((3, 3), np.uint8),
                            )
                            > 0
                        )
                        self.assertTrue((d["alpha"][sample & ~border] > 0.99).all())
                        self.assertTrue((d["alpha"][sample & border] > 0.8).all())
                        self.assertFalse((out[sample, 2] > 220).any())
                    self.assertTrue((d["alpha"][d["protection"]] == 0).all())
                    np.testing.assert_array_equal(
                        out[d["protection"]], rgb[d["protection"]]
                    )

    def test_blue_underlayer_across_full_elbow(self):
        for name in POSES:
            pose, rgb, _, d = scene(name, marked())
            mask = np.zeros(rgb.shape[:2], np.uint8)
            for s in (11, 12):
                joints = pose[[s, s + 2, s + 4]].astype(np.int32)
                cv2.polylines(mask, [joints], False, 1, 32)
                # The cuff is flat. Exclude the round end beyond the wrist.
                cv2.circle(mask, tuple(joints[-1]), 18, 0, -1)
            holes = (mask > 0) & ~d["protection"] & (d["alpha"] < 0.5)
            self.assertFalse(holes.any(), name)

    def test_horizontal_uv_orientation_and_mirror(self):
        _, _, out, d = scene("horizontal", marked())
        self.assertEqual(out[170, 80, 0], 200)
        self.assertEqual(out[170, 300, 2], 150)
        self.assertLess(out[160, 80, 1], out[180, 80, 1])
        self.assertLess(out[160, 300, 0], out[180, 300, 0])
        self.assertEqual(cv2.flip(out, 1)[170, 79, 2], 150)
        self.assertEqual(np.count_nonzero(d["arms"][:, 160:221]), 0)

    def test_guarded_strip_and_narrow_projection(self):
        r = []
        strips = build_strips(
            np.float32([(140, 170), (140, 85), (140, 8)]), 1, 46, 100, False, r
        )
        self.assertEqual(len(strips), 2)
        for points, reason in [
            (REFERENCE * [-1, 1], "flipped"),
            (REFERENCE * 0, "degenerate"),
            (REFERENCE * 5, "stretch"),
        ]:
            self.assertEqual(check_strip(points, 1, 1)[0], reason)
        self.assertFalse(build_strips(np.zeros((3, 2)), 1, 100, 130, False, []))

    def test_fold_sweep(self):
        for length in (10, 25, 50, 80):
            for angle in range(181):
                a = np.radians(angle)
                p = np.float32(
                    [[0, 0], [0, 75], [length * np.sin(a), 75 + length * np.cos(a)]]
                )
                checks = []
                self.assertEqual(
                    len(build_strips(p, 1, 100, 130, False, checks)),
                    2,
                    (angle, length, checks),
                )

    def test_debug_layers(self):
        _, rgb, _, d = scene("horizontal", marked())
        for mode in DEBUG_MODES:
            view = debug_view(rgb, d, mode)
            self.assertEqual(view.shape, rgb.shape)
            self.assertFalse(np.array_equal(rgb, view))
        self.assertTrue(
            (
                debug_view(rgb, d, "alpha")[:, :, 0]
                == (d["alpha"] * 255).astype(np.uint8)
            ).all()
        )

    def test_source_cutouts(self):
        paths = [*RACK.glob("*.png"), RACK.parent.parent / "ar-dataset/v1/tshirt.png"]
        self.assertGreaterEqual(len(paths), 13)
        for path in paths:
            with self.subTest(path=path.name):
                garment = rack_assets(path, [np.empty((335, 313, 4))])
                self.assertEqual(garment.short, path.stem == "tshirt")
                for i, anchors in enumerate(garment.anchors):
                    self.assertTrue((np.diff(anchors[:, 0, 1]) > 0).all())
                    self.assertTrue(
                        (np.diff(anchors[:, :, 0], axis=1) * (1 - 2 * i) > 0).all()
                    )
                    self.assertTrue(((anchors[:, :, 0] - 156) * (1 - 2 * i) < 0).all())
                    if path.stem == "camel-trench":
                        self.assertLess(anchors[-1, 0, 1] / 335, 0.69)
                _, _, out, d = scene("horizontal", garment)
                self.assertIsNotNone(out)
                self.assertEqual(len(d["meshes"]["left"]), 1 if garment.short else 2)


if __name__ == "__main__":
    unittest.main()
