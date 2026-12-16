"""T16-QA-2R.1 | Offline diagnostic for one visible sleeve in one render.

Run: python t16_sleeve_audit.py --self-test
From the renderer call audit_arm(...), then print(json.dumps(report)).
Input maps must already be registered on the same pixel grid. No camera I/O.
"""
from __future__ import annotations

import argparse
import json
import math
import unittest
from collections.abc import Mapping

import numpy as np


def _alpha(a, name, shape=None):
    a = np.asarray(a)
    if a.ndim != 2 or not a.size or (shape is not None and a.shape != shape):
        raise ValueError(f"{name}: expected same nonempty H x W canvas")
    if a.dtype.kind not in "bufi" or not np.isfinite(a).all() or a.min() < 0 or a.max() > 1:
        raise ValueError(f"{name}: supply finite alpha 0..1. For byte alpha use a.astype(float)/255.")
    return a


def _mask(a, name, shape):
    a = _alpha(a, name, shape)
    if not np.all((a == 0) | (a == 1)):
        raise ValueError(f"{name}: expected boolean or binary 0/1")
    return a.astype(bool, copy=False)


def _count(a):
    return int(np.count_nonzero(a))


def _xy(p):
    p = np.asarray(p, dtype=float)
    if p.shape != (2,) or not np.isfinite(p).all():
        raise ValueError("Expected finite (x, y) in the render canvas")
    return p


def direction(elbow, wrist, cuff):
    """For straight, visible forearms only. Cuff is the target mesh cuff centre."""
    a = _xy(wrist) - _xy(elbow)
    b = _xy(cuff) - _xy(elbow)
    la, lb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if min(la, lb) < 1.0:
        return {"status": "DEGENERATE_AXIS", "angle_deg": None}
    cosine = float(np.clip((a @ b) / (la * lb), -1., 1.))
    return {"status": "MEASURED", "angle_deg": round(math.degrees(math.acos(cosine)), 2),
            "cuff_behind_elbow": cosine < 0, "length_ratio": round(lb / la, 4),
            "wrist_to_cuff_px": round(float(np.linalg.norm(a - b)), 2)}


def triangle_check(src_xy, dst_xy, triangles, *, mirrored=False, eps=1e-6):
    """Compare source and destination winding. Coordinates use a common y direction."""
    src, dst = (np.asarray(a, dtype=float) for a in (src_xy, dst_xy))
    t = np.asarray(triangles)
    if (src.ndim != 2 or src.shape[1] != 2 or src.shape != dst.shape
            or not np.isfinite(src).all() or not np.isfinite(dst).all()
            or t.ndim != 2 or t.shape[1] != 3 or not t.size or t.dtype.kind not in "iu"
            or t.min() < 0 or t.max() >= len(src) or not np.isfinite(eps) or eps <= 0):
        raise ValueError("Bad triangle indices, pixel coordinates or eps")
    def area2(v):
        p, q, r = v[t].transpose(1, 0, 2)
        x, y = q - p, r - p
        return x[:, 0] * y[:, 1] - x[:, 1] * y[:, 0]
    a, b = area2(src), area2(dst)
    bad_src, bad_dst = np.abs(a) <= eps, np.abs(b) <= eps
    flipped = ((a < 0) != (b < 0)) != bool(mirrored)
    return {"triangles": len(t), "degenerate_source_ids": np.flatnonzero(bad_src).tolist(),
            "degenerate_target_ids": np.flatnonzero(bad_dst).tolist(),
            "unexpected_winding_ids": np.flatnonzero(flipped & ~bad_src & ~bad_dst).tolist()}


