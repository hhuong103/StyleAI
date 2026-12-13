"""T13-2: optimized unified offline VTON candidate, using the frozen renderer + hand + A1/B1.
Run on Colab with the existing Texture_VTON_Lab Drive artifacts. CPU only.
No training, no new video required. C and D intentionally disabled.
This is an integration replay and compute benchmark, NOT a webcam/server test.
Original renderer remains unmodified; the integrated RGB is emitted by a hook.
"""
from pathlib import Path
from datetime import datetime
import argparse
import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import types
from collections import Counter
import cv2
import numpy as np
import pandas as pd

ROOT=Path('/content/drive/MyDrive/Texture_VTON_Lab')
RUN=ROOT/'output/T12D1_heldout_video/1796875462743996530'
PROV=RUN/'T12D4D2D_core_provenance/20261211_065054_295460'
REFERENCE_RUN=RUN/'T12D4D2E_video_regression/20261211_074532_623929'
IND=RUN/'T12D4D2F_independent_video/20261211_081640_142916'
GEO=RUN/'T12D5A0_geometry_attribution/20261211_083203_073297'
REF=RUN/'T12D4D2D4_semantic_hand/20261211_072011_501161'
MASK=RUN/'T12D5A1_upper_garment_mask/20261211_084816_519511'
B1=RUN/'T12D5B1_hem_boundary_refinement/20261211_090623_762602'
SCRIPT='T09A_RGB_Capture_Pilot.py'
FRAMES=set(range(int(os.environ.get('VTON_REG_FRAME_COUNT','0'))))
VIDEO=None
SELECTED={'pilot':[35,38,41], 'independent':[0,108,109,123,124]}
EXPECTED={'pilot':{35:458,38:825,41:1141}, 'independent':{0:91,108:0,109:0,123:55,124:111}}
HAND_KEYS=['target_pixels','restored_pixels','remaining_pixels','rgb_changed_pixels','changed_geometric_hand_zone','reliable_pose_sides','outside_zone_near_semantic_risk','outside_zone_unreliable_pose','anchor_blocked_target','guard_pass','outside_target','changed_hard','changed_head','changed_hard_hand','changed_anchor','changed_nonclothes','changed_invalid','inside_semantic_risk','inside_unreliable_pose','changed_outside_restore','protection_outside_restore','new_core_violation','changed_outside_alpha','alpha_decreased']

# Original helper functions from T12D-4D2F, preserved for AST parity checks.
CONFIG = dict(clothes_min=.75, margin_min=.35, preprotect_max=.15,
              clothes_erode=2, semantic_risk_buffer=4,
              pose_visibility_min=.45, wrist_radius_ratio=.09,
              finger_radius_ratio=.045, forearm_width_ratio=.09,
              uncertain_finger_wrist_ratio=.15)

def count(a):
    return int(np.count_nonzero(a))

def kernel(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*r+1, 2*r+1))

def erode(a, r):
    return cv2.erode(a.astype(np.uint8), kernel(r),
                     borderType=cv2.BORDER_CONSTANT, borderValue=0).astype(bool)

def dilate(a, r):
    return cv2.dilate(a.astype(np.uint8), kernel(r)).astype(bool)

def load_npz(p):
    with np.load(p, allow_pickle=False) as d:
        return {k: d[k] for k in d.files}

def eq(a, b, name):
    if not np.array_equal(a, b):
        raise AssertionError(f'Parity failed: {name}, shapes {a.shape} / {b.shape}')

def sha(p):
    digest = hashlib.sha256()
    with Path(p).open('rb') as fp:
        for block in iter(lambda: fp.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()

def build_pose_anchors(pose, visibility, shape):
    # Frozen from T12D-4D2D-4. Do not tune in this regression.
    h, w = shape
    anchors = np.zeros((h, w), np.uint8)
    eligible = np.zeros((h, w), bool)
    pose = np.asarray(pose)
    if pose.ndim != 2 or pose.shape[0] < 23 or pose.shape[1] < 2:
        return anchors.astype(bool), eligible, 0, 0.
    pose = pose[:, :2]
    visibility = np.asarray(visibility).reshape(-1)
    if visibility.size < 23:
        visibility = np.zeros(len(pose), dtype=np.float32)

    def valid_point(k):
        q = pose[k]
        return bool(np.isfinite(q).all() and 0 <= q[0] < w and 0 <= q[1] < h)

    def point(k):
        q = np.rint(pose[k]).astype(int)
        return int(np.clip(q[0], 0, w-1)), int(np.clip(q[1], 0, h-1))

    def visible(k):
        return bool(valid_point(k) and np.isfinite(visibility[k]) and
                    visibility[k] >= CONFIG['pose_visibility_min'])

    if not (valid_point(11) and valid_point(12)):
        return anchors.astype(bool), eligible, 0, 0.
    sw = float(np.linalg.norm(pose[11]-pose[12]))
    if not np.isfinite(sw) or sw < 5:
        return anchors.astype(bool), eligible, 0, 0.
    yy, xx = np.mgrid[:h, :w]
    distances, reliable_sides = [], []
    for elbow, wrist, fingers in [(13,15,[17,19,21]), (14,16,[18,20,22])]:
        if not valid_point(wrist):
            distances.append(np.full((h,w), np.inf))
            reliable_sides.append(False)
            continue
        wp = point(wrist)
        r = max(3, round(CONFIG['wrist_radius_ratio']*sw))
        fr = max(2, round(CONFIG['finger_radius_ratio']*sw))
        cv2.circle(anchors, wp, r, 1, -1)
        if valid_point(elbow):
            cv2.line(anchors, point(elbow), wp, 1,
                     max(3, round(CONFIG['forearm_width_ratio']*sw)))
        nf = 0
        for k in fingers:
            if not visible(k) or np.linalg.norm(pose[k]-pose[wrist]) > .38*sw:
                continue
            nf += 1
            cv2.circle(anchors, point(k), fr, 1, -1)
            cv2.line(anchors, wp, point(k), 1, 2*fr+1)
        if nf == 0:
            cv2.circle(anchors, wp,
                       max(r, round(CONFIG['uncertain_finger_wrist_ratio']*sw)), 1, -1)
        reliable_sides.append(visible(wrist) and visible(elbow))
        distances.append((xx-pose[wrist,0])**2 + (yy-pose[wrist,1])**2)
    if valid_point(15) and valid_point(16):
        nearest = np.argmin(np.stack(distances, axis=0), axis=0)
        for i, reliable in enumerate(reliable_sides):
            if reliable:
                eligible |= nearest == i
    return anchors.astype(bool), eligible, int(sum(reliable_sides)), sw

def frozen_policy(d, split, composite):
    rgb, warped, baseline = d['rgb'], d['warped'], d['baseline_rgb']
    p, before, alpha = d['protection'], d['protection_before_fallback'], d['visible_alpha']
    valid, core, hard = (d[k].astype(bool) for k in ['valid','core','hard_core'])
    hand, zone = (d[k].astype(bool) for k in ['hand','hand_zone'])
    arm = split['arm'].astype(bool)
    head = (split['head_near'] | split['head_face']).astype(bool)
    conf, labels, raw = d['conf'], d['semantic_labels'], warped[...,3]
    eq(arm | head, d['fallback'], 'fallback reconstruction')
    eq(hard | arm | head, core, 'core reconstruction')
    br, ba = composite(rgb, warped, p)
    eq(br, baseline, 'baseline RGB')
    eq(ba, alpha, 'baseline alpha')
    assert valid.any() and np.isfinite(conf[valid]).all()
    assert float(np.abs(conf[valid].sum(axis=-1)-1).max()) < 1e-5
    assert count((conf.argmax(axis=-1)!=labels) & valid)==0
    t0 = time.perf_counter()
    clothes = (labels == 4) & valid
    target = arm & ~head & ~hard & clothes & valid & (raw > .5)
    score = conf[...,4]
    margin = score - np.max(conf[...,[0,1,2,3,5]], axis=-1)
    # Exact BUFFER0 and interior policy from the completed experiment.
    buffer0 = (target & erode(clothes,1) & (score>=.60) & (margin>=.20)
               & (before<=.35) & ~(zone | hand))
    risk = (~valid | (labels!=4) | (conf[...,1]>=.32) | (conf[...,2]>=.25)
            | (conf[...,3]>=.18) | (conf[...,5]>=.40) | hard | head | hand)
    risk_guard = dilate(risk, CONFIG['semantic_risk_buffer'])
    anchors, eligible, sides, sw = build_pose_anchors(d['pose'], d['visibility'], valid.shape)
    interior = (target & zone & eligible & erode(clothes,CONFIG['clothes_erode'])
                & (score>=CONFIG['clothes_min']) & (margin>=CONFIG['margin_min'])
                & (before<=CONFIG['preprotect_max']) & ~risk_guard & ~anchors)
    restore = (buffer0 | interior) & target & ~anchors
    pn = p.copy(); pn[restore] = before[restore]
    cn = core & ~restore
    result, an = composite(rgb, warped, pn)
    ms = (time.perf_counter()-t0)*1000
    changed = np.any(result != baseline, axis=-1)
    orig_changed = np.any(result != rgb, axis=-1)
    inside = changed & zone
    v = dict(outside_target=count(restore & ~target), changed_hard=count(changed & hard),
             changed_head=count(changed & head), changed_hard_hand=count(changed & hand),
             changed_anchor=count(changed & anchors), changed_nonclothes=count(changed & ~clothes),
             changed_invalid=count(changed & ~valid), inside_semantic_risk=count(inside & risk_guard),
             inside_unreliable_pose=count(inside & ~eligible), changed_outside_restore=count(changed & ~restore),
             protection_outside_restore=count((pn!=p) & ~restore), new_core_violation=count(orig_changed & cn),
             changed_outside_alpha=count(orig_changed & (an<1e-6)), alpha_decreased=count(an+1e-6<alpha))
    assert not any(v.values()), v
    if not target.any():
        eq(result, baseline, 'no-target control')
    # These are independent review flags, not additional policy gates.
    row = dict(target_pixels=count(target), restored_pixels=count(restore),
               remaining_pixels=count(target & ~restore), rgb_changed_pixels=count(changed),
               changed_geometric_hand_zone=count(inside), reliable_pose_sides=sides,
               shoulder_distance=sw, policy_ms=ms, guard_pass=True,
               visible_alpha_gain=float(an.sum(dtype=np.float64)-alpha.sum(dtype=np.float64)),
               outside_zone_near_semantic_risk=count(changed & ~zone & risk_guard),
               outside_zone_unreliable_pose=count(changed & ~zone & ~eligible),
               anchor_blocked_target=count(target & anchors), **v)
    layers = dict(result_rgb=result, protection_new=pn, core_new=cn, visible_alpha_new=an,
                  restore_mask=restore, arm_target=target, anchor_guard=anchors,
                  semantic_risk_guard=risk_guard, pose_eligible=eligible)
    return row, layers

def out_dir():
    return Path(os.environ['VTON_REG_OUT'])

def append_row(name, row):
    with (out_dir()/name).open('a', encoding='utf-8') as f:
        f.write(json.dumps(row, allow_nan=False)+'\n')

def frame_id(local):
    # The actual renderer passes process(..., fid=fid, ...).
    # Prefer that explicit identifier over generic counters.
    import re

    def parse(val):
        if isinstance(val, (bool, np.bool_)):
            return None
        if isinstance(val, (int, np.integer)):
            return int(val)
        if isinstance(val, str):
            match = re.fullmatch(r'(?:frame_|f)?([0-9]+)', val.strip(), re.IGNORECASE)
            if match:
                return int(match.group(1))
        return None

    if 'fid' in local:
        val = local['fid']
        f = parse(val)
        if f is None or f not in FRAMES:
            raise RuntimeError(f'Invalid renderer fid={val!r} (type={type(val).__name__}); expected frame 0..{len(FRAMES)-1}')
        return f

    rec = local.get('rec', {})
    for obj in (rec, local):
        if isinstance(obj, dict):
            for key in ('fid','frame','frame_idx','frame_id','frame_index','index','idx','fi','i'):
                f = parse(obj.get(key))
                if f is not None and f in FRAMES:
                    return f
    raise RuntimeError(f'Cannot resolve frame ID. rec={rec!r}; locals={list(local)}')

class SplitFallback(ast.NodeTransformer):
    def __init__(self):
        self.counts = dict(arm=0, head_near=0, head_face=0)

    def visit_AugAssign(self,node):
        if not (isinstance(node.target,ast.Name) and node.target.id=='fallback' and isinstance(node.op,ast.BitOr)):
            return self.generic_visit(node)
        names = {n.id for n in ast.walk(node.value) if isinstance(n,ast.Name)}
        if 'wrist_guard' in names: key='arm'
        elif 'expanded_head' in names: key='head_face'
        elif {'xx','yy','pose'}.issubset(names): key='head_near'
        else: raise RuntimeError('Unknown fallback component: '+ast.unparse(node))
        self.counts[key]+=1
        expr=ast.unparse(node.value)
        return ast.parse(f'_reg_piece = ({expr})\n_reg_{key} |= _reg_piece\nfallback |= _reg_piece').body

def instrument(text):
    tree=ast.parse(text)
    funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='protection']
    assert len(funcs)==1
    fn=funcs[0]
    assert '_T12D4D_PROVENANCE' in ast.unparse(fn), 'Missing prior provenance instrumentation'
    trans=SplitFallback(); trans.visit(fn)
    assert trans.counts==dict(arm=1,head_near=1,head_face=1), trans.counts
    at=1 if ast.get_docstring(fn) else 0
    fn.body[at:at]=ast.parse('_reg_arm=np.zeros_like(raw,dtype=bool)\n_reg_head_near=np.zeros_like(raw,dtype=bool)\n_reg_head_face=np.zeros_like(raw,dtype=bool)').body
    assert isinstance(fn.body[-1],ast.Return)
    fn.body[-1:-1]=ast.parse("globals()['_REG_SPLIT']={'arm':(_reg_arm&valid).copy(),'head_near':(_reg_head_near&valid).copy(),'head_face':(_reg_head_face&valid).copy()}").body
    parents={child:parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    markers=[]; saves=[]
    required={'rgb','warped','protection','visible_alpha','core','hand','valid','semantic_labels','baseline_rgb'}
    for node in ast.walk(tree):
        if not isinstance(node,ast.Expr) or not isinstance(node.value,ast.Call): continue
        call=node.value
        if not isinstance(call.func,ast.Attribute): continue
        if call.func.attr=='update' and isinstance(call.func.value,ast.Name) and call.func.value.id=='rec':
            if any(k.arg=='rendered' and isinstance(k.value,ast.Constant) and k.value.value is True for k in call.keywords):
                markers.append(node)
        if call.func.attr in {'savez','savez_compressed'} and required.issubset({k.arg for k in call.keywords}):
            saves.append(node)
    assert len(markers)==1 and len(saves)==1, (len(markers),len(saves))
    mark, save=markers[0], saves[0]
    owner=parents[mark]
    while not isinstance(owner,ast.FunctionDef): owner=parents[owner]
    save_owner=parents[save]
    while not isinstance(save_owner,ast.FunctionDef): save_owner=parents[save_owner]
    assert save_owner is owner

    class Hook(ast.NodeTransformer):
        def visit_Expr(self,node):
            if node is save:
                # Disable old three-frame capture write in the isolated copy only.
                return ast.Pass()
            if node is mark:
                before=ast.parse("_reg.on_render(locals(), globals()['_T12D4D_PROVENANCE'], globals()['_REG_SPLIT'], composite)").body
                return before+[node]
            return self.generic_visit(node)

    Hook().visit(owner)
    at=1 if ast.get_docstring(owner) else 0
    prefix=owner.body[:at]; original=owner.body[at:]
    owner.body=prefix+ast.parse('import regression_hook as _reg').body+[ast.Try(
        body=original, handlers=[], orelse=[], finalbody=ast.parse('_reg.on_finish(locals())').body)]
    ast.fix_missing_locations(tree)
    result=ast.unparse(tree)+'\n'
    compile(result,SCRIPT,'exec')
    return result, owner.name

def read_rows(path):
    if not path.is_file(): return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

def make_video(out, attempted):
    # Fill non-rendered positions with clearly marked ORIGINAL-only previews.
    # These are not candidate renders and never counted as successful frames.
    cap=cv2.VideoCapture(str(VIDEO)); fps=float(cap.get(cv2.CAP_PROP_FPS))
    if not np.isfinite(fps) or fps<=0: fps=30.; fps_source='preview default 30'
    else: fps_source='input video metadata'
    for f in sorted(FRAMES):
        ok,bgr=cap.read()
        p=out/'frames'/f'frame_{f:05d}.png'
        if p.exists(): continue
        rgb=cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB) if ok else np.zeros((768,432,3),np.uint8)
        row=attempted.get(f)
        label='SKIPPED - INPUT ONLY' if row else 'MISSING - INPUT ONLY'
        if not ok: label='NO DECODED FRAME'
        preview(f,[rgb,rgb,rgb],label,out/'frames')
    cap.release()
    video=out/'comparison.mp4'
    ff=shutil.which('ffmpeg')
    if ff:
        cmd=[ff,'-y','-loglevel','error','-framerate',str(fps),'-start_number','0','-i',str(out/'frames/frame_%05d.png'),
             '-frames:v',str(len(FRAMES)),'-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(video)]
        res=subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,text=True)
        if res.returncode:
            (out/'video_encode_error.txt').write_text(res.stdout,encoding='utf-8')
            if video.exists(): video.unlink()
    if not video.is_file():
        writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'mp4v'),fps,(1296,812))
        if writer.isOpened():
            for f in sorted(FRAMES):
                im=cv2.imread(str(out/'frames'/f'frame_{f:05d}.png'))
                assert im is not None
                writer.write(im)
            writer.release()
        else: writer.release()
    return str(video) if video.is_file() and video.stat().st_size>0 else None, fps, fps_source

