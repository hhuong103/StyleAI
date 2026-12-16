"""Synthetic action sequences and summaries for the two CPU arms."""
from itertools import groupby
from statistics import median
from unittest.mock import patch
import json
import os

import cv2
import numpy as np
import articulated
import qa_coverage as qa
from qa_2c_trace import decode
from web_server import RACK, rack_assets


def sample(left, right):
    data = qa.fixture(90)
    pose, vis, _, conf, _ = data
    vis[:] = 1
    mask = np.zeros(conf.shape[:2],np.uint8)
    cv2.rectangle(mask,(158,171),(274,340),4,-1)
    for i,angle,sign in ((11,left,1),(12,right,-1)):
        if angle == "chest":
            pose[[i+2,i+4]] = [[145,240],[215,215]]
        else:
            a = np.radians(angle)
            if angle < 0:
                delta = np.array([sign*np.cos(a),-np.sin(a)])*75
                pose[i+2] = pose[i]+delta
                pose[i+4] = pose[i+2]+delta
            else:
                pose[i+4] = pose[i+2]+np.array([sign*np.cos(a),-np.sin(a)])*75
        cv2.polylines(mask,[pose[[i,i+2,i+4]].astype(np.int32)],False,4,34)
        cv2.circle(mask,tuple(pose[i+4].astype(int)),10,2,-1)
    conf[:] = np.eye(6)[mask]
    return data


def summarize(rows,side):
    missing = []
    centers,widths = [],[]
    valid = 0
    for g in rows:
        a = g.get(side,{}).get("axis",{})
        # Report incomplete meshes separately from occluded samples.
        if a.get("reason") == "no_lower_mesh":
            valid += 1
            missing.append(True)
            continue
        if not a.get("slices"):
            missing.append(False)
            continue
        valid += 1
        cut = decode(a,[[0,0],[1,0]])["slices"]["75"]
        m = cut["alpha"]
        missing.append(m is None and not cut["protected"])
        if m and m["runs"]==1:
            centers.append(m["center"])
            widths.append(m["width"])
    longest = max((len(list(v)) for k,v in groupby(missing) if k),default=0)
    return [valid,sum(missing),longest,*[median(v) if v else None for v in (centers,widths)]]


def actions(name,enabled):
    product = rack_assets(RACK/(name+".png"),[np.empty((335,313,4))])
    motion = articulated.Motion()
    fid = 0
    for label, pairs in [
        ("still",[(0,0)]*5),
        ("slow",[(a,a) for a in (30,60,90,120,150,120,90,60,30,0)]),
        ("fast",[(140,140),(0,0)]*2),
        ("up",[(90,90)]*5),
        ("left",[(a,0) for a in (-30,-60,-90,-60,-30,0)]),
        ("right",[(0,a) for a in (-30,-60,-90,-60,-30,0)]),
        ("chest",[(0,"chest")]*3+[(0,-90)])]:
        rows = []
        for pair in pairs:
            fid += 1
            trace = {}
            with patch.object(qa,"fixture",return_value=sample(*pair)), patch.dict(
                os.environ,VTON_TORSO_GUARD="1",VTON_ELBOW_RETRY="1",VTON_CONFIRMED_ARM=str(int(enabled))
            ):
                qa.replay(articulated,90,product,fid*80,motion=motion,runtime_trace=trace)
            g = trace["geometry"]
            assert not g["protected_overlap"]
            rows.append(g)
        yield label,[summarize(rows,s) for s in ("left","right")]


if __name__=="__main__":
    for garment in ("black-biker","lilac-puffer"):
        for enabled in (False,True):
            print(garment,enabled,json.dumps(dict(actions(garment,enabled))))
