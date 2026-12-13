"""T09A: diagnose the T08B V2 geometry/occlusion failures on offline clips.
Uses the frame-34 reference mesh and previously downloaded MediaPipe models.
No SegFormer, GrabCut, diffusion, color correction, or per-frame grid search.
The six-class segmenter is not a garment-specific parser or hair matting model.
Run --self-test to exercise the pure NumPy/OpenCV parts without MediaPipe.
"""
import argparse
import collections
import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
ROOT = Path('/content/drive/MyDrive/Texture_VTON_Lab')
VIDEO = Path('/content/drive/MyDrive/CatVTON_Lab/final_20261209_005445/input/input.mp4')
MODEL_HASH = 'c6748b1253a99067ef71f7e26ca71096cd449baefa8f101900ea23016507e0e0'
CLASSES = ['background', 'hair', 'body-skin', 'face-skin', 'clothes', 'others']

def basis(pose):
    center = (pose[11] + pose[12]) / 2
    horizontal = pose[11] - pose[12]
    vertical = (pose[23] + pose[24]) / 2 - center
    return (center, np.column_stack([horizontal, vertical]))

def gate(pose, vis, world, h, w):
    ids = [0, 11, 12, 13, 14, 15, 16, 23, 24]
    if pose.shape != (33, 2) or not np.isfinite(pose[ids]).all():
        return 'invalid_landmarks'
    if not np.isfinite(vis[ids]).all() or min(vis[ids]) < 0.55:
        return 'low_landmark_visibility'
    if ((pose[ids] < 0) | (pose[ids] >= [w, h])).any():
        return 'upper_body_outside_frame'
    c, b = basis(pose)
    sw, tl = np.linalg.norm(b, axis=0)
    if sw < 30 or tl < 50:
        return 'person_too_small'
    if b[0, 0] <= 0 or b[1, 1] <= 0 or sw / tl < 0.36:
        return 'unsupported_orientation'
    if abs(np.linalg.det(b)) / (sw * tl) < 0.35:
        return 'unstable_body_basis'
    if world is None or not np.isfinite(world[[11, 12]]).all():
        return 'orientation_not_available'
    d = world[11] - world[12]
    xz = np.linalg.norm(d[[0, 2]])
    if xz < 1e-06 or abs(d[0]) / xz < 0.7:
        return 'strong_side_view'
    if pose[0, 1] > c[1] - 0.08 * tl:
        return 'unsupported_head_pose'
    for s, e in [(11, 13), (12, 14)]:
        if pose[e, 1] < pose[s, 1] + 0.1 * tl:
            return 'raised_arm'
    return None

def arm_shift(pose, s, e):
    _, b = basis(pose)
    sw, tl = np.linalg.norm(b, axis=0)
    vertical = b[:, 1] / tl
    arm = pose[e] - pose[s]
    return float(np.clip((arm - vertical * np.dot(arm, vertical)) @ (b[:, 0] / sw) / sw, -0.32, 0.32))

def target_grid(ref_grid, ref_pose, pose):
    rc, rb = basis(ref_pose)
    c, b = basis(pose)
    local = (ref_grid - rc) @ np.linalg.inv(rb).T
    grid = (local @ b.T + c).astype(np.float32)
    for s, e, cols in [(12, 14, [0, 1]), (11, 13, [6, 5])]:
        delta = arm_shift(pose, s, e) - arm_shift(ref_pose, s, e)
        for r, f in [(2, 0.45), (3, 0.55)]:
            for col, weight in zip(cols, [1.0, 0.3]):
                grid[r, col] += delta * f * weight * b[:, 0]
    wrist_local = (pose[[15, 16]] - c) @ np.linalg.inv(b).T
    proximity = np.clip((0.7 - np.abs(wrist_local[:, 0])) / 0.25, 0, 1)
    vertical = np.clip((1.6 - wrist_local[:, 1]) / 0.25, 0, 1) * np.clip((wrist_local[:, 1] - 0.1) / 0.2, 0, 1)
    near = float(np.max(proximity * vertical))
    sw, tl = np.linalg.norm(b, axis=0)
    close = float(np.clip((sw - 85) / 55, 0, 1))
    bw = 1 - 0.1 * close * (1 - near)
    sleeve = 1 - 0.06 * close * (1 - near)
    hem = 0.04 * close * (1 - near)
    loc = (grid - c) @ np.linalg.inv(b).T
    rows = np.array([0, 0, 0.25, 0.65, 1, 1], np.float32)
    sleeve_rows = np.array([0.15, 0.75, 1, 0.5, 0, 0], np.float32)
    sleeve_cols = np.array([1, 0.65, 0.15, 0, 0.15, 0.65, 1], np.float32)
    scale = 1 + (bw - 1) * rows[:, None] + (sleeve - 1) * sleeve_rows[:, None] * sleeve_cols[None, :]
    mid = loc[:, 3:4, 0].copy()
    loc[:, :, 0] = mid + (loc[:, :, 0] - mid) * scale
    loc[:, :, 1] += hem * np.array([0, 0, 0, 0.1, 0.45, 1], np.float32)[:, None]
    return ((loc @ b.T + c).astype(np.float32), dict(body_width=bw, sleeve_width=sleeve, hem_extension=hem, hand_proximity=near))

