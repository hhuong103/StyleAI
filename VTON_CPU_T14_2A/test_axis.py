import os
import unittest
from unittest.mock import patch

import numpy as np
import articulated
import qa_coverage as qa
from web_server import RACK, rack_assets


def sequence(product, enabled, weak=False):
    motion = articulated.Motion()
    for fid in range(1,7):
        data = qa.fixture(90)
        data[1][:] = 1
        if fid in (2,3):
            data[1][16] = 0
        if weak and fid == 4:
            data[1][16] = .4
        trace = {}
        with patch.dict(os.environ,VTON_CONFIRMED_ARM=str(int(enabled))), patch.object(
            qa,"fixture",return_value=data
        ):
            qa.replay(articulated,90,product,40*fid,motion=motion,runtime_trace=trace)
        yield trace["geometry"]


if __name__ == "__main__":
    # Synthetic response fixture for the browser download test.
    import json
    garment = rack_assets(RACK/"black-biker.png",[np.empty((335,313,4))])
    print(json.dumps(dict(list(sequence(garment,True))[3],axisTest=True)))


class RecoveryTest(unittest.TestCase):
    def test_current_evidence(self):
        for name in ("black-biker","lilac-puffer"):
            product = rack_assets(RACK / (name+".png"), [np.empty((335,313,4))])
            old = list(sequence(product,False))
            new = list(sequence(product,True))
            self.assertIn("recovering_forearm",old[3]["right"]["flags"])
            self.assertEqual(new[3]["right"]["mode"],"long")
            self.assertEqual(new[3]["right"]["pixels"],new[4]["right"]["pixels"])
            self.assertEqual(list(sequence(product,True,True))[3]["right"]["mode"],"upper_only")
            for a,b in zip(old,new):
                self.assertEqual(a["left"],b["left"])
                self.assertEqual(b["protected_overlap"],0)

    def test_slices(self):
        from qa_2c_trace import decode
        product = rack_assets(RACK / "black-biker.png",[np.empty((335,313,4))])
        rows = list(sequence(product,True))
        self.assertEqual(rows[2]["right"]["axis"]["reason"],"weak")
        axis = rows[3]["right"]["axis"]
        self.assertAlmostEqual(axis["projection"],1)
        for cut in decode(axis,[[91,185],[16,185]])["slices"].values():
            self.assertIsNotNone(cut["warp"])
            self.assertLessEqual(cut["alpha"]["samples"],cut["warp"]["samples"])
        changed = decode({"slices":[[{"0":[-4,4,9,1],"5":[0,4,5,1],"8":None},0,0]]},
                         [[0,0],[30,0]],2,2)["slices"]["25"]
        self.assertEqual(changed["foreground"]["center"],4)
        self.assertIsNone(changed["alpha"])