def count_decodable_prefix(video, limit):
    cap=cv2.VideoCapture(str(video))
    assert cap.isOpened(), f'Cannot open input video: {video}'
    try:
        n=0
        while n<limit:
            ok,im=cap.read()
            if not ok or im is None: break
            n+=1
        return n
    finally:
        cap.release()

def function_fingerprint(source_text,names):
    tree=ast.parse(source_text)
    out={n.name:ast.dump(n,include_attributes=False) for n in tree.body
         if isinstance(n,ast.FunctionDef) and n.name in names}
    assert set(out)==set(names), f'Missing functions: {set(names)-set(out)}'
    return out

# Exact pure A1/B1 implementation in an isolated namespace.
HEM_SOURCE='CFG = dict(min_gap_pixels=16, min_component_pixels=4, max_depth_ratio=.12,\n           max_depth_pixels=24, min_source_alpha=.98, min_source_visible=.90,\n           source_inset=2, guard_buffer=2, feather_pixels=1.5)\n\ndef eq(a,b,label):\n    assert np.array_equal(a,b),f\'Parity failed: {label}\'\n\ndef count(m):\n    return int(np.count_nonzero(m))\n\ndef torso(pose,shape):\n    p=np.asarray(pose)[:,:2].astype(np.float64)\n    assert len(p)>=25 and np.isfinite(p[[11,12,23,24]]).all(),\'Invalid pose\'\n    shoulder=(p[11]+p[12])/2\n    hip=(p[23]+p[24])/2\n    b=np.column_stack((p[12]-p[11],hip-shoulder))\n    assert np.linalg.norm(b[:,0])>=5 and np.linalg.norm(b[:,1])>=5 and np.linalg.cond(b)<30,\'Invalid torso basis\'\n    yy,xx=np.mgrid[:shape[0],:shape[1]]\n    inv=np.linalg.inv(b)\n    x=inv[0,0]*(xx-shoulder[0])+inv[0,1]*(yy-shoulder[1])\n    y=inv[1,0]*(xx-shoulder[0])+inv[1,1]*(yy-shoulder[1])\n    return shoulder,b,x,y\n\ndef composite(rgb, warped, protect):\n    # Original premultiplied RGBA convention, verified against frozen captures.\n    keep = 1 - np.clip(protect, 0, 1)\n    alpha = (warped[...,3]*keep).clip(0,1)\n    result = warped[...,:3]*keep[...,None] + rgb.astype(np.float32)/255*(1-alpha[...,None])\n    return (result.clip(0,1)*255).round().astype(np.uint8), alpha\n\ndef dilate(mask, radius):\n    k=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,2*radius+1))\n    return cv2.dilate(mask.astype(np.uint8),k).astype(bool)\n\ndef remove_small(mask, n):\n    _, lab, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)\n    keep = stats[:,cv2.CC_STAT_AREA]>=n\n    keep[0]=False\n    return keep[lab]\n\ndef validate(d,m):\n    valid=d[\'valid\'].astype(bool); labels=d[\'semantic_labels\']; raw=d[\'warped\'][...,3]\n    assert d[\'rgb\'].shape==(*valid.shape,3) and d[\'warped\'].shape==(*valid.shape,4)\n    assert np.isfinite(d[\'warped\']).all() and raw.min()>=-1e-6 and raw.max()<=1+1e-6\n    assert np.isfinite(d[\'candidate_protection\']).all()\n    assert d[\'candidate_protection\'].min()>=-1e-6 and d[\'candidate_protection\'].max()<=1+1e-6\n    assert np.all(d[\'warped\'][...,:3]>=-1e-6)\n    assert np.all(d[\'warped\'][...,:3]<=raw[...,None]+2e-5),\'Expected premultiplied RGB\'\n    _,_,x,y=torso(d[\'pose\'],valid.shape)\n    proxy=(labels==4)&valid&(np.abs(x)<=.65)&(y>=.70)&(y<=1.15)\n    eq(m[\'proxy\'],proxy,\'prior hem ROI\')\n    assert all(m[k].shape==valid.shape and m[k].dtype==bool for k in [\'proxy\',\'shirt\',\'pants\',\'uncertain\',\'potential_gap\',\'boundary\'])\n    assert not (m[\'shirt\']&m[\'pants\']).any()\n    assert not ((m[\'shirt\']|m[\'pants\'])&m[\'uncertain\']).any()\n    eq(m[\'shirt\']|m[\'pants\']|m[\'uncertain\'],proxy,\'mask partition\')\n    gap=m[\'shirt\']&(raw<.95)&(d[\'candidate_alpha\']<.95)&(d[\'candidate_protection\']<=.10)&~d[\'candidate_core\'].astype(bool)\n    eq(gap,m[\'potential_gap\'],\'prior potential gap\')\n    eq(d[\'candidate_core\'],d[\'core\']&~d[\'restore_mask\'],\'frozen core\')\n    assert not (d[\'restore_mask\']&(d[\'hard_core\']|d[\'head_fallback\'])).any()\n    rgb,a=composite(d[\'rgb\'],d[\'warped\'],d[\'candidate_protection\'])\n    eq(rgb,d[\'candidate_rgb\'],\'frozen RGB\')\n    eq(a,d[\'candidate_alpha\'],\'frozen alpha\')\n    rgb,a=composite(d[\'rgb\'],d[\'warped\'],d[\'protection\'])\n    eq(rgb,d[\'baseline_rgb\'],\'baseline RGB\')\n    eq(a,d[\'visible_alpha\'],\'baseline alpha\')\n\ndef extend(d,m,cfg=CFG):\n    """Find opaque texture upstream along body axis. Add coverage only in gap.\n    Never pull texture across uncertain, lower-garment or protected pixels.\n    Keeps already rendered pixels unchanged outside the explicitly approved gap.\n    """\n    valid=d[\'valid\'].astype(bool); labels=d[\'semantic_labels\']; conf=d[\'conf\']\n    raw=d[\'warped\'][...,3]; p=d[\'candidate_protection\']; a=d[\'candidate_alpha\']\n    gap=m[\'potential_gap\']; h,w=valid.shape\n    _,basis,_,_=torso(d[\'pose\'],valid.shape)\n    body_len=float(np.linalg.norm(basis[:,1])); direction=basis[:,1]/body_len\n    max_depth=min(cfg[\'max_depth_pixels\'],int(np.floor(cfg[\'max_depth_ratio\']*body_len)))\n    # Freeze even the original (pre-hand-policy) core and all geometric hand zones.\n    # This preserves existing hand-policy changes, and prevents any additional\n    # changes inside a previously protected region.\n    frozen=(d[\'core\']|d[\'candidate_core\']|d[\'hard_core\']|d[\'head_fallback\']|\n            d[\'arm_fallback\']|d[\'hand\']|d[\'hand_zone\']|d[\'restore_mask\']|~valid)\n    risk=(frozen|(labels!=4)|(conf[...,1]>=.32)|(conf[...,2]>=.25)|\n          (conf[...,3]>=.18)|(conf[...,5]>=.40))\n    guard=dilate(risk,cfg[\'guard_buffer\'])\n    allowed=m[\'shirt\']&~guard&(p<=.10)\n    eligible=gap&allowed\n    reachable=np.zeros_like(gap); accepted=np.zeros_like(gap)\n    source_x=np.full(gap.shape,-1,np.int32); source_y=source_x.copy()\n    depth=np.zeros(gap.shape,np.int32)\n    reason=\'CANDIDATE_FOR_VISUAL_REVIEW\'\n    if not gap.any(): reason=\'NO_TARGET_CONTROL\'\n    elif count(gap)<cfg[\'min_gap_pixels\']: reason=\'SMALL_GAP_NOOP\'\n    elif not eligible.any(): reason=\'ALL_GAPS_GUARDED\'\n    elif max_depth<=cfg[\'source_inset\']: reason=\'TORSO_TOO_SMALL\'\n    else:\n        ys,xs=np.where(eligible)\n        active=np.ones(len(xs),bool)\n        # Search upward along the pose torso axis in native pixel coordinates.\n        # Each sampled point must remain inside the approved shirt corridor.\n        for k in range(1,max_depth-cfg[\'source_inset\']+1):\n            ids=np.flatnonzero(active)\n            if not len(ids): break\n            tx=np.rint(xs[ids]-k*direction[0]).astype(int)\n            ty=np.rint(ys[ids]-k*direction[1]).astype(int)\n            inside=(tx>=0)&(tx<w)&(ty>=0)&(ty<h)\n            active[ids[~inside]]=False\n            ids,tx,ty=ids[inside],tx[inside],ty[inside]\n            if not len(ids): continue\n            ok=allowed[ty,tx]\n            active[ids[~ok]]=False\n            ids,tx,ty=ids[ok],tx[ok],ty[ok]\n            if not len(ids): continue\n            opaque=(raw[ty,tx]>=cfg[\'min_source_alpha\'])&(a[ty,tx]>=cfg[\'min_source_visible\'])\n            ids=ids[opaque]\n            if not len(ids): continue\n            # Sample a short distance farther into opaque cloth, checking the\n            # intervening points as well. Avoid pulling a fringe or seam pixel.\n            good=np.ones(len(ids),bool)\n            for j in range(1,cfg[\'source_inset\']+1):\n                sx=np.rint(xs[ids]-(k+j)*direction[0]).astype(int)\n                sy=np.rint(ys[ids]-(k+j)*direction[1]).astype(int)\n                inside=(sx>=0)&(sx<w)&(sy>=0)&(sy<h)\n                safe_x=np.clip(sx,0,w-1); safe_y=np.clip(sy,0,h-1)\n                good &= inside&allowed[safe_y,safe_x]&(raw[safe_y,safe_x]>=cfg[\'min_source_alpha\'])&(a[safe_y,safe_x]>=cfg[\'min_source_visible\'])\n            # Once an opaque edge is found, do not search farther through a failed inset.\n            active[ids]=False\n            ids,sx,sy=ids[good],sx[good],sy[good]\n            if not len(ids): continue\n            dy,dx=ys[ids],xs[ids]\n            reachable[dy,dx]=True\n            source_x[dy,dx]=sx; source_y[dy,dx]=sy\n            depth[dy,dx]=k+cfg[\'source_inset\']\n        accepted=remove_small(reachable,cfg[\'min_component_pixels\'])\n        if not accepted.any(): reason=\'NO_CONTIGUOUS_SAFE_EXTENSION\'\n    # Feather only within accepted pixels, not outside the allowed region.\n    distance=cv2.distanceTransform(accepted.astype(np.uint8),cv2.DIST_L2,5)\n    weight=np.minimum(distance/cfg[\'feather_pixels\'],1).astype(np.float32)\n    delta=np.zeros_like(raw)\n    delta[accepted]=(1-raw[accepted])*weight[accepted]\n    warped=d[\'warped\'].copy()\n    yy,xx=np.where(accepted)\n    if len(xx):\n        src=d[\'warped\'][source_y[yy,xx],source_x[yy,xx]]\n        color=np.clip(src[:,:3]/np.maximum(src[:,3:4],1e-8),0,1)\n        warped[yy,xx,:3]+=color*delta[yy,xx,None]\n        warped[yy,xx,3]+=delta[yy,xx]\n    result,alpha=composite(d[\'rgb\'],warped,p)\n    changed=np.any(result!=d[\'candidate_rgb\'],axis=-1)\n    rgba_changed=np.any(warped!=d[\'warped\'],axis=-1)\n    # Review-only band: uncertainty close to predicted shirt and raw support.\n    # This is NOT permission to expand onto these pixels.\n    uncertain_near=m[\'uncertain\']&(a<.95)&(raw<.95)&dilate(m[\'shirt\'],5)&dilate(raw>=.5,5)\n    checks={\n        \'accepted_outside_gap\':count(accepted&~gap),\n        \'rgba_changed_outside_accepted\':count(rgba_changed&~accepted),\n        \'rgb_changed_outside_accepted\':count(changed&~accepted),\n        \'changed_pants\':count(rgba_changed&m[\'pants\']),\n        \'changed_uncertain\':count(rgba_changed&m[\'uncertain\']),\n        \'changed_guard\':count(rgba_changed&guard),\n        \'changed_original_core\':count(rgba_changed&d[\'core\']),\n        \'changed_hand_zone\':count(rgba_changed&d[\'hand_zone\']),\n        \'changed_head\':count(rgba_changed&d[\'head_fallback\']),\n        \'changed_previous_restore\':count(rgba_changed&d[\'restore_mask\']),\n        \'changed_nonclothes\':count(rgba_changed&(labels!=4)),\n        \'changed_invalid\':count(rgba_changed&~valid),\n        \'alpha_changed_outside_accepted\':count((alpha!=a)&~accepted),\n        \'alpha_decreased\':count(alpha+1e-6<a),\n        \'candidate_core_violation\':count(np.any(result!=d[\'rgb\'],axis=-1)&d[\'candidate_core\']),\n    }\n    assert np.isfinite(warped).all() and np.isfinite(alpha).all()\n    assert warped[...,3].min()>=-1e-6 and warped[...,3].max()<=1+1e-6\n    assert np.all(warped[...,:3]<=warped[...,3,None]+2e-5),\'Premultiplication violation\'\n    assert all(v==0 for v in checks.values()),checks\n    before_mass=float(np.sum((1-a)[gap],dtype=np.float64))\n    after_mass=float(np.sum((1-alpha)[gap],dtype=np.float64))\n    assert after_mass<=before_mass+1e-5\n    row=dict(status=reason,gap_pixels=count(gap),eligible_pixels=count(eligible),\n             blocked_by_guard_pixels=count(gap&~allowed),reachable_pixels=count(reachable),\n             extended_pixels=count(accepted),rgb_changed_pixels=count(changed),\n             remaining_below_095_pixels=count(gap&(alpha<.95)),\n             raw_alpha_gain=float(np.sum((warped[...,3]-raw)[gap],dtype=np.float64)),\n             visible_alpha_gain=before_mass-after_mass,deficit_before=before_mass,deficit_after=after_mass,\n             deficit_reduction_percent=100*(before_mass-after_mass)/before_mass if before_mass>0 else None,\n             uncertain_near_gap_proxy=count(uncertain_near),\n             max_allowed_depth_px=max_depth,max_used_depth_px=int(depth[accepted].max()) if accepted.any() else 0,\n             guard_pass=True,**checks)\n    layers=dict(result_rgb=result,warped_new=warped,visible_alpha_new=alpha,extension_mask=accepted,\n                changed_mask=changed,eligible_mask=eligible,reachable_mask=reachable,guard_mask=guard,\n                remaining_gap=gap&(alpha<.95),uncertain_near_gap=uncertain_near,source_x=source_x,source_y=source_y,source_depth=depth)\n    return row,layers\n\nMASK_CFG = dict(seed_separation_min=18., seed_agreement_min=.78, min_seed_pixels=60,\n           score_min=.22, edge_score_min=.15, central_support_min=.45,\n           boundary_band=.022, min_clothes_score=.60, min_margin=.20,\n           x_min=-.65,x_max=.65,y_min=.30,y_max=1.32,nx=131,ny=205,\n           search_y_min=.47,search_y_max=1.14, strip_rows=7,\n           max_step=5, smooth_penalty=.018)\n\ndef lab_rgb(rgb):\n    return cv2.cvtColor(rgb.astype(np.float32)/255.,cv2.COLOR_RGB2LAB)\n\ndef color_scores(lab,upper,lower):\n    # A perceptual color-space heuristic; these scores are not probabilities.\n    weight=np.array([.85,1.,1.],dtype=np.float32)\n    du=np.linalg.norm((lab-upper)*weight,axis=-1)\n    dl=np.linalg.norm((lab-lower)*weight,axis=-1)\n    return (dl-du)/np.maximum(du+dl,1e-6),du,dl\n\ndef boundary_dp(score,support,xs,ys,cfg):\n    """Smooth boundary in pose coordinates with local color-transition evidence."""\n    idx=np.flatnonzero((ys>=cfg[\'search_y_min\'])&(ys<=cfg[\'search_y_max\']))\n    nr,nc=len(idx),len(xs)\n    strip=cfg[\'strip_rows\']\n    costs=np.zeros((nr,nc),np.float64)\n    evidence=np.zeros((nr,nc),bool)\n    v=support.astype(np.float64)\n    val=np.where(support,score,0.)\n    for k,r in enumerate(idx):\n        top=slice(max(0,r-strip),max(0,r-1))\n        bottom=slice(r+2,min(len(ys),r+strip+1))\n        ct=v[top].sum(0);cb=v[bottom].sum(0)\n        above=val[top].sum(0)/np.maximum(ct,1)\n        below=val[bottom].sum(0)/np.maximum(cb,1)\n        evidence[k]=(ct>=3)&(cb>=3)&(above>=cfg[\'edge_score_min\'])&(below<=-cfg[\'edge_score_min\'])\n        # Penalize shirt-like pixels below the split and pants-like above it.\n        wrong_top=np.maximum(-val[:r+1],0).sum(0)\n        wrong_bottom=np.maximum(val[r+1:],0).sum(0)\n        total=v.sum(0)\n        global_cost=(wrong_top+wrong_bottom)/np.maximum(total,1)\n        contrast=(np.clip(above,0,1)+np.clip(-below,0,1))/2\n        costs[k]=global_cost+.35*(1-contrast)+.35*(~evidence[k])\n    dp=costs[:,0].copy()\n    parents=np.zeros((nc,nr),np.int32)\n    for j in range(1,nc):\n        new=np.full(nr,np.inf)\n        for k in range(nr):\n            lo=max(0,k-cfg[\'max_step\']);hi=min(nr,k+cfg[\'max_step\']+1)\n            opts=dp[lo:hi]+cfg[\'smooth_penalty\']*np.abs(np.arange(lo,hi)-k)\n            z=lo+int(np.argmin(opts));parents[j,k]=z\n            new[k]=costs[k,j]+opts[z-lo]\n        dp=new\n    path=np.zeros(nc,np.int32);path[-1]=int(np.argmin(dp))\n    for j in range(nc-1,0,-1):path[j-1]=parents[j,path[j]]\n    supported=evidence[path,np.arange(nc)]&(path>1)&(path<nr-2)\n    return ys[idx[path]],supported\n\ndef separate(d,cfg=MASK_CFG):\n    rgb=d[\'rgb\'];valid=d[\'valid\'].astype(bool);labels=d[\'semantic_labels\']\n    conf=d[\'conf\'];hard=d[\'hard_core\'].astype(bool);head=d[\'head_fallback\'].astype(bool)\n    hand=d[\'hand\'].astype(bool)\n    shoulder,b,x,y=torso(d[\'pose\'],valid.shape)\n    proxy=(labels==4)&valid&(np.abs(x)<=.65)&(y>=.70)&(y<=1.15)\n    safe_sem=(labels==4)&valid&~hard&~head&~hand\n    # Confidence gates are diagnostic, not calibrated probabilities.\n    margin=conf[...,4]-np.max(conf[...,[0,1,2,3,5]],axis=-1)\n    safe_sem &= (conf[...,4]>=cfg[\'min_clothes_score\'])&(margin>=cfg[\'min_margin\'])\n    xs=np.linspace(cfg[\'x_min\'],cfg[\'x_max\'],cfg[\'nx\'])\n    ys=np.linspace(cfg[\'y_min\'],cfg[\'y_max\'],cfg[\'ny\'])\n    gx,gy=np.meshgrid(xs,ys)\n    mx=(shoulder[0]+b[0,0]*gx+b[0,1]*gy).astype(np.float32)\n    my=(shoulder[1]+b[1,0]*gx+b[1,1]*gy).astype(np.float32)\n    lab=lab_rgb(rgb)\n    glab=cv2.remap(lab,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_CONSTANT)\n    gs=cv2.remap(safe_sem.astype(np.uint8),mx,my,cv2.INTER_NEAREST,borderMode=cv2.BORDER_CONSTANT).astype(bool)\n    # Only central torso seeds. The lower seed is deliberately below the hip.\n    u_seed=gs&(np.abs(gx)<=.40)&(gy>=.35)&(gy<=.53)\n    l_seed=gs&(np.abs(gx)<=.40)&(gy>=1.15)&(gy<=1.28)\n    meta=dict(status=\'ABSTAIN\',reason=\'\',upper_seed_samples=count(u_seed),lower_seed_samples=count(l_seed),\n              seed_color_distance=np.nan,upper_seed_agreement=np.nan,lower_seed_agreement=np.nan,\n              central_boundary_support=np.nan)\n    empty=np.zeros_like(proxy)\n    result=dict(proxy=proxy,shirt=empty.copy(),pants=empty.copy(),uncertain=proxy.copy(),\n                potential_gap=empty.copy(),boundary=empty.copy(),upper_seed=empty.copy(),lower_seed=empty.copy())\n    result[\'upper_seed\']=safe_sem&(np.abs(x)<=.40)&(y>=.35)&(y<=.53)\n    result[\'lower_seed\']=safe_sem&(np.abs(x)<=.40)&(y>=1.15)&(y<=1.28)\n    if min(meta[\'upper_seed_samples\'],meta[\'lower_seed_samples\'])<cfg[\'min_seed_pixels\']:\n        meta[\'reason\']=\'INSUFFICIENT_SEEDS\';return result,meta\n    u=np.median(glab[u_seed],axis=0);l=np.median(glab[l_seed],axis=0)\n    distance=float(np.linalg.norm((u-l)*np.array([.85,1.,1.])))\n    gscores,gdu,gdl=color_scores(glab,u,l)\n    ua=float(np.mean(gscores[u_seed]>=cfg[\'score_min\']))\n    la=float(np.mean(gscores[l_seed]<=-cfg[\'score_min\']))\n    meta.update(seed_color_distance=distance,upper_seed_agreement=ua,lower_seed_agreement=la)\n    if distance<cfg[\'seed_separation_min\'] or min(ua,la)<cfg[\'seed_agreement_min\']:\n        meta[\'reason\']=\'AMBIGUOUS_COLOR_SEEDS\';return result,meta\n    curve,cols=boundary_dp(gscores,gs,xs,ys,cfg)\n    central=np.abs(xs)<=.40\n    fraction=float(np.mean(cols[central]));meta[\'central_boundary_support\']=fraction\n    # Map curve back to the actual frame, retaining only locally supported columns.\n    nearest=np.clip(np.rint((x-xs[0])/(xs[1]-xs[0])).astype(np.int32),0,len(xs)-1)\n    yy_curve=np.interp(x.ravel(),xs,curve).reshape(x.shape)\n    local=cols[nearest]&(x>=xs[0])&(x<=xs[-1])\n    result[\'boundary\']=local&(np.abs(y-yy_curve)<.009)&valid\n    if fraction<cfg[\'central_support_min\']:\n        meta[\'reason\']=\'INSUFFICIENT_BOUNDARY_EVIDENCE\';return result,meta\n    score,du,dl=color_scores(lab,u,l)\n    # Use seed-derived color radii to reject unfamiliar colors.\n    ur=max(10.,float(np.quantile(gdu[u_seed],.90))+5.)\n    lr=max(10.,float(np.quantile(gdl[l_seed],.90))+5.)\n    band=cfg[\'boundary_band\']\n    shirt=proxy&safe_sem&local&(y<yy_curve-band)&(score>=cfg[\'score_min\'])&(du<=ur)\n    pants=proxy&safe_sem&local&(y>yy_curve+band)&(score<=-cfg[\'score_min\'])&(dl<=lr)\n    uncertain=proxy&~(shirt|pants)\n    raw=d[\'warped\'][...,3]\n    # Potential gap, not permission to draw. Keep all existing protection.\n    gap=shirt&(raw<.95)&(d[\'candidate_alpha\']<.95)&(d[\'candidate_protection\']<=.10)&~d[\'candidate_core\'].astype(bool)\n    assert not (shirt&pants).any()\n    eq(shirt|pants|uncertain,proxy,\'hem partition\')\n    assert not (gap&~shirt).any()\n    assert not (gap&(hard|head|hand|~valid)).any()\n    result.update(shirt=shirt,pants=pants,uncertain=uncertain,potential_gap=gap)\n    # Return the evidence used by the original partition, without changing it.\n    result.update(curve_y=yy_curve, local_support=local, color_score=score,\n                  upper_distance=du, upper_radius=np.asarray(ur), safe_sem=safe_sem)\n    meta.update(status=\'MASK_CANDIDATE_FOR_REVIEW\',reason=\'\')\n    return result,meta\n\nREFINE = dict(central_x=.48, min_above_boundary_px=.8,\n              max_promotion_distance_px=8, near_existing_shirt_px=5,\n              color_score_min=.45, min_horizontal_support=3,\n              min_component_width_px=4, source_proximity_px=9)\n\nNEW_CFG = dict(CFG, min_gap_pixels=8, feather_pixels=1.0)\n\ndef horizontal_components(mask, x, shoulder_width, min_width):\n    n,lab,stats,_=cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)\n    keep=np.zeros(n,bool)\n    for k in range(1,n):\n        if stats[k,cv2.CC_STAT_AREA]<4:\n            continue\n        xx=x[lab==k]\n        keep[k]=bool((xx.max()-xx.min())*shoulder_width+1>=min_width)\n    return keep[lab]\n\ndef make_masks(d,m,e):\n    valid=d[\'valid\'].astype(bool)\n    raw=d[\'warped\'][...,3]; a=d[\'candidate_alpha\']; p=d[\'candidate_protection\']\n    _,b,x,y=torso(d[\'pose\'],valid.shape)\n    # Signed normal distance from the approximate hem curve, in native pixels.\n    inv=np.linalg.inv(b)\n    normal_scale=1.0/np.linalg.norm(inv[1])\n    above=(e[\'curve_y\']-y)*normal_scale\n    center=(np.abs(x)<=REFINE[\'central_x\'])&e[\'local_support\']\n    # Restrict even the old gap to the central hem, avoiding side stripes.\n    central_gap=m[\'potential_gap\']&center&(above>0)&(above<=24)\n    # Refine only the shirt side of the uncertain boundary; never old pants.\n    # In addition to color, require adjacency to confident shirt and opacity.\n    proposed=(m[\'uncertain\']&center&e[\'safe_sem\']\n              &(above>=REFINE[\'min_above_boundary_px\'])\n              &(above<=REFINE[\'max_promotion_distance_px\'])\n              &(e[\'color_score\']>=REFINE[\'color_score_min\'])\n              &(e[\'upper_distance\']<=e[\'upper_radius\'])\n              &dilate(m[\'shirt\'],REFINE[\'near_existing_shirt_px\'])\n              &dilate(raw>=NEW_CFG[\'min_source_alpha\'],REFINE[\'source_proximity_px\'])\n              &(p<=.10)&~d[\'core\'].astype(bool)&~d[\'candidate_core\'].astype(bool))\n    # Require local support along the shoulder axis to reject isolated pixels.\n    # Remap five neighbor samples along the shoulder axis in native coordinates.\n    h,w=valid.shape\n    yy,xx=np.mgrid[:h,:w].astype(np.float32)\n    unit=b[:,0]/np.linalg.norm(b[:,0]); support=np.zeros_like(raw,np.uint8)\n    # Neighbor color/position evidence is checked without requiring a gap;\n    # already-covered shirt can support a thin one-pixel uncovered stripe.\n    evidence=(center&e[\'safe_sem\']&(above>=REFINE[\'min_above_boundary_px\'])\n              &(above<=REFINE[\'max_promotion_distance_px\']+2)\n              &(e[\'color_score\']>=REFINE[\'color_score_min\'])\n              &(e[\'upper_distance\']<=e[\'upper_radius\'])&~m[\'pants\'])\n    for off in [-2,-1,0,1,2]:\n        support+=cv2.remap(evidence.astype(np.uint8),\n                          (xx+off*unit[0]).astype(np.float32),\n                          (yy+off*unit[1]).astype(np.float32),cv2.INTER_NEAREST,\n                          borderMode=cv2.BORDER_CONSTANT)\n    promoted=proposed&(support>=REFINE[\'min_horizontal_support\'])\n    # Include promoted non-gap pixels for a continuous source-search corridor.\n    promoted_gap=promoted&(raw<.95)&(a<.95)\n    promoted_gap=horizontal_components(promoted_gap,x,float(np.linalg.norm(b[:,0])),\n                                       REFINE[\'min_component_width_px\'])\n    # Do not authorize disconnected rejected deficit pixels as source corridors.\n    promoted=promoted&((raw>=.95)|(a>=.95)|promoted_gap)\n    assert not (promoted&~m[\'uncertain\']).any()\n    assert not (promoted&m[\'pants\']).any()\n    assert not (promoted_gap&~promoted).any()\n    central=dict(m,potential_gap=central_gap)\n    refined=dict(m,shirt=m[\'shirt\']|promoted,uncertain=m[\'uncertain\']&~promoted,\n                 potential_gap=central_gap|promoted_gap)\n    eq(refined[\'shirt\']|refined[\'uncertain\']|refined[\'pants\'],m[\'proxy\'],\'refined partition\')\n    assert not (refined[\'shirt\']&refined[\'uncertain\']).any()\n    return central,refined,promoted,promoted_gap,above\n\ndef audit_candidate(d,m,new_m,old_layers,layers,approved,common_gap):\n    changed=np.any(layers[\'warped_new\']!=d[\'warped\'],axis=-1)\n    rgb_changed=np.any(layers[\'result_rgb\']!=d[\'candidate_rgb\'],axis=-1)\n    assert not (changed&~new_m[\'potential_gap\']).any()\n    assert not (changed&m[\'pants\']).any()\n    assert not (changed&m[\'uncertain\']&~approved).any()\n    assert not (changed&~m[\'shirt\']&~approved).any()\n    assert not (changed&d[\'core\']).any()\n    assert not (changed&d[\'hand_zone\']).any()\n    assert not (changed&d[\'restore_mask\']).any()\n    assert not (changed&~d[\'valid\'].astype(bool)).any()\n    # Compare each candidate to the same frozen input, not sequentially.\n    a0=d[\'candidate_alpha\']; anew=layers[\'visible_alpha_new\']\n    b0=old_layers[\'visible_alpha_new\']\n    mass=lambda a:float((1-a)[common_gap].sum(dtype=np.float64))\n    original=mass(a0); remaining=mass(anew); b0_remaining=mass(b0)\n    return dict(changed_prior_pants=count(changed&m[\'pants\']),\n                changed_prior_uncertain=count(changed&m[\'uncertain\']),\n                changed_prior_uncertain_outside_approved=count(changed&m[\'uncertain\']&~approved),\n                changed_previous_hand_restore=count(changed&d[\'restore_mask\']),\n                changed_outside_new_target=count(changed&~new_m[\'potential_gap\']),\n                rgb_changed_vs_B0=count(np.any(layers[\'result_rgb\']!=old_layers[\'result_rgb\'],axis=-1)),\n                rgb_changed_in_promoted_gap=count(rgb_changed&approved),\n                common_gap_pixels=count(common_gap),common_deficit_before=original,\n                common_deficit_after=remaining,common_deficit_after_B0=b0_remaining,\n                common_alpha_gain=original-remaining,\n                common_gain_vs_B0=b0_remaining-remaining)\n'
hem=types.ModuleType("frozen_hem")
hem.__dict__.update(np=np,cv2=cv2)
exec(compile(HEM_SOURCE,"frozen_A1_B1.py","exec"),hem.__dict__)

