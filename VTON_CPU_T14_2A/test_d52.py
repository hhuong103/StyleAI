"""Same-frame forearm dropouts in the production compositor."""
import unittest
from unittest.mock import patch

import numpy as np
import articulated as engine
import qa_coverage as qa
from web_server import RACK, rack_assets


def render(name, side, elbow=False, support=.61, contrast=False, weak=False, suspect=False):
    garment = rack_assets(RACK/(name+".png"),[np.empty((335,313,4))])
    pose,vis,z,conf,rgb = qa.fixture(90)
    vis[:] = 1
    if weak:
        vis[side+4] = .42
    person = (conf[:,:,0] < .5).astype(np.float32)
    x = np.arange(432)
    if side == 11:
        x = 432-x
    gap = (x>=64)&(x<=103) if elbow else x<=69
    conf[166:205,gap] = [.76,0,0,0,.24,0]
    person[166:205,gap] = support
    if contrast:
        rgb[166:205,gap] = 220
    d = {"continuity":True}
    out = engine.dress(rgb,conf,pose,vis,z,garment,100,130,d,
                       person_mask=person,fabric_guard=True,uncertain_axes={side} if suspect else ())
    np.testing.assert_array_equal(out[d["protection"]],rgb[d["protection"]])
    return d, out


class ForearmCoverage(unittest.TestCase):
    def test_both_ends(self):
        for side in (11,12):
            for elbow in (False,True):
                for name in ("rose-boucle","cream-blazer","lilac-puffer","camel-trench"):
                    with self.subTest(side=side,elbow=elbow,name=name):
                        d,_ = render(name,side,elbow)
                        xs = np.arange(68,87) if elbow else np.arange(37,66)
                        if side==11:
                            xs = 432-xs
                        segment = d["visible"][185,xs]
                        self.assertTrue(segment.all(),np.flatnonzero(~segment))
                        with patch.object(engine,"recover_sections",return_value=0):
                            before,_ = render(name,side,elbow)
                        self.assertFalse(before["visible"][185,xs].any())
                        self.assertFalse((before["visible"] & ~d["visible"]).any())
                        np.testing.assert_array_equal(d["protection"],before["protection"])
                        other = np.s_[:,216:] if side==12 else np.s_[:,:216]
                        np.testing.assert_array_equal(d["visible"][other],before["visible"][other])

    def test_pose_sweep(self):
        for name in ("rose-boucle","cream-blazer","lilac-puffer","camel-trench","tshirt"):
            path = qa.GARMENTS[-1] if name=="tshirt" else RACK/(name+".png")
            garment = rack_assets(path,[np.empty((335,313,4))])
            improved = 0
            for case in qa.CASES:
                pose,vis,z,conf,rgb = qa.fixture(case)
                vis[:] = 1
                person = (conf[:,:,0]<.5).astype(np.float32)
                yy,xx = np.indices(person.shape)
                for s in (11,12):
                    a,b = pose[s+2],pose[s+4]
                    axis = b-a
                    distal = (xx-a[0])*axis[0]+(yy-a[1])*axis[1] > .29*(axis@axis)
                    gap = distal & (np.hypot(xx-b[0],yy-b[1])<55) & (conf[:,:,4]>.9)
                    conf[gap] = [.76,0,0,0,.24,0]
                    person[gap] = .61

                def run():
                    d = {"continuity":True}
                    out = engine.dress(rgb,conf,pose,vis,z,garment,100,130,d,
                                       person_mask=person,fabric_guard=True)
                    return d,out

                with patch.object(engine,"recover_sections",return_value=0):
                    before,old = run()
                after,new = run()
                gain = after["visible"] & ~before["visible"]
                self.assertFalse((gain & (person==0)).any())
                self.assertFalse((before["visible"] & ~after["visible"]).any())
                self.assertFalse(after["alpha"][after["protection"]].any())
                self.assertEqual(old is None,new is None)
                if garment.short:
                    np.testing.assert_array_equal(old,new)
                improved += int(gain.any())
            if not garment.short:
                self.assertGreaterEqual(improved,10)

    def test_reject_uncertain_regions(self):
        for options in [dict(weak=True),dict(support=.1),dict(contrast=True),dict(suspect=True)]:
            with patch.object(engine,"recover_sections",return_value=0):
                _,old = render("rose-boucle",12,**options)
            _,new = render("rose-boucle",12,**options)
            np.testing.assert_array_equal(old,new)

    def test_barriers_and_extent(self):
        shape = (15,100)
        rgb = np.full((*shape,3),100,np.uint8)
        conf = np.zeros((*shape,6),np.float32)
        conf[:,:,4] = .24
        conf[:,15:36,4] = .9
        person = np.full(shape,.61,np.float32)
        person[:,15:36] = 1
        for gap in ("blocked","narrow","clear"):
            fg = conf[:,:,4] > .7
            blocked = np.zeros(shape,bool)
            core = np.ones(shape,bool)
            if gap=="blocked":
                blocked[:,45] = True
            if gap=="narrow":
                core[1:,45] = False
            added = engine.recover_sections(rgb,conf,person,core,fg,blocked,
                                             np.array([[10,7],[70,7]]),80)
            self.assertGreater(added,0)
            self.assertFalse(fg[:,:10].any())
            self.assertTrue(fg[:,44].all())
            self.assertFalse(fg[:,66 if gap=="clear" else 45:].any())
            self.assertFalse(fg[blocked].any())