def audit_arm(*, frame_id, side, stages, expected_visible=None, guards=None,
              original=None, output=None, threshold=0.5):
    """stages: ordered dict of alpha snapshots IN EXECUTION ORDER for ONE arm.

    Last stage is named 'final' and represents the actual visible sleeve
    contribution after occlusion & layer ordering. Never pass total garment alpha.
    expected_visible: optional independent binary sleeve mask, visible pixels only.
    guards: optional dict of binary forbidden masks, e.g. hand, face_hair, hard.
    original/output: optional same-frame, same-colour-space uint8 HxWx3, before encoding.
    A loss is assigned to the start of the last uninterrupted absence ending in
    'final'. This is an observation interval, not a diagnosis of the underlying code.
    """
    if side not in ("left", "right"):
        raise ValueError("Use anatomical left or right, before any preview flip")
    if not isinstance(stages, Mapping) or len(stages) < 2 or list(stages)[-1] != "final":
        raise ValueError("Provide ordered, observed per-arm stages ending with 'final'")
    if not 0.0 < threshold <= 1.0:
        raise ValueError("threshold must be in (0,1]")
    shape = _alpha(stages["final"], "final").shape
    reference = None if expected_visible is None else _mask(expected_visible, "expected_visible", shape)
    n = None if reference is None else _count(reference)
    transitions = []
    previous = None
    missing_since = np.full(shape, -1, dtype=np.int32) if n else None
    for i, (name, alpha) in enumerate(stages.items()):
        if not isinstance(name, str) or not name:
            raise ValueError("Use nonempty string names for observed stages")
        a = _alpha(alpha, name, shape)
        present = a >= threshold
        row = {"stage": name, "active_px": _count(present), "alpha_sum": float(a.sum(dtype=float))}
        if previous is not None:
            row.update(lost_px=_count(previous & ~present), gained_px=_count(present & ~previous))
        if n:
            row["inside_expected_px"] = _count(reference & present)
            row["coverage"] = row["inside_expected_px"] / n
            # Reappearing pixels cannot remain attributed to an earlier loss.
            missing_since[present] = -1
            missing_since[reference & ~present & (missing_since < 0)] = i
        transitions.append(row)
        previous = present
    report = {"frame_id": str(frame_id), "side": side, "threshold": float(threshold),
              "stages": transitions, "expected_visible_px": n,
              "reference": "MISSING" if n is None else ("EMPTY" if not n else "SUPPLIED"),
              "coverage": None, "missing_px": None, "missing_since_stage_px": None,
              "outside_reference_px": None, "guards": None}
    if n:
        report.update(coverage=transitions[-1]["coverage"], missing_px=_count(reference & ~present),
                      outside_reference_px=_count(present & ~reference),
                      missing_since_stage_px={key: _count(missing_since == i)
                                              for i, key in enumerate(stages)})
    changed = None
    if original is not None or output is not None:
        x, y = np.asarray(original), np.asarray(output)
        if x.shape != shape + (3,) or x.shape != y.shape or x.dtype != np.uint8 or y.dtype != np.uint8:
            raise ValueError("Need matching uint8 original/output H x W x 3 before encoding")
        changed = np.any(x != y, axis=2)
    if guards:
        report["guards"] = {}
        for name, mask in guards.items():
            g = _mask(mask, name, shape)
            size = _count(g)
            report["guards"][name] = {
                "guard_px": size,
                "sleeve_alpha_positive_px": _count(g & (a > 0)) if size else None,
                "full_render_rgb_changed_px": _count(g & changed) if size and changed is not None else None,
                "conflict_with_reference_px": _count(g & reference) if size and n else None,
            }
    return report


class Checks(unittest.TestCase):
    def setUp(self):
        self.full = np.ones((2, 4), bool)
        self.blank = np.zeros_like(self.full)

    def run_case(self, stages=None, **kw):
        if stages is None:
            stages = {"raw": self.full, "final": self.blank}
        return audit_arm(frame_id=6, side="left", stages=stages, **kw)

    def test_missing_and_empty(self):
        self.assertIsNone(self.run_case()["coverage"])
        self.assertIsNone(self.run_case(expected_visible=self.blank)["coverage"])

    def test_disappearance(self):
        r = self.run_case(expected_visible=self.full)
        self.assertEqual(r["coverage"], 0)
        self.assertEqual(r["missing_since_stage_px"], {"raw": 0, "final": 8})

    def test_recovery_and_loss(self):
        a, b, c = self.full.copy(), self.full.copy(), self.full.copy()
        a.flat[:3] = False
        b.flat[[0, 3]] = False
        c.flat[[0, 1, 3]] = False
        r = self.run_case({"raw": a, "crop": b, "final": c}, expected_visible=self.full)
        self.assertEqual(r["missing_since_stage_px"], {"raw": 1, "crop": 1, "final": 1})
        self.assertEqual(r["coverage"], 5 / 8)

    def test_guard_residual(self):
        g = self.blank.copy()
        g[0, 1] = True
        x = np.zeros((2, 4, 3), dtype=np.uint8)
        y = x.copy()
        y[0, 1, 2] = 1
        r = self.run_case({"warp": self.full, "final": g * 0.01},
                          guards={"hand": g}, original=x, output=y)
        self.assertEqual(r["guards"]["hand"]["sleeve_alpha_positive_px"], 1)
        self.assertEqual(r["guards"]["hand"]["full_render_rgb_changed_px"], 1)

    def test_bad_alpha(self):
        for bad in [self.full * 255, self.full * np.nan, self.full.T]:
            with self.assertRaises(ValueError):
                self.run_case({"raw": bad, "final": self.blank})

    def test_direction(self):
        self.assertTrue(direction([0, 0], [0, 20], [0, -20])["cuff_behind_elbow"])
        self.assertEqual(direction([1, 0], [30, 0], [25, 0])["angle_deg"], 0)
        self.assertIsNone(direction([1, 0], [1, 0], [25, 0])["angle_deg"])

    def test_winding(self):
        s = [[0, 0], [1, 0], [0, 1]]
        t = [[0, 1, 2]]
        self.assertEqual(triangle_check(s, s[::-1], t)["unexpected_winding_ids"], [0])
        self.assertEqual(triangle_check(s, s[::-1], t, mirrored=True)["unexpected_winding_ids"], [])
        self.assertEqual(triangle_check(s, [[0, 0]] * 3, t)["degenerate_target_ids"], [0])

    def test_no_input_mutation(self):
        self.full.flags.writeable = False
        self.blank.flags.writeable = False
        json.dumps(self.run_case(expected_visible=self.full), allow_nan=False)

    def test_unknown_guards(self):
        self.assertIsNone(self.run_case()["guards"])
        self.assertIsNone(self.run_case(guards={"hand": self.blank})["guards"]["hand"]["sleeve_alpha_positive_px"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    if parser.parse_args().self_test:
        unittest.main(argv=["t16_sleeve_audit"], verbosity=2)
    else:
        parser.print_help()
