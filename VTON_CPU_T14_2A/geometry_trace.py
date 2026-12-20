"""Numeric 2B trace in full, unmirrored processing pixels. No images."""
import numpy as np


def sections(mesh, trace, d, final, start, changed):
    """Five normal cuts, nine equidistant probes per projected cross section."""
    # Probe the interpolated half-width perpendicular to the anatomical axis.
    end = mesh[4]
    normal = (end-start)[::-1] * [1,-1]
    length = np.linalg.norm(normal)
    if length <= 2:
        return []
    normal /= length
    h, w = final.shape
    own = trace["owner"] == trace["side"]
    rows = []
    for t in (.1,.3,.5,.7,.9):
        center = start + t*(end-start)
        radius = ((1-t)*np.linalg.norm(mesh[0]-mesh[1]) + t*np.linalg.norm(mesh[3]-end))
        x, y = np.rint(center + np.linspace(-.95,.95,9)[:,None]*radius*normal).astype(int).T
        inside = (x>=0)&(x<w)&(y>=0)&(y<h)
        at = y[inside], x[inside]
        raw = trace["lower"][at]
        supported = raw & trace["lower_support"][at]
        painted = supported & (trace["lower_paint"][at] if "lower_paint" in trace else False)
        owned = painted & own[at]
        fg = owned & d["foreground"][at]
        safe = fg & ~d["protection"][at]
        kept = safe & d["visible"][at]
        rows.append([int(m.sum()) for m in (inside,raw,supported,painted,owned,fg,
                     safe,kept,kept & final[at],raw & d["protection"][at], kept & final[at] & changed[at])])
    return rows


def xy(point):
    return [round(float(x), 2) if np.isfinite(x) else None for x in point]


def pose_metrics(pose, vis):
    ids = [11, 12, 13, 14, 15, 16, 23, 24]
    data = {"points": {i: xy(pose[i]) + [round(float(vis[i]), 3)
                        if np.isfinite(vis[i]) else None] for i in ids}}
    if np.isfinite(pose[[11, 12, 23, 24]]).all():
        s, h = pose[11:13].mean(0), pose[23:25].mean(0)
        data.update(shoulder=xy(s), hip=xy(h),
                    span=round(float(np.linalg.norm(pose[11]-pose[12])), 2),
                    length=round(float(np.linalg.norm(h-s)), 2))
    return data