def warp_texture(tex, src, tris, grid, h, w):
    src = src.reshape(-1, 2)
    dst = grid.reshape(-1, 2)
    if not np.isfinite(dst).all():
        return None
    mx = np.full((h, w), -1, np.float32)
    my = mx.copy()
    for ids in tris:
        s, t = (src[ids], dst[ids])
        a, b, c = t
        d = b - a
        e = c - a
        sd = s[1] - s[0]
        se = s[2] - s[0]
        sa = float(sd[0] * se[1] - sd[1] * se[0])
        ta = float(d[0] * e[1] - d[1] * e[0])
        if abs(ta) < 0.001 or sa * ta <= 0 or abs(sa) < 1e-06:
            return None
        x0 = max(0, int(np.floor(t[:, 0].min())))
        x1 = min(w - 1, int(np.ceil(t[:, 0].max())))
        y0 = max(0, int(np.floor(t[:, 1].min())))
        y1 = min(h - 1, int(np.ceil(t[:, 1].max())))
        if x1 < x0 or y1 < y0:
            continue
        yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1].astype(np.float32)
        u = ((xx - a[0]) * e[1] - (yy - a[1]) * e[0]) / ta
        v = (d[0] * (yy - a[1]) - d[1] * (xx - a[0])) / ta
        ok = (u >= -1e-05) & (v >= -1e-05) & (u + v <= 1.00001)
        mx[y0:y1 + 1, x0:x1 + 1][ok] = (s[0, 0] + u * sd[0] + v * se[0])[ok]
        my[y0:y1 + 1, x0:x1 + 1][ok] = (s[0, 1] + u * sd[1] + v * se[1])[ok]
    return cv2.remap(tex, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)

def roi_box(pose, grid, h, w):
    c, b = basis(pose)
    sw, tl = np.linalg.norm(b, axis=0)
    pts = np.concatenate([grid.reshape(-1, 2), pose[[0, 11, 12, 13, 14, 15, 16, 23, 24]]])
    return (max(0, int(np.floor(pts[:, 0].min() - 0.3 * sw))), max(0, int(np.floor(min(pts[:, 1].min() - 0.1 * tl, pose[0, 1] - 0.48 * tl)))), min(w, int(np.ceil(pts[:, 0].max() + 0.3 * sw)) + 1), min(h, int(np.ceil(pts[:, 1].max() + 0.25 * tl)) + 1))

def segment_roi(segmenter, mp, rgb, box):
    x0, y0, x1, y1 = box
    h, w = rgb.shape[:2]
    crop = np.ascontiguousarray(rgb[y0:y1, x0:x1])
    rh, rw = crop.shape[:2]
    if rh < 20 or rw < 20:
        raise ValueError('Empty/too small segmentation ROI')
    result = segmenter.segment(mp.Image(image_format=mp.ImageFormat.SRGB, data=crop))
    if result.confidence_masks is None or len(result.confidence_masks) != 6:
        raise ValueError('Expected six confidence masks')
    full = np.zeros((h, w, 6), np.float32)
    for i, m in enumerate(result.confidence_masks):
        a = np.asarray(m.numpy_view(), np.float32).copy().squeeze()
        if a.ndim != 2 or not np.isfinite(a).all() or a.min() < -0.0001 or (a.max() > 1.0001):
            raise ValueError('Invalid model confidence values')
        if a.shape != (rh, rw):
            a = cv2.resize(a, (rw, rh), interpolation=cv2.INTER_LINEAR)
        full[y0:y1, x0:x1, i] = a.clip(0, 1)
    valid = np.zeros((h, w), bool)
    valid[y0:y1, x0:x1] = True
    return (full, valid)