def ms(start):
    return (time.perf_counter()-start)*1000


def valid_torso(pose):
    # Only the same geometric prerequisite as A1; D's extra visibility gate
    # is NOT introduced here. Invalid geometry means no hem refinement.
    p=np.asarray(pose)
    if p.ndim!=2 or p.shape[0]<25 or p.shape[1]<2: return False
    p=p[:,:2].astype(np.float64)
    if not np.isfinite(p[[11,12,23,24]]).all():return False
    b=np.column_stack((p[12]-p[11],(p[23]+p[24]-p[11]-p[12])/2))
    return bool(np.linalg.norm(b[:,0])>=5 and np.linalg.norm(b[:,1])>=5 and np.linalg.cond(b)<30)


def process_frame(d, split, composite=hem.composite, *, enable_hand=True, enable_hem=True):
    """Unified per-frame POSTPROCESS API for the verified renderer's live layers.
    d: RGB, premultiplied warped RGBA, base alpha/core/protection, semantic
    confidence and labels, pose/visibility and provenance from protection().
    split: arm, head_near, head_face. All outputs are native-resolution arrays.
    Returns (row, layers). C/D intentionally omitted; no input mutation.
    """
    start=time.perf_counter()
    # Always verify the original baseline and frozen hand policy on this input.
    hrow,hand=frozen_policy(d,split,composite)
    hand_ms=ms(start)
    z=np.zeros_like(d['valid'],dtype=bool)
    dd=dict(d,arm_fallback=split['arm'].astype(bool),
            head_fallback=(split['head_near']|split['head_face']).astype(bool))
    if enable_hand:
        dd.update(candidate_rgb=hand['result_rgb'],candidate_alpha=hand['visible_alpha_new'],
                  candidate_protection=hand['protection_new'],candidate_core=hand['core_new'],restore_mask=hand['restore_mask'])
    else:
        dd.update(candidate_rgb=d['baseline_rgb'],candidate_alpha=d['visible_alpha'],
                  candidate_protection=d['protection'],candidate_core=d['core'],restore_mask=z)
    l=dict(result_rgb=dd['candidate_rgb'],warped_new=d['warped'],visible_alpha_new=dd['candidate_alpha'],
           extension_mask=z,changed_mask=z,proposed_reclassification=z,promoted_gap=z,refined_gap=z)
    m=None; meta={}; hstatus='HEM_DISABLED'; reason=''; mask_ms=0.; refine_ms=0.; guard_ms=0.; gap=0; promoted=0
    if enable_hem:
        t=time.perf_counter()
        if not valid_torso(d['pose']):
            hstatus='ABSTAIN_INVALID_TORSO';reason='A1 torso geometry invalid'
        else:
            m,meta=hem.separate(dd)
            if meta['status']!='MASK_CANDIDATE_FOR_REVIEW':
                hstatus='ABSTAIN_A1';reason=str(meta.get('reason',''))
            else:hstatus='A1_READY'
        mask_ms=ms(t)
        if hstatus=='A1_READY':
            t=time.perf_counter()
            # Validation stays enabled for integration; cost reported separately.
            hem.validate(dd,m)
            guard_ms=ms(t)
            t=time.perf_counter()
            _,refined,approved,pg,_=hem.make_masks(dd,m,m)
            hr,hl=hem.extend(dd,refined,hem.NEW_CFG)
            # Compare to frozen hand, not B0; audit_candidate uses B0 only
            # for comparative metrics, not to authorize a modification.
            audit=hem.audit_candidate(dd,m,refined,l,hl,approved,m['potential_gap']|pg)
            assert audit['changed_prior_pants']==0 and audit['changed_prior_uncertain_outside_approved']==0
            l=dict(hl,proposed_reclassification=approved,promoted_gap=pg,refined_gap=refined['potential_gap'])
            hstatus=hr['status']; gap=hr['gap_pixels']; promoted=count(pg)
            refine_ms=ms(t)
    t=time.perf_counter()
    rgb=l['result_rgb']; alpha=l['visible_alpha_new']; w=l['warped_new']
    hc=dd['candidate_core'].astype(bool); actual=np.any(rgb!=d['rgb'],axis=-1)
    hd=np.any(rgb!=dd['candidate_rgb'],axis=-1); restore=dd['restore_mask']
    # End-to-end invariants independent of incremental B1 audit.
    assert not (actual&hc).any(), 'Final candidate core violation'
    assert not (actual&~d['valid'].astype(bool)).any(), 'Final invalid region changed'
    assert not (actual&(alpha<1e-6)).any(), 'Final RGB outside visible alpha'
    assert not (hd&(d['core']|d['hand_zone']|d['hand']|restore|dd['head_fallback'])).any(), 'Hem modifies frozen regions'
    assert not (hd&~l['extension_mask']).any(), 'Hem RGB outside extension'
    assert not (alpha+1e-6<dd['candidate_alpha']).any(), 'Hem reduced visible alpha'
    check_rgb,check_alpha=composite(d['rgb'],w,dd['candidate_protection'])
    eq(check_rgb,rgb,'final RGB recomposition');eq(check_alpha,alpha,'final alpha recomposition')
    assert np.isfinite(alpha).all() and np.isfinite(w).all()
    assert w[...,3].min()>=-1e-6 and w[...,3].max()<=1+1e-6
    assert np.all(w[...,:3]>=-1e-6) and np.all(w[...,:3]<=w[...,3,None]+2e-5)
    guard_ms+=ms(t)
    row={**{'hand_'+k:hrow[k] for k in HAND_KEYS},
         'hem_status':hstatus,'hem_reason':reason,'hem_gap_pixels':int(gap),'hem_promoted_gap_pixels':int(promoted),
         'hem_rgb_changed_pixels':count(hd),'hem_visible_alpha_gain':float(np.sum(alpha-dd['candidate_alpha'],dtype=np.float64)),
         'total_rgb_changed_vs_baseline':count(np.any(rgb!=d['baseline_rgb'],axis=-1)),
         'hand_ms':hand_ms,'mask_ms':mask_ms,'hem_ms':refine_ms,'guard_ms':guard_ms,
         'postprocess_ms':ms(start),'guard_pass':True}
    l.update(hand_rgb=dd['candidate_rgb'],hand_alpha=dd['candidate_alpha'],protection=dd['candidate_protection'],
             core=hc,restore_mask=restore,a1_mask=m,hand_layers=hand)
    return row,l


