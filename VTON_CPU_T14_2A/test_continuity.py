"""Synthetic masks, live renderer fixtures and local browser payload."""
import json
import unittest
from unittest.mock import patch

import numpy as np
import articulated
import qa_coverage as qa
from continuity import chain, pocket_counts
from qa_2c_trace import records
from web_server import RACK, rack_assets


def fixture(weak=False, debug=True, gap=False, pocket=False):
    garment = rack_assets(RACK/"rose-boucle.png",[np.empty((335,313,4))])
    data = qa.fixture(90)
    data[1][:] = 1
    data[3][260:310,150:190] = [0,0,0,0,1,0]
    if weak:
        data[1][16] = 0
    if gap:
        data[3][:,375:386] = [1,0,0,0,0,0]
    if pocket:
        data[3][266:300,168:182] = [1,0,0,0,0,0]
    trace = {"continuity":True} if debug else None
    with patch.object(qa,"fixture",return_value=data):
        out,_ = qa.replay(articulated,90,garment,1,session=("rose-boucle","fixture"),
                          runtime_trace=trace)
    return out,trace["geometry"] if trace else None


class TestContinuity(unittest.TestCase):
    def test_band(self):
        sleeve = np.ones((13,61),bool)
        distance = np.indices(sleeve.shape)[1]
        empty = np.zeros_like(sleeve)
        torso = np.ones_like(sleeve)
        cut = sleeve.copy()
        cut[:,25:35] = False
        self.assertTrue((cut | torso).all())
        def measure(layer,guard=empty):
            return chain(dict(warp=sleeve,foreground=layer,alpha=layer),
                         distance,60,guard,empty)
        self.assertIsNone(measure(sleeve)["first"])
        result = measure(cut)
        self.assertTrue(result["broken"])
        self.assertEqual(result["first"],"foreground")
        self.assertEqual(result["stages"]["alpha"][1:5],[1,1,0,10])
        self.assertEqual(measure(cut,~cut)["excluded"],"protected")
        no_end = cut.copy()
        no_end[:,48:] = False
        missing = chain(dict(warp=sleeve,foreground=cut,alpha=no_end),
                        distance,60,empty,empty)
        self.assertEqual(missing["excluded"],"endpoint_missing")
        self.assertFalse(missing["broken"])
        cut[6,:] = True
        self.assertEqual(measure(cut)["stages"]["alpha"][5],1)

    def test_pocket_hand(self):
        full = np.ones(12,bool)
        hand = np.arange(12)<3
        stages = dict(frame=full,roi=full,body=full,protection=~hand,alpha=~hand)
        result = pocket_counts(stages,hand,hand,~full)
        self.assertEqual(result["first"],"protection")
        self.assertEqual(result["hands"],3)
        self.assertEqual(result["stages"]["alpha"],[9,0])

    def test_renderer(self):
        out,g = fixture()
        np.testing.assert_array_equal(out,fixture(debug=False)[0])
        self.assertIsNone(fixture(debug=False)[1])
        self.assertIsNone(g["continuity"]["pocket"]["first"])
        self.assertEqual(fixture(pocket=True)[1]["continuity"]["pocket"]["first"],"semantic")
        damaged = fixture(gap=True)[1]
        self.assertTrue(damaged["left"]["bridge"]["broken"])
        self.assertEqual(damaged["left"]["bridge"]["first"],"semantic")
        weak = fixture(weak=True)[1]
        self.assertEqual(weak["left"]["bridge"],g["left"]["bridge"])
        self.assertIsNone(weak["right"]["bridge"])
        self.assertEqual(weak["right"]["axis"]["reason"],"weak")

    def test_held(self):
        g = json.loads(json.dumps(fixture()[1]))
        report = dict(run_id="test",geometry=[dict(id=1,camera=[432,388],metrics=g)],
                      events=[dict(step="capture",id=1,t=4),
                              dict(step="receive",request_id=1,result_frame_id=1,
                                   pose_frame_id=1,mask_frame_id=1),
                              dict(step="display",status="held",id=2,source_id=1,t=20),
                              dict(step="drop",id=3,t=22)])
        held,drop = records(report)
        self.assertTrue(held["matched"])
        self.assertEqual(held["age_ms"],16)
        self.assertEqual(held["left"]["bridge"],g["left"]["bridge"])
        self.assertNotIn("left",drop)


if __name__ == "__main__":
    print(json.dumps([dict(fixture(gap=loss,pocket=loss)[1],axisTest=True)
                      for loss in (False,True,False)]))