def protection(conf, valid, pose, raw, visibility=None):
    """V2: semantic face protection, anatomically limited skin protection.
    The geometry is a support region, never a solid pasted hand mask.
    No color replacement or change to the orientation gate.
    """
    h, w = raw.shape
    c, b = basis(pose)
    sw, tl = np.linalg.norm(b, axis=0)
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    inv = np.linalg.inv(b)
    x = inv[0, 0] * (xx - c[0]) + inv[0, 1] * (yy - c[1])
    y = inv[1, 0] * (xx - c[0]) + inv[1, 1] * (yy - c[1])
    hair = conf[..., 1]
    skin = conf[..., 2]
    face = conf[..., 3]
    clothes = conf[..., 4]
    others = conf[..., 5]
    sleeve_zone = np.zeros((h, w), bool)
    distal_zone = np.zeros((h, w), bool)
    hand_zone = np.zeros((h, w), bool)
    arm_support = np.zeros((h, w), bool)
    pxy = lambda k: tuple(np.rint(pose[k]).astype(int))
    for s, e, r, fingers in [(11, 13, 15, [17, 19, 21]), (12, 14, 16, [18, 20, 22])]:
        d = pose[e] - pose[s]
        norm2 = max(float(d @ d), 1.0)
        proj = ((xx - pose[s, 0]) * d[0] + (yy - pose[s, 1]) * d[1]) / norm2
        distance = np.abs((xx - pose[s, 0]) * d[1] - (yy - pose[s, 1]) * d[0]) / np.sqrt(norm2)
        sleeve_zone |= (proj >= -0.12) & (proj < 0.52) & (distance < 0.19 * sw) & (np.abs(x) > 0.34)
        upper = np.zeros((h, w), np.uint8)
        cv2.line(upper, pxy(s), pxy(e), 1, max(3, round(0.36 * sw)))
        lower = np.zeros((h, w), np.uint8)
        cv2.line(lower, pxy(e), pxy(r), 1, max(3, round(0.32 * sw)))
        hand = np.zeros((h, w), np.uint8)
        cv2.circle(hand, pxy(r), max(3, round(0.25 * sw)), 1, -1)
        for k in fingers:
            if visibility is None or not np.isfinite(visibility[k]) or visibility[k] < 0.45:
                continue
            q = pose[k]
            if not np.isfinite(q).all() or (q < 0).any() or (q >= [w, h]).any():
                continue
            if np.linalg.norm(q - pose[r]) > 0.38 * sw:
                continue
            cv2.line(hand, pxy(r), pxy(k), 1, max(2, round(0.13 * sw)))
        hand_zone |= hand.astype(bool)
        distal_zone |= (lower | hand).astype(bool)
        arm_support |= (upper | lower | hand).astype(bool)
    sleeve_zone &= ~distal_zone
    neck_support = (y < 0.1) & (y > -0.45) & (np.abs(x) < 0.43)
    skin_support = (arm_support | neck_support) & ~sleeve_zone & valid
    skin_dominant = skin >= clothes
    hard_skin = (skin >= 0.55) & skin_dominant & skin_support
    fallback = np.zeros((h, w), dtype=bool)
    fallback_reasons = []
    for r in [15, 16]:
        radius = max(2, 0.085 * sw)
        d2 = (xx - pose[r, 0]) ** 2 + (yy - pose[r, 1]) ** 2
        circle = d2 <= radius ** 2
        uncertain = (circle & (raw > 0.5)).any() and ((skin[circle] >= 0.35) & skin_dominant[circle]).mean() < 0.25
        if uncertain:
            fallback_reasons.append('uncertain_hand_occlusion')
            wrist_guard = d2 <= max(3.0, 0.25 * sw) ** 2
            hand_guard = hand_zone & (d2 <= max(3.0, 0.45 * sw) ** 2)
            forearm_guard = np.zeros((h, w), np.uint8)
            cv2.line(forearm_guard, pxy(r - 2), pxy(r), 1, max(3, round(0.32 * sw)))
            fallback |= wrist_guard | hand_guard | forearm_guard.astype(bool)
            if np.linalg.norm(pose[r] - pose[0]) < 0.6 * sw:
                fallback |= ((xx - pose[0, 0]) / max(3.0, 0.32 * sw)) ** 2 + ((yy - pose[0, 1]) / max(3.0, 0.27 * tl)) ** 2 <= 1.0
    hard_face = (face >= 0.45) & valid
    hard_hair = (hair >= 0.78) & valid
    hard_others = (others >= 0.75) & valid
    core = hard_skin | hard_face | hard_hair | hard_others | ~valid
    smooth = lambda a, lo, hi: np.clip((a - lo) / (hi - lo), 0, 1).astype(np.float32)
    skin_soft = smooth(skin, 0.25, 0.55) * smooth(skin - clothes, -0.1, 0.1) * skin_support
    p = np.maximum.reduce([smooth(hair, 0.32, 0.78), smooth(face, 0.18, 0.45), smooth(others, 0.4, 0.75), skin_soft])
    p[core] = 1.0
    bg = (conf.argmax(axis=-1) == 0) & valid
    distance = cv2.distanceTransform(bg.astype(np.uint8), cv2.DIST_L2, 5)
    far = bg & (distance > max(2.0, 0.065 * sw))
    p = np.maximum(p, np.clip((distance - max(2.0, 0.045 * sw)) / max(1.0, 0.02 * sw), 0, 1) * bg)
    p[far] = 1.0
    head = ((xx - pose[0, 0]) / max(3.0, 0.23 * sw)) ** 2 + ((yy - pose[0, 1]) / max(3.0, 0.18 * tl)) ** 2 <= 1.0
    if (head & (raw > 0.5) & (p < 0.95)).sum() > 4:
        fallback_reasons.append('uncertain_face_overlap')
        expanded_head = ((xx - pose[0, 0]) / max(3.0, 0.32 * sw)) ** 2 + ((yy - pose[0, 1]) / max(3.0, 0.27 * tl)) ** 2 <= 1.0
        fallback |= expanded_head
    if fallback_reasons:
        fallback &= valid.astype(bool)
        p_before = p.copy()
        p[fallback] = 1.0
        core |= fallback
        raw_mass = float(raw.sum())
        visible_mass = float((raw * (1 - p)).sum())
        added_protection_mass = float((raw * np.maximum(p - p_before, 0)).sum())
        visible_ratio = visible_mass / max(raw_mass, 1e-06)
        fallback_ratio = added_protection_mass / max(raw_mass, 1e-06)
        rejected = raw_mass <= 0 or visible_ratio < 0.45 or fallback_ratio > 0.4
        print('T12D3C_EVENT', {'reasons': fallback_reasons, 'fallback_pixels': int(fallback.sum()), 'visible_ratio': visible_ratio, 'fallback_ratio': fallback_ratio, 'rejected': bool(rejected)}, flush=True)
        if rejected:
            return (None, None, None, 'local_fallback_low_coverage')
    globals()['_T12D4D_PROVENANCE'] = {'hard_skin': hard_skin.copy(), 'hard_face': hard_face.copy(), 'hard_hair': hard_hair.copy(), 'hard_others': hard_others.copy(), 'hard_invalid': (~valid).copy(), 'hard_core': (hard_skin | hard_face | hard_hair | hard_others | ~valid).copy(), 'fallback': fallback.copy(), 'fallback_reasons': np.asarray(fallback_reasons, dtype='U64'), 'protection_before_fallback': p_before.copy() if fallback_reasons else p.copy(), 'hand_zone': hand_zone.copy(), 'arm_support': arm_support.copy(), 'distal_zone': distal_zone.copy(), 'sleeve_zone': sleeve_zone.copy(), 'skin_support': skin_support.copy(), 'conf': np.asarray(conf).copy(), 'pose': np.asarray(pose).copy(), 'visibility': np.asarray(visibility).copy() if visibility is not None else np.empty(0, dtype=np.float32)}
    return (p.astype(np.float32), core, hand_zone & hard_skin, None)

def composite(rgb, warped, protect):
    keep = 1 - np.clip(protect, 0, 1)
    a = (warped[..., 3] * keep).clip(0, 1)
    result = warped[..., :3] * keep[..., None] + rgb.astype(np.float32) / 255 * (1 - a[..., None])
    return ((result.clip(0, 1) * 255).round().astype(np.uint8), a)