def verify_selected(clip,f,d,l,row):
    """Exact parity only on the eight previously saved native frames."""
    if f not in SELECTED[clip]:return False
    stem=f'{clip}_frame_{f:05d}'
    prior=load_npz(B1/'layers'/f'{stem}_BOUNDARY_REFINED.npz')
    ma=load_npz(MASK/'masks'/f'{stem}.npz')
    assert l['a1_mask'] is not None and row['hem_status']!='ABSTAIN_A1'
    for k in ['proxy','shirt','pants','uncertain','potential_gap','boundary','upper_seed','lower_seed']:
        eq(l['a1_mask'][k],ma[k],f'{stem} A1 {k}')
    for k in ['result_rgb','warped_new','visible_alpha_new','extension_mask','changed_mask','proposed_reclassification','promoted_gap','refined_gap']:
        eq(l[k],prior[k],f'{stem} B1 {k}')
    assert row['hem_rgb_changed_pixels']==EXPECTED[clip][f]
    if clip=='pilot':
        p=load_npz(PROV/'captures'/f'frame_{f:05d}_rgb_layers.npz')
        c=load_npz(REF/f'frame_{f:05d}_ARM_SEMANTIC_ANCHORED.npz')
        for k in ['rgb','warped','protection','visible_alpha','baseline_rgb','core','valid','semantic_labels']:
            eq(d[k],p[k],f'{stem} native {k}')
        for k in ['result_rgb','visible_alpha_new','restore_mask','protection_new','core_new']:
            eq(l['hand_layers'][k],c[k],f'{stem} hand {k}')
    else:
        p=load_npz(GEO/'geometry_captures'/f'frame_{f:05d}.npz')
        for k in ['rgb','warped','protection','visible_alpha','baseline_rgb','core','valid','semantic_labels']:
            eq(d[k],p[k],f'{stem} native {k}')
        for lk,pk in [('hand_rgb','candidate_rgb'),('hand_alpha','candidate_alpha'),('restore_mask','restore_mask'),('protection','candidate_protection'),('core','candidate_core')]:
            eq(l[lk],p[pk],f'{stem} hand {lk}')
    return True


