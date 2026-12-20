"""2D.1: numeric probes only, never retain image data."""
import cv2
import numpy as np


def span(mask, distance, length):
    """8-connected path and longitudinal gaps in one fixed pixel band."""
    _, labels = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
    start = np.unique(labels[mask & (distance <= .16*length)])
    end = np.unique(labels[mask & (distance >= .84*length)])
    # 2px bins avoid empty diagonal raster rows.
    bins = max(1, int(length/2))
    counts = np.histogram(distance[mask], bins, (0, length))[0]
    # Count missing projected pixel centres without rounding to the width bins.
    positions = np.unique(np.rint(distance[mask]).astype(int))
    gap = int(np.diff(np.r_[-1,positions,int(round(length))+1]).max()-1)
    return [int(mask.sum()),int(start.size>0),int(end.size>0),
            int(np.intersect1d(start,end).size>0),
            gap,round(float(counts.min()*bins/length),1)]


def chain(stages, distance, length, protected, other):
    rows = {}
    first = None
    last = None
    for stage,mask in stages.items():
        # Identical adjacent masks in this band have identical connectivity.
        # Keep a separate loss column and never reuse across frames or arms.
        if last is not None and np.array_equal(last,mask):
            row = row[:6] + [0]
        else:
            row = span(mask,distance,length)
            row.append(0 if last is None else int((last & ~mask).sum()))
        rows[stage] = row
        if first is None and not row[3]:
            first = stage
        last = mask
    reason = None
    if first and not rows["alpha"][3]:
        if not all(rows["alpha"][1:3]):
            reason = "endpoint_missing"
        for label,occlusion in (("protected",protected),("other_arm",other)):
            overlap = stages["warp"] & occlusion
            if overlap.any() and span(last | overlap,distance,length)[3]:
                reason = label
                break
    return dict(stages=rows,first=first,excluded=reason,
                broken=bool(not rows["alpha"][3] and reason is None),
                protected=int((protected & stages["warp"]).sum()),
                other_arm=int((other & stages["warp"]).sum()))


def masks(d, at, owned, final):
    stages = {}
    for key,mask in d["fg_steps"].items():
        stages[key] = owned & mask[at]
    stages["protection"] = stages["foreground"] & ~d["protection"][at]
    stages["connected"] = stages["protection"] & d["visible"][at]
    stages["alpha"] = stages["connected"] & final[at]
    return stages


def sleeve(g,d,name,before,e,u,length,final):
    trace = d["traces"][name]
    w,h = g["size"]
    end = e+length*u
    radius = max(2.,g["width"]*.15)
    x0,y0 = np.maximum(0,np.floor(np.minimum(e,end)-radius)).astype(int)
    x1,y1 = np.minimum([w,h],np.ceil(np.maximum(e,end)+radius+1)).astype(int)
    yy,xx = np.mgrid[y0:y1,x0:x1]
    distance = (xx-e[0])*u[0]+(yy-e[1])*u[1]
    side = (yy-e[1])*u[0]-(xx-e[0])*u[1]
    band = (distance>=0)&(distance<=length)&(np.abs(side)<=radius)
    a,b,c,f = d["roi"]
    valid = band & (xx>=a)&(xx<c)&(yy>=b)&(yy<f)
    at = (yy-b).clip(0,f-b-1),(xx-a).clip(0,c-a-1)
    stages = dict(warp=band & (before[y0:y1,x0:x1]>0))
    for key,source in (("roi","lower"),("edge","lower_support"),("torso","lower_paint")):
        stages[key] = valid & trace[source][at] if source in trace else np.zeros_like(valid)
    owner = trace["owner"][at]
    stages["owner"] = stages["torso"] & (owner==trace["side"])
    stages.update(masks(d,at,stages["owner"],final))
    result = chain(stages,distance,length,valid & d["protection"][at],
                   valid & (owner==-trace["side"]))
    # Match span()'s cuff interval. Separate hard protection even where
    # the semantic classifier has already removed the same pixels.
    tip = stages["owner"] & (distance >= .84*length)
    result["tip"] = dict(owned=int(tip.sum()),
                         protected=int((tip & d["protection"][at]).sum()),
                         semantic=int((tip & stages["semantic"]).sum()),
                         final=int((tip & stages["alpha"]).sum()))
    return result


def pocket_counts(stages,hands,protected,arms):
    rows = {}
    first = None
    prior = None
    for key,mask in stages.items():
        lost = np.zeros_like(mask) if prior is None else prior & ~mask
        count = int(lost.sum())
        rows[key] = [int(mask.sum()),count]
        if first is None and count and key not in ("frame","roi"):
            first = key
        prior = mask
    return dict(stages=rows,first=first,hands=int(hands.sum()),protected=int(protected.sum()),
                sleeves=int(arms.sum()),outside=int((~stages["frame"]).sum()),
                clipped=int((stages["frame"] & ~stages["roi"]).sum()))


def pocket(g,d,final):
    # Invert dress() on the lower left of the source panel (screen right).
    # Fixed texel centres in the 192 x 256 panel. Ivory flap, Rose below button.
    if g["garment"] in ("cream-blazer", "hanging-cream-blazer"):
        v,u = np.mgrid[173:185,5:36]
    else:
        v,u = np.mgrid[189:217,10:49]
    width,torso,tilt,delta = d["projection"]
    y = (v/255)*(d["hem"]+.16)-.16
    x = (2*u/191-1)*(.59+(.07+delta)*np.clip(y,0,1))
    # y = t - x * tilt * (1-t) for this interior pocket.
    t = (y+x*tilt)/(1+x*tilt)
    shoulder = d["pose"][11:13].mean(0)
    axis = (d["pose"][23:25].mean(0)-shoulder)/torso
    xx = np.rint(shoulder[0]+axis[1]*width*x+axis[0]*torso*t).astype(int)
    yy = np.rint(shoulder[1]-axis[0]*width*x+axis[1]*torso*t).astype(int)
    a,b,c,f = d["roi"]
    w,h = g["size"]
    frame = (xx+a>=0)&(xx+a<w)&(yy+b>=0)&(yy+b<h)
    roi = (xx>=0)&(xx<c-a)&(yy>=0)&(yy<f-b)
    at = yy.clip(0,f-b-1),xx.clip(0,c-a-1)
    body = roi & d["body"][at]
    arms = body & d["arms"][at]
    owned = body & ~arms
    stages = dict(warp=np.ones_like(frame),frame=frame,roi=roi,body=body,owner=owned)
    stages.update(masks(d,at,owned,final))
    return pocket_counts(stages,body & d["hands"][at],body & d["protection"][at],arms)
