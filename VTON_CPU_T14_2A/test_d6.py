import unittest
import numpy as np
from articulated import raised_strip
from continuity import chain


class RaisedStrip(unittest.TestCase):
    def setUp(self):
        self.rgb = np.full((120,120,3),180,np.uint8)
        self.rgb[:,52:69] = 80
        self.conf = np.zeros((120,120,6),np.float32)
        self.conf[:,:,0] = 1
        self.conf[20:45,52:69] = (0,0,0,0,1,0)
        self.person = np.zeros((120,120),np.float32)
        self.person[:,52:69] = .9
        self.arm = np.float32([[60,100],[60,60],[80,20]])

    def fit(self):
        return raised_strip(self.rgb,self.conf,self.person,self.arm,40)

    def test_both_directions(self):
        for x in (40,80):
            self.arm[2,0] = x
            points,mask = self.fit()
            self.assertTrue(52<=points[2,0]<=68)
            self.assertEqual(points[2,1],20)
            self.assertFalse(mask[self.person==0].any())

    def test_untracked(self):
        self.person.fill(0)
        self.assertIsNone(self.fit())

    def test_no_edge(self):
        self.rgb.fill(80)
        self.assertIsNone(self.fit())

    def test_no_fabric(self):
        self.conf[:,:,4] = 0
        self.assertIsNone(self.fit())

    def test_valid_segmentation_unchanged(self):
        self.conf[:,:,0] = 0
        self.assertIsNone(self.fit())

    def test_outside_or_lowered(self):
        for y in (-2,110,np.nan):
            self.arm[2,1] = y
            self.assertIsNone(self.fit())

    def test_identical_stages_reset_loss(self):
        full = np.ones((5,10),bool)
        cut = full.copy()
        cut[:,4:6] = False
        rows = chain(dict(warp=full,semantic=cut,alpha=cut.copy()),
                     np.indices(full.shape)[1],9,~full,~full)["stages"]
        self.assertEqual(rows["semantic"][-1],10)
        self.assertEqual(rows["alpha"],rows["semantic"][:-1]+[0])