def preview(frame, images, label, folder):
    panels=[]
    for title,rgb in zip(('ORIGINAL','BASELINE','UNIFIED: HAND + B1'),images):
        h,w=rgb.shape[:2];scale=min(432/w,768/h)
        nw,nh=max(1,round(w*scale)),max(1,round(h*scale))
        im=cv2.resize(rgb,(nw,nh),interpolation=cv2.INTER_AREA if scale<=1 else cv2.INTER_LINEAR)
        canvas=np.full((812,432,3),20,np.uint8)
        x,y=(432-nw)//2,44+(768-nh)//2
        canvas[y:y+nh,x:x+nw]=cv2.cvtColor(im,cv2.COLOR_RGB2BGR)
        cv2.putText(canvas,title,(8,17),cv2.FONT_HERSHEY_SIMPLEX,.49,(255,255,255),1,cv2.LINE_AA)
        cv2.putText(canvas,f'{frame:03d} | {label}'[:65],(8,35),cv2.FONT_HERSHEY_SIMPLEX,.39,(220,220,220),1,cv2.LINE_AA)
        panels.append(canvas)
    path=folder/f'frame_{frame:05d}.png'
    assert cv2.imwrite(str(path),np.concatenate(panels,axis=1)),path


def on_render(local,prov,split,composite):
    begin=time.perf_counter(); base_ms=(begin-local['_unified_started'])*1000
    f=frame_id(local);d=dict(prov)
    for saved,name in [('rgb','rgb'),('warped','warped'),('protection','p'),('visible_alpha','a'),('core','core'),('hand','hand'),('valid','valid'),('baseline_rgb','out')]:
        d[saved]=local[name]
    d['semantic_labels']=d['conf'].argmax(axis=-1).astype(np.int64)
    row,l=process_frame(d,split,composite)
    # Stop the compute timer before reference reads and preview/CSV writes.
    compute_ms=(time.perf_counter()-local['_unified_started'])*1000
    clip=os.environ['VTON_UNIFIED_CLIP']
    # Exact native RGB/alpha/masks/metrics on the same live layers. Outside timer.
    if f in SELECTED[clip]:
        reference_row,reference_layers=ORIGINAL_PROCESS(d,split,composite)
        exact_equal(discrete_row(reference_row),discrete_row(row),f'{clip} {f} full row')
        exact_equal(reference_layers,l,f'{clip} {f} full layers')
        row['t13_full_exact_parity']=True
        row['t13_reference_postprocess_ms']=float(reference_row['postprocess_ms'])
        row['t13_optimized_postprocess_ms']=float(row['postprocess_ms'])
    # Record existing base-stage timings when exposed by the renderer.
    for key,value in local.get('rec',{}).items():
        if key.endswith('_ms') and isinstance(value,(int,float,np.integer,np.floating)) and np.isfinite(value):
            row['renderer_'+key]=float(value)
    row.update(frame=f,base_to_hook_ms=base_ms,frame_compute_ms=compute_ms,
               selected_reference_checked=f in SELECTED[clip])
    row['selected_exact_parity']=verify_selected(clip,f,d,l,row) if f in SELECTED[clip] else None
    row['width']=int(d['rgb'].shape[1]);row['height']=int(d['rgb'].shape[0])
    append_row('rendered.jsonl',row)
    preview(f,[d['rgb'],d['baseline_rgb'],l['result_rgb']],
            f"hand={row['hand_restored_pixels']} hem={row['hem_rgb_changed_pixels']}",out_dir()/'frames')
    if f in SELECTED[clip]:
        assert cv2.imwrite(str(out_dir()/'selected_native'/f'frame_{f:05d}.png'),cv2.cvtColor(l['result_rgb'],cv2.COLOR_RGB2BGR))
    if f%10==0 or f==len(FRAMES)-1:
        print(f'UNIFIED {clip} {f+1}/{len(FRAMES)}: compute={compute_ms:.1f} ms | hem={row["hem_status"]}',flush=True)
    # The underlying original renderer still returns baseline. Unified RGB is
    # returned by process_frame() and emitted to the integrated output preview.


