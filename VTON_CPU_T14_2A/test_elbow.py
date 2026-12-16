"""Measured right elbow from raw-webcam frame 117."""
import unittest
import numpy as np
from sleeve_mesh import build_strips, check_strip


class ElbowTest(unittest.TestCase):
    def test_short_projection(self):
        for side in (1, -1):
            joints = np.float32([[188.45,145.59],[154.84,150.56],[156.18,131.34]])
            joints[:,0] *= side
            report = []
            strips = build_strips(joints, side, 72.34, 108, False, report,
                                  cuff_at_wrist=True, retry_joint=True)
            self.assertEqual(len(strips), 2, report)
            np.testing.assert_allclose(strips[-1][0][4], joints[2])
            for points, _ in strips:
                self.assertEqual(check_strip(points, side, 73.44)[0], "ok")

    def test_stationary_sequence(self):
        import os
        from unittest.mock import patch
        import articulated
        import qa_coverage as qa
        from web_server import RACK, rack_assets

        for name in ("lilac-puffer","teal-tweed-jacket"):
            product = rack_assets(RACK / (name+".png"), [np.empty((335,313,4))])
            motion = articulated.Motion()
            for fid in range(1, 21):
                pose, vis, depth, conf, rgb = qa.fixture(90)
                vis[:] = 1
                if fid <= 10:
                    pose[[13,14,15,16],1] += 12
                    pose[[15,16],1] += fid % 2
                    # Only change finger direction during frames 6-10.
                    for wrist in (15,16):
                        direction = 1 if fid <= 5 else -1
                        pose[wrist+2:wrist+7:2] = pose[wrist]+np.array(
                            [[-6,12],[0,15],[6,12]])*[1,direction]
                if fid in (14,15):
                    vis[16] = 0
                trace = {}
                with patch.dict(os.environ,VTON_ELBOW_RETRY="1"), patch.object(
                    qa, "fixture", return_value=(pose,vis,depth,conf,rgb)
                ):
                    _, d = qa.replay(articulated,90,product,40*fid,motion=motion,runtime_trace=trace)
                g = trace["geometry"]
                self.assertEqual(g["protected_overlap"],0)
                for side in ("left","right"):
                    arm = g[side]
                    if side=="right" and fid in (14,15,16):
                        continue
                    self.assertEqual(arm["mode"],"long")
                    self.assertLess(arm["angle_error"],.1)
                    self.assertAlmostEqual(arm["ratio"],1,places=2)
                    self.assertEqual(len(arm["cuts"]),5)
                    self.assertGreater(sum(row[8] for row in arm["cuts"]),0)

    def test_debug_mosaic_and_camera_coordinates(self):
        import json
        import os
        from unittest.mock import patch
        import articulated
        import qa_coverage as qa
        from qa_2c_trace import records
        from web_server import RACK, rack_assets

        garment = rack_assets(RACK / "lilac-puffer.png", [np.empty((335,313,4))])
        trace = {}
        with patch.dict(os.environ, VTON_LAYER_VIEW="1"):
            out, _ = qa.replay(articulated,90,garment,1,runtime_trace=trace)
        self.assertEqual(out.shape[:2],(776,864))
        report = dict(run_id="test",geometry=[dict(id=1,camera=[864,776],metrics=trace["geometry"])],
                      events=[dict(step="capture",id=1,t=1),
                              dict(step="receive",request_id=1,result_frame_id=1,**trace),
                              dict(step="display",id=1,source_id=1,t=9)])
        row = next(records(json.loads(json.dumps(report))))
        self.assertTrue(row["matched"])
        self.assertEqual(row["age_ms"],8)
        self.assertEqual(row["left"]["cuff"],[832.5,370.5,30.5])