def layers(g, d, garment, alternatives, output, crop):
    rendered = output is not None
    changed = np.any(output != crop, axis=2) if rendered else np.zeros(crop.shape[:2],bool)
    x, y, _, _ = d["roi"]
    offset = np.array([x, y])
    s, h = d["pose"][11:13].mean(0), d["pose"][23:25].mean(0)
    axis = h - s
    hem = d["hem"]
    body = d["body"] & ~d["arms"]
    fg = body & d["foreground"]
    safe = fg & ~d["protection"]
    final = (d["alpha"] >= .5) & d["visible"]
    g.update(roi=d["roi"], layer_id=g["frame_id"] if rendered else None,
             target=dict(center=xy(s + offset + axis * ((hem-.16)/2)),
                         angle=round(float(np.degrees(np.arctan2(axis[0], axis[1]))), 2),
                         height=round(float(np.linalg.norm(axis))*(hem+.16), 2)),
             body=dict(roi=int(d["body"].sum()), owned=int(body.sum()),
                       foreground=int(fg.sum()), safe=int(safe.sum()),
                       final=int((body & final).sum()) if rendered else 0),
             protected_overlap=int(np.count_nonzero(d["alpha"][d["protection"]])),
             fraction=garment.forearm_fraction)
    if d.get("continuity"):
        from continuity import pocket
        g["continuity"] = dict(restored=d.get("fabric_restored"), wrist_boundary=d.get("wrist_boundary"), cuff_extension=d.get("cuff_extension"), reused=False, camera_restore=None,
                               section_recovery=d.get("section_recovery"),
                               measured_palm=d.get("measured_palm"),
                               stage_functions={"section_recovery":"recover_sections" if "section_recovery" in d else None,
                                    "cuff_extension":"extend_cuff" if "cuff_extension" in d else None,
                                    "warp":"paint_strip","roi":"paint_strip",
                                    "edge":"paint_strip","torso":"paint_strip","owner":"paint_strip",
                                    "body":"dress","semantic":"dress","close":"dress","context":"dress",
                                    "person":"dress","foreground":"recover_fabric" if "fabric_restored" in d else "dress","protection":"dress","connected":"connected","alpha":"dress"},
                               bridge_columns=["pixels","elbow","cuff","joined","gap_px","min_width_px","lost"],
                               pocket_columns=["samples","lost"],
                               restore_reason="direct_blend_no_restore",
                               pocket=pocket(g,d,final) if g["garment"] in
                               ("rose-boucle","hanging-rose-boucle","cream-blazer","hanging-cream-blazer") else None)
    top = int(np.argmax(d["body"].any(axis=1)))
    g["collar"] = dict(top=top+y, roi_margin=top)
    for name, i in (("left", 11), ("right", 12)):
        meshes = d["meshes"][name]
        info = dict(d["states"][name], flags=[k for k, _ in d["reports"][name]],
                    pixels=d["counts"].get(name, {}).copy())
        g[name] = info
        if d.get("continuity"):
            info["bridge"] = None
            selected = d.get("selected",{}).get(name)
            info["used"] = [xy(p+offset) for p in selected] if selected is not None else None
            info["branch"] = ("rejected" if selected is None else
                              "wrist_unreliable" if "wrist_unreliable" in info["flags"] else
                              g.get("direction_check",{}).get(name,"verified_current_frame") if "verified_current_frame" in info["flags"] else
                              "mirrored_current_frame" if i in alternatives else
                              "predicted_wrist" if i+4 in g.get("predicted",[]) else "filtered")
        if i in alternatives:
            info["alternate"] = [xy(p) for p in alternatives[i]]
        if not meshes:
            if not garment.short:
                axis_profile(g,d,name,i,final,changed,rendered)
            continue
        trace = d["traces"][name]
        if d.get("continuity"):
            info["depth_promoted"] = trace.get("depth_promoted",0)
            info["depth_behind_body"] = trace.get("depth_behind_body",0)
            info["depth_behind_arm"] = trace.get("depth_behind_arm",0)
        own = trace["owner"] == trace["side"]
        info["pixels"]["final"] = int((own & final).sum()) if rendered else 0
        if info["mode"] == "long":
            cuff = meshes[-1][4] + offset
            info["cuff"] = xy(cuff)
            info["edges"] = [xy(p+offset) for p in meshes[-1][[3,5]]]
            w = g["size"][0]
            info["display_cuff"] = xy([w - 1 - cuff[0], cuff[1]])
            _, e, wrist = alternatives.get(i, d["pose"][[i,i+2,i+4]] + offset)
            if "lower" in trace:
                info["cuts"] = sections(meshes[-1], trace, d, final if rendered else final & False,
                                        e-offset, changed)
            a, b = wrist - e, cuff - e
            if (min(np.linalg.norm(a), np.linalg.norm(b)) > 2 and
                    min(d["visibility"][[i+2,i+4]]) >= .25):
                info["angle_error"] = round(float(np.degrees(
                    np.arctan2(abs(a[0]*b[1]-a[1]*b[0]), a@b))), 2)
                info["ratio"] = round(float(np.linalg.norm(b)/np.linalg.norm(a)), 3)
        if not garment.short:
            axis_profile(g,d,name,i,final,changed,rendered)