def on_finish(local):
    if sys.exc_info()[0] is not None:return
    f=frame_id(local);rec=local.get('rec',{});reason=rec.get('reason')
    append_row('attempted.jsonl',dict(frame=f,rendered=bool(rec.get('rendered',False)),status=str(rec.get('status','UNKNOWN')),reason=None if reason is None else str(reason)))


def instrument_timed(text):
    patched,owner_name=instrument(text)
    tree=ast.parse(patched)
    owners=[node for node in ast.walk(tree) if isinstance(node,ast.FunctionDef) and node.name==owner_name and any(isinstance(a,ast.Import) and any(alias.name=='regression_hook' and alias.asname=='_reg' for alias in a.names) for a in node.body)]
    assert len(owners)==1,'Unexpected instrumented frame function'
    owner=owners[0]
    positions=[i for i,a in enumerate(owner.body) if isinstance(a,ast.Import) and any(alias.name=='regression_hook' and alias.asname=='_reg' for alias in a.names)]
    assert len(positions)==1
    owner.body[positions[0]+1:positions[0]+1]=ast.parse('_unified_started = _reg.time.perf_counter()').body
    ast.fix_missing_locations(tree);result=ast.unparse(tree)+'\n'
    compile(result,SCRIPT,'exec')
    return result,owner_name


def stats(rows,warmup=5):
    # Drop first five rendered frames per clip, not five from the entire run.
    rows=sorted(rows,key=lambda r:r['frame'])[warmup:]
    if not rows:return {'samples':0}
    res={'samples':len(rows),'warmup_rendered_frames_excluded':warmup}
    for k in ['base_to_hook_ms','hand_ms','mask_ms','hem_ms','guard_ms','postprocess_ms','frame_compute_ms']:
        a=np.array([r[k] for r in rows],dtype=float)
        assert np.isfinite(a).all() and (a>=0).all()
        res[k]={'mean':float(a.mean()),'p50':float(np.median(a)),'p95':float(np.percentile(a,95))}
    res['estimated_serial_compute_fps']=1000/res['frame_compute_ms']['mean']
    return res


def preflight():
    source=PROV/'replay'/SCRIPT
    er=REFERENCE_RUN/'regression_summary.json';ir=IND/'independent_summary.json'
    reports=[json.loads(p.read_text()) for p in [er,ir]]
    assert reports[0]['coverage_pass'] and reports[0]['guard_pass'] and reports[0]['pilot_exact_parity']
    assert reports[1]['coverage_pass'] and reports[1]['guard_pass'] and reports[1]['reference_policy_parity']
    assert sha(source)==reports[0]['source_sha256']==reports[1]['source_sha256']
    assert sha(source)=='db510aa477b706407edace3cf16afe406ae8dfed43922ef21648871989bea393','Unexpected source version'
    names={'frozen_policy','build_pose_anchors','kernel','erode','dilate','count','eq'}
    own=Path(__file__).read_text(encoding='utf-8')
    paths=[source,er,ir]
    for folder in [REFERENCE_RUN,IND]:
        hook=folder/'replay/regression_hook.py';cfg=folder/'frozen_config.json'
        assert function_fingerprint(own,names)==function_fingerprint(hook.read_text(),names),'Hand source mismatch'
        assert CONFIG==json.loads(cfg.read_text()),'Hand config mismatch'
        paths.extend([hook,cfg,folder/'rendered_frames.csv'])
    ma=json.loads((MASK/'summary.json').read_text());b1=json.loads((B1/'summary.json').read_text())
    assert ma['prior_hem_parity'] and ma['config']==hem.MASK_CFG
    assert b1['prior_A1_mask_parity'] and b1['prior_B0_exact_parity'] and b1['all_guard_pass']
    assert b1['refinement_config']==hem.REFINE and b1['extension_config']==hem.NEW_CFG
    paths.extend([MASK/'summary.json',B1/'summary.json'])
    for clip,ids in SELECTED.items():
        for f in ids:
            stem=f'{clip}_frame_{f:05d}'
            paths.extend([MASK/'masks'/f'{stem}.npz',B1/'layers'/f'{stem}_BOUNDARY_REFINED.npz'])
            if clip=='pilot':paths.extend([PROV/'captures'/f'frame_{f:05d}_rgb_layers.npz',REF/f'frame_{f:05d}_ARM_SEMANTIC_ANCHORED.npz'])
            else:paths.append(GEO/'geometry_captures'/f'frame_{f:05d}.npz')
    vids={'pilot':RUN/'heldout_input.mp4','independent':Path(reports[1]['video'])}
    assert sha(vids['independent'])==reports[1]['input_sha256'],'Independent input changed'
    assert sha(vids['pilot'])!=sha(vids['independent'])
    paths.extend(vids.values())
    # Check the renderer patch before performing any replay.
    instrument_timed(source.read_text(encoding='utf-8'))
    return source,vids,{str(p):sha(p) for p in paths}


def verify_hand_metrics(clip,rows):
    folder=REFERENCE_RUN if clip=='pilot' else IND
    old=pd.read_csv(folder/'rendered_frames.csv').set_index('frame')
    for r in rows:
        f=r['frame'];assert f in old.index, f'Missing prior hand frame {clip} {f}'
        for key in HAND_KEYS:
            if key not in old.columns:continue
            a=old.loc[f,key];b=r['hand_'+key]
            assert a==b,f'{clip} {f} hand {key}: {a} != {b}'
    return len(rows)==len(old) and set(old.index)=={r['frame'] for r in rows}


def encode_unified_only(preview_path,out):
    # Crop the output pane. Presentation-scaled video, not native pixel data.
    if not preview_path:return None
    ff=shutil.which('ffmpeg');dest=out/'unified_output.mp4'
    if ff:
        p=subprocess.run([ff,'-y','-loglevel','error','-i',preview_path,'-vf','crop=432:768:864:44','-an','-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',str(dest)],capture_output=True,text=True)
        if p.returncode==0 and dest.is_file() and dest.stat().st_size:return str(dest)
    if dest.exists():dest.unlink()
    return None


