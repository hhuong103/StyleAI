"""Direction history and re-verification in the live renderer."""
import unittest
from unittest.mock import patch
import numpy as np
from test_d4 import engine, qa, sample, ROSE


def sequence(times, case="weak", flip=False):
    motion = engine.Motion()
    s = 11 if flip else 12
    rows = []
    for fid, stamp in enumerate(times, 1):
        data, check = sample(fid > 1, case == "real", flip, case == "weak" and fid == 2)
        pose, _, _, mask, _ = data
        if case == "flow_retry":
            # Positions from 7229/7230. The second detector sees an arm
            # displaced off the synthetic strip. Only LK follows the texture.
            up = [(129.29,145.35),(100.04,94.91),(76.52,31.99)]
            pose[[12,14,16]] = up if fid == 1 else [(129.05,144.91),(106.68,185.39),(116.44,211.85)]
            mask[:,:155] = [1,0,0,0,0,0]
            mask[145:,114:155] = [0,0,0,0,1,0]
            for y in range(24,146):
                x = round(np.interp(y,[32,95,145],[77,100,129]))
                mask[y,x-9:x+10] = [0,0,0,0,1,0]
            for k,(x,y) in zip((12,14,16),up):
                check[0][k].x,check[0][k].y = (x+(16 if k!=12 else 0))/384,y/288
            gray = np.random.default_rng(42).integers(0,255,(288,384),dtype=np.uint8)
            data[-1][:] = gray[:,:,None]
        if case == "horizontal":
            if fid == 1:
                pose[[14,16]] = [(65,150),(10,150)]
            for k,x in ((14,65),(16,10)):
                check[0][k].x,check[0][k].y = x/384,150/288
            mask[139:162,8:114] = [0,0,0,0,1,0]
        if case == "unsupported" and fid == 2:
            mask[:140,:,:] = [1,0,0,0,0,0]
        trace = {"continuity":True}
        options = dict(capture_ms=stamp,torso_guard=True,elbow_retry=True,
                       verify_pose=lambda image: check)
        with patch.object(qa,"fixture",return_value=data):
            qa.replay(engine,0,ROSE,fid,motion=motion,runtime_trace=trace,options=options)
        rows.append((trace["geometry"],motion.direction.get(s),motion.direction.get(23-s)))
    return rows


class DirectionHistory(unittest.TestCase):
    def test_current_flow_when_secondary_misses_strip(self):
        frame,ref,_ = sequence([100,318],"flow_retry")[1]
        self.assertEqual(frame["direction_check"]["right"],"verified_flow")
        self.assertAlmostEqual(frame["right"]["cuff"][1],31.99,delta=1)
        self.assertIsNone(ref)
        self.assertEqual(frame["protected_overlap"],0)

    def test_unconfirmed_then_recheck(self):
        for case in ("weak","unsupported"):
            for flip in (False,True):
                side = "left" if flip else "right"
                rows = sequence([100,266,433],case,flip)
                self.assertEqual(rows[1][0]["direction_check"][side],
                                 "weak_check" if case=="weak" else "candidate_unsupported")
                np.testing.assert_equal(rows[1][1],rows[0][1])
                self.assertIsNotNone(rows[1][2])
                self.assertEqual(rows[1][0]["direction_reference_age_ms"][side],166)
                self.assertEqual(rows[2][0]["direction_check"][side],"verified_current_frame")
                self.assertLess(rows[2][0][side]["cuff"][1],100)
                self.assertEqual(rows[2][0]["protected_overlap"],0)

    def test_expiry_uses_last_trusted_time(self):
        rows = sequence([100,266,450])
        self.assertNotIn("direction_check",rows[2][0])

    def test_horizontal_drop_rechecked(self):
        rows = sequence([100,266],"horizontal")
        self.assertEqual(rows[1][0]["direction_check"]["right"],"verified_current_frame")

    def test_real_lowering_accepted(self):
        rows = sequence([100,266],"real")
        self.assertEqual(rows[1][0]["direction_check"]["right"],"primary_supported")
        self.assertGreater(rows[1][1][2,1],200)
