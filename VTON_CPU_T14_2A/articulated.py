"""Articulated showroom garments. Coordinates are in the current camera frame."""

import hashlib
import os
import time
from dataclasses import dataclass

import cv2
import numpy as np
from sleeve_mesh import FACES, build_strips, paint_strip


@dataclass
class Garment:
    body: np.ndarray
    sleeves: tuple
    length: float
    short: bool = False
    anchors: tuple = ()
    cuff_at_wrist: bool = False
    mode: str = "replacement"
    forearm_fraction: float = 1.0
    fit: str = "regular"


def split_garment(
    texture, name, length, *, short=None, mode=None, forearm_fraction=1.0, fit="regular"
):
    """Sample opaque fabric inside the torso and sleeves, excluding hanger gaps."""
    h, w = texture.shape[:2]
    alpha = texture[:, :, 3]
    rgb = np.clip(
        texture[:, :, :3] * 255 / np.maximum(alpha[:, :, None], 0.01), 0, 255
    ).astype(np.uint8)
    # Extend fabric into transparent texels before sampling near collars and seams.
    gaps = (alpha < 0.85).astype(np.uint8)
    _, labels = cv2.distanceTransformWithLabels(
        gaps, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL
    )
    rgb = rgb[gaps == 0][labels - 1]
    short = name == "tshirt" if short is None else short
    sleeves, anchors = [], []
    # Outer ninth excludes the hem on these front-facing catalog cutouts.
    for index, side in enumerate((rgb, rgb[:, ::-1])):
        opacity = alpha if index == 0 else alpha[:, ::-1]
        cuff_rows = np.flatnonzero((opacity[:, : max(1, w // 9)] > 0.85).any(axis=1))
        if not len(cuff_rows):
            raise ValueError(f"Missing sleeve edge for {name}")
        cuff = int(cuff_rows[-1]) - max(1, round(0.015 * h))
        if cuff <= 0.18 * h:
            raise ValueError(f"Invalid sleeve length for {name}")
        yy = np.linspace(0.18 * h, cuff, 192, dtype=np.float32)
        rows = opacity[np.rint(yy).astype(int)] > 0.85
        outer = np.argmax(rows, axis=1)
        # Bound each row by its first transparent gap or the torso seam.
        columns = np.arange(w)[None, :]
        gap = np.min(np.where((columns > outer[:, None]) & ~rows, columns, w), axis=1)
        seam = np.interp(yy / h, [0.18, 0.38, 0.8, 1], [0.22, 0.23, 0.20, 0.22]) * w
        available = np.minimum(gap - 1, seam) - outer
        widths = np.interp(yy / h, [0.18, 0.38, 0.8, 1], [0.09, 0.15, 0.14, 0.12]) * w
        span = np.minimum(widths, np.maximum(2, available))
        xx = outer[:, None] + span[:, None] * np.linspace(0.07, 0.96, 48)
        anchors.append(
            np.stack(
                (
                    xx if not index else w - 1 - xx,
                    np.broadcast_to(yy[:, None], xx.shape),
                ),
                axis=-1,
            ).astype(np.float32)
        )
        sleeves.append(
            cv2.remap(
                side,
                xx.astype(np.float32),
                np.broadcast_to(yy[:, None], xx.shape).copy(),
                cv2.INTER_LINEAR,
            )
        )
    bottom = np.flatnonzero(alpha[:, w // 2] > 0.8)
    hem = min(h - 1, int(bottom[-1]) if len(bottom) else h - 1)
    # Use the middle panel only. The outer columns of the rack image are hanging arms.
    # The exposed hanger extends below the generic neck cutout on these fronts.
    neckline = {"rose-boucle": 0.128, "lilac-puffer": 0.106}.get(name, 0.035)
    y = np.linspace(neckline * h, hem, 256, dtype=np.float32)
    half = np.interp(
        y / h, [0, 0.12, 0.34, 0.55, 0.85, 1], [0.11, 0.25, 0.27, 0.23, 0.29, 0.27]
    )
    x = (0.5 + half[:, None] * np.linspace(-1, 1, 192)) * w
    body = cv2.remap(
        rgb,
        x.astype(np.float32),
        np.broadcast_to(y[:, None], x.shape).copy(),
        cv2.INTER_LINEAR,
    )
    if mode is None:
        mode = "layering" if length < 1 else "replacement"
    if (
        mode not in ("layering", "replacement")
        or fit not in ("regular", "oversize")
        or not 0 < forearm_fraction <= 1
    ):
        raise ValueError("Invalid garment coverage profile")
    return Garment(
        body,
        tuple(sleeves),
        length,
        short,
        tuple(anchors),
        not short,
        mode,
        forearm_fraction,
        fit,
    )


@dataclass
class SleeveState:
    status: str = "VALID"
    mode: str = "none"

    def select(self, strips, short, report, confirmed=False):
        complete = len(strips) == (1 if short else 2)
        if not complete:
            self.status = "UNCERTAIN" if self.status == "VALID" else "LOST"
        elif self.status == "LOST":
            self.status = "RECOVERING"
            # Confirm a recovered forearm twice. Never revive rejected geometry.
            if confirmed:
                report.append(("current_arm_confirmed", 0.0))
            elif not short:
                strips = strips[:1]
                report.append(("recovering_forearm", 0.0))
        else:
            self.status = "VALID"
        self.mode = (
            ("short" if short else "long")
            if len(strips) == (1 if short else 2)
            else ("upper_only" if strips else "rejected")
        )
        return strips


class Motion:
    """Smooth subpixel noise, following larger motions without a long moving average."""

    def __init__(
        self, *, enabled=True, min_cutoff=0.35, beta=14.0, derivative_cutoff=1.0
    ):
        self.enabled = enabled
        self.min_cutoff = min_cutoff
        self.beta = beta
        self.derivative_cutoff = derivative_cutoff
        self.reset()

    def reset(self):
        self.direction = {}
        self.direction_gray = {}
        self.direction_stamp = {}
        self.last_gray = None
        self.last_scale = None
        self.sleeves = {k: SleeveState() for k in ("left", "right")}
        self.shape = None
        self.visibility = None
        self.predicted = set()
        self.frame_id = None
        self.tracking = "LOST"
        self.processing_ms = 0
        self.velocity = None
        self.raw = None
        self.signature = None
        self.previous = None
        self.timestamp = 0
        self.session = None

    def update(self, pose, visible, shape, stamp, session, rgb=None):
        self.last_gray = None
        started = time.perf_counter_ns()
        size = np.array(shape[::-1], np.float32)
        current = pose / size
        raw = current.copy()
        velocity = np.zeros_like(current)
        measured = np.where(
            np.isfinite(raw).all(axis=1) & np.isfinite(visible), visible, 0
        )
        dt = stamp - self.timestamp
        self.predicted = set()
        signature = hashlib.sha256(rgb).digest() if rgb is not None else None
        if (
            self.session == session
            and self.previous is not None
            and 0 < dt < 350
            and self.shape == shape
        ):
            delta = current - self.previous
            valid = (measured >= 0.25) & (self.visibility >= 0.25)
            # One Euro in image fractions, seconds and Hz. Preserve the old
            # immediate response once motion reaches the old full-gain speed.
            seconds = dt * 0.001

            def gain(hz):
                k = 2 * np.pi * hz * seconds
                return k / (1 + k)

            rate = (raw[valid] - self.raw[valid]) / seconds
            velocity[valid] = self.velocity[valid] + gain(self.derivative_cutoff) * (
                rate - self.velocity[valid]
            )
            speed = np.linalg.norm(velocity, axis=1)
            weight = gain(self.min_cutoff + self.beta * speed)
            full_speed = 0.52 / (23 * 0.167)
            weight = np.maximum(
                weight,
                np.minimum(1, np.linalg.norm(delta, axis=1) / (seconds * full_speed)),
            )
            if self.enabled and signature and signature == self.signature:
                # Identical input, same tracking interval. Reject tracker noise only.
                error = np.linalg.norm(delta * size, axis=1)
                joints = np.r_[11:17, 23:25]
                weight[:] = error > 2
                # Re-anchor the chain together during tracker acquisition.
                weight[joints] = np.any(valid[joints] & (error[joints] > 2))
            if self.enabled:
                current[valid] -= delta[valid] * (1 - weight[valid, None])
            # Only bridge a brief occlusion, never recursively keep an old arm.
            for wrist in (15, 16):
                elbow = wrist - 2
                old_forearm = self.previous[wrist] - self.previous[elbow]
                observed = current[wrist] - current[elbow]
                # Do not propagate a wrist through a direction change or a jump.
                compatible = np.linalg.norm(
                    delta[elbow] - delta[elbow - 2]
                ) < 0.5 * np.linalg.norm(old_forearm) and (
                    visible[wrist] == 0
                    or np.linalg.norm(observed - old_forearm)
                    < 0.5 * np.linalg.norm(old_forearm)
                )
                if (
                    compatible
                    and visible[wrist] < 0.35
                    # A weak measured wrist must undergo the current-frame
                    # segment support test at its actual location.
                    and (visible[wrist] == 0 or visible[wrist] >= 0.25)
                    and self.visibility[wrist] >= 0.55
                    and self.visibility[elbow] >= 0.45
                    and visible[elbow] >= 0.45
                ):
                    current[wrist] = current[elbow] + old_forearm
                    self.predicted.add(wrist)
                    measured[wrist] = 0
        else:
            self.sleeves = {k: SleeveState() for k in ("left", "right")}
        self.tracking = "TRACKING"
        self.previous = current.copy()
        self.raw = raw
        self.velocity = velocity
        self.raw[measured < 0.25] = 0
        self.velocity[measured < 0.25] = 0
        self.previous[measured < 0.25] = 0
        self.visibility = measured
        self.shape = shape
        self.signature = signature
        self.session = session
        self.timestamp = stamp
        self.processing_ms = (time.perf_counter_ns() - started) * 1e-6
        return current * size


def connected(mask, seed, min_area):
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    keep = np.zeros(len(stats), bool)
    keep[labels[seed]] = True
    keep[0] = False
    return keep[labels] & (stats[:, cv2.CC_STAT_AREA] >= min_area)[labels]


def forearm_seeds(mask, joints, width):
    """Seed only an existing continuous cloth component spanning both banks."""
    vector = joints[1]-joints[0]
    length = np.linalg.norm(vector)
    result = np.zeros_like(mask)
    if length < .35*width:
        return result
    x,y,w,h = cv2.boundingRect(mask.astype(np.uint8))
    if not w:
        return result
    at = np.s_[y:y+h,x:x+w]
    yy,xx = np.ogrid[y:y+h,x:x+w]
    t = ((xx-joints[0,0])*vector[0]+(yy-joints[0,1])*vector[1])/length**2
    narrow = mask[at] & (t>=0) & (t<=1)
    _,labels,stats,_ = cv2.connectedComponentsWithStats(narrow.astype(np.uint8))
    valid = stats[:,cv2.CC_STAT_AREA] >= max(12,int(width**2*.025))
    valid[0] = False
    for bank in (t<=.25,t>=.75):
        valid &= np.bincount(labels[bank],minlength=len(valid)) >= max(8,round(.002*width**2))
    result[at] = valid[labels]
    return result


def projected_support(arm, measured, width, person, cloth):
    """Verify foreshortening on the original fabric before wrist exclusion."""
    length = np.linalg.norm(arm[2]-arm[1])
    if (not 2 <= length < .35*width or not np.isfinite(measured).all()
            or np.max(np.linalg.norm(arm[1:]-measured[1:],axis=1))>2):
        return False
    h,w = person.shape
    x,y = np.rint(np.linspace(arm[1],arm[2],16)).astype(int).T
    if not ((x>=0)&(x<w)&(y>=0)&(y<h)).all():
        return False
    return bool(np.all((person[y,x]>.85) & (cloth[y,x]>.70)))


def cuff_support(arm, measured, width, person, cloth, hand, hard_guard):
    """Verify foreshortened fabric beside a distal hand on this frame."""
    axis = arm[2]-arm[1]
    length = np.linalg.norm(axis)
    if (not 2 <= length < .5*width or not np.isfinite(measured).all()
            or np.max(np.linalg.norm(arm-measured,axis=1))>2):
        return False
    normal = np.array([-axis[1],axis[0]]) / length
    # Stay within the .205-width cuff. Test both sides of the centreline.
    # Sample the band between the .17 wrist guard and .205 cuff edge.
    offsets = np.array([0,-.18,-.19,.18,.19])*width
    samples = np.linspace(arm[1],arm[2],16)[:,None,:]+offsets[None,:,None]*normal
    x,y = np.rint(samples).astype(int).transpose(2,0,1)
    h,w = person.shape
    if not ((x>=0)&(x<w)&(y>=0)&(y<h)).all():
        return False
    fabric = (person[y,x]>.85)&(cloth[y,x]>.70)&~hard_guard[y,x]
    palm = hand[y,x]
    if not (fabric[:8,0] & ~palm[:8,0]).all() or not palm[-1,0]:
        return False
    bands = (fabric[:,1:] & ~palm[:,1:]).all(axis=0)
    return bool(bands[:2].all() or bands[2:].all())


def supported_segment(a, b, support, width, hand=None):
    """Require a continuous visible limb before using a weak landmark."""
    h, w = support.shape
    ok, start, end = cv2.clipLine(
        (0, 0, w, h), tuple(np.rint(a).astype(int)), tuple(np.rint(b).astype(int))
    )
    if not ok or np.linalg.norm(np.subtract(end, start)) < 0.22 * width:
        return False
    xs, ys = np.rint(np.linspace(start, end, 16)).astype(int).T
    samples = support[ys, xs]
    if hand is not None:
        # The wrist protection disk is intentionally absent from limb support.
        # Exclude only its distal intersection, never a gap along the shaft.
        distal = np.linalg.norm(np.column_stack((xs, ys)) - b, axis=1) <= 0.18 * width
        samples = samples[~(distal & hand[ys, xs])]
    return len(samples) >= 10 and np.mean(samples) >= 0.8


def sleeve_diagnostics(debug, traces, protected, foreground, visible, alpha):
    raw = np.zeros_like(visible)
    occlusion = np.zeros_like(visible)
    final = np.zeros_like(alpha)
    counts = {}
    for label, trace in traces.items():
        owned = trace["owner"] == trace["side"]
        hidden = trace["supported"] & ~owned
        kept = owned & foreground & ~protected
        result = alpha * owned * visible
        raw |= trace["raw"]
        occlusion |= hidden
        final += result
        counts[label] = {
            "raw": int(trace["raw"].sum()),
            "edge": int((trace["raw"] & ~trace["supported"]).sum()),
            "torso": int((trace["supported"] & ~trace["painted"]).sum()),
            "other_arm": int((trace["painted"] & ~owned).sum()),
            "background": int((owned & ~foreground).sum()),
            "protection": int((owned & foreground & protected).sum()),
            "fragments": int((kept & ~visible).sum()),
            "final": float(result.sum()),
        }
    debug.update(sleeve_raw=raw, occlusion=occlusion, sleeve_alpha=final, counts=counts)


def bridge_forearm(rgb, conf, person, lower, foreground, blocked, joints, width):
    """Join short, colour-consistent gaps between two visible sleeve patches."""
    axis = joints[1] - joints[0]
    length = np.linalg.norm(axis)
    if length < .35 * width:
        return 0
    region = lower & ~blocked
    # A strong person response can survive an independent cloth dropout.
    uncertain = region & ~foreground & (person >= .35) & ((conf[:,:,4] >= .08) | (person >= .60))
    if not uncertain.any():
        return 0
    x,y,w,h = cv2.boundingRect(region.astype(np.uint8))
    at = np.s_[y:y+h,x:x+w]
    fg = foreground[at]
    fabric = conf[at][:,:,4]
    support = person[at]
    anchors = region[at] & fg
    trusted = anchors & ((support > .9) | ((support >= .7) & (fabric >= .5)))
    if trusted.sum() < max(8, .002 * width**2):
        return 0
    color = np.median(rgb[at][trusted],axis=0)
    matches = cv2.inRange(rgb[at],tuple(color-28),tuple(color+28)) > 0
    original = anchors.copy()
    anchors &= matches
    yy,xx = np.mgrid[y:y+h,x:x+w]
    along = np.rint(((xx-joints[0,0])*axis[0] + (yy-joints[0,1])*axis[1])/length).astype(int)
    # Find populated cross sections along the actual elbow-to-wrist direction.
    bins,counts = np.unique(along[anchors],return_counts=True)
    bins = bins[counts >= max(2,round(width*.045))]
    total = 0
    for i in np.flatnonzero((np.diff(bins)>1) & (np.diff(bins)<=min(.32*width,.42*length))):
        a,b = bins[i:i+2]
        band = (along >= a-2) & (along <= b+2)
        possible = (anchors | (matches & uncertain[at])) & band
        _,labels = cv2.connectedComponents(possible.astype(np.uint8),connectivity=8)
        both = np.intersect1d(labels[anchors & band & (along<=a)],labels[anchors & band & (along>=b)])
        if both.size:
            extra = uncertain[at] & (along>=a) & (along<=b) & np.isin(labels,both) & ~fg
            fg |= extra
            total += int(extra.sum())
    # On two-tone fabric the arm-wide median can exclude both ends of
    # a gap. Require matching trusted patches directly on BOTH banks.
    if (trusted & ~matches).any() and (uncertain[at] & ~fg).any():
        bins,counts = np.unique(along[original],return_counts=True)
        bins = bins[counts >= max(2,round(width*.045))]
        for i in np.flatnonzero((np.diff(bins)>1) & (np.diff(bins)<=min(.32*width,.42*length))):
            a,b = bins[i:i+2]
            near = trusted & (along>=a-2) & (along<=a)
            far = trusted & (along>=b) & (along<=b+2)
            if min(near.sum(),far.sum()) < max(8,round(.002*width**2)):
                continue
            first,last = (np.median(rgb[at][bank],axis=0) for bank in (near,far))
            if np.max(abs(first-last)) > 28:
                continue
            local = cv2.inRange(rgb[at],tuple(np.maximum(first,last)-28),
                                tuple(np.minimum(first,last)+28)) > 0
            gap = uncertain[at] & (along>a) & (along<b)
            _,labels = cv2.connectedComponents((local & (near|far|gap)).astype(np.uint8))
            both = np.intersect1d(labels[near & local],labels[far & local])
            if both.size:
                extra = gap & local & np.isin(labels,both) & ~fg
                fg |= extra
                total += int(extra.sum())
    # A diagonal cut can leave every axial bin populated. Look for short
    # continuous runs between distinct trusted patches on the dominant axis.
    if (uncertain[at] & ~fg).any():
        banks = trusted & (fabric > .70)
        count, labels, stats, _ = cv2.connectedComponentsWithStats(banks.astype(np.uint8))
        if count > 2:
            sizes = stats[:,cv2.CC_STAT_AREA]
            labels[sizes[labels] < max(8,.002*width**2)] = 0
            gap = uncertain[at] & ~fg
            colors = rgb[at].astype(np.int16)
            vertical = abs(axis[1]) > abs(axis[0])
            if vertical:
                gap, labels = gap.T, labels.T
                colors = colors.transpose(1,0,2)
            edges = np.diff(np.pad(gap.astype(np.int8),((0,0),(1,1))),axis=1)
            rows,start = np.where(edges==1)
            end = np.where(edges==-1)[1]
            limit = min(.32*width,.42*length)*max(abs(axis))/length
            valid = (start>0) & (end<gap.shape[1]) & (end-start+1<=limit)
            target = fg.T if vertical else fg
            for r,a,b in zip(rows[valid],start[valid],end[valid]):
                left,right = labels[r,a-1],labels[r,b]
                if left and right and left!=right:
                    # Compare against BOTH banks, even for a minority colour.
                    if np.all(np.ptp(colors[r,a-1:b+1],axis=0)<=28):
                        target[r,a:b] = True
                        total += int(b-a)
    return total


def wrist_boundary(pose, measured, vis, wrist, width, core, rgb, conf, person, blocked,
                   *, allow_lateral=False):
    """Find only the proximal, fabric-supported part of the wrist safety disc."""
    if min(vis[[wrist-4,wrist-2,wrist]]) < .55:
        return None
    radius = max(2, round(.17*width))
    x,y = np.rint(pose[wrist]).astype(int)
    h,w = core.shape
    if not (0 <= x < w and 0 <= y < h):
        return None
    pad = 2*radius
    ys,xs = np.mgrid[max(0,y-pad):min(h,y+pad+1),max(0,x-pad):min(w,x+pad+1)]
    at = ys,xs
    inside = (xs-x)**2 + (ys-y)**2 <= radius**2
    safe = (core[at] == (2 if wrist==16 else -2)) & ~blocked[at]
    # Both the raw and stabilized wrist must place the pixel on the
    # forearm side. Fail closed for foreshortening or a folded-back hand.
    lateral = False
    for points in (pose,) if measured is None else (pose,measured):
        p = points[wrist]
        arm = p - points[wrist-2]
        length = np.linalg.norm(arm)
        if length < .35*width:
            return None
        unit = arm / length
        tips = [points[k]-p for k in (wrist+2,wrist+4,wrist+6)
                if vis[k] >= .55 and .06*width < np.linalg.norm(points[k]-p) < .5*width]
        if len(tips) < 2:
            return None
        forward = [t @ unit for t in tips]
        if min(forward) <= 0:
            # MediaPipe order: pinky, index, thumb. Only tolerate a lateral
            # thumb within the existing two-pixel measurement jitter band.
            if (not allow_lateral or len(tips) != 3 or min(forward[:2]) <= .06*width
                    or forward[2] < -2):
                return None
            lateral = True
        palm = np.mean(tips,axis=0)
        palm /= np.linalg.norm(palm)
        dx,dy = xs-p[0],ys-p[1]
        margin = max(2.,.04*width)
        safe &= (dx*unit[0]+dy*unit[1] < -margin) & (dx*palm[0]+dy*palm[1] < -margin)
        other = points[31-wrist]
        safe &= (xs-other[0])**2 + (ys-other[1])**2 > radius**2
    cloth = conf[at][:,:,4]
    support = person[at]
    if lateral:
        safe &= support >= .60
    seed = safe & ~inside & (cloth > .43) & (support >= .35)
    if seed.sum() < max(8,.002*width**2):
        return None
    color = np.median(rgb[at][seed],axis=0)
    match = cv2.inRange(rgb[at],tuple(color-22),tuple(color+22)) > 0
    path = safe & match & (support >= .35) & (cloth >= .12)
    allowed = inside & connected(path,seed & path,8)
    # A contrasting cuff can be a minority in the full seed window.
    # Require a connected, high-confidence swatch just outside the disc.
    if not allowed.any():
        rim = seed & (support >= .85) & ((xs-x)**2+(ys-y)**2 <= (radius+3)**2)
        minimum = max(8,round(.002*width**2))
        if rim.sum() >= minimum:
            local = np.median(rgb[at][rim],axis=0)
            match = cv2.inRange(rgb[at],tuple(local-22),tuple(local+22)) > 0
            path = safe & match & (support >= .85) & (cloth >= .12)
            anchors = rim & path
            n,labels,stats,_ = cv2.connectedComponentsWithStats(anchors.astype(np.uint8))
            if n>1:
                anchors &= stats[labels,cv2.CC_STAT_AREA] >= minimum
                if anchors.any():
                    allowed = inside & connected(path,anchors,minimum)
    return ys[allowed],xs[allowed]


def extend_cuff(rgb, conf, person, core, foreground, blocked, joints, width):
    """Extend from a visible forearm toward its product cuff in this frame only."""
    axis = joints[1] - joints[0]
    length = np.linalg.norm(axis)
    if length < .35 * width:
        return 0
    x,y,w,h = cv2.boundingRect(core.astype(np.uint8))
    if not w:
        return 0
    at = np.s_[y:y+h,x:x+w]
    fg = foreground[at]
    cloth = conf[at][:,:,4]
    support = person[at]
    yy,xx = np.mgrid[y:y+h,x:x+w]
    u = ((xx-joints[0,0])*axis[0] + (yy-joints[0,1])*axis[1])/length
    safe = core[at] & ~blocked[at] & (u >= 0) & (u <= length)
    # Require semantic evidence from the original image, never a prior repair.
    seed = safe & fg & (cloth > .43) & ((support >= .35) | (cloth >= .60))
    # Estimate reach separately across the sleeve. A surviving edge must
    # not hide a shorter strip in the centre of an oblique cuff.
    lateral = ((yy-joints[0,1])*axis[0] - (xx-joints[0,0])*axis[1])/length
    lanes = np.rint(lateral / max(3.,.07*width)).astype(int)
    uncertain = safe & ~fg & (support >= .35) & (cloth >= .12) & (u >= .4*length)
    total = 0
    for lane in np.unique(lanes[uncertain]):
        strip = lanes == lane
        bins,counts = np.unique(np.floor(u[seed & strip]).astype(int),return_counts=True)
        bins = bins[counts >= 2]
        if len(bins) < 3:
            continue
        end = bins[-1]
        source = seed & strip & (u >= end-.20*width) & (u < end+1)
        if source.sum() < max(8,.002*width**2):
            continue
        band = safe & strip & (u >= end-.20*width) & (u <= end+min(.30*length,.22*width))
        candidate = uncertain & band & (u >= end)
        if not candidate.any():
            continue
        color = np.median(rgb[at][source],axis=0)
        match = cv2.inRange(rgb[at],tuple(color-22),tuple(color+22)) > 0
        path = connected(((band & fg) | candidate) & match,source & match,8)
        extra = candidate & path
        fg |= extra
        total += int(extra.sum())
    return total


def raised_strip(rgb, conf, person, joints, width):
    """Check a poorly segmented raised forearm against paired image edges.

    Work in ROI pixels. Keep the observed wrist height and search laterally
    only. Require a cloth anchor, tracked person and a continuous colour path.
    """
    shoulder, elbow, wrist = joints
    rise = shoulder[1]-wrist[1]
    h,w = rgb.shape[:2]
    if (not np.isfinite(joints).all() or width < 12 or rise < width or not wrist[1] < elbow[1] < shoulder[1]
            or np.linalg.norm(elbow-shoulder) < .25*width
            or not np.all((joints >= 0) & (joints < [w,h]))):
        return None
    x,y = np.rint(np.linspace(elbow,wrist,16)).astype(int).T
    if (x>=w).any() or (y>=h).any() or np.mean(conf[y,x,0] < .62) >= .8:
        return None
    # Search straight lines from shoulder. Each cross section compares
    # the centre with the two flanks, in either contrast polarity.
    ends = np.arange(round(wrist[0]-.65*width),round(wrist[0]+.65*width)+1)
    ends = ends[(ends > .32*width) & (ends < w-.32*width)]
    if not ends.size:
        return None
    t = np.linspace(.28,1,24)[:,None]
    xs = np.rint(shoulder[0]+t*(ends-shoulder[0])).astype(int)
    ys = np.rint(shoulder[1]-t*rise).astype(int)
    if ys.max() >= h:
        return None
    offsets = np.rint(width*np.array([-.28,-.07,0,.07,.28])).astype(int)
    cols = xs[:,:,None]+offsets
    valid = (cols[:,:,0]>=0) & (cols[:,:,-1]<w)
    l,a,c,b,r = rgb[ys[:,:,None],cols.clip(0,w-1)].mean(axis=3).transpose(2,0,1)
    edges = valid & ((l-c)*(r-c)>0) & (np.minimum(abs(l-c),abs(r-c))>=8)
    edges &= (np.maximum(abs(a-c),abs(b-c))<=10)
    cloth = (conf[ys,xs,4]>.43) & (conf[ys,xs,0]<.62)
    score = edges.sum(axis=0) + (edges & cloth).sum(axis=0)
    k = int(score.argmax())
    # Require a run of tracked-person evidence. A mean over the whole
    # line is misleading when the segmenter misses one end of the arm.
    tracked = person[ys[:,0],xs[:,k]] >= .35
    patch_confirmed = False
    # A narrow classifier dropout along the centre need not invalidate
    # the entire strip. Require a consistent patch across three sections.
    if not (tracked[:-2] & tracked[1:-1] & tracked[2:]).any():
        radius = round(.1*width)
        band = xs[:,k,None] + np.arange(-radius,radius+1)
        inside = (band>=0) & (band<w)
        band = band.clip(0,w-1)
        similar = np.max(abs(rgb[ys,band].astype(np.int16)-rgb[ys,xs[:,k,None]]),axis=2)<=14
        patch = inside & similar & (person[ys,band]>=.35)
        tracked = patch.sum(axis=1)>radius
        # Also accept a continuous off-axis patch where BOTH classifiers
        # agree on every sample. A few scattered pixels cannot qualify.
        fabric = patch & (conf[ys,band,4]>.43) & (conf[ys,band,0]<.62)
        run = fabric[:-2] & fabric[1:-1] & fabric[2:]
        patch_confirmed = (run[:,:-2] & run[:,1:-1] & run[:,2:]).any()
    if (edges[:,k].sum()<12 or (edges[:,k] & cloth[:,k]).sum()<4
            or not edges[-6:,k].any() or not edges[:13,k].any()
            or np.max(np.abs(np.diff(c[:,k])))>20
            or not (patch_confirmed or (tracked[:-2] & tracked[1:-1] & tracked[2:]).any())):
        return None
    tip = np.float32([ends[k],wrist[1]])
    mid = (shoulder+tip)*.5
    if (np.linalg.norm(mid-elbow)>.55*width
            or np.linalg.norm(mid-shoulder)>1.65*width):
        return None
    # Only pixels matching their row's centre, connected to original cloth.
    rows = np.arange(round(wrist[1]),round(mid[1])+1)
    centers = np.rint(shoulder[0]+(shoulder[1]-rows)*(tip[0]-shoulder[0])/rise).astype(int)
    region = np.zeros((h,w),bool)
    xx = np.arange(w)
    match = np.max(abs(rgb[rows].astype(np.int16)-rgb[rows,centers,None]),axis=2)<=14
    region[rows] = match & (abs(xx-centers[:,None])<=.14*width)
    return np.float32([shoulder,mid,tip]), region


def recover_sections(rgb, conf, person, core, foreground, blocked, joints, width):
    """Follow broad, connected fabric from either end of this forearm only."""
    axis = joints[1] - joints[0]
    length = np.linalg.norm(axis)
    if length < .35*width:
        return 0
    x,y,w,h = cv2.boundingRect(core.astype(np.uint8))
    if not w:
        return 0
    at = np.s_[y:y+h,x:x+w]
    fg = foreground[at]
    cloth, support = conf[at][:,:,4], person[at]
    safe = core[at] & ~blocked[at]
    evidence = safe & (support >= .60) & (cloth >= .12)
    if not (evidence & ~fg).any():
        return 0
    yy,xx = np.ogrid[y:y+h,x:x+w]
    u = ((xx-joints[0,0])*axis[0]+(yy-joints[0,1])*axis[1])/length
    evidence &= (u>=0) & (u<=length)
    # Neither a prior repair nor a single surviving edge can start a path.
    seed = evidence & fg & (support > .85) & (cloth > .70)
    minimum = max(8,round(.002*width**2))
    if seed.sum() < minimum:
        return 0
    color = np.median(rgb[at][seed],axis=0)
    evidence &= cv2.inRange(rgb[at],tuple(color-22),tuple(color+22)) > 0
    section = np.rint(u).astype(int).clip(0,round(length))
    breadth = max(2,round(.045*width))
    populated = np.bincount(section[evidence],minlength=round(length)+1) >= breadth
    evidence &= populated[section]
    seed &= evidence
    strong = np.bincount(section[seed],minlength=len(populated)) >= breadth
    runs = strong[:-2] & strong[1:-1] & strong[2:]
    strong[:] = False
    for offset in range(3):
        strong[offset:offset+len(runs)] |= runs
    seed &= strong[section]
    anchors = np.flatnonzero(strong)
    if len(anchors) < 3 or seed.sum() < minimum:
        return 0
    # Limit reach to half a forearm from original anchors. A missing
    # cross-section or a protected barrier breaks the path even inside it.
    bins = np.arange(len(populated))
    nearest = np.searchsorted(anchors,bins)
    padded = np.pad(anchors,1,mode="edge")
    distance = np.minimum(abs(bins-padded[nearest]),abs(bins-padded[nearest+1]))
    path = connected(evidence & (distance[section] <= .5*length),seed,minimum)
    extra = path & ~fg
    fg |= extra
    return int(extra.sum())


def recover_fabric(rgb, conf, person, core, foreground, blocked, vis, width, joints):
    """Recover uncertain cloth only on the current limb and its painted core."""
    restored = {}
    for s,side,label in ((11,-1,"left"), (12,1,"right")):
        if min(vis[[s,s+2,s+4]]) < .55:
            continue
        lower = core == 2*side
        if s in joints:
            restored[label] = bridge_forearm(rgb,conf,person,lower,foreground,blocked,joints[s],width)
        candidate = lower & ~foreground & ~blocked & (person >= .65) & (conf[:,:,4] >= .12)
        if not candidate.any():
            continue
        # Require confident original fabric as a colour reference on this arm.
        seed = ((core == side) | lower) & ~blocked & (person > .85) & (conf[:,:,4] > .70)
        if seed.sum() < max(12, .01*width*width):
            continue
        color = np.median(rgb[seed],axis=0)
        similar = cv2.inRange(rgb,tuple(color-32),tuple(color+32)) > 0
        # No disconnected additions, even if the background has a similar colour.
        path = connected((candidate | (foreground & ~blocked & (person >= .65)
                          & ((core == side) | lower))) & similar,seed,12)
        extra = candidate & path
        foreground |= extra
        restored[label] = restored.get(label,0) + int(extra.sum())
    return restored


def dress(
    rgb,
    conf,
    pose,
    vis,
    depth,
    garment,
    width,
    torso,
    debug=None,
    *,
    sleeves=None,
    measured_pose=None,
    sleeve_context=None,
    person_mask=None,
    alternate=None,
    verified_tips=None,
    flow_arms=(),
    strips_by_arm=None,
    uncertain_axes=(),
    elbow_retry=False,
    confirmed_arm=False,
    fabric_guard=False,
):
    h, w = rgb.shape[:2]
    shoulder = (pose[11] + pose[12]) * 0.5
    hip = (pose[23] + pose[24]) * 0.5
    axis = (hip - shoulder) / torso
    yy, xx = np.ogrid[:h, :w]
    dx = xx.astype(np.float32) - shoulder[0]
    dy = yy.astype(np.float32) - shoulder[1]
    x = (dx * axis[1] - dy * axis[0]) / width
    y = (dx * axis[0] + dy * axis[1]) / torso
    # Follow shoulder tilt, tapering toward the hip axis.
    span = pose[11] - pose[12]
    tilt = x * np.clip(span @ axis / torso, -0.28, 0.28) * np.clip(1 - y, 0, 1)
    y -= tilt
    clothes = conf[:, :, 4] > 0.43
    skin = conf[:, :, 2] > 0.3
    protected = (conf[:, :, 1] > 0.38) | (conf[:, :, 3] > 0.22) | (conf[:, :, 5] > 0.55)
    protected |= skin & (y < 0.1) & (np.abs(x) < 0.29)
    hands = np.zeros((h, w), np.uint8)
    palms = np.zeros_like(hands)
    finger_lines = np.zeros_like(hands)
    palm_updates = []
    for wrist in (15, 16):
        # Fingers can rotate around a stationary wrist. Protect both hulls
        # when the measured wrist or a reliable fingertip leaves the jitter band.
        if (
            measured_pose is not None
            and vis[wrist] >= 0.55
            and (np.linalg.norm(measured_pose[wrist] - pose[wrist]) > 2
                 or any(vis[k] >= .55 and np.linalg.norm(measured_pose[k]-pose[k]) > 2
                        for k in (wrist+2,wrist+4,wrist+6)))
        ):
            observed = measured_pose[wrist]
            tips = [
                measured_pose[k]
                for k in (wrist + 2, wrist + 4, wrist + 6)
                if vis[k] >= 0.55
                and 0.06 * width
                < np.linalg.norm(measured_pose[k] - observed)
                < 0.5 * width
            ]
            if len(tips) >= 2:
                palm_updates.append("right" if wrist==16 else "left")
                cv2.fillConvexPoly(
                    palms,
                    cv2.convexHull(np.rint([observed, *tips]).astype(np.int32)),
                    1,
                )
        pt = tuple(np.rint(pose[wrist]).astype(int))
        cv2.circle(hands, pt, max(2, round(width * 0.17)), 1, -1)
        fingers = []
        for k in (wrist + 2, wrist + 4, wrist + 6):
            if (
                vis[k] >= 0.55
                and 0.06 * width < np.linalg.norm(pose[k] - pose[wrist]) < 0.5 * width
            ):
                fingers.append(pose[k])
            if vis[k] > 0.3 and np.linalg.norm(pose[k] - pose[wrist]) < width * 0.5:
                cv2.line(
                    finger_lines,
                    pt,
                    tuple(np.rint(pose[k]).astype(int)),
                    1,
                    max(3, round(width * 0.21)),
                )
        if vis[wrist] >= 0.55 and len(fingers) >= 2:
            hull = cv2.convexHull(np.rint([pose[wrist], *fingers]).astype(np.int32))
            cv2.fillConvexPoly(palms, hull, 1)
    hands |= finger_lines
    if debug is not None and debug.get("continuity"):
        debug["measured_palm"] = palm_updates
    hand_mask = ((hands > 0) & (skin | ~clothes)) | (palms > 0)
    if alternate:
        for joints in alternate.values():
            # Include the candidate wrist as well as the primary hand guard.
            cv2.circle(hands, tuple(np.rint(joints[2]).astype(int)), max(2, round(width*0.17)), 1, -1)
        for s,tips in (verified_tips or {}).items():
            wrist = alternate[s][2]
            if s in flow_arms:
                cv2.circle(palms,tuple(np.rint(wrist).astype(int)),max(2,round(width*.17)),1,-1)
            for tip in tips:
                cv2.line(hands,tuple(np.rint(wrist).astype(int)),tuple(np.rint(tip).astype(int)),
                         1,max(3,round(width*.21)))
            if len(tips)>=2:
                cv2.fillConvexPoly(palms,cv2.convexHull(np.rint([wrist,*tips]).astype(np.int32)),1)
        hand_mask |= ((hands > 0) & (skin | ~clothes)) | (palms > 0)
    hard_guard = protected.copy()
    protected |= hand_mask
    # Restrict extra hem coverage to clothing matching the original top just above the waist.
    hem = 1.09 * garment.length
    band = clothes & (y > 0.58) & (y < 0.82) & (np.abs(x) < 0.4)
    if garment.mode == "replacement" and band.sum() > 20 and hem < 1.16:
        color = np.median(rgb[band], axis=0)
        similar = cv2.inRange(rgb, tuple(color - 44), tuple(color + 44)) > 0
        candidate = clothes & similar & (np.abs(x) < 0.45) & (y > 0.64) & (y < 1.3)
        extension = connected(candidate, band, 8)
        # Only lengthen when a lower boundary is visible. A matching pair
        # of trousers continuing through the search window is not a hem.
        rows = np.bincount((y[extension] * 50).astype(int), minlength=66)
        substantial = np.flatnonzero(rows > width * torso * 0.009)
        if substantial.size and substantial[-1] < 63:
            hem = max(hem, min(1.21, (int(substantial[-1]) + 1) / 50))
    # Follow the projected hip span during turns, keeping the shoulder seam fixed.
    hip_span = abs(float((pose[23] - pose[24]) @ np.array([axis[1], -axis[0]])))
    hip_delta = np.clip(0.35 * (hip_span / width - 0.52), -0.08, 0.10)
    half = 0.59 + (0.07 + float(hip_delta)) * np.clip(y, 0, 1)
    cloth_edge = cv2.GaussianBlur(conf[:, :, 4], (5, 5), 1)
    # Compensate only the downhill side of a tilted shoulder when clothing
    # continues to the level of the opposite seam. Keep the skin opening.
    collar = 0.13 * np.maximum(0, 1 - np.abs(x) * 4)
    fabric = (cloth_edge > 0.7) & clothes & ~skin & ~protected
    seam = -0.16 + collar - fabric * (collar + np.maximum(-tilt, 0))
    body = (np.abs(x) < half + 0.08 * cloth_edge) & (y > seam) & (y < hem)
    if garment.fit == "oversize":
        body |= clothes & (np.abs(x) < half + 0.08) & (y > seam) & (y < hem)
    u = np.clip(0.5 + 0.5 * x / half, 0, 1) * (garment.body.shape[1] - 1)
    v = np.clip((y + 0.16) / (hem + 0.16), 0, 1) * (garment.body.shape[0] - 1)
    panel = cv2.remap(garment.body, u, v, cv2.INTER_LINEAR)
    layer = np.zeros((h, w, 4), np.uint8)
    skeleton = np.zeros((h, w), np.uint8)
    meshes = {"left": [], "right": []}
    reports = {"left": [], "right": []}
    traces = {}
    checks = {"left": [], "right": []}
    uv_maps = {"left": [], "right": []}
    owner = np.zeros((h, w), np.int8) if debug is not None else None
    forearms = {}
    forearm_z = None
    core = np.zeros((h,w), np.int8) if fabric_guard and person_mask is not None and not garment.short else None
    limb = (clothes | skin) & (conf[:, :, 0] < 0.62) & ~protected
    for index in sorted(
        (0, 1), key=lambda i: depth[12 - i : 17 : 2].mean(), reverse=True
    ):
        s = 12 - index
        label = ("right", "left")[index]
        log = reports[label]
        arm = pose[[s, s + 2, s + 4]]
        if alternate and s in alternate:
            arm = alternate[s].copy()
            log.append(("verified_current_frame" if verified_tips and s in verified_tips else "mirrored_current_frame", 0.0))
        if vis[s + 2] < 0.25:
            if (
                vis[s] < 0.55
                or vis[s + 4] < 0.45
                or not supported_segment(arm[0], arm[1], limb, width)
                or not supported_segment(arm[1], arm[2], limb, width, hand_mask)
            ):
                log.append(("elbow_unreliable", float(vis[s + 2])))
                if sleeves is not None:
                    sleeves[label].select([], garment.short, log)
                continue
            log.append(("elbow_supported", float(vis[s + 2])))
        if vis[s + 4] < 0.25:
            if (
                vis[s + 2] >= 0.45
                and vis[s + 4] > 0
                and supported_segment(arm[1], arm[2], limb, width, hand_mask)
            ):
                log.append(("wrist_supported", float(vis[s + 4])))
            else:
                arm[2] = arm[1]
                log.append(("wrist_unreliable", float(vis[s + 4])))
        if debug is not None and debug.get("continuity"):
            debug.setdefault("selected", {})[label] = arm.copy()
        if not garment.short and garment.forearm_fraction < 1:
            arm[2] = arm[1] + garment.forearm_fraction * (arm[2] - arm[1])
        cv2.polylines(
            skeleton,
            [np.rint(arm).astype(np.int32)],
            False,
            1,
            max(3, round(width * 0.12)),
        )
        # Front view: image left = anatomical right (12,14,16). The
        # browser mirrors the completed image only, never the model input.
        side = 1 - 2 * index
        trace = None
        if debug is not None:
            trace = {
                "raw": np.zeros_like(body),
                "supported": np.zeros_like(body),
                "painted": np.zeros_like(body),
                "owner": owner,
                "side": side,
            }
            traces[label] = trace
        retry = (elbow_retry and not garment.short and vis[s+4]>=.55
                 and vis[s+2]>=.45 and supported_segment(arm[1],arm[2],limb,width,hand_mask))
        projected = False
        if (elbow_retry and core is not None and measured_pose is not None
                and (not retry or (sleeves is not None and sleeves[label].status=="LOST"))
                and s not in uncertain_axes and s not in (alternate or {})
                and min(vis[[s,s+2,s+4]])>=.55
                and np.linalg.norm(arm[2]-arm[1]) < .5*width
                and supported_segment(arm[0],arm[1],limb,width)):
            observed = measured_pose[[s,s+2,s+4]]
            projected = projected_support(arm,observed,width,person_mask,conf[:,:,4])
            if projected:
                log.append(("projected_support",0.))
            elif garment.forearm_fraction==1 and cuff_support(
                    arm,observed,width,person_mask,conf[:,:,4],hand_mask,hard_guard):
                projected = True
                log.append(("cuff_support",0.))
            retry = retry or projected
        strips = build_strips(
            arm,
            side,
            width,
            torso,
            garment.short,
            reports[label],
            checks[label] if debug is not None else None,
            cuff_at_wrist=garment.cuff_at_wrist,
            retry_joint=retry,
        )
        if sleeves is not None:
            state = sleeves[label]
            confirmed = (
                confirmed_arm and state.status == "LOST" and len(strips) == 2
                and measured_pose is not None and not garment.short
                and garment.forearm_fraction == 1 and not (alternate and s in alternate)
                and min(vis[[s,s+2,s+4]]) >= .55
                and np.max(np.linalg.norm(arm-measured_pose[[s,s+2,s+4]],axis=1)) <= 2
                and supported_segment(arm[0],arm[1],limb,width)
                and (projected or supported_segment(arm[1],arm[2],limb,width,hand_mask))
            )
            strips = state.select(strips, garment.short, log, confirmed)
        if core is not None and len(strips)==2 and not (alternate and s in alternate):
            forearms[s] = arm[1:]
        for points, uv in strips:
            front = (
                uv[0, 1] > 0.0 and min(depth[s + 2], depth[s + 4]) < depth[s] - 0.025
            )
            local_depth = None
            if (fabric_guard and not garment.short and uv[0,1] > 0
                    and not (alternate and s in alternate)
                    and min(vis[[11,12,23,24,s+2,s+4]]) >= .55
                    and supported_segment(arm[1],arm[2],limb,width,hand_mask)):
                # Opposite depth order at the shoulder and at the waist is
                # possible. Compare z on the overlapping panel itself.
                local_depth = (depth[[12,11,24,23,s+2,s+4]], y, clothes & ~skin & ~protected & (hands == 0))
                if forearm_z is None:
                    forearm_z = np.full((h,w),np.inf,np.float32)
            paint_strip(
                layer,
                garment.sleeves[index],
                points,
                uv,
                clothes if garment.short else (clothes | (skin & ~protected)),
                body,
                x,
                side,
                front,
                trace, core=core, local_depth=local_depth, forearm_z=forearm_z,
            )
            meshes[label].append(points)
            uv_maps[label].append(uv)
    arms = layer[:, :, 3] > 0
    if debug is not None:
        debug["hem"] = float(hem)
        debug["body_only"] = np.where(body[:, :, None], panel, 0)
    panel[arms] = layer[:, :, :3][arms]
    foreground = conf[:, :, 0] < 0.62
    detail = debug is not None and debug.get("continuity", False)
    if detail:
        debug["projection"] = (width,torso,float(np.clip(span @ axis / torso,-.28,.28)),float(hip_delta))
        debug["fg_steps"] = {"semantic":foreground.copy()}
    # Fill only small uncertain gaps enclosed by person pixels within the mesh.
    closed = cv2.morphologyEx(
        foreground.astype(np.uint8),
        cv2.MORPH_CLOSE,
        np.ones((3, 3), np.uint8),
        borderType=cv2.BORDER_REPLICATE,
    )
    foreground |= (
        (closed > 0) & (conf[:, :, 0] < 0.8) & (conf[:, :, 4] > 0.2) & (body | arms)
    )
    if detail:
        debug["fg_steps"]["close"] = foreground.copy()
    if sleeve_context is not None:
        # Only revisit existing sleeve texels outside the torso. Require the
        # second segmentation to identify fabric, with all hard guards intact.
        extra = arms & ~body & ~foreground & ~protected
        extra &= (sleeve_context.argmax(axis=2) == 4) & (sleeve_context[:, :, 4] > 0.7)
        extra &= ((sleeve_context[:, :, 1] <= 0.38) & (sleeve_context[:, :, 3] <= 0.22)
                  & (sleeve_context[:, :, 5] <= 0.55) & (sleeve_context[:, :, 2] <= 0.3)
                  & (hands == 0) & (palms == 0))
        foreground |= extra
        if detail:
            debug["fg_steps"]["context"] = foreground.copy()
    if person_mask is not None:
        # The pose model segments the tracked person independently of the
        # clothing classifier. Restrict recovery to existing sleeve texels.
        foreground |= (arms & ~body & (person_mask > 0.85) & ~protected
                       & ~skin & (hands == 0) & (palms == 0))
    if core is not None:
        if detail:
            debug["fg_steps"]["person"] = foreground.copy()
        blocked = protected | skin | body | (hands>0) | (palms>0)
        for s, band in (strips_by_arm or {}).items():
            safe = band & (core == (2 if s==12 else -2)) & ~blocked
            seed = safe & (conf[:,:,4]>.43) & (conf[:,:,0]<.62)
            if seed.sum() >= max(8,.002*width**2):
                foreground |= connected(safe,seed,max(8,int(.002*width**2)))
        restored = recover_fabric(rgb,conf,person_mask,core,foreground,blocked,vis,width,forearms)
        extended = {}
        sections = {}
        for s, joints in forearms.items():
            if min(vis[[s,s+2,s+4]]) >= .55:
                label = "right" if s == 12 else "left"
                added = extend_cuff(rgb,conf,person_mask,core == (2 if s==12 else -2),
                                    foreground,blocked,joints,width)
                extended[label] = added
                restored[label] = restored.get(label,0) + added
                if s not in uncertain_axes:
                    sections[label] = recover_sections(
                        rgb,conf,person_mask,core == (2 if s==12 else -2),
                        foreground,blocked,joints,width)
                    restored[label] += sections[label]
        if detail:
            debug["section_recovery"] = sections
            debug["cuff_extension"] = extended
            debug["fabric_restored"] = restored
    # Refine only after the existing recovery pass so its anchors are unchanged.
    if core is not None and (not alternate or verified_tips):
        wrist_counts = {}
        fixed = hard_guard | skin | body | (palms>0) | (finger_lines>0)
        for s in verified_tips or {}:
            yy,xx = np.ogrid[:h,:w]
            wx,wy = alternate[s][2]
            fixed |= (xx-wx)**2+(yy-wy)**2 <= (round(.17*width)+1)**2
        for s in forearms:
            at = wrist_boundary(pose,measured_pose,vis,s+4,width,core,rgb,conf,person_mask,fixed,
                                allow_lateral=measured_pose is not None and s not in uncertain_axes
                                and s not in (alternate or {}))
            if at is None:
                continue
            if detail:
                wrist_counts["right" if s==12 else "left"] = int(hand_mask[at].sum())
            foreground[at] |= hand_mask[at]
            hands[at] = 0
        hand_mask = ((hands > 0) & (skin | ~clothes)) | (palms > 0)
        protected = hard_guard | hand_mask
        if detail:
            debug["wrist_boundary"] = wrist_counts
    if detail:
        debug["fg_steps"]["foreground"] = foreground
    coverage = (body | arms) & foreground & ~protected
    # Reject isolated scraps after occlusion, keeping torso and joint-connected pieces.
    seeds = (body & (np.abs(x) < 0.23) & (y > 0.05) & (y < 0.88)) | (
        arms & (skeleton > 0)
    )
    if core is not None:
        for s,joints in forearms.items():
            if s in uncertain_axes or min(vis[[s,s+2,s+4]])<.55:
                continue
            # No expansion of coverage. A shifted strip can miss the
            # skeleton; require independent person and fabric evidence.
            strong = (core == (2 if s==12 else -2)) & coverage & ~blocked
            strong &= (person_mask>.85) & (conf[:,:,4]>.70)
            if strong.any() and not (strong & seeds).any():
                seeds |= forearm_seeds(strong,joints,width)
    visible = connected(coverage, seeds, max(12, int(width * width * 0.025)))
    alpha = cv2.GaussianBlur(visible.astype(np.float32), (3, 3), 0.65)
    alpha[protected | ~foreground] = 0
    if debug is not None:
        sleeve_diagnostics(debug, traces, protected, foreground, visible, alpha)
        debug.update(
            traces=traces,
            checks=checks,
            uv=uv_maps,
            hands=hand_mask,
            semantic=conf.argmax(axis=2).astype(np.uint8),
            foreground=foreground,
            visible=visible,
            protection=protected,
            alpha=alpha,
            raw=np.where((body | arms)[:, :, None], panel, 0),
            pose=pose,
            meshes=meshes,
            reports=reports,
            arms=arms,
            body=body,
            torso=(u / (garment.body.shape[1] - 1), v / (garment.body.shape[0] - 1)),
        )
    if np.count_nonzero(visible & body) < 0.14 * width * torso:
        return None
    return cv2.blendLinear(panel, rgb, alpha, 1 - alpha)


MASKS = ("protection", "alpha", "sleeve_raw", "occlusion", "sleeve_alpha")
DEBUG_MODES = (
    "pose",
    "torso",
    "left",
    "right",
    "raw",
    *MASKS,
)
TRACE_MODES = ("trace-left", "trace-right")


def debug_view(rgb, debug, mode):
    """One same-frame diagnostic, in camera coordinates. Never save camera data."""
    if mode == "raw":
        return debug["raw"]
    if mode in MASKS:
        return cv2.cvtColor((debug[mode] * 255).astype(np.uint8), cv2.COLOR_GRAY2RGB)
    out = rgb.copy()
    if mode == "pose":
        pts = np.rint(debug["pose"]).astype(np.int32)
        for chain, color in (
            ([11, 13, 15], (255, 170, 0)),
            ([12, 14, 16], (0, 225, 255)),
            ([11, 12, 24, 23, 11], (60, 255, 80)),
        ):
            cv2.polylines(out, [pts[chain]], False, color, 2)
            for point in pts[chain]:
                cv2.circle(out, tuple(point), 3, color, -1)
    elif mode == "torso":
        # Visualize the actual inverse remap rather than a separate proxy mesh.
        u, v = debug["torso"]
        for coord in (u, v):
            cells = np.floor(10 * coord)
            lines = (np.diff(cells, axis=0, prepend=cells[:1]) != 0) | (
                np.diff(cells, axis=1, prepend=cells[:, :1]) != 0
            )
            out[debug["body"] & lines] = (60, 255, 80)
        contours, _ = cv2.findContours(
            debug["body"].astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        cv2.drawContours(out, contours, -1, (60, 255, 80), 1)
    else:
        color = (255, 170, 0) if mode == "left" else (0, 225, 255)
        for points in debug["meshes"][mode]:
            cv2.polylines(
                out, list(np.rint(points[FACES]).astype(np.int32)), True, color, 1
            )
            for point in np.rint(points[::3]).astype(np.int32):
                cv2.circle(out, tuple(point), 3, (255, 40, 80), -1)
        if any(
            reason not in ("ok", "elbow_supported", "wrist_supported")
            for reason, _ in debug["reports"][mode]
        ):
            cv2.rectangle(
                out, (0, 0), (out.shape[1] - 1, out.shape[0] - 1), (255, 40, 80), 2
            )
    return out


def alternate_arms(pose, visibility, landmarks, shape, width, torso):
    """Look for a full-length raised arm only when the primary forearm collapsed."""
    h, w = shape
    arms = {}
    if not landmarks:
        return arms
    points = landmarks[0]
    for shoulder, opposite in ((11, 12), (12, 11)):
        ids = [shoulder, shoulder + 2, shoulder + 4]
        if min(visibility[ids]) < 0.55:
            continue
        upper, lower = np.linalg.norm(np.diff(pose[ids], axis=0), axis=1)
        if lower >= 0.55 * upper:
            continue
        observed = [points[opposite + offset] for offset in (0, 2, 4)]
        if min(p.visibility for p in observed) < 0.55:
            continue
        joints = np.float32([[(1-p.x)*w, p.y*h] for p in observed])
        lengths = np.linalg.norm(np.diff(joints, axis=0), axis=1)
        if (np.isfinite(joints).all() and np.linalg.norm(joints[0]-pose[shoulder]) < width*0.5
                and joints[2,1] < joints[1,1] < joints[0,1]
                and 0.55*lengths[0] <= lengths[1] <= 1.65*max(width, 0.68*torso)
                and lengths[1] > 2*lower and np.all((joints >= 0) & (joints < [w,h]))):
            joints[0] = pose[shoulder]
            arms[shoulder] = joints
    return arms


def track_arm(previous, gray, arm, width):
    """Forward/backward LK around the elbow and wrist. Reject ambiguous patches."""
    if previous is None:
        return None
    pts = np.float32(arm[1:])
    options = dict(winSize=(15,15),maxLevel=2)
    new,ok,error = cv2.calcOpticalFlowPyrLK(previous,gray,pts,None,**options)
    if not ok.all() or not np.isfinite(new).all() or error.max()>12:
        return None
    back,valid,_ = cv2.calcOpticalFlowPyrLK(gray,previous,new,None,**options)
    if not valid.all() or not np.isfinite(back).all():
        return None
    if np.max(np.linalg.norm(back-pts,axis=1))>1.5 or np.max(np.linalg.norm(new-pts,axis=1))>.35*width:
        return None
    return new


def tracked_raised_arm(previous, old_gray, gray, shoulder, width):
    tracked = track_arm(old_gray,gray,previous,width)
    if tracked is None or not np.all((tracked>=0) & (tracked<gray.shape[::-1])):
        return None
    arm = np.vstack((shoulder,tracked))
    lengths = np.linalg.norm(np.diff(arm,axis=0),axis=1)
    if (arm[2,1]<arm[0,1]-.35*width and arm[1,1]<arm[0,1]
            and np.all((lengths>=.25*width)&(lengths<=1.65*width))):
        return arm
    return None


def distinct_forearm(arm, crop, conf, width):
    """Check a continuous contrasting sleeve inside a merged person mask."""
    a,b = arm[1:]
    normal = np.array([a[1]-b[1], b[0]-a[0]]) / max(1.,np.linalg.norm(b-a))
    offsets = np.array([-.32,-.07,0,.07,.32])*width
    samples = np.linspace(a,b,16)[:,None,:] + offsets[None,:,None]*normal
    x,y = np.rint(samples).astype(int).transpose(2,0,1)
    h,w = crop.shape[:2]
    valid = ((x>=0)&(x<w)&(y>=0)&(y<h)).all(axis=1)
    x,y = x.clip(0,w-1),y.clip(0,h-1)
    l,p,c,q,r = crop[y,x].mean(axis=2).T
    center = conf[y[:,2],x[:,2]]
    fabric = (center[:,4]>.70) & (center[:,0]<.62)
    stable = np.maximum(abs(p-c),abs(q-c))<=10
    for sign in (-1,1):
        stripe = valid & fabric & stable & ((l-c)*sign>=8) & ((r-c)*sign>=8)
        if np.convolve(stripe,np.ones(12),mode="valid").max()==12:
            return True
    return False


def arm_evidence(joints, support, pose, origin, width):
    """Sample centre support, overlap with projected torso and isolated flanks."""
    shoulder = pose[11:13].mean(axis=0)
    axis = pose[23:25].mean(axis=0)-shoulder
    height = np.linalg.norm(axis)
    axis /= height
    cross = np.array([axis[1],-axis[0]])
    hip = abs((pose[23]-pose[24]) @ cross)
    taper = .07 + np.clip(.35*(hip/width-.52),-.08,.10)
    counts = {}
    for name,a,b in zip(("upper","lower"),joints,joints[1:]):
        length = np.linalg.norm(b-a)
        normal = np.array([a[1]-b[1],b[0]-a[0]]) / max(1.,length)
        points = np.linspace(a,b,16)
        samples = points[:,None,:] + np.array([0,-.32,.32])[None,:,None]*width*normal
        x,y = np.rint(samples-origin).astype(int).transpose(2,0,1)
        h,w = support.shape
        valid = (x>=0)&(x<w)&(y>=0)&(y<h)
        hits = valid & support[y.clip(0,h-1),x.clip(0,w-1)]
        t = (points-shoulder)@axis/height
        torso = (t>=0)&(t<=1)&(abs((points-shoulder)@cross) <= width*(.59+taper*t))
        center = hits[:,0]
        broad = center & hits[:,1] & hits[:,2]
        narrow = center & valid.all(axis=1) & ~hits[:,1] & ~hits[:,2]
        counts[name] = dict(hits=int(center.sum()),torso=int((center & torso).sum()),
                            broad=int(broad.sum()),isolated=int(narrow.sum()))
    return counts


def direction_checks(previous, pose, vis, width, shape, verify, image, old_gray, gray):
    """History triggers a check only. All replacement points come from this image."""
    h,w = shape
    suspect = {}
    raised = set()
    for s,old in previous.items():
        ids = [s,s+2,s+4]
        arm = pose[ids]
        if min(vis[ids]) < .55 or np.linalg.norm(arm[0]-old[0]) > .4*width:
            continue
        before = old[1:,1]-old[0,1]
        now = arm[1:,1]-arm[0,1]
        if (before[1] < -.5*width and now[1] > .5*width
                and now[0]-before[0] > .4*width):
            suspect[s] = "no_confirmation"
            raised.add(s)
        else:
            # Include horizontal and reverse jumps. A large displacement
            # triggers verification only, never a clamp on real movement.
            delta = (arm[1:]-arm[0]) - (old[1:]-old[0])
            if np.max(np.linalg.norm(delta,axis=1)) > width:
                suspect[s] = "no_confirmation"
    # A collapsed projection has no usable upper-arm normal. Ask IMAGE
    # for an independent elbow, never extrapolate it from stale coordinates.
    collapsed = set()
    for s in (11,12):
        if (s not in suspect and min(vis[[s,s+2,s+4]])>=.55
                and np.linalg.norm(pose[s+2]-pose[s])<2):
            collapsed.add(s)
            suspect[s] = "collapsed_upper"
    if not suspect:
        return {},{},{}
    candidates,guards = {},{}
    found = verify(image())
    points = found[0] if found else []
    coords = np.float32([[p.x*w,p.y*h] for p in points])
    for s in suspect:
        ids = [s,s+2,s+4]
        if not points:
            continue
        arm = coords[ids].copy()
        if not all(points[k].visibility >= .55 for k in ids):
            suspect[s] = "weak_check"
            continue
        if not np.all((arm >= 0) & (arm < [w,h])) or np.linalg.norm(arm[0]-pose[s]) > .3*width:
            suspect[s] = "shoulder_mismatch"
            continue
        arm[0] = pose[s]
        lengths = np.linalg.norm(np.diff(arm,axis=0),axis=1)
        if not np.all((lengths >= .25*width) & (lengths <= 1.65*width)):
            suspect[s] = "invalid_lengths"
            continue
        if s in raised and (arm[2,1] >= arm[0,1]-.35*width or arm[1,1] >= arm[0,1]):
            suspect[s] = "no_raised_candidate"
            continue
        if s in collapsed:
            if np.linalg.norm(arm[2]-pose[s+4]) > .2*width:
                suspect[s] = "wrist_mismatch"
                continue
        elif s not in raised:
            # New cases need independent confirmation near the prior axis.
            old = previous[s]
            if np.max(np.linalg.norm((arm[1:]-arm[0])-(old[1:]-old[0]),axis=1)) > .35*width:
                suspect[s] = "unconfirmed_jump"
                continue
        candidates[s] = arm
        guards[s] = [coords[k] for k in (s+6,s+8,s+10) if points[k].visibility > .3
                     and np.linalg.norm(coords[k]-arm[2]) < .5*width]
    for s in suspect.keys()-candidates.keys():
        if s not in raised or suspect[s] in ("no_raised_candidate","shoulder_mismatch","invalid_lengths"):
            continue
        arm = tracked_raised_arm(previous[s],old_gray[s],gray,pose[s],width)
        if arm is not None:
            candidates[s] = arm
            guards[s] = []
            suspect[s] = "flow"
    return candidates,guards,suspect


def render_garment(
    renderer,
    detector,
    segmenter,
    mp,
    garment,
    bgr,
    timestamp,
    side,
    motion,
    session,
    debug_mode=None,
    diagnostics=None,
    *,
    frame_id=None,
    capture_ms=None,
    experimental_sleeve_context=False,
    use_person_mask=False,
    mirror_detector=None,
    verify_pose=None,
    runtime_trace=None,
    torso_guard=None,
    elbow_retry=None,
    confirmed_arm=None,
    fabric_guard=None,
):
    start = time.perf_counter()
    rgb = renderer.resize_frame(bgr, side)
    h, w = rgb.shape[:2]
    trace_mode = debug_mode in TRACE_MODES
    garment_id, session_id = session if isinstance(session, tuple) else ("", session)
    identity = {
        "frame_id": timestamp if frame_id is None else frame_id,
        "timestamp_ms": timestamp,
        "session_id": session_id,
        "garment_id": garment_id,
        "capture_ms": timestamp if capture_ms is None else capture_ms,
    }
    if fabric_guard is None:
        fabric_guard = os.getenv("VTON_FABRIC_GUARD") == "1"
    if confirmed_arm is None:
        confirmed_arm = os.getenv("VTON_CONFIRMED_ARM") == "1"
    if elbow_retry is None:
        elbow_retry = os.getenv("VTON_ELBOW_RETRY") == "1"
    guard = os.getenv("VTON_TORSO_GUARD") == "1" if torso_guard is None else torso_guard
    if runtime_trace is not None:
        from geometry_trace import pose_metrics
        geometry = dict(frame_id=identity["frame_id"], size=[w, h], guard=guard,
                        prior=motion.tracking, garment=garment_id, retry=elbow_retry, confirmed_arm=confirmed_arm)
        runtime_trace["geometry"] = geometry
    if trace_mode and diagnostics is None:
        diagnostics = {}

    def finish(reason):
        if reason not in ("RENDERED", "stale_frame"):
            # Preserve only scale evidence across loss, never pose, alpha or mesh.
            reference = motion.last_scale if guard else None
            motion.reset()
            motion.last_scale = reference
        elif reason == "RENDERED" and guard:
            motion.last_scale = (session, (h, w), identity["capture_ms"], raw_span, raw_length)
        if diagnostics is not None:
            diagnostics["reason"] = reason
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), {
            **identity,
            "runtime_trace": runtime_trace,
            "tracking": motion.tracking,
            "temporal_ms": motion.processing_ms,
            "sleeves": {k: vars(v).copy() for k, v in motion.sleeves.items()},
            "rendered": reason == "RENDERED",
            "reason": reason,
            "compute_ms": (time.perf_counter() - start) * 1000,
        }

    if diagnostics is not None:
        diagnostics.clear()
        diagnostics.update(**identity, original=rgb.copy())
    if (
        motion.session == session
        and motion.frame_id is not None
        and (
            identity["frame_id"] <= motion.frame_id
            or identity["capture_ms"] <= motion.timestamp
        )
    ):
        return finish("stale_frame")
    mirrored = None
    if mirror_detector is not None and not garment.short:
        mirrored = mirror_detector.detect_for_video(
            mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.flip(rgb, 1)), timestamp)
    image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    result = detector.detect_for_video(image, timestamp)
    # Retry only a recent loss in the same session. Never mix a new pose
    # with a prior mask or retain a rejected scale as the new reference.
    recover = getattr(verify_pose,"recover",None)
    if guard and recover and motion.last_scale and not garment.short:
        old_session,shape,old_stamp,span,length = motion.last_scale
        age = identity["capture_ms"]-old_stamp
        if old_session==session and shape==(h,w) and 0<age<=700:
            lost = not result.pose_landmarks
            collapsed = False
            if not lost and motion.previous is None:
                pts = result.pose_landmarks[0]
                a,b,c,f = np.float32([(pts[k].x*w,pts[k].y*h) for k in (11,12,23,24)])
                collapsed = (np.linalg.norm(a-b)<.75*span and np.linalg.norm((a+b-c-f)/2)<.75*length)
            if lost or collapsed:
                candidate = recover(image)
                if (candidate is not None and len(candidate.pose_landmarks)==1
                        and candidate.segmentation_masks
                        and candidate.segmentation_masks[0].numpy_view().squeeze().shape==(h,w)):
                    result = candidate
                    motion.reset()
                    motion.last_scale = (old_session,shape,old_stamp,span,length)
                    if runtime_trace is not None:
                        geometry["pose_retry"] = "no_pose" if lost else "scale_collapse"
    if runtime_trace is not None:
        runtime_trace["pose_frame_id"] = identity["frame_id"]
    if not result.pose_landmarks:
        motion.previous = None
        return finish("no_pose")
    points = result.pose_landmarks[0]
    pose = np.array([(p.x * w, p.y * h) for p in points], np.float32)
    vis = np.array([p.visibility or 0 for p in points], np.float32)
    depth = np.array([p.z for p in points], np.float32)
    if runtime_trace is not None:
        geometry["raw"] = pose_metrics(pose, vis)
    if diagnostics is not None:
        diagnostics.update(
            input_visibility=vis.copy(),
            input_pose=pose.copy(),
            valid=np.isfinite(pose).all(axis=1) & (vis >= 0.25),
        )
    if (
        not np.isfinite(pose[[11, 12, 23, 24]]).all()
        or max(vis[11:13]) < 0.55
        or max(vis[23:25]) < 0.35
    ):
        if runtime_trace is not None:
            geometry["visibility_loss"] = {
                "shoulders": bool(max(vis[11:13]) < .55),
                "hips": bool(max(vis[23:25]) < .35),
                "hips_in_frame": [bool(0 <= x < w and 0 <= y < h) for x,y in pose[23:25]],
            }
        return finish("low_landmark_visibility")
    bad = ~np.isfinite(pose).all(axis=1) | ~np.isfinite(vis) | ~np.isfinite(depth)
    if bad[[11, 12, 23, 24]].any():
        return finish("invalid_torso")
    # Width clipping is for turns. It cannot recover a shoulder axis
    # with both anchors inside the tracker's two-pixel noise band.
    if guard:
        raw_span = float(np.linalg.norm(pose[11] - pose[12]))
        raw_length = float(np.linalg.norm(pose[23:25].mean(0) - pose[11:13].mean(0)))
        if motion.previous is None and motion.last_scale is not None:
            previous_session, shape, stamp, span, length = motion.last_scale
            age = identity["capture_ms"] - stamp
            # Two tracker windows cover the observed 532ms failed reacquisition.
            # Both axes shrank to 71% on frame 33. A turn narrows only one.
            if previous_session == session and shape == (h, w) and 0 < age <= 700:
                if runtime_trace is not None:
                    geometry["reference"] = [age, round(span, 2), round(length, 2)]
                if raw_span < .75 * span and raw_length < .75 * length:
                    if runtime_trace is not None:
                        geometry["reject"] = "recovery_scale_collapse"
                    return finish("invalid_torso")
    if guard and raw_span <= 2:
        if runtime_trace is not None:
            geometry["reject"] = "collapsed_shoulders_raw"
        return finish("invalid_torso")
    depth[bad] = 0
    pose[bad] = 0
    vis[bad] = 0
    measured_pose = pose
    previous_stamp = motion.timestamp
    stamp = identity["capture_ms"]
    prior = {s:arm for s,arm in motion.direction.items()
             if motion.session == session and motion.shape == (h,w)
             and 0 < stamp-previous_stamp < 350
             and 0 < stamp-motion.direction_stamp[s] < 350}
    # Keep the previous observation separate from trusted references. A
    # down/up/down reversal looks stationary against the older down pose.
    recent = {}
    previous_gray = motion.last_gray
    if (motion.session==session and motion.shape==(h,w) and motion.last_gray is not None
            and 0 < stamp-previous_stamp < 350 and motion.raw is not None):
        for s in (11,12):
            ids = [s,s+2,s+4]
            if min(motion.visibility[ids])>=.55 and motion.direction_stamp.get(s)!=previous_stamp:
                recent[s] = motion.raw[ids]*np.float32([w,h])
    pose = motion.update(pose, vis, (h, w), identity["capture_ms"], session, rgb)
    motion.frame_id = identity["frame_id"]
    for s in (11, 12):
        if bad[s + 2]:
            pose[s + 2] = pose[s]
        if bad[s + 4]:
            pose[s + 4] = pose[s + 2]
    if runtime_trace is not None:
        geometry["filtered"] = pose_metrics(pose, vis)
        geometry["predicted"] = sorted(motion.predicted)
        if runtime_trace.get("continuity"):
            geometry["prediction_age_ms"] = identity["capture_ms"]-previous_stamp if motion.predicted else 0
            geometry["view"] = runtime_trace.get("view","off")
    if guard and np.linalg.norm(pose[11] - pose[12]) <= 2:
        if runtime_trace is not None:
            geometry["reject"] = "collapsed_shoulders_filtered"
        return finish("invalid_torso")
    shoulder = pose[11:13].mean(0)
    hip = pose[23:25].mean(0)
    torso = float(np.linalg.norm(hip - shoulder))
    if torso < 40 or torso > h * 1.35 or hip[1] - shoulder[1] < 0.5 * torso:
        return finish("unsupported_orientation")
    # A side view narrows the shoulder projection, but the torso still has depth.
    width = float(
        np.clip(np.linalg.norm(pose[11] - pose[12]), 0.46 * torso, 1.12 * torso)
    )
    if runtime_trace is not None:
        geometry["width"] = round(width, 2)
    ids = [11, 12, 23, 24]
    for s in (11, 12):
        for k in (s + 2, s + 4):
            if np.linalg.norm(pose[k] - pose[k - 2]) > 1.65 * max(width, 0.68 * torso):
                break
            ids.append(k)
    extent = np.vstack(
        (pose[ids], shoulder + (hip - shoulder) * max(1.33, 1.1 * garment.length))
    )
    x0, y0 = np.maximum(
        0, np.floor(extent.min(0) - [0.85 * width, 0.48 * torso])
    ).astype(int)
    x1, y1 = np.minimum(
        [w, h], np.ceil(extent.max(0) + [0.85 * width, 0.24 * torso])
    ).astype(int)
    if x1 - x0 < 25 or y1 - y0 < 25:
        return finish("outside_frame")
    alternatives = alternate_arms(pose, vis, mirrored.pose_landmarks, (h,w), width, torso) if mirrored else {}
    candidates,guards,reasons = {},{},{}
    gray = None
    if verify_pose is not None and not garment.short and mirror_detector is None:
        gray = cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY)
        references = prior.copy()
        images = motion.direction_gray.copy()
        reversals = set()
        for s,old in recent.items():
            if (old[2,1]<old[0,1]-.5*width and pose[s+4,1]>pose[s,1]+.5*width
                    and pose[s+4,1]-old[2,1]>width):
                references[s],images[s] = old,previous_gray
                reversals.add(s)
        candidates,guards,reasons = direction_checks(
            references, pose, vis, width, (h,w), verify_pose,
            lambda: mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb),images,gray)
        # An untrusted observation can trigger IMAGE, never a flow-only override.
        for s in reversals:
            if reasons.get(s)=="flow":
                candidates.pop(s)
                reasons[s] = "unconfirmed_jump"
    original_roi = (x0,y0,x1,y1)
    if alternatives or candidates:
        extra = np.concatenate(list((alternatives or candidates).values()))
        lo = np.floor(extra.min(axis=0) - width * 0.35).astype(int)
        hi = np.ceil(extra.max(axis=0) + width * 0.35).astype(int)
        x0,y0 = np.maximum([0,0], np.minimum([x0,y0],lo))
        x1,y1 = np.minimum([w,h], np.maximum([x1,y1],hi))
    crop = rgb[y0:y1, x0:x1]
    segmentation_start = time.perf_counter()
    conf, _ = renderer.segment_roi(
        segmenter, mp, crop, (0, 0, crop.shape[1], crop.shape[0])
    )
    if (alternatives or candidates) and original_roi != (x0,y0,x1,y1):
        a,b,c,e = original_roi
        base_conf, _ = renderer.segment_roi(segmenter, mp, rgb[b:e,a:c], (0,0,c-a,e-b))
        conf[b-y0:e-y0,a-x0:c-x0] = base_conf
    if runtime_trace is not None:
        geometry["segmentation_ms"] = round((time.perf_counter()-segmentation_start)*1000,2)
        geometry["segmentation_calls"] = 1 + int(original_roi != (x0,y0,x1,y1))
    origin = np.float32([x0,y0])
    if candidates:
        support = ((conf[:,:,0] < .62) & ((conf[:,:,4] > .43) | (conf[:,:,2] > .3))
                   & (conf[:,:,1] <= .38) & (conf[:,:,3] <= .22) & (conf[:,:,5] <= .55))
        # Same tracked-person evidence as the production sleeve recovery.
        # A candidate also needs a visible elbow and wrist on this frame.
        if use_person_mask and result.segmentation_masks:
            person = result.segmentation_masks[0].numpy_view().squeeze()
            if person.shape == (h,w):
                support |= ((person[y0:y1,x0:x1] > .85) & (conf[:,:,1] <= .38)
                            & (conf[:,:,3] <= .22) & (conf[:,:,5] <= .55))
        for s,arm in candidates.items():
            def supported(joints):
                a,b,c = joints-origin
                return supported_segment(a,b,support,width) and supported_segment(b,c,support,width)
            primary = pose[[s,s+2,s+4]]
            flow_only = reasons[s]=="flow"
            primary_ok = supported(primary)
            alternate_ok = supported(arm)
            if runtime_trace is not None or primary_ok:
                main = arm_evidence(primary,support,pose,origin,width)
                alt = arm_evidence(arm,support,pose,origin,width)
                evidence = dict(primary=main,alternate=alt,flow_agrees=None)
                if runtime_trace is not None:
                    geometry.setdefault("arm_evidence",{})["right" if s==12 else "left"] = evidence
            if primary_ok:
                reasons[s] = "primary_supported"
                # A person/cloth line through a panel is not independent
                # evidence of a lowered forearm. Require agreement between
                # IMAGE inference and bidirectional LK on the current frame.
                panel_jump = (primary[2,1] > primary[0,1]+.5*width
                        and primary[2,1]-arm[2,1] > .85*width
                        and max(main["lower"]["broad"],main["lower"]["torso"])>=12)
                if panel_jump:
                    # An inconclusive second mask must not turn a torso
                    # crossing into a trusted reference for the next frame.
                    reasons[s] = "ambiguous_panel"
                if (panel_jump and s in references and not flow_only
                        and arm[2,1]<arm[0,1]-.35*width and arm[1,1]<arm[0,1]):
                    tracked = tracked_raised_arm(references[s],images[s],gray,pose[s],width)
                    evidence["flow_agrees"] = bool(tracked is not None and
                        np.max(np.linalg.norm(tracked-arm,axis=1)) <= .2*width)
                    if (evidence["flow_agrees"] and not alternate_ok and s not in reversals
                            and np.all((tracked>=origin)&(tracked<[x1,y1])) and supported(tracked)):
                        # A displaced IMAGE line can miss a thin raised sleeve.
                        # Require both limb segments on this image plus isolated
                        # flanks outside the torso before selecting the LK axis.
                        band = arm_evidence(tracked,support,pose,origin,width)
                        evidence["tracked"] = band
                        if band["lower"]["isolated"]>=8 and band["lower"]["torso"]==0:
                            alternatives[s] = tracked
                            reasons[s] = "verified_flow"
                    if (alternate_ok and evidence["flow_agrees"] and alt["lower"]["torso"]==0
                            and alt["lower"]["isolated"]<8):
                        evidence["distinct_forearm"] = distinct_forearm(arm-origin,crop,conf,width)
                    if (alternate_ok and evidence["flow_agrees"] and alt["lower"]["torso"]==0
                            and (alt["lower"]["isolated"]>=8 or evidence.get("distinct_forearm"))):
                        alternatives[s] = arm
                        reasons[s] = "verified_current_frame"
            elif not alternate_ok:
                # A valid second pose can still miss the segmented limb.
                # Retry only with corroborating current-image motion and
                # full support on both segments, never with old coordinates.
                retry = None
                if s in prior and s not in reversals and reasons[s] != "flow" and arm[2,1] < arm[0,1]-.35*width:
                    retry = tracked_raised_arm(prior[s],motion.direction_gray[s],gray,pose[s],width)
                if (retry is not None and np.max(np.linalg.norm(retry-arm,axis=1)) <= .35*width
                        and np.all((retry >= origin) & (retry < [x1,y1])) and supported(retry)):
                    alternatives[s] = retry
                    reasons[s] = "verified_flow"
                    continue
                reasons[s] = "candidate_unsupported"
            else:
                alternatives[s] = arm
                reasons[s] = "verified_flow" if reasons[s]=="flow" else "verified_current_frame"
        if not alternatives:
            # A failed check must not change the primary crop or coordinates.
            a,b,c,e = original_roi
            conf = conf[b-y0:e-y0,a-x0:c-x0]
            x0,y0,x1,y1 = original_roi
            crop = rgb[b:e,a:c]
    bands = {}
    if (gray is not None and fabric_guard and use_person_mask and result.segmentation_masks
            and garment.forearm_fraction == 1):
        person = result.segmentation_masks[0].numpy_view().squeeze()
        for s in (11,12):
            ids = [s,s+2,s+4]
            if (s in alternatives or s in reasons or min(vis[ids])<.55
                    or person.shape!=(h,w) or s+4 in motion.predicted):
                continue
            strip = raised_strip(crop,conf,person[y0:y1,x0:x1],pose[ids]-[x0,y0],width)
            if strip is not None:
                arm,bands[s] = strip
                alternatives[s] = arm + [x0,y0]
                guards[s] = []
                reasons[s] = "verified_strip"
    if reasons and runtime_trace is not None:
        geometry["direction_check"] = {("right" if s==12 else "left"):r for s,r in reasons.items()}
    debug = diagnostics if diagnostics is not None else ({} if debug_mode or runtime_trace is not None else None)
    if debug is not None:
        debug.update(
            continuity=bool(runtime_trace and runtime_trace.get("continuity")),
            **identity,
            roi=(int(x0), int(y0), int(x1), int(y1)),
            visibility=vis.copy(),
        )
    sleeve_context = None
    if experimental_sleeve_context and not garment.short:
        full_conf, _ = renderer.segment_roi(segmenter, mp, rgb, (0, 0, w, h))
        sleeve_context = full_conf[y0:y1, x0:x1]
    person_mask = None
    if use_person_mask and not garment.short and result.segmentation_masks:
        mask = result.segmentation_masks[0].numpy_view().squeeze()
        if mask.shape == (h, w):
            person_mask = mask[y0:y1, x0:x1]
    if runtime_trace is not None:
        runtime_trace["mask_frame_id"] = identity["frame_id"]
    output = dress(
        crop,
        conf,
        pose - np.array([x0, y0], np.float32),
        vis,
        depth,
        garment,
        width,
        torso,
        debug,
        sleeves=motion.sleeves, elbow_retry=elbow_retry, confirmed_arm=confirmed_arm,
        fabric_guard=fabric_guard,
        sleeve_context=sleeve_context,
        person_mask=person_mask,
        flow_arms={s for s in alternatives if reasons.get(s) in ("verified_flow","verified_strip")},
        strips_by_arm=bands,
        uncertain_axes={s for s,r in reasons.items() if r!="primary_supported"},
        verified_tips={s:[tip-origin for tip in guards[s]] for s in alternatives if s in guards},
        alternate={s: joints - [x0,y0] for s,joints in alternatives.items()},
        measured_pose=measured_pose - np.float32([x0, y0]),
    )
    if debug is not None:
        debug["states"] = {k: vars(v).copy() for k, v in motion.sleeves.items()}
        debug["temporal_ms"] = motion.processing_ms
        for wrist in motion.predicted:
            debug["reports"]["left" if wrist == 15 else "right"].append(
                ("predicted_wrist", float(vis[wrist]))
            )
        for label, strips in debug["meshes"].items():
            if not strips:
                continue
            raster = np.zeros((h, w), np.uint8)
            for strip in strips:
                for triangle in strip[FACES]:
                    cv2.fillConvexPoly(
                        raster,
                        np.rint((triangle + [x0, y0]) * 16).astype(np.int32),
                        1,
                        shift=4,
                    )
            raster[y0:y1, x0:x1] = 0
            debug["counts"][label]["roi_loss"] = int(raster.sum())
    if runtime_trace is not None:
        from geometry_trace import layers
        layers(geometry, debug, garment, alternatives, output, crop)
    if diagnostics is not None:
        from sleeve_trace import collect

        diagnostics["reason"] = "RENDERED" if output is not None else "low_coverage"
        composite = rgb.copy()
        if output is not None:
            composite[y0:y1, x0:x1] = output
        collect(diagnostics, garment, composite)
    if output is None:
        return finish("low_coverage")
    if verify_pose is not None:
        # History is for checking only. Keep the image, coordinates and
        # capture time together, even when just one arm needs a retry.
        arms, images, times = {}, {}, {}
        for s in (11,12):
            ids = [s,s+2,s+4]
            reason = reasons.get(s)
            if gray is None or min(vis[ids]) < .55 or reason in ("verified_flow","verified_strip"):
                continue
            if reason in (None,"verified_current_frame","primary_supported"):
                arms[s] = alternatives.get(s,pose[ids]).copy()
                images[s], times[s] = gray, stamp
            elif s in prior:
                arms[s] = prior[s]
                images[s], times[s] = motion.direction_gray[s], motion.direction_stamp[s]
        motion.direction, motion.direction_gray, motion.direction_stamp = arms, images, times
        motion.last_gray = gray
        if runtime_trace is not None and reasons:
            geometry["direction_reference_age_ms"] = {
                ("right" if s==12 else "left"):stamp-times[s] if s in times else None
                for s in reasons}
    if trace_mode:
        from sleeve_trace import preview

        rgb = preview(diagnostics, debug_mode.split("-")[1])
        return finish("RENDERED")
    if runtime_trace is not None and geometry.get("view") in ("axes","body","left","right"):
        from geometry_trace import direction_view
        rgb = direction_view(rgb,output,debug,geometry)
        return finish("RENDERED")
    if runtime_trace is not None and os.getenv("VTON_LAYER_VIEW") == "1":
        # Browser mirrors the entire bitmap. Reverse columns to keep reading order.
        pose_view = rgb.copy()
        pose_view[y0:y1,x0:x1] = debug_view(crop, debug, "pose")
        # Orange raw joints, green filtered joints, magenta accepted cuff.
        for stage,color,radius in (("raw",(255,155,0),5),("filtered",(0,255,0),3)):
            for k in range(11,17):
                point = geometry[stage]["points"][k][:2]
                if None not in point:
                    cv2.circle(pose_view,tuple(np.rint(point).astype(int)),radius,color,1)
        for label in ("left","right"):
            if "cuff" in geometry[label]:
                cv2.drawMarker(pose_view,tuple(np.rint(geometry[label]["cuff"]).astype(int)),
                               (255,0,255),cv2.MARKER_CROSS,14,2)
        raw_view = np.zeros_like(rgb)
        raw_view[y0:y1,x0:x1] = debug["raw"]
        mask_view = np.zeros_like(rgb)
        mask_view[y0:y1,x0:x1,0] = debug["protection"] * 255
        mask_view[y0:y1,x0:x1,1] = debug["alpha"] * 255
        mask_view[y0:y1,x0:x1,2] = debug["sleeve_alpha"] * 255
        crop[:] = output
        rgb = np.vstack((np.hstack((raw_view,pose_view)), np.hstack((rgb,mask_view))))
        geometry["mosaic"] = True
        return finish("RENDERED")
    if debug_mode:
        output = debug_view(crop, debug, debug_mode)
        if debug_mode in ("raw", *MASKS):
            rgb[:] = 0
    crop[:] = output
    return finish("RENDERED")