def run_clip(source,video,clip,n,out):
    global FRAMES,VIDEO
    VIDEO=video;FRAMES=set(range(n))
    assert count_decodable_prefix(video,n)==n,f'{clip} expected {n} decodable frames'
    out.mkdir();(out/'frames').mkdir();(out/'selected_native').mkdir()
    work=out/'replay'
    shutil.copytree(PROV/'replay',work,ignore=shutil.ignore_patterns('__pycache__','*.pyc','T09A_diagnostics'))
    shutil.copy2(Path(__file__).resolve(),work/'regression_hook.py')
    patched,owner=instrument_timed(source.read_text(encoding='utf-8').replace(str(PROV),str(out)))
    (work/SCRIPT).write_text(patched,encoding='utf-8')
    print(f'CPU integrated replay: {clip}, {n} frames, hook={owner}',flush=True)
    env=os.environ.copy();env.update(CUDA_VISIBLE_DEVICES='',VTON_REG_OUT=str(out),VTON_REG_FRAME_COUNT=str(n),VTON_UNIFIED_CLIP=clip)
    cmd=[sys.executable,'-u',str(work/SCRIPT),'--root',str(work),'--video',str(video),'--clips',f'0:{n}','--stride','1','--max-side','768']
    log=out/'replay.log';t=time.perf_counter()
    with log.open('w',encoding='utf-8') as fp:
        proc=subprocess.Popen(cmd,cwd=str(work),env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',bufsize=1)
        for line in proc.stdout:
            fp.write(line);fp.flush()
            if line.startswith('UNIFIED '):print(line,end='',flush=True)
        rc=proc.wait()
    wall=time.perf_counter()-t
    if rc!=0:
        print('\n'.join(log.read_text(errors='replace').splitlines()[-70:]),flush=True)
        raise RuntimeError(f'{clip} replay failed: {log}')
    a=read_rows(out/'attempted.jsonl');r=read_rows(out/'rendered.jsonl')
    aids=[i['frame'] for i in a];rids=[i['frame'] for i in r]
    assert len(aids)==len(set(aids)) and len(rids)==len(set(rids)),'Duplicate frames'
    assert set(rids)=={i['frame'] for i in a if i['rendered']},'Hook/render status mismatch'
    coverage=set(aids)==FRAMES
    pd.DataFrame(a).sort_values('frame').to_csv(out/'attempted_frames.csv',index=False) if a else None
    pd.DataFrame(r).sort_values('frame').to_csv(out/'unified_frame_audit.csv',index=False) if r else None
    exact_frames=sorted(i['frame'] for i in r if i['selected_exact_parity'] is True)
    prior_ok=verify_hand_metrics(clip,r)
    assert exact_frames==SELECTED[clip],f'{clip}: selected exact parity incomplete: {exact_frames}'
    assert prior_ok,f'{clip}: prior hand regression coverage differs'
    assert coverage and len(r)==n,f'{clip}: incomplete render coverage'
    assert all(i['guard_pass'] for i in r)
    preview_path,preview_fps,preview_source=make_video(out,{i['frame']:i for i in a})
    single=encode_unified_only(preview_path,out)
    summary={'clip':clip,'expected_frames':n,'attempted_frames':len(a),'rendered_frames':len(r),'coverage_pass':coverage,'all_guard_pass':all(i['guard_pass'] for i in r),'prior_hand_discrete_metric_parity':prior_ok,'selected_exact_parity_frames':exact_frames,
             'hem_changed_frames':sum(i['hem_rgb_changed_pixels']>0 for i in r),'hem_rgb_changed_pixels':sum(i['hem_rgb_changed_pixels'] for i in r),'hem_status_counts':dict(Counter(i['hem_status'] for i in r)),
             'hand_restored_pixels':sum(i['hand_restored_pixels'] for i in r),'hand_target_pixels':sum(i['hand_target_pixels'] for i in r),'compute_timing':stats(r),'subprocess_wall_seconds_including_io_and_startup':wall,
             'preview_video':preview_path,'unified_preview_video':single,'preview_playback_fps':preview_fps,'preview_fps_source':preview_source}
    (out/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    print(f'CLIP COMPLETE: {clip} | rendered={len(r)} | selected parity={len(exact_frames)} | hem edited frames={summary["hem_changed_frames"]}',flush=True)
    return summary


def self_test():
    h,w=240,220
    pose=np.full((33,2),np.nan,np.float32)
    for k,xy in {11:(60,25),12:(160,25),13:(40,80),14:(180,80),15:(35,140),16:(185,140),17:(35,144),19:(37,145),21:(39,143),18:(185,144),20:(183,145),22:(181,143),23:(60,175),24:(160,175)}.items():pose[k]=xy
    visibility=np.ones(33,np.float32)
    _,_,x,y=hem.torso(pose,(h,w));valid=np.ones((h,w),bool);labels=np.full((h,w),4,np.int64);z=np.zeros((h,w),bool)
    rgb=np.where((y<1.)[...,None],np.array([225,215,201]),np.array([25,24,26])).astype(np.uint8)
    raw=((np.abs(x)<.65)&(y<.98)&(y>.2)).astype(np.float32)
    warped=np.zeros((h,w,4),np.float32);warped[...,3]=raw;warped[...,:3]=raw[...,None]*np.array([.1,.12,.14],np.float32)
    conf=np.zeros((h,w,6),np.float32);conf[...,4]=1
    hard=z.copy();hard[168:181,70:77]=True
    arm=z.copy();arm[80:95,106:117]=True
    head=z.copy();head[57:65,100:120]=True
    core=hard|arm|head;protection=core.astype(np.float32);before=hard.astype(np.float32)
    base,a=hem.composite(rgb,warped,protection)
    d=dict(rgb=rgb,warped=warped,valid=valid,semantic_labels=labels,conf=conf,pose=pose,visibility=visibility,
           core=core,hard_core=hard,fallback=arm|head,protection=protection,baseline_rgb=base,visible_alpha=a,
           protection_before_fallback=before,hand=hard,hand_zone=hard)
    split=dict(arm=arm,head_near=head,head_face=z)
    r,l=process_frame(d,split)
    assert r['hand_restored_pixels']>0 and r['hem_rgb_changed_pixels']>0 and r['guard_pass']
    assert not (l['changed_mask']&(y>=1.)).any()
    assert np.array_equal(l['result_rgb'][hard|head],rgb[hard|head]);assert not (l['changed_mask']&l['restore_mask']).any()
    print('PASS: hand + B1 integrated rendering, hard/head/pants guards',r['hand_restored_pixels'],r['hem_rgb_changed_pixels'])
    r2,l2=process_frame(d,split,enable_hem=False);eq(l2['result_rgb'],l['hand_rgb'],'hem disabled');assert r2['hem_status']=='HEM_DISABLED'
    r3,l3=process_frame(d,split,enable_hand=False,enable_hem=False);eq(l3['result_rgb'],base,'both disabled')
    print('PASS: module toggles and baseline parity')
    uniform=dict(d,rgb=np.full_like(rgb,120));uniform['baseline_rgb'],uniform['visible_alpha']=hem.composite(uniform['rgb'],warped,protection)
    rr,ll=process_frame(uniform,split);assert rr['hem_status']=='ABSTAIN_A1';eq(ll['result_rgb'],ll['hand_rgb'],'ambiguous abstain')
    bad=dict(d,pose=pose.copy());bad['pose'][23:25]=bad['pose'][11:13]
    rr,ll=process_frame(bad,split);assert rr['hem_status']=='ABSTAIN_INVALID_TORSO';eq(ll['result_rgb'],ll['hand_rgb'],'bad torso abstain')
    print('PASS: ambiguous colors and invalid torso fallback')
    # Exercise AST patch against a minimal structural fixture, not the real renderer.
    fixture='''
import numpy as np
def protection(conf,valid,pose,raw):
    fallback=np.zeros_like(raw,dtype=bool)
    fallback |= wrist_guard
    fallback |= (xx > pose[0,0]) & (yy > 0)
    fallback |= expanded_head
    globals()['_T12D4D_PROVENANCE']={}
    return fallback
def process(fid):
    np.savez_compressed('a.npz',rgb=rgb,warped=warped,protection=p,visible_alpha=a,core=core,hand=hand,valid=valid,semantic_labels=labels,baseline_rgb=out)
    rec.update(rendered=True)
    return out
'''
    patched,owner=instrument_timed(fixture);assert owner=='process' and '_unified_started' in patched
    print('PASS: isolated renderer hook and timing instrumentation (fixture)')
    print('SELF_TEST_PASS')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--self-test',action='store_true');args=parser.parse_args()
    if args.self_test:self_test();return
    source,vids,hashes=preflight();print('SOURCE / HAND / A1 / B1 PREFLIGHT: PASS',flush=True)
    prior_hashes=verify_t13_preflight();print('T13-1 AND T12D-6 PREFLIGHT: PASS',flush=True)
    out=OPT_ROOT/datetime.now().strftime('%Y%m%d_%H%M%S_%f');out.mkdir(parents=True,exist_ok=False)
    print('Output directory:',out,flush=True)
    shutil.copy2(Path(__file__).resolve(),out/'T13_2_integrated_exact_optimization.py')
    config=dict(hand=CONFIG,a1=hem.MASK_CFG,b1_refine=hem.REFINE,b1_extend=hem.NEW_CFG,neckline_C_enabled=False,adaptive_D_enabled=False,max_side=768,temporal_smoothing=False)
    (out/'pipeline_config.json').write_text(json.dumps(config,indent=2));(out/'reference_sha256.json').write_text(json.dumps(hashes,indent=2))
    summaries=[run_clip(source,vids[clip],clip,n,out/clip) for clip,n in [('pilot',75),('independent',125)]]
    unchanged=all(sha(Path(p))==v for p,v in hashes.items());assert unchanged,'Prior files changed'
    aggregate=[]
    for s in summaries:
        timings=s['compute_timing'];aggregate.append({'clip':s['clip'],'frames':s['rendered_frames'],'hem_changed_frames':s['hem_changed_frames'],'hem_rgb_changed_pixels':s['hem_rgb_changed_pixels'],'hand_restored_pixels':s['hand_restored_pixels'],'hand_target_pixels':s['hand_target_pixels'],'measured_frames':timings['samples'],'base_mean_ms':timings['base_to_hook_ms']['mean'],'hand_mean_ms':timings['hand_ms']['mean'],'mask_mean_ms':timings['mask_ms']['mean'],'hem_mean_ms':timings['hem_ms']['mean'],'guard_mean_ms':timings['guard_ms']['mean'],'total_mean_ms':timings['frame_compute_ms']['mean'],'total_p95_ms':timings['frame_compute_ms']['p95'],'estimated_serial_compute_fps':timings['estimated_serial_compute_fps']})
    pd.DataFrame(aggregate).to_csv(out/'performance_summary.csv',index=False)
    summary=dict(status='UNIFIED_OFFLINE_REPLAY_COMPLETE_VISUAL_REVIEW_REQUIRED',rendered_frames=sum(s['rendered_frames'] for s in summaries),expected_frames=200,selected_exact_parity_count=sum(len(s['selected_exact_parity_frames']) for s in summaries),all_guard_pass=True,prior_hand_discrete_metric_parity=True,reference_files_unchanged=unchanged,new_inference=True,gpu_requested=False,model_training=False,production_policy_changed=False,neckline_C_enabled=False,adaptive_D_enabled=False,temporal_smoothing_enabled=False,real_time_proven=False,webcam_tested=False,automatic_quality_pass=False,timing_scope='From renderer frame function entry to unified hook completion; includes baseline and guard checks; excludes new preview/reference IO, video decode/encode and network; original renderer internal overhead may remain.',clips=summaries)
    assert all(sha(Path(p))==v for p,v in prior_hashes.items()),'T12D-6/T13-1 reference modified'
    summary=compare_previous(out,summary)
    summary['prior_optimization_references_unchanged']=True
    summary['optimization_changes']=['T13-1 vectorized DP','frame-scoped torso cache','broadcast coordinate grids','channel-wise hem compositing']
    (out/'summary.json').write_text(json.dumps(summary,indent=2,allow_nan=False))
    print('\nPERFORMANCE SUMMARY\n'+pd.DataFrame(aggregate).round(3).to_string(index=False),flush=True)
    print('\nFINAL UNIFIED PIPELINE AUDIT\n'+json.dumps(summary,indent=2,allow_nan=False),flush=True)
    print('Output directory:',out,flush=True);print('T13-2 COMPLETED',flush=True)



# T13-2 exact optimizations. The original functions remain intact for preflight.
from contextlib import contextmanager

BASE_RUN = RUN/'T12D6_unified_pipeline/20261212_092220_583934'
A1_RUN = RUN/'T13_1_exact_a1_optimization/20261212_095405_397090'
OPT_ROOT = RUN/'T13_2_integrated_exact_optimization'
BASE_SHA = '16a0464c0df1ca56abf1b8946f94242e03ca3454c526e8202a66caae68ec05b6'
ORIGINAL_PROCESS = process_frame
ORIGINAL_ANCHORS = build_pose_anchors
ORIGINAL_TORSO = hem.torso
ORIGINAL_COMPOSITE = hem.composite
ORIGINAL_DP = hem.boundary_dp
ORIGINAL_SELF_TEST = self_test

def boundary_dp_fast(score,support,xs,ys,cfg):
    # Cost construction deliberately identical to frozen boundary_dp.
    idx=np.flatnonzero((ys>=cfg['search_y_min'])&(ys<=cfg['search_y_max']))
    nr,nc=len(idx),len(xs)
    strip=cfg['strip_rows']
    costs=np.zeros((nr,nc),np.float64)
    evidence=np.zeros((nr,nc),bool)
    v=support.astype(np.float64)
    val=np.where(support,score,0.)
    for k,r in enumerate(idx):
        top=slice(max(0,r-strip),max(0,r-1))
        bottom=slice(r+2,min(len(ys),r+strip+1))
        ct=v[top].sum(0);cb=v[bottom].sum(0)
        above=val[top].sum(0)/np.maximum(ct,1)
        below=val[bottom].sum(0)/np.maximum(cb,1)
        evidence[k]=(ct>=3)&(cb>=3)&(above>=cfg['edge_score_min'])&(below<=-cfg['edge_score_min'])
        wrong_top=np.maximum(-val[:r+1],0).sum(0)
        wrong_bottom=np.maximum(val[r+1:],0).sum(0)
        total=v.sum(0)
        global_cost=(wrong_top+wrong_bottom)/np.maximum(total,1)
        contrast=(np.clip(above,0,1)+np.clip(-below,0,1))/2
        costs[k]=global_cost+.35*(1-contrast)+.35*(~evidence[k])
    dp=costs[:,0].copy()
    parents=np.zeros((nc,nr),np.int32)
    # Ascending predecessor indices preserve np.argmin's first-minimum tie rule.
    states=np.arange(nr,dtype=np.int64)
    offsets=np.arange(-cfg['max_step'],cfg['max_step']+1,dtype=np.int64)
    prev=states[:,None]+offsets[None,:]
    in_bounds=(prev>=0)&(prev<nr)
    safe=np.clip(prev,0,nr-1)
    penalty=cfg['smooth_penalty']*np.abs(offsets)
    for j in range(1,nc):
        opts=dp[safe]+penalty[None,:]
        opts[~in_bounds]=np.inf
        best=np.argmin(opts,axis=1)
        parents[j]=safe[states,best]
        dp=costs[:,j]+opts[states,best]
    path=np.zeros(nc,np.int32);path[-1]=int(np.argmin(dp))
    for j in range(nc-1,0,-1):path[j-1]=parents[j,path[j]]
    supported=evidence[path,np.arange(nc)]&(path>1)&(path<nr-2)
    return ys[idx[path]],supported

def _fast_anchors(pose, visibility, shape):
    # Frozen from T12D-4D2D-4. Do not tune in this regression.
    h, w = shape
    anchors = np.zeros((h, w), np.uint8)
    eligible = np.zeros((h, w), bool)
    pose = np.asarray(pose)
    if pose.ndim != 2 or pose.shape[0] < 23 or pose.shape[1] < 2:
        return anchors.astype(bool), eligible, 0, 0.
    pose = pose[:, :2]
    visibility = np.asarray(visibility).reshape(-1)
    if visibility.size < 23:
        visibility = np.zeros(len(pose), dtype=np.float32)

    def valid_point(k):
        q = pose[k]
        return bool(np.isfinite(q).all() and 0 <= q[0] < w and 0 <= q[1] < h)

    def point(k):
        q = np.rint(pose[k]).astype(int)
        return int(np.clip(q[0], 0, w-1)), int(np.clip(q[1], 0, h-1))

    def visible(k):
        return bool(valid_point(k) and np.isfinite(visibility[k]) and
                    visibility[k] >= CONFIG['pose_visibility_min'])

    if not (valid_point(11) and valid_point(12)):
        return anchors.astype(bool), eligible, 0, 0.
    sw = float(np.linalg.norm(pose[11]-pose[12]))
    if not np.isfinite(sw) or sw < 5:
        return anchors.astype(bool), eligible, 0, 0.
    yy, xx = np.ogrid[:h, :w]
    distances, reliable_sides = [], []
    for elbow, wrist, fingers in [(13,15,[17,19,21]), (14,16,[18,20,22])]:
        if not valid_point(wrist):
            distances.append(np.full((h,w), np.inf))
            reliable_sides.append(False)
            continue
        wp = point(wrist)
        r = max(3, round(CONFIG['wrist_radius_ratio']*sw))
        fr = max(2, round(CONFIG['finger_radius_ratio']*sw))
        cv2.circle(anchors, wp, r, 1, -1)
        if valid_point(elbow):
            cv2.line(anchors, point(elbow), wp, 1,
                     max(3, round(CONFIG['forearm_width_ratio']*sw)))
        nf = 0
        for k in fingers:
            if not visible(k) or np.linalg.norm(pose[k]-pose[wrist]) > .38*sw:
                continue
            nf += 1
            cv2.circle(anchors, point(k), fr, 1, -1)
            cv2.line(anchors, wp, point(k), 1, 2*fr+1)
        if nf == 0:
            cv2.circle(anchors, wp,
                       max(r, round(CONFIG['uncertain_finger_wrist_ratio']*sw)), 1, -1)
        reliable_sides.append(visible(wrist) and visible(elbow))
        distances.append((xx-pose[wrist,0])**2 + (yy-pose[wrist,1])**2)
    if valid_point(15) and valid_point(16):
        nearest = (distances[1] < distances[0]).astype(np.uint8)
        for i, reliable in enumerate(reliable_sides):
            if reliable:
                eligible |= nearest == i
    return anchors.astype(bool), eligible, int(sum(reliable_sides)), sw

def _fast_torso(pose,shape):
    # Same float64 arithmetic, broadcasting instead of two dense integer grids.
    p=np.asarray(pose)[:,:2].astype(np.float64)
    assert len(p)>=25 and np.isfinite(p[[11,12,23,24]]).all(),'Invalid pose'
    shoulder=(p[11]+p[12])/2
    hip=(p[23]+p[24])/2
    b=np.column_stack((p[12]-p[11],hip-shoulder))
    assert np.linalg.norm(b[:,0])>=5 and np.linalg.norm(b[:,1])>=5 and np.linalg.cond(b)<30,'Invalid torso basis'
    yy,xx=np.ogrid[:shape[0],:shape[1]]
    inv=np.linalg.inv(b)
    x=inv[0,0]*(xx-shoulder[0])+inv[0,1]*(yy-shoulder[1])
    y=inv[1,0]*(xx-shoulder[0])+inv[1,1]*(yy-shoulder[1])
    return shoulder,b,x,y


def _fast_composite(rgb,warped,protect):
    # Same operations and rounding, but use 2-D channel workspaces. No cache
    # of composite results: independent validation still recomputes them.
    if rgb.dtype!=np.uint8 or warped.dtype!=np.float32 or protect.dtype!=np.float32:
        return ORIGINAL_COMPOSITE(rgb,warped,protect)
    keep=1-np.clip(protect,0,1)
    alpha=(warped[...,3]*keep).clip(0,1)
    inv=1-alpha
    out=np.empty_like(rgb)
    for c in range(3):
        color=warped[...,c]*keep+rgb[...,c].astype(np.float32)/255*inv
        out[...,c]=(color.clip(0,1)*255).round().astype(np.uint8)
    return out,alpha


@contextmanager
def exact_kernels():
    # Single-threaded renderer call; temporary replacements are frame-scoped.
    # Torso inputs are read-only by convention in the frozen frame function.
    global build_pose_anchors
    cache={}
    old=(hem.torso,hem.boundary_dp,hem.composite,build_pose_anchors)
    def torso(pose,shape):
        key=(id(pose),tuple(shape))
        if key not in cache:cache[key]=(pose,_fast_torso(pose,shape))
        return cache[key][1]
    hem.torso=torso;hem.boundary_dp=boundary_dp_fast
    hem.composite=_fast_composite;build_pose_anchors=_fast_anchors
    try:yield
    finally:
        hem.torso,hem.boundary_dp,hem.composite,build_pose_anchors=old
        cache.clear()


def optimized_process(d,split,composite=ORIGINAL_COMPOSITE,**kwargs):
    with exact_kernels():
        # Keep the actual renderer compositor for the hand/final guard.
        return ORIGINAL_PROCESS(d,split,composite,**kwargs)


def exact_equal(a,b,label):
    if isinstance(a,dict):
        assert isinstance(b,dict) and a.keys()==b.keys(),label+' keys'
        for k in a:exact_equal(a[k],b[k],label+'.'+str(k))
    elif isinstance(a,np.ndarray):
        assert isinstance(b,np.ndarray) and a.dtype==b.dtype and np.array_equal(a,b,equal_nan=True),label+' array'
    elif isinstance(a,(float,np.floating)) and np.isnan(a):
        assert isinstance(b,(float,np.floating)) and np.isnan(b),label+' nan'
    else:assert a==b,label+' scalar'


def discrete_row(row):
    return {k:v for k,v in row.items() if not k.endswith('_ms')}


def self_test():
    rng=np.random.default_rng(1302)
    for h,w in [(1,1),(17,23),(240,220),(768,432)]:
        rgb=rng.integers(0,256,(h,w,3),dtype=np.uint8)
        p=rng.random((h,w),dtype=np.float32);p[::3]=1;p[1::3]=0
        a=rng.random((h,w),dtype=np.float32);a[::4]=0;a[1::4]=1
        rgba=np.concatenate((rng.random((h,w,3),dtype=np.float32)*a[...,None],a[...,None]),axis=-1)
        for x,y in zip(ORIGINAL_COMPOSITE(rgb,rgba,p),_fast_composite(rgb,rgba,p)):
            exact_equal(x,y,'compositor parity')
    print('PASS: exact channel-wise RGB/alpha composite')
    cfg=hem.MASK_CFG
    xs=np.linspace(cfg['x_min'],cfg['x_max'],cfg['nx']);ys=np.linspace(cfg['y_min'],cfg['y_max'],cfg['ny'])
    for k in range(6):
        s=rng.uniform(-1,1,(len(ys),len(xs))).astype(np.float32) if k else np.zeros((len(ys),len(xs)),np.float32)
        v=rng.random(s.shape)>.2 if k else np.ones(s.shape,bool)
        for c in (cfg,dict(cfg,max_step=0,smooth_penalty=0.),dict(cfg,max_step=2,smooth_penalty=0.)):
            for x,y in zip(ORIGINAL_DP(s,v,xs,ys,c),boundary_dp_fast(s,v,xs,ys,c)):
                exact_equal(x,y,'DP parity')
    print('PASS: 18 DP tests')
    for k in range(20):
        pose=rng.uniform(0,100,(33,2)).astype(np.float32)
        pose[[11,12,23,24]]=[[20,20],[80,25],[25,80],[75,85]]
        visibility=rng.random(33,dtype=np.float32)
        if k%4==0:pose[15]=np.nan
        if k%5==0:pose[16]=np.nan
        for a,b in zip(ORIGINAL_TORSO(pose,(113,119)),_fast_torso(pose,(113,119))):exact_equal(a,b,'torso parity')
        for a,b in zip(ORIGINAL_ANCHORS(pose,visibility,(113,119)),_fast_anchors(pose,visibility,(113,119))):exact_equal(a,b,'anchor parity')
    print('PASS: 20 torso and anchor tests including missing wrists')
    global process_frame
    old=process_frame; collected=[]
    def collect(fn):
        def call(*a,**kw):
            r,l=fn(*a,**kw);collected.append((discrete_row(r),l));return r,l
        return call
    try:
        process_frame=collect(ORIGINAL_PROCESS);ORIGINAL_SELF_TEST();ref=collected.copy();collected.clear()
        process_frame=collect(optimized_process);ORIGINAL_SELF_TEST()
        assert len(ref)==len(collected)
        for i,((r,l),(rr,ll)) in enumerate(zip(ref,collected)):
            exact_equal(r,rr,f'synthetic row {i}');exact_equal(l,ll,f'synthetic layers {i}')
    finally:process_frame=old
    print('PASS: full synthetic postprocess exact parity and all guard checks')


# Both the parent and the renderer subprocess import the same optimized file.
process_frame=optimized_process


def verify_t13_preflight():
    assert sha(BASE_RUN/'T12D_6_unified_pipeline.py')==BASE_SHA,'Frozen base hash mismatch'
    prev=json.loads((BASE_RUN/'summary.json').read_text())
    assert prev['rendered_frames']==200 and prev['selected_exact_parity_count']==8 and prev['all_guard_pass'] and prev['prior_hand_discrete_metric_parity'] and prev['reference_files_unchanged']
    a=json.loads((A1_RUN/'summary.json').read_text())
    assert a['exact_parity_count']==8 and a['all_guard_pass'] and a['reference_files_unchanged'] and a['stage_speedup']>1
    paths=[BASE_RUN/'summary.json',BASE_RUN/'performance_summary.csv',BASE_RUN/'T12D_6_unified_pipeline.py',A1_RUN/'summary.json']
    for clip in SELECTED:paths.append(BASE_RUN/clip/'rendered.jsonl')
    return {str(p):sha(p) for p in paths}


def compare_previous(out,summary):
    prior=pd.read_csv(BASE_RUN/'performance_summary.csv').set_index('clip')
    new=pd.read_csv(out/'performance_summary.csv').set_index('clip')
    result=[]; mismatches=[]; preview_equal=0;preview_available=0
    stage_rows=[]; paired=[]
    for clip in SELECTED:
        old={r['frame']:r for r in read_rows(BASE_RUN/clip/'rendered.jsonl')}
        cur={r['frame']:r for r in read_rows(out/clip/'rendered.jsonl')}
        assert old.keys()==cur.keys(),clip+' frame coverage'
        count_equal=0
        for f,ref in old.items():
            bad=[]
            for key,v in discrete_row(ref).items():
                if key not in cur[f] or cur[f][key]!=v:bad.append(key)
            if bad:mismatches.append(dict(clip=clip,frame=f,keys=bad))
            else:count_equal+=1
            p=BASE_RUN/clip/'frames'/f'frame_{f:05d}.png';q=out/clip/'frames'/f'frame_{f:05d}.png'
            if p.is_file() and q.is_file():
                x=cv2.imread(str(p));y=cv2.imread(str(q))
                if x is not None and y is not None and x.shape==y.shape:
                    preview_available+=1;preview_equal+=int(np.array_equal(x[44:,864:],y[44:,864:]))
        measured=[cur[f] for f in sorted(cur)[5:]]
        for key in sorted({k for r in measured for k in r if k.startswith('renderer_') and k.endswith('_ms')}):
            values=[r[key] for r in measured if key in r]
            stage_rows.append(dict(clip=clip,module=key,samples=len(values),mean_ms=float(np.mean(values)),p95_ms=float(np.percentile(values,95))))
        for f in SELECTED[clip]:
            r=cur[f]
            paired.append(dict(clip=clip,frame=f,exact_parity=r['t13_full_exact_parity'],original_postprocess_ms=r['t13_reference_postprocess_ms'],optimized_postprocess_ms=r['t13_optimized_postprocess_ms']))
        a=prior.loc[clip];b=new.loc[clip]
        result.append(dict(clip=clip,frames=len(cur),discrete_metric_parity_frames=count_equal,
            prior_compute_ms=float(a.total_mean_ms),optimized_compute_ms=float(b.total_mean_ms),
            historical_compute_speedup=float(a.total_mean_ms/b.total_mean_ms),
            prior_fps=float(a.estimated_serial_compute_fps),optimized_fps=float(b.estimated_serial_compute_fps),
            optimized_p95_ms=float(b.total_p95_ms)))
    pd.DataFrame(result).to_csv(out/'optimization_comparison.csv',index=False)
    pd.DataFrame(paired).to_csv(out/'selected_paired_postprocess.csv',index=False)
    pd.DataFrame(stage_rows,columns=['clip','module','samples','mean_ms','p95_ms']).to_csv(out/'renderer_stage_summary.csv',index=False)
    (out/'metric_mismatches.json').write_text(json.dumps(mismatches,indent=2))
    summary.update(discrete_metric_parity_frames=sum(r['discrete_metric_parity_frames'] for r in result),
        preview_pixel_parity_frames=preview_equal,preview_comparable_frames=preview_available,
        all_previous_discrete_metrics_match=not mismatches,
        selected_full_postprocess_parity_count=sum(int(r.get('t13_full_exact_parity',False)) for clip in SELECTED for r in read_rows(out/clip/'rendered.jsonl')),
        historical_benchmark_comparison=result,
        full_pipeline_controlled_speedup_proven=False,
        status='OPTIMIZED_PIPELINE_CANDIDATE' if not mismatches and preview_equal==preview_available else 'REGRESSION_REVIEW_REQUIRED')
    print('\nOPTIMIZATION COMPARISON\n'+pd.DataFrame(result).round(3).to_string(index=False),flush=True)
    print('\nRENDERER STAGE SUMMARY (if available)\n'+pd.DataFrame(stage_rows).round(3).to_string(index=False),flush=True)
    if mismatches:print('Metric mismatch details:',out/'metric_mismatches.json',flush=True)
    return summary


if __name__=='__main__':main()
