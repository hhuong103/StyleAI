"""D5.4 local forearm depth in the website compositor."""
import unittest
import numpy as np
import articulated
import qa_coverage as qa
from web_server import RACK, rack_assets


class Occlusion(unittest.TestCase):
    garment = rack_assets(RACK/"rose-boucle.png",[np.empty((335,313,4))])

    def render(self, crossed=False, weak=False, enabled=True):
        pose,vis,z,conf,rgb = qa.fixture("front")
        z[[14,16]] = [-.16,.32]
        if crossed:
            pose[[14,16,13,15]] = [(140,245),(260,215),(292,245),(172,215)]
            z[[14,16,13,15]] = [-.06,-.42,-.30,-.28]
            conf[195:265,125:310] = [0,0,0,0,1,0]
        if weak:
            vis[16] = .5
        d = {}
        out = articulated.dress(rgb,conf,pose,vis,z,self.garment,100,130,d,
                                fabric_guard=enabled)
        np.testing.assert_array_equal(out[d["protection"]],rgb[d["protection"]])
        return d["traces"]["right"]

    def test_wrist_behind_torso(self):
        self.assertTrue(self.render(enabled=False)["lower_paint"][230,190])
        self.assertFalse(self.render()["lower_paint"][230,190])

    def test_forearms_cross(self):
        trace = self.render(crossed=True)
        self.assertEqual(trace["owner"][225,230],1)
        self.assertEqual(trace["owner"][225,202],-1)

    def test_weak_depth_preserves_order(self):
        self.assertTrue(self.render(weak=True)["lower_paint"][230,190])