DIAGNOSTIC_FRAMES = {35, 38, 41, 145, 148, 169, 181, 184, 193, 481, 484, 508, 526, 529, 532, 535, 538}

def diagnose_occlusion(rgb, pose, conf, valid, warped, protect, alpha):
    h, w = alpha.shape
    center, b = basis(pose)
    sw, tl = np.linalg.norm(b, axis=0)
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    inv = np.linalg.inv(b)
    x = inv[0, 0] * (xx - center[0]) + inv[0, 1] * (yy - center[1])
    y = inv[1, 0] * (xx - center[0]) + inv[1, 1] * (yy - center[1])
    raw = warped[..., 3].clip(0, 1)
    cls = conf.argmax(axis=-1)
    torso = (np.abs(x) < 0.42) & (y >= 0.1) & (y <= 0.88) & valid
    shirt_proxy = torso & (cls == 4) & (conf[..., 4] >= 0.6)
    geometry_loss = shirt_proxy & (raw < 0.9)
    mask_loss = shirt_proxy & (raw >= 0.9) & (alpha < 0.9)
    missing = shirt_proxy & (alpha < 0.9)
    k = max(3, 2 * round(0.025 * sw) + 1)
    interior = cv2.erode((raw >= 0.95).astype(np.uint8), np.ones((k, k), np.uint8)) > 0
    blocked = interior & (protect >= 0.5)
    by_class = {name: int((blocked & valid & (cls == i)).sum()) for i, name in enumerate(CLASSES)}
    by_class['outside_roi'] = int((blocked & ~valid).sum())
    n = int(shirt_proxy.sum())
    geom_n = int(geometry_loss.sum())
    mask_n = int(mask_loss.sum())
    missing_n = int(missing.sum())
    pct = lambda v: float(100 * v / n) if n else None
    count, _, cc, _ = cv2.connectedComponentsWithStats(missing.astype(np.uint8), connectivity=8)
    largest = int(cc[1:, cv2.CC_STAT_AREA].max()) if count > 1 else 0
    metrics = dict(torso_clothes_proxy_pixels=n, geometry_loss_pixels=geom_n, occlusion_loss_pixels=mask_n, total_uncovered_proxy_pixels=missing_n, geometry_loss_percent=pct(geom_n), occlusion_loss_percent=pct(mask_n), uncovered_proxy_percent=pct(missing_n), largest_uncovered_proxy_component_pixels=largest, raw_interior_blocked_pixels=int(blocked.sum()), raw_interior_blocked_by_predicted_class=by_class, raw_interior_blocked_percent=float(100 * blocked.sum() / max(int(interior.sum()), 1)))
    enough = n >= 100
    severe = bool(enough and pct(missing_n) > 12 and (largest >= max(20, 0.03 * n)))
    metrics['severe_torso_gap_warning'] = severe
    metrics['diagnostic_status'] = 'REVIEW_GAP' if severe else 'REVIEW' if enough else 'INSUFFICIENT_PROXY'
    arrays = dict(raw=raw, alpha=alpha, protect=protect, classes=cls, valid=valid, proxy=shirt_proxy, geometry_loss=geometry_loss, mask_loss=mask_loss, blocked=blocked)
    return (metrics, arrays)