def axis_profile(g, d, name, index, final, changed, rendered):
    """Fixed cuts based on the measured forearm, independent of rendered cuff."""
    import cv2
    from sleeve_mesh import FACES

    arm = g[name]
    arm["axis"] = result = dict(reason=None, projection=None, lateral_px=None, slices=None)
    points = [g["raw"]["points"][j] for j in (index,index+2,index+4)]
    if arm.get("branch") in ("verified_current_frame","verified_flow","verified_strip"):
        # Measure coverage along the selected arm. Keep raw separately for diagnosis.
        points = [xy + [raw[2]] for xy,raw in zip(arm["used"],points)]
        result["reference"] = "used"
    if any(None in p for p in points):
        result["reason"] = "missing"
        return
    if any(p[2] < .55 for p in points):
        result["reason"] = "weak"
        return
    w,h = g["size"]
    if any(not (0 <= x < w and 0 <= y < h) for x,y,_ in points):
        result["reason"] = "outside"
        return
    e, wrist = np.array(points)[1:,:2]
    length = np.linalg.norm(wrist-e)
    if length < max(2,.22*g["width"]):
        result["reason"] = "short_projection"
        return
    u = (wrist-e)/length
    normal = np.array([-u[1],u[0]])
    if "cuff" in arm:
        result["projection"] = round(float((arm["cuff"]-e)@u/length),4)
        # Signed cross(W-E, P-E)/length in unmirrored processing pixels.
        result["lateral_px"] = round(float((arm["cuff"]-e)@normal),3)
    if arm["mode"] != "long":
        result["reason"] = "no_lower_mesh"
        return
    trace = d["traces"][name]
    strip = d["meshes"][name][-1]
    origin = np.array(d["roi"][:2])
    before = np.zeros((h,w),np.uint8)
    for triangle in strip[FACES]:
        cv2.fillConvexPoly(before,np.rint((triangle+origin)*16).astype(np.int32),1,shift=4)
    if d.get("continuity"):
        from continuity import sleeve
        arm["bridge"] = sleeve(g,d,name,before,e,u,length*g["fraction"],final)
    radius = int(np.ceil(np.linalg.norm(strip+origin-e,axis=1).max()))+1
    distances = np.arange(-radius,radius+1)
    rows = []
    for t in (.25,.5,.75,.90):
        x,y = np.rint(e + t*g["fraction"]*length*u + distances[:,None]*normal).astype(int).T
        inside = (x>=0)&(y>=0)&(x<w)&(y<h)
        x,y,steps = x[inside],y[inside],distances[inside]
        warped = before[y,x]>0
        x,y = x-origin[0],y-origin[1]
        valid = (x>=0)&(y>=0)&(x<final.shape[1])&(y<final.shape[0])
        at = y.clip(0,final.shape[0]-1),x.clip(0,final.shape[1]-1)
        raw = valid & trace["lower"][at] if "lower" in trace else valid & False
        edge = raw & trace["lower_support"][at] if "lower_support" in trace else raw
        paint = edge & trace["lower_paint"][at] if "lower_paint" in trace else edge & False
        own = paint & (trace["owner"][at]==trace["side"])
        fg = own & d["foreground"][at]
        safe = fg & ~d["protection"][at]
        visible = safe & d["visible"][at]
        alpha = visible & final[at] & rendered
        # Store only changes. Signed endpoints yield centre and edge-to-edge width.
        changes = {}
        previous = None
        for stage,mask in enumerate((warped,raw,edge,paint,own,fg,safe,visible,alpha,alpha & changed[at])):
            offsets = steps[mask]
            value = ([int(offsets[0]),int(offsets[-1]),len(offsets),
                      int(1+np.sum(np.diff(offsets)>1))] if len(offsets) else None)
            if stage == 0 or value != previous:
                changes[str(stage)] = value
            previous = value
        rows.append([changes,int((raw & d["protection"][at]).sum()),int((raw & d["hands"][at]).sum())])
    result["slices"] = rows


def direction_view(rgb, output, d, g):
    """Only for an explicitly requested debug frame. UI mirrors the JPEG once."""
    import cv2
    x,y,r,b = d["roi"]
    view = g["view"]
    image = rgb.copy()
    crop = image[y:b,x:r]
    if view == "axes":
        crop[:] = output
    else:
        if view == "body":
            mask,texture = d["body"],d["body_only"]
        else:
            t = d["traces"].get(view)
            mask = t["owner"] == t["side"] if t else np.zeros_like(d["body"])
            texture = d["raw"]
        keep = mask & ~d["protection"] & d["foreground"]
        crop[keep] = texture[keep]
    screen = cv2.flip(image,1)
    width = screen.shape[1]

    def point(p):
        return (width-1-round(p[0]),round(p[1]))

    for label,i,text,x0 in (("left",11,"L / screen L",4),("right",12,"R / screen R",width//2)):
        cv2.putText(screen,text,(x0,16),cv2.FONT_HERSHEY_SIMPLEX,.42,(255,255,255),1,cv2.LINE_AA)
        raw = [g["raw"]["points"][k] for k in (i,i+2,i+4)]
        for chain,color,size in ((raw,(255,150,0),3),(g[label]["used"],(0,255,150),1)):
            if not chain or any(None in p[:2] for p in chain):
                continue
            pts = np.int32([point(p) for p in chain])
            cv2.polylines(screen,[pts],False,color,size)
            for p in pts:
                cv2.circle(screen,tuple(p),size+2,color,1)
        if "cuff" in g[label]:
            cv2.drawMarker(screen,point(g[label]["cuff"]),(255,0,255),cv2.MARKER_CROSS,15,2)
    return cv2.flip(screen,1)
