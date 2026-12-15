"""Articulated showroom garments. Coordinates are in the current camera frame."""

import hashlib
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

    def select(self, strips, short, report):
        complete = len(strips) == (1 if short else 2)
        if not complete:
            self.status = "UNCERTAIN" if self.status == "VALID" else "LOST"
        elif self.status == "LOST":
            self.status = "RECOVERING"
            # Confirm a recovered forearm twice. Never revive rejected geometry.
            if not short:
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
    for wrist in (15, 16):
        # Keep the filtered hull inside Motion's existing two-pixel jitter
        # band. Add current palm evidence when the wrist outruns it.
        if (
            measured_pose is not None
            and vis[wrist] >= 0.55
            and np.linalg.norm(measured_pose[wrist] - pose[wrist]) > 2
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
                    hands,
                    pt,
                    tuple(np.rint(pose[k]).astype(int)),
                    1,
                    max(3, round(width * 0.21)),
                )
        if vis[wrist] >= 0.55 and len(fingers) >= 2:
            hull = cv2.convexHull(np.rint([pose[wrist], *fingers]).astype(np.int32))
            cv2.fillConvexPoly(palms, hull, 1)
    hand_mask = ((hands > 0) & (skin | ~clothes)) | (palms > 0)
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
    limb = (clothes | skin) & (conf[:, :, 0] < 0.62) & ~protected
    for index in sorted(
        (0, 1), key=lambda i: depth[12 - i : 17 : 2].mean(), reverse=True
    ):
        s = 12 - index
        label = ("right", "left")[index]
        log = reports[label]
        arm = pose[[s, s + 2, s + 4]]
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
        strips = build_strips(
            arm,
            side,
            width,
            torso,
            garment.short,
            reports[label],
            checks[label] if debug is not None else None,
            cuff_at_wrist=garment.cuff_at_wrist,
        )
        if sleeves is not None:
            strips = sleeves[label].select(strips, garment.short, log)
        for points, uv in strips:
            front = (
                uv[0, 1] > 0.0 and min(depth[s + 2], depth[s + 4]) < depth[s] - 0.025
            )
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
                trace,
            )
            meshes[label].append(points)
            uv_maps[label].append(uv)
    arms = layer[:, :, 3] > 0
    panel[arms] = layer[:, :, :3][arms]
    foreground = conf[:, :, 0] < 0.62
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
    coverage = (body | arms) & foreground & ~protected
    # Reject isolated scraps after occlusion, keeping torso and joint-connected pieces.
    seeds = (body & (np.abs(x) < 0.23) & (y > 0.05) & (y < 0.88)) | (
        arms & (skeleton > 0)
    )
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
    if trace_mode and diagnostics is None:
        diagnostics = {}

    def finish(reason):
        if reason not in ("RENDERED", "stale_frame"):
            motion.reset()
        if diagnostics is not None:
            diagnostics["reason"] = reason
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), {
            **identity,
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
    result = detector.detect_for_video(
        mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), timestamp
    )
    if not result.pose_landmarks:
        motion.previous = None
        return finish("no_pose")
    points = result.pose_landmarks[0]
    pose = np.array([(p.x * w, p.y * h) for p in points], np.float32)
    vis = np.array([p.visibility or 0 for p in points], np.float32)
    depth = np.array([p.z for p in points], np.float32)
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
        return finish("low_landmark_visibility")
    bad = ~np.isfinite(pose).all(axis=1) | ~np.isfinite(vis) | ~np.isfinite(depth)
    if bad[[11, 12, 23, 24]].any():
        return finish("invalid_torso")
    depth[bad] = 0
    pose[bad] = 0
    vis[bad] = 0
    measured_pose = pose
    pose = motion.update(pose, vis, (h, w), identity["capture_ms"], session, rgb)
    motion.frame_id = identity["frame_id"]
    for s in (11, 12):
        if bad[s + 2]:
            pose[s + 2] = pose[s]
        if bad[s + 4]:
            pose[s + 4] = pose[s + 2]
    shoulder = pose[11:13].mean(0)
    hip = pose[23:25].mean(0)
    torso = float(np.linalg.norm(hip - shoulder))
    if torso < 40 or torso > h * 1.35 or hip[1] - shoulder[1] < 0.5 * torso:
        return finish("unsupported_orientation")
    # A side view narrows the shoulder projection, but the torso still has depth.
    width = float(
        np.clip(np.linalg.norm(pose[11] - pose[12]), 0.46 * torso, 1.12 * torso)
    )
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
    crop = rgb[y0:y1, x0:x1]
    conf, _ = renderer.segment_roi(
        segmenter, mp, crop, (0, 0, crop.shape[1], crop.shape[0])
    )
    debug = diagnostics if diagnostics is not None else ({} if debug_mode else None)
    if debug is not None:
        debug.update(
            **identity,
            roi=(int(x0), int(y0), int(x1), int(y1)),
            visibility=vis.copy(),
        )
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
        sleeves=motion.sleeves,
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
    if diagnostics is not None:
        from sleeve_trace import collect

        diagnostics["reason"] = "RENDERED" if output is not None else "low_coverage"
        composite = rgb.copy()
        if output is not None:
            composite[y0:y1, x0:x1] = output
        collect(diagnostics, garment, composite)
    if output is None:
        return finish("low_coverage")
    if trace_mode:
        from sleeve_trace import preview

        rgb = preview(diagnostics, debug_mode.split("-")[1])
        return finish("RENDERED")
    if debug_mode:
        output = debug_view(crop, debug, debug_mode)
        if debug_mode in ("raw", *MASKS):
            rgb[:] = 0
    crop[:] = output
    return finish("RENDERED")