def save_diagnostic(save, fid, rgb, result, warped, arrays):
    from PIL import ImageDraw
    raw = arrays['raw']
    protect = arrays['protect']
    alpha = arrays['alpha']
    cls = arrays['classes']
    valid = arrays['valid']
    colors = np.array([[35, 35, 35], [32, 133, 230], [40, 210, 85], [255, 180, 120], [186, 65, 190], [255, 210, 40]], np.uint8)
    labels = colors[cls].copy()
    labels[~valid] = [85, 85, 85]
    raw_view = (warped[..., :3] + (1 - raw[..., None]) * 0.65).clip(0, 1)
    raw_view = np.rint(raw_view * 255).astype(np.uint8)
    gray = lambda a: np.repeat(np.rint(a.clip(0, 1) * 255).astype(np.uint8)[..., None], 3, axis=2)
    causes = result.copy()
    for mask, color in [(arrays['geometry_loss'], [255, 60, 40]), (arrays['mask_loss'], [0, 225, 255])]:
        causes[mask] = np.rint(0.25 * causes[mask] + 0.75 * np.array(color)).astype(np.uint8)
    blocked = rgb.copy()
    m = arrays['blocked']
    blocked[m] = np.rint(0.25 * rgb[m] + 0.75 * labels[m]).astype(np.uint8)
    support = (raw > 0.03) | arrays['proxy']
    if support.any():
        ys, xs = np.where(support)
        x0 = max(0, int(xs.min()) - 30)
        x1 = min(rgb.shape[1], int(xs.max()) + 31)
        y0 = max(0, int(ys.min()) - 45)
        y1 = min(rgb.shape[0], int(ys.max()) + 31)
    else:
        x0, y0, x1, y1 = (0, 0, rgb.shape[1], rgb.shape[0])
    panels = [('Original', rgb), ('V2 output', result), ('Raw warped texture', raw_view), ('Semantic labels', labels), ('Protection (white = keep original)', gray(protect)), ('Visible garment alpha', gray(alpha)), ('Red: geometry / cyan: mask loss', causes), ('Blocked interior by predicted class', blocked)]
    cell_w = 320
    cell_h = 350
    title_h = 25
    sheet = Image.new('RGB', (4 * cell_w, 2 * cell_h), (245, 245, 245))
    draw = ImageDraw.Draw(sheet)
    for i, (title, img) in enumerate(panels):
        tile = Image.fromarray(img[y0:y1, x0:x1]).copy()
        tile.thumbnail((cell_w - 12, cell_h - title_h - 8), Image.Resampling.LANCZOS)
        bx = i % 4 * cell_w
        by = i // 4 * cell_h
        draw.text((bx + 5, by + 5), title, fill=(20, 20, 20))
        sheet.paste(tile, (bx + (cell_w - tile.width) // 2, by + title_h + (cell_h - title_h - tile.height) // 2))
    sheet.save(save / f'frame_{fid:05d}_diagnostic.png')
    np.savez_compressed(save / f'frame_{fid:05d}_layers.npz', raw_alpha=raw, visible_alpha=alpha, protection=protect, semantic_labels=cls.astype(np.uint8), valid=valid, torso_proxy=arrays['proxy'], geometry_loss=arrays['geometry_loss'], occlusion_loss=arrays['mask_loss'])

def process(rgb, detector, segmenter, mp, timestamp, tex, src, tris, ref_grid, ref_pose, *, fid=None, save=None, safe_preview=False):
    start = time.perf_counter()
    h, w = rgb.shape[:2]
    rec = dict(rendered=False, pose_ms=None, warp_ms=None, segmentation_ms=None, composite_ms=None)

    def skip(reason):
        rec.update(status='SKIPPED', reason=reason, processing_ms=(time.perf_counter() - start) * 1000)
        return (rgb.copy(), rec)
    t = time.perf_counter()
    r = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb)), timestamp)
    rec['pose_ms'] = (time.perf_counter() - t) * 1000
    if not r.pose_landmarks:
        return skip('no_pose')
    landmarks = r.pose_landmarks[0]
    pose = np.array([[p.x * w, p.y * h] for p in landmarks], np.float32)
    vis = np.array([p.visibility if p.visibility is not None else 0.0 for p in landmarks], np.float32)
    world = np.array([[p.x, p.y, p.z] for p in r.pose_world_landmarks[0]], np.float32) if r.pose_world_landmarks else None
    why = gate(pose, vis, world, h, w)
    if why:
        return skip(why)
    t = time.perf_counter()
    grid, params = target_grid(ref_grid, ref_pose, pose)
    warped = warp_texture(tex, src, tris, grid, h, w)
    rec['warp_ms'] = (time.perf_counter() - t) * 1000
    if warped is None:
        return skip('invalid_mesh')
    raw = warped[..., 3]
    if raw.sum() < 100:
        return skip('small_rendered_area')
    box = roi_box(pose, grid, h, w)
    t = time.perf_counter()
    conf, valid = segment_roi(segmenter, mp, rgb, box)
    rec['segmentation_ms'] = (time.perf_counter() - t) * 1000
    t = time.perf_counter()
    p, core, hand, why = protection(conf, valid, pose, raw, vis)
    if why:
        return skip(why)
    out, a = composite(rgb, warped, p)
    rec['composite_ms'] = (time.perf_counter() - t) * 1000
    if a.sum() < 100 or a.sum() / max(float(raw.sum()), 1e-06) < 0.25:
        return skip('insufficient_visible_garment')
    changed = np.any(out != rgb, axis=-1)
    if (changed & core).any() or (changed & (a < 1e-06)).any():
        return skip('protected_pixel_invariant_failed')
    if fid is not None and int(fid) in [35, 38, 41]:
        np.savez_compressed(__import__('pathlib').Path('/content/drive/MyDrive/Texture_VTON_Lab/output/T12D1_heldout_video/1796875462743996530/T12D4D2D_core_provenance/20261211_065054_295460/captures') / __import__('pathlib').Path(Path('/content/drive/MyDrive/Texture_VTON_Lab/output/T12D1_heldout_video/1796875462743996530/T12D4D2D_core_provenance/20261211_065054_295460/captures') / f'frame_{int(fid):05d}_rgb_layers.npz').name, rgb=rgb, warped=warped, protection=p, visible_alpha=a, core=core, hand=hand, valid=valid, semantic_labels=conf.argmax(axis=-1), baseline_rgb=out, **globals()['_T12D4D_PROVENANCE'])
    bg = (conf.argmax(axis=-1) == 0) & valid
    cc, bb = basis(pose)
    yi, xi = np.mgrid[:h, :w].astype(np.float32)
    ib = np.linalg.inv(bb)
    bx = ib[0, 0] * (xi - cc[0]) + ib[0, 1] * (yi - cc[1])
    by = ib[1, 0] * (xi - cc[0]) + ib[1, 1] * (yi - cc[1])
    old_rectangle = (by < 0.015) & (np.abs(bx) < 0.25)
    collar_probe = old_rectangle & valid & (raw > 0.9) & (conf.argmax(axis=-1) == 4)
    rec['legacy_collar_clothes_pixels'] = int(collar_probe.sum())
    rec['legacy_collar_clothes_visible_pixels'] = int((collar_probe & (a > 0.9)).sum())
    rec['legacy_collar_clothes_still_protected_pixels'] = int((collar_probe & (p > 0.5)).sum())
    rec.update(rendered=True, status='RENDERED_REVIEW', reason=None, params=params, visible_alpha_mass=float(a.sum()), protected_core_overlap_pixels=int((core & (raw > 0.5)).sum()), protected_hand_overlap_pixels=int((hand & (raw > 0.5)).sum()), changed_protected_core_pixels=int((changed & core).sum()), changed_outside_alpha_pixels=int((changed & (a < 1e-06)).sum()), background_overlap_proxy_percent=float(a[bg].sum() / max(float(a.sum()), 1e-06) * 100), processing_ms=(time.perf_counter() - start) * 1000)
    dt = time.perf_counter()
    diagnosis, arrays = diagnose_occlusion(rgb, pose, conf, valid, warped, p, a)
    rec.update(diagnosis)
    if save is not None and (fid in DIAGNOSTIC_FRAMES or diagnosis['severe_torso_gap_warning']):
        save_diagnostic(save, fid, rgb, out, warped, arrays)
        rec['diagnostic_file'] = str(save / f'frame_{fid:05d}_diagnostic.png')
    rec['diagnostic_ms'] = (time.perf_counter() - dt) * 1000
    rec['candidate_rendered'] = True
    if safe_preview and diagnosis['severe_torso_gap_warning']:
        rec.update(rendered=False, status='SKIPPED', reason='severe_torso_gap_proxy')
        return (rgb.copy(), rec)
    return (out, rec)

