"""Wrist boundary checks through the CPU compositor."""
import unittest
import numpy as np
import articulated
import qa_coverage as qa
from web_server import RACK, rack_assets


class WristTests(unittest.TestCase):
    garment = rack_assets(RACK/"teal-tweed-jacket.png",[np.empty((335,313,4))])

    def render(self, wrist, case):
        pose,vis,z,conf,rgb = qa.fixture(90)
        vis[:] = 1
        x,d = (16,-1) if wrist==16 else (416,1)
        tips = [wrist+2,wrist+4,wrist+6]
        pose[tips] = [(x+d*13,180),(x+d*13,190),(x,198)]
        raw = pose.copy()
        person = (conf[:,:,0]<.5).astype(np.float32)
        probe = (185,x-d*12)
        conf[probe] = [.60,0,0,0,.40,0]
        if case=="turn":
            raw[tips] = [(x-d*22,177),(x-d*22,193),(x-d*15,185)]
            conf[probe] = [0,0,0,0,1,0]
        if case=="fold":
            raw[tips[-1],0] -= d*6
        if case=="skin":
            conf[probe] = [.25,0,.35,0,.40,0]
        if case=="weak":
            vis[tips[0]] = .3
        debug = {"continuity":True}
        out = articulated.dress(rgb,conf,pose,vis,z,self.garment,100,130,debug,
            person_mask=person,fabric_guard=True,measured_pose=raw,
            uncertain_axes={wrist-4} if case=="uncertain" else set())
        mask = debug["protection"]
        np.testing.assert_array_equal(out[mask],rgb[mask])
        self.assertTrue(mask[185,x])
        return bool(debug["visible"][probe]),bool(mask[probe])

    def test_side_thumb(self):
        for wrist in (15,16):
            self.assertEqual(self.render(wrist,"side"),(True,False))

    def test_rotated_wrist_disc(self):
        shape = (121,121)
        rgb = np.zeros((*shape,3),np.uint8)
        person = np.ones(shape,np.float32)
        conf = np.zeros((*shape,6),np.float32)
        conf[:,:,4] = .8
        blocked = np.zeros(shape,bool)
        blocked[50:54] = True
        for wrist in (15,16):
            core = np.full(shape,2 if wrist==16 else -2,np.int8)
            for degrees in range(0,181,15):
                theta = np.deg2rad(degrees)
                u = np.array([np.sin(theta)*(1 if wrist==15 else -1),np.cos(theta)])
                v = np.array([-u[1],u[0]])
                pose = np.zeros((33,2))
                pose[wrist] = 60
                pose[wrist-2] = 60-55*u
                pose[wrist+2] = 60+14*u+4*v
                pose[wrist+4] = 60+14*u-4*v
                pose[wrist+6] = 60+14*v-u
                at = articulated.wrist_boundary(pose,pose.copy(),np.ones(33),wrist,
                    100,core,rgb,conf,person,blocked,allow_lateral=True)
                self.assertIsNotNone(at)
                y,x = at
                self.assertGreater(len(x),0)
                self.assertFalse(blocked[at].any())
                self.assertTrue(np.all((x-60)*u[0]+(y-60)*u[1] < -4))

    def test_turn_without_wrist_translation(self):
        for wrist in (15,16):
            self.assertEqual(self.render(wrist,"turn"),(False,True))

    def test_keep_guard(self):
        for wrist in (15,16):
            for case in ("fold","skin","weak","uncertain"):
                with self.subTest(wrist=wrist,case=case):
                    self.assertEqual(self.render(wrist,case),(False,True))
