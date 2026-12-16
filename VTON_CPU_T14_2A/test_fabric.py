"""Same-frame cloth evidence through the CPU compositor."""
import unittest

import numpy as np

import articulated
import qa_coverage as qa
from web_server import RACK, rack_assets


class FabricTests(unittest.TestCase):
    garment = rack_assets(RACK/"rose-boucle.png",[np.empty((335,313,4))])

    def render(self, enabled, support=.75, contrast=False, weak=False, side=1):
        pose,vis,z,conf,rgb = qa.fixture(90)
        vis[:] = 1
        if weak:
            vis[15 if side==1 else 16] = .42
        person = (conf[:,:,0] < .5).astype(np.float32)
        x = 380 if side==1 else 52
        gap = np.s_[167:204,x-5:x+6]
        conf[gap] = [.76,0,0,0,.24,0]
        person[gap] = support
        if contrast:
            rgb[gap] = [245,230,225]
        out = articulated.dress(rgb,conf,pose,vis,z,self.garment,100,130,
                                person_mask=person, fabric_guard=enabled)
        return out,rgb,x

    def test_both_sides(self):
        for side in (1,-1):
            before,rgb,x = self.render(False,side=side)
            after,_,_ = self.render(True,side=side)
            np.testing.assert_array_equal(before[185,x],rgb[185,x])
            self.assertFalse(np.array_equal(after[185,x],rgb[185,x]))
            np.testing.assert_array_equal(before[:,432-x],after[:,432-x])

    def test_negative_controls(self):
        for options in (dict(support=.1),dict(contrast=True),dict(weak=True)):
            a,_,_ = self.render(False,**options)
            b,_,_ = self.render(True,**options)
            np.testing.assert_array_equal(a,b)

    def test_segmenter_dip_both_arms(self):
        for side in (1,-1):
            before,rgb,x = self.render(False,support=.46,side=side)
            after,_,_ = self.render(True,support=.46,side=side)
            np.testing.assert_array_equal(before[185,x],rgb[185,x])
            self.assertFalse(np.array_equal(after[185,x],rgb[185,x]))
            np.testing.assert_array_equal(before[:,432-x],after[:,432-x])

    def test_camel_one_ended_cuff(self):
        garment = rack_assets(RACK/"camel-trench.png",[np.empty((335,313,4))])
        for side in (1,-1):
            pose,vis,z,conf,rgb = qa.fixture(90)
            vis[:] = 1
            person = (conf[:,:,0] < .5).astype(np.float32)
            gap = np.s_[166:205, :52] if side==-1 else np.s_[166:205,381:]
            conf[gap] = [.76,0,0,0,.24,0]
            person[gap] = .48
            d = {"continuity":True}
            out = articulated.dress(rgb,conf,pose,vis,z,garment,100,130,d,
                                    person_mask=person,fabric_guard=True)
            x = 42 if side==-1 else 390
            self.assertTrue(d["visible"][185,x])
            np.testing.assert_array_equal(out[d["protection"]],rgb[d["protection"]])

    def test_cuff_stops_at_barriers_and_product_end(self):
        size = (12,60)
        rgb = np.full((*size,3),100,np.uint8)
        person = np.full(size,.48,np.float32)
        conf = np.zeros((*size,6),np.float32)
        conf[:,:,4] = .24
        conf[:,:36,4] = .70
        blocked = np.zeros(size,bool)
        core = np.ones(size,bool)
        def run(end=44):
            fg = conf[:,:,4] > .43
            original = fg.copy()
            n = articulated.extend_cuff(rgb,conf,person,core,fg,blocked,
                                         np.array([[0,6],[end,6]]),65)
            self.assertEqual(n,int((fg & ~original).sum()))
            return fg
        self.assertTrue(run()[:,44].all())
        self.assertFalse(run()[:,45:].any())
        # A longer edge must not suppress recovery in the middle lane.
        conf[:4,36:45,4] = .7
        self.assertTrue(run()[6,44])
        conf[:4,36:45,4] = .24
        blocked[:,38] = True
        self.assertFalse(run()[:,38:].any())
        blocked[:] = False
        rgb[:,37] = 210
        self.assertFalse(run()[:,37:].any())
        rgb[:] = 100
        person[:,36:] = .05
        self.assertFalse(run()[:,36:].any())
        person[:] = .48
        conf[:,:36,4] = .24
        self.assertFalse(run().any())

    def test_wrist_disc_boundary(self):
        product = rack_assets(RACK/"teal-tweed-jacket.png",[np.empty((335,313,4))])
        for wrist,x,direction in ((16,16,-1),(15,416,1)):
            pose,vis,z,conf,rgb = qa.fixture(90)
            vis[:] = 1
            tips = [wrist+2,wrist+4,wrist+6]
            pose[tips] = [[x+direction*13,y] for y in (180,185,190)]
            person = (conf[:,:,0] < .5).astype(np.float32)
            probe = (185,x-direction*12)
            conf[probe] = [.60,0,0,0,.40,0]
            def render(measured=None):
                d = {"continuity": True}
                out = articulated.dress(rgb,conf,pose,vis,z,product,100,130,d,
                                         person_mask=person,fabric_guard=True,measured_pose=measured)
                np.testing.assert_array_equal(out[d["protection"]],rgb[d["protection"]])
                self.assertTrue(d["protection"][185,x])
                self.assertTrue(d["protection"][185,x+direction*9])
                return d["visible"][probe]
            self.assertTrue(render())
            measured = pose.copy()
            measured[[wrist,*tips],0] -= direction*12
            self.assertFalse(render(measured))
            measured = pose.copy()
            measured[31-wrist] = pose[wrist]
            self.assertFalse(render(measured))
            person[probe] = .01
            self.assertFalse(render())
            person[probe] = 1
            vis[tips] = .3
            self.assertFalse(render())
            vis[tips] = 1
            pose[tips,0] = x-direction*13
            self.assertFalse(render())
            pose[tips,0] = x+direction*13
            for k in (1,2,3,5):
                conf[probe] = np.eye(6)[k]
                self.assertFalse(render())

    def test_bounded_gap(self):
        # Cloth continuity across a classifier dip as in replay frame 62.
        for side in (1,-1):
            core = np.full((12,60),side*2,np.int8)
            conf = np.zeros((12,60,6),np.float32)
            conf[:,:,4] = .8
            person = np.ones(core.shape,np.float32)
            rgb = np.full((*core.shape,3),110,np.uint8)
            blocked = np.zeros_like(person,bool)
            gap = np.s_[:,18:31]
            conf[gap+(4,)] = .16
            person[gap] = .46
            def run():
                fg = conf[:,:,4] > .5
                return articulated.bridge_forearm(rgb,conf,person,core==side*2,
                    fg,blocked,np.array([[0,6],[59,6]]),70)
            self.assertEqual(run(),156)
            blocked[:,24] = True
            self.assertEqual(run(),0)
            blocked[:] = False
            rgb[gap] = 220
            self.assertEqual(run(),0)
            rgb[gap] = 110
            person[gap] = .05
            self.assertEqual(run(),0)
            person[gap] = .46
            conf[:,:18,4] = 0
            self.assertEqual(run(),0)

    def test_crossing_depth(self):
        pose,vis,z,conf,rgb = qa.fixture("front")
        # Shoulder is closer than elbow, but torso recedes toward the waist.
        z[[11,12]] = -.40
        z[[14,16]] = -.38
        def visible(enabled):
            d = {}
            out = articulated.dress(rgb,conf,pose,vis,z,self.garment,100,130,d,
                                     fabric_guard=enabled)
            np.testing.assert_array_equal(out[d["protection"]],rgb[d["protection"]])
            return d["traces"]["right"]["lower_paint"][230,190]
        self.assertFalse(visible(False))
        self.assertTrue(visible(True))
        z[[14,16]] = .2
        self.assertFalse(visible(True))

    def test_lost_forearm_core(self):
        for name in ("rose-boucle","cream-blazer","lilac-puffer","black-biker"):
            product = rack_assets(RACK/(name+".png"),[np.empty((335,313,4))])
            pose,vis,z,conf,rgb = qa.fixture(90)
            vis[:] = 1
            # The generic fixture adds a 2x2 ambiguous patch inside the torso.
            conf[287:289,180:182] = [0,0,0,0,1,0]
            person = (conf[:,:,0] < .5).astype(np.float32)
            gap = np.s_[169:202,18:92]
            conf[gap] = [.76,0,0,0,.24,0]
            person[gap] = .76
            for enabled in (False,True):
                d = {}
                out = articulated.dress(rgb,conf,pose,vis,z,product,100,130,d,
                                         person_mask=person,fabric_guard=enabled)
                mask = d["visible"][185,36:91]
                self.assertEqual(int(mask.sum()),55 if enabled else 0)
                np.testing.assert_array_equal(out[d["protection"]],rgb[d["protection"]])
                self.assertFalse(d["visible"][person==0].any())