def resize_frame(bgr, max_side):
    h, w = bgr.shape[:2]
    scale = min(1.0, max_side / max(h, w))
    nw = max(2, 2 * round(w * scale / 2))
    nh = max(2, 2 * round(h * scale / 2))
    if (nw, nh) != (w, h):
        bgr = cv2.resize(bgr, (nw, nh), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

def h264_if_available(path):
    ffmpeg = shutil.which('ffmpeg')
    if not ffmpeg:
        return path
    dst = path.with_name(path.stem + '_web.mp4')
    r = subprocess.run([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-i', str(path), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(dst)], capture_output=True)
    if r.returncode == 0 and dst.is_file() and (dst.stat().st_size > 0):
        return dst
    dst.unlink(missing_ok=True)
    print('H264 conversion unavailable; original MP4 retained:', path.name)
    return path

def stats(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return None
    return dict(mean=float(np.mean(vals)), median=float(np.median(vals)), p95=float(np.percentile(vals, 95)))

def summarize(rows):
    rendered = [r for r in rows if r['rendered']]
    n = len(rows)
    mean = stats([r['processing_ms'] for r in rows])
    rs = stats([r['processing_ms'] for r in rendered])
    return dict(sampled_frames=n, rendered_frames=len(rendered), skipped_frames=n - len(rendered), rendered_fraction=len(rendered) / n if n else None, skipped_reasons=dict(collections.Counter((r['reason'] for r in rows if not r['rendered']))), all_sampled_processing_ms=mean, rendered_processing_ms=rs, all_sampled_processing_fps=1000 / mean['mean'] if mean and mean['mean'] > 0 else None, rendered_processing_fps=1000 / rs['mean'] if rs and rs['mean'] > 0 else None, stages_ms={k: stats([r[k] for r in rendered]) for k in ['pose_ms', 'warp_ms', 'segmentation_ms', 'composite_ms']}, render_skip_transitions=sum((a['rendered'] != b['rendered'] for a, b in zip(rows, rows[1:]))), candidate_rendered_frames=sum((bool(r.get('candidate_rendered')) for r in rows)), severe_torso_gap_warning_frames=[r['frame'] for r in rows if r.get('severe_torso_gap_warning')], diagnostics_ms=stats([r.get('diagnostic_ms') for r in rows]), diagnostic_frames=[{k: r.get(k) for k in ['frame', 'diagnostic_status', 'geometry_loss_percent', 'occlusion_loss_percent', 'uncovered_proxy_percent', 'raw_interior_blocked_by_predicted_class', 'diagnostic_file']} for r in rows if r.get('candidate_rendered')])

def run_clip(video, first, last, stride, max_side, mp, pose_options, segmenter, assets, save, safe_preview=False):
    cap = cv2.VideoCapture(str(video))
    assert cap.isOpened(), f'Cannot open {video}'
    fps = float(cap.get(cv2.CAP_PROP_FPS))
    count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if not np.isfinite(fps) or fps <= 0 or first < 0 or (last <= first) or (count > 0 and last > count):
        cap.release()
        raise ValueError(f'Invalid clip {first}:{last}, source fps={fps}, frames={count}')
    name = f'clip_{first:04d}_{last:04d}'
    raw_path = save / f'{name}_result.mp4'
    cmp_path = save / f'{name}_comparison.mp4'
    rw = cw = None
    rows = []
    wall = time.perf_counter()
    last_ts = -1
    try:
        with mp.tasks.vision.PoseLandmarker.create_from_options(pose_options) as detector:
            for fid in range(last):
                ok, bgr = cap.read()
                if not ok:
                    break
                if fid < first or (fid - first) % stride:
                    continue
                rgb = resize_frame(bgr, max_side)
                h, w = rgb.shape[:2]
                if rw is None:
                    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
                    rw = cv2.VideoWriter(str(raw_path), fourcc, fps / stride, (w, h))
                    cw = cv2.VideoWriter(str(cmp_path), fourcc, fps / stride, (2 * w, h))
                    if not rw.isOpened() or not cw.isOpened():
                        raise RuntimeError('MP4 encoder failed')
                ts = max(last_ts + 1, round(fid * 1000 / fps))
                last_ts = ts
                result, rec = process(rgb, detector, segmenter, mp, ts, *assets, fid=fid, save=save, safe_preview=safe_preview)
                rec.update(frame=fid, timestamp_ms=ts)
                rows.append(rec)
                rw.write(cv2.cvtColor(result, cv2.COLOR_RGB2BGR))
                panel = np.concatenate([rgb, result], axis=1).copy()
                cv2.putText(panel, 'ORIGINAL', (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 2, cv2.LINE_AA)
                label = 'TRY-ON / REVIEW' if rec['rendered'] else 'ORIGINAL / SKIPPED'
                cv2.putText(panel, label, (w + 8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.52, (255, 255, 255), 2, cv2.LINE_AA)
                cv2.putText(panel, f'Frame {fid}', (w + 8, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
                if not rec['rendered']:
                    cv2.putText(panel, rec['reason'][:36], (w + 8, 63), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (255, 255, 255), 1, cv2.LINE_AA)
                cw.write(cv2.cvtColor(panel, cv2.COLOR_RGB2BGR))
                print(fid, rec['status'], rec['reason'] or '', f"{rec['processing_ms']:.1f} ms", flush=True)
    finally:
        cap.release()
        if rw is not None:
            rw.release()
        if cw is not None:
            cw.release()
    elapsed = time.perf_counter() - wall
    expected = len(range(first, last, stride))
    if len(rows) != expected:
        raise RuntimeError(f'Incomplete clip: {len(rows)} of {expected} sampled frames')
    for p in (raw_path, cmp_path):
        probe = cv2.VideoCapture(str(p))
        ok, _ = probe.read()
        probe.release()
        assert ok, f'Could not decode written output {p}'
    report = summarize(rows)
    report.update(source_range_start_inclusive=first, source_range_end_exclusive=last, source_fps=fps, playback_fps=fps / stride, sampling_stride=stride, wall_seconds_including_decode_and_write=elapsed, wall_fps=len(rows) / elapsed if elapsed else None, result_file=str(h264_if_available(raw_path)), comparison_file=str(h264_if_available(cmp_path)), frames=rows)
    (save / f'{name}_metrics.json').write_text(json.dumps(report, indent=2))
    return report

def main(root, video, clips, stride, max_side, safe_preview=False):
    import mediapipe as mp
    out = root / 'output'
    pose_path = root / 'models/pose_landmarker_lite.task'
    seg_path = root / 'models/selfie_multiclass_256x256.tflite'
    req = [video, pose_path, seg_path, out / 'garment_texture.png', out / 'frame34_refined_mesh.npz', out / 'frame34_pose_landmarks.npz']
    missing = [str(p) for p in req if not p.is_file()]
    if missing:
        raise FileNotFoundError('Missing saved data:\n' + '\n'.join(missing))
    with seg_path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != MODEL_HASH:
            raise ValueError('Selfie model SHA256 differs from T08A4')
    tex = np.array(Image.open(out / 'garment_texture.png').convert('RGBA'), np.float32) / 255.0
    tex[..., :3] *= tex[..., 3:4]
    with np.load(out / 'frame34_refined_mesh.npz') as d:
        src = d['source_grid'].astype(np.float32)
        grid = d['target_grid'].astype(np.float32)
        tris = d['triangles'].astype(np.int32)
    with np.load(out / 'frame34_pose_landmarks.npz') as d:
        pose = d['xy'].astype(np.float32)
    assert src.shape == grid.shape == (6, 7, 2) and pose.shape == (33, 2) and (tris.shape == (60, 3))
    assert np.isfinite(src).all() and np.isfinite(grid).all() and np.isfinite(pose).all()
    assert abs(np.linalg.det(basis(pose)[1])) > 1e-05 and tex[..., 3].max() > 0.9
    save = out / ('T09A_safe_preview' if safe_preview else 'T09A_diagnostics')
    save.mkdir(parents=True, exist_ok=True)
    pose_options = mp.tasks.vision.PoseLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(pose_path)), running_mode=mp.tasks.vision.RunningMode.VIDEO, num_poses=1, min_pose_detection_confidence=0.5, min_pose_presence_confidence=0.5, min_tracking_confidence=0.5, output_segmentation_masks=False)
    seg_options = mp.tasks.vision.ImageSegmenterOptions(base_options=mp.tasks.BaseOptions(model_asset_path=str(seg_path)), running_mode=mp.tasks.vision.RunningMode.IMAGE, output_category_mask=False, output_confidence_masks=True)
    print('MediaPipe:', mp.__version__, 'Video:', video, 'Stride:', stride, 'Output:', save)
    reports = []
    with mp.tasks.vision.ImageSegmenter.create_from_options(seg_options) as segmenter:
        labels = list(getattr(segmenter, 'labels', []) or [])
        if labels and labels != CLASSES:
            raise ValueError(f'Unexpected class order {labels}')
        for first, last in clips:
            reports.append(run_clip(video, first, last, stride, max_side, mp, pose_options, segmenter, (tex, src, tris, grid, pose), save, safe_preview))
    allrows = [r for clip in reports for r in clip['frames']]
    summary = summarize(allrows)
    summary['render_skip_transitions'] = sum((r['render_skip_transitions'] for r in reports))
    summary.update(method='T09A_v2_failure_attribution', safe_preview=safe_preview, video=str(video), mediapipe_version=mp.__version__, clips=reports, pose_tracking_mode='VIDEO', segmentation_on_each_supported_sample=True, segformer_used=False, grabcut_used=False, hair_matting_used=False, shading_used=False, texture_recoloring=False, diffusion_used=False, visual_approval_required=True, automatic_quality_pass=False, real_time_proven=False, notes='Offline sampled clips. Background overlap is a segmentation proxy; six-class model does not separate shirt and pants. Output silent.')
    (save / 'metrics.json').write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: v for k, v in summary.items() if k != 'clips'}, indent=2))
    print('T09A DIAGNOSTICS COMPLETED:', save)

def self_test():
    h, w = (160, 120)
    rgb = np.full((h, w, 3), 180, np.uint8)
    pose = np.zeros((33, 2), np.float32)
    pose[0] = [60, 25]
    pose[11] = [85, 45]
    pose[12] = [35, 45]
    pose[13] = [90, 75]
    pose[14] = [30, 75]
    pose[15] = [67, 101]
    pose[16] = [53, 101]
    pose[23] = [78, 110]
    pose[24] = [42, 110]
    world = np.zeros((33, 3), np.float32)
    world[11, 0] = 0.2
    world[12, 0] = -0.2
    vis = np.ones(33, np.float32)
    assert gate(pose, vis, world, h, w) is None
    vis[15] = 0.1
    assert gate(pose, vis, world, h, w) == 'low_landmark_visibility'
    vis[15] = 1
    reversed_pose = pose.copy()
    reversed_pose[[11, 12]] = reversed_pose[[12, 11]]
    assert gate(reversed_pose, vis, world, h, w) is not None
    x, y = np.meshgrid(np.linspace(0, 39, 7), np.linspace(0, 49, 6))
    src = np.stack([x, y], -1).astype(np.float32)
    grid = src.copy()
    grid[..., 0] += 40
    grid[..., 1] += 45
    tris = []
    for r in range(5):
        for c in range(6):
            i = r * 7 + c
            tris.extend([[i, i + 1, i + 7], [i + 1, i + 8, i + 7]])
    tris = np.array(tris, np.int32)
    tex = np.ones((50, 40, 4), np.float32)
    tex[..., :3] = [0.1, 0.1, 0.1]
    g, _ = target_grid(grid, pose, pose)
    warped = warp_texture(tex, src, tris, g, h, w)
    assert warped is not None
    bad = grid.copy()
    bad[..., 0] *= -1
    assert warp_texture(tex, src, tris, bad, h, w) is None
    conf = np.zeros((h, w, 6), np.float32)
    conf[..., 4] = 1
    valid = np.ones((h, w), bool)
    conf[48:55, 55:65] = [0, 0, 0, 1, 0, 0]
    conf[55:85, 58:61] = [0, 1, 0, 0, 0, 0]
    conf[94:110, 43:77] = [0, 0, 1, 0, 0, 0]
    p, core, hand, why = protection(conf, valid, pose, warped[..., 3])
    assert why is None
    result, a = composite(rgb, warped, p)
    changed = np.any(result != rgb, axis=-1)
    assert not (changed & core).any() and (not (changed & (a < 1e-06)).any()) and changed.any()
    assert np.array_equal(result[core], rgb[core])
    assert np.all(result[a > 0.999] == 26)
    rgb2 = np.full((h, w, 3), 220, np.uint8)
    raw2 = np.zeros((h, w), np.float32)
    raw2[43:126, 38:82] = 1
    conf2 = np.zeros((h, w, 6), np.float32)
    conf2[..., 4] = 1
    conf2[44, 60] = [0, 0, 0, 0, 1, 0]
    conf2[97:104, 63:71] = [0, 0, 1, 0, 0, 0]
    conf2[97:104, 49:57] = [0, 0, 1, 0, 0, 0]
    conf2[120:124, 59:63] = [0, 0, 1, 0, 0, 0]
    conf2[95:108, 61:74] = [0, 0, 1, 0, 0, 0]
    conf2[95:108, 46:60] = [0, 0, 1, 0, 0, 0]
    conf2[48:52, 56:64] = [0, 0, 0, 1, 0, 0]
    prot2, core2, hand2, why2 = protection(conf2, valid, pose, raw2, vis)
    assert why2 is None, why2
    assert prot2[44, 60] == 0, 'V1 collar rectangle persists'
    assert prot2[50, 60] == 1 and prot2[101, 67] == 1, 'Face/hand seed not preserved'
    assert prot2[122, 61] == 0, 'Unrelated skin-like pants patch is retained'
    fake = np.zeros((h, w, 4), np.float32)
    fake[..., 3] = raw2
    fake[..., :3] = 0.1 * raw2[..., None]
    out2, a2 = composite(rgb2, fake, prot2)
    assert np.all(out2[44, 60] == 26) and np.all(out2[101, 67] == 220)
    assert np.all(out2[122, 61] == 26) and np.array_equal(out2[core2], rgb2[core2])
    print('V2 REGRESSION PASSED: collar clothes visible; semantic face and hand preserved; unrelated skin patch rejected')
    print('SELF-TEST PASSED: pose gate, triangle orientation, texture and protected-pixel invariants')
    r = np.zeros((h, w, 4), np.float32)
    r[48:110, 30:90, 3] = 1.0
    r[65:75, 45:55, 3] = 0.0
    r[..., :3] = 0.1 * r[..., 3:4]
    c = np.zeros((h, w, 6), np.float32)
    c[..., 4] = 1.0
    p = np.zeros((h, w), np.float32)
    p[78:88, 60:70] = 1.0
    a = r[..., 3] * (1 - p)
    diag, arr = diagnose_occlusion(rgb, pose, c, valid, r, p, a)
    assert diag['geometry_loss_pixels'] > 0 and diag['occlusion_loss_pixels'] > 0
    assert diag['total_uncovered_proxy_pixels'] == diag['geometry_loss_pixels'] + diag['occlusion_loss_pixels']
    assert not (arr['geometry_loss'] & arr['mask_loss']).any()
    assert diag['raw_interior_blocked_by_predicted_class']['clothes'] > 0
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        result, _ = composite(rgb, r, p)
        save_diagnostic(d, 41, rgb, result, r, arr)
        assert (d / 'frame_00041_diagnostic.png').stat().st_size > 0
        with np.load(d / 'frame_00041_layers.npz') as layers:
            assert layers['raw_alpha'].shape == (h, w)
            assert np.allclose(layers['visible_alpha'], a)
    print('T09A SELF-TEST PASSED: geometry/mask separation, PNG and layer archive')
if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, default=ROOT)
    p.add_argument('--video', type=Path, default=VIDEO)
    p.add_argument('--clips', nargs='+', default=['35:95', '145:205', '481:541'])
    p.add_argument('--stride', type=int, default=3)
    p.add_argument('--max-side', type=int, default=768)
    p.add_argument('--self-test', action='store_true')
    p.add_argument('--safe-preview', action='store_true')
    a = p.parse_args()
    if a.self_test:
        self_test()
    else:
        if a.stride < 1 or a.max_side < 128:
            p.error('Invalid stride/max-side')
        clips = [tuple(map(int, c.split(':'))) for c in a.clips]
        if any((len(c) != 2 for c in clips)):
            p.error('Expected start:end for each clip')
        main(a.root, a.video, clips, a.stride, a.max_side, a.safe_preview)
