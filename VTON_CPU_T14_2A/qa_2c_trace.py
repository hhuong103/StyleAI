"""Convert local 2A/2C events to camera-pixel records. No image access."""
import json
import sys
from pathlib import Path


STAGES = ("warp","roi","edge","torso","owner","foreground","safe","connected","alpha","rgb")


def decode(axis, points, sx=1., sy=1.):
    if not axis or not axis.get("slices"):
        return axis
    from math import hypot
    e,w = points
    dx,dy = w[0]-e[0],w[1]-e[1]
    scale = hypot(dy*sx,dx*sy)/hypot(dx,dy)
    cuts = {}
    for t,(changes,protected,hands) in zip(("25","50","75","90"),axis["slices"]):
        cut = dict(protected=protected,hands=hands)
        value = None
        for j,key in enumerate(STAGES):
            value = changes.get(str(j),value)
            if value is None:
                cut[key] = None
                continue
            lo,hi,count,runs = value
            cut[key] = dict(edges=[lo*scale,hi*scale],center=(lo+hi)*scale/2,
                            width=(hi-lo)*scale,samples=count,runs=runs)
        cuts[t] = cut
    return dict(axis,slices=cuts)


def records(report):
    events = report["events"]
    geometry = {row["id"]:row for row in report["geometry"]}
    captured = {e["id"]:e["t"] for e in events if e["step"]=="capture"}
    received = {e["request_id"]:e for e in events if e["step"]=="receive"}
    for event in events:
        if event["step"] not in ("display","drop","error"):
            continue
        fid = event["id"]
        source = event.get("source_id")
        age = event["t"]-captured[source] if source in captured else None
        rx = received.get(fid,{})
        out = dict(run_id=report["run_id"], request=fid, source=source, age_ms=age,
                   event=event, receive=rx)
        row = geometry.get(source)
        if row and source is not None:
            g = row["metrics"]
            out["continuity"] = g.get("continuity")
            out["source_receive"] = received.get(source)
            out["mirror_display"] = row.get("mirror_display")
            sx, sy = [a/b for a,b in zip(row["camera"],g["size"])]
            def convert(pt):
                if pt is None or None in pt[:2]:
                    return None
                x,y = (pt[0]+.5)*sx-.5, (pt[1]+.5)*sy-.5
                return [round(x,2),round(y,2),round(row["camera"][0]-1-x,2)]
            out["matched"] = all(received.get(source,{}).get(k)==source for k in
                                  ("pose_frame_id","mask_frame_id","result_frame_id")) and g.get("layer_id")==source
            for name,i in (("left",11),("right",12)):
                arm = g.get(name,{})
                info = dict(mode=arm.get("mode"), flags=arm.get("flags"), cuts=arm.get("cuts"),
                            cuff=convert(arm.get("cuff")), edges=[convert(p) for p in arm.get("edges",[])])
                for stage in ("raw","filtered"):
                    points = g.get(stage,{}).get("points",{})
                    info[stage] = []
                    for j in (i,i+2,i+4):
                        pt = points.get(str(j),[None]*3)
                        pos = convert(pt)
                        info[stage].append(dict(x_y_mirrorX=pos, visibility=pt[2],
                            valid=pos is not None and pt[2] is not None and pt[2]>=.25))
                info["axis"] = decode(arm.get("axis"),
                    [g.get("raw",{}).get("points",{}).get(str(j)) for j in (i+2,i+4)],sx,sy)
                info["bridge"] = arm.get("bridge")
                info["expected"] = g.get("fraction")
                out[name] = info
        yield out


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
    for record in records(data):
        print(json.dumps(record))
