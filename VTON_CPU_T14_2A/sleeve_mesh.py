"""T16-QA-1B. All positions are unmirrored crop pixels, UV runs outer to inner."""

import cv2
import numpy as np

# Each cross section includes a centre vertex so the three joint anchors
# stay on the centreline even when width and direction change together.
FACES = np.int32([[0, 1, 3], [1, 4, 3], [1, 2, 4], [2, 5, 4]])
REFERENCE = np.float32(
    [[-0.30, 0], [0, 0], [0.30, 0], [-0.25, 0.75], [0, 0.75], [0.25, 0.75]]
)


def check_strip(points, side, scale, fraction=1.0, checks=None):
    """Check signed winding and principal stretches in body-width units."""
    if not np.isfinite(points).all() or scale <= 0:
        return "invalid", 0.0
    tri = points[FACES]
    edges = (tri[:, 1:] - tri[:, :1]) / scale
    det = edges[:, 0, 0] * edges[:, 1, 1] - edges[:, 0, 1] * edges[:, 1, 0]
    if checks is not None:
        checks.append(
            {
                "flipped": int((det * side <= -0.001).sum()),
                "degenerate": int((np.abs(det) < 0.001).sum()),
                "triangles": len(det),
            }
        )
    if np.any(np.abs(det) < 0.001):
        return "degenerate", 0.0
    if np.any(det * side < 0):
        return "flipped", 0.0
    ref = REFERENCE[FACES].copy()
    ref[:, :, 1] *= fraction
    transform = np.linalg.solve(ref[:, 1:] - ref[:, :1], edges)
    stretches = np.linalg.svd(transform, compute_uv=False)
    peak = float(stretches.max())
    if peak > 3.25 or stretches.min() < 0.035:
        return "stretch", peak
    return "ok", peak


def section(point, normal, radius):
    return point + np.float32([[-radius], [0], [radius]]) * normal


def build_strips(
    joints, side, width, torso, short, report, checks=None, *, cuff_at_wrist=False, retry_joint=False
):
    """Use a shared elbow edge, bounded on tight folds and foreshortening."""
    shoulder, elbow, wrist = joints
    scale = max(width, 0.68 * torso)
    lengths = np.linalg.norm(np.diff(joints, axis=0), axis=1)
    valid = (lengths >= 2) & (lengths <= 1.65 * scale)
    if not valid[0]:
        report.append(("upper_rejected", float(lengths[0])))
        return []
    upper = (elbow - shoulder) / lengths[0]
    lower = (wrist - elbow) / lengths[1] if valid[1] else upper

    def normal(t):
        return side * np.float32([t[1], -t[0]])

    n0, n1 = normal(upper), normal(lower)
    radius = max(width, 0.56 * torso)
    start = section(shoulder - 0.075 * radius * upper, n0, 0.30 * radius)
    if short:
        end = section(shoulder + 0.62 * (elbow - shoulder), n0, 0.26 * radius)
        candidates = [(start, end, 0.0, 1.0, 0.62)]
    else:
        mid = n0 + n1
        norm = float(np.linalg.norm(mid))
        # Above 120 degrees the bisector would pinch the inside triangles.
        folded = norm <= 1.0
        if not folded and valid[1]:
            mid /= norm
            # Limit the inside corner to avoid crossing a neighbouring edge.
            bend = abs(float(mid @ upper))
            r = min(
                0.25 * radius / max(0.77, norm / 2),
                0.70 * min(lengths) / max(0.01, bend),
            )
            joint = section(elbow, mid, r)
        else:
            joint = section(
                elbow + (0.17 * radius * upper if folded else 0), n0, 0.25 * radius
            )
        candidates = [(start, joint, 0.0, 0.5, 1.0)]
        if valid[1]:
            if folded:
                # Nearly folded back: two overlapping ends instead of a bow tie.
                joint = section(elbow - 0.17 * radius * lower, n1, 0.25 * radius)
            cuff = wrist if cuff_at_wrist else wrist + 0.17 * radius * lower
            end = section(cuff, n1, 0.205 * radius)
            candidates.append((joint, end, 0.5, 1.0, 1.0))
        else:
            report.append(("lower_rejected", float(lengths[1])))
    # Either side of the shared bisector can invert on a tight bend.
    # Validate both replacement strips before committing the split.
    if retry_joint and len(candidates) == 2 and not folded:
        state, _ = check_strip(np.vstack((start, joint)), side, scale)
        if state == "ok":
            state, _ = check_strip(np.vstack((joint, end)), side, scale)
        if state in ("stretch", "flipped", "degenerate"):
            # A short projection has less room for an oblique cross section.
            # Bias the common seam towards its normal, keeping both centres
            # and the UV boundary fixed. Fall back to the validated overlap.
            seam = n0 / np.sqrt(lengths[0]) + n1 / np.sqrt(lengths[1])
            shared = section(elbow, seam / np.linalg.norm(seam), .25 * radius)
            for kind,a,b in (
                ("shared",shared,shared),
                ("split",section(elbow + .17*radius*upper,n0,.25*radius),
                         section(elbow - .17*radius*lower,n1,.25*radius)),
            ):
                if all(check_strip(np.vstack(pair), side, scale)[0] == "ok"
                       for pair in ((start, a), (b, end))):
                    report.append((kind+"_"+state,0.0))
                    candidates = [(start, a, 0., .5, 1.), (b, end, .5, 1., 1.)]
                    break
    strips = []
    for a, b, v0, v1, fraction in candidates:
        points = np.vstack((a, b)).astype(np.float32)
        state, peak = check_strip(points, side, scale, fraction, checks)
        report.append((state, peak))
        if state == "ok":
            uv = np.float32([[u, v] for v in (v0, v1) for u in (0, 0.5, 1)])
            strips.append((points, uv))
        else:
            break
    return strips


def paint_strip(layer, fabric, points, uv, clothing, body, x, side, front, trace=None, core=None, local_depth=None, forearm_z=None):
    """Rasterize one continuous UV map. Only one layer owns each output pixel."""
    h, w = layer.shape[:2]
    lo = np.maximum(0, np.floor(points.min(0)).astype(int))
    hi = np.minimum([w, h], np.ceil(points.max(0)).astype(int) + 1)
    if np.any(hi <= lo):
        return
    roi = np.s_[lo[1] : hi[1], lo[0] : hi[0]]
    rw, rh = hi - lo
    atlas = np.full((rh, rw, 2), -1, np.float32)
    owners = np.zeros((rh, rw), np.uint8)
    triangles = points[FACES] - lo.astype(np.float32)
    for i, tri in enumerate(triangles, 1):
        cv2.fillConvexPoly(owners, np.rint(tri * 16).astype(np.int32), i, shift=4)
    for i, tri in enumerate(triangles, 1):
        yy, xx = np.nonzero(owners == i)
        if not len(xx):
            continue
        affine = cv2.getAffineTransform(tri, uv[FACES[i - 1]]).astype(np.float32)
        atlas[yy, xx] = (
            np.column_stack((xx, yy)).astype(np.float32) @ affine[:, :2].T
            + affine[:, 2]
        )
    # Permit extra width only on actual clothing. Keep the central zip and
    # lapels unless a nearer forearm physically crosses the torso.
    outer = np.abs(atlas[:, :, 0] - 0.5) * 2
    inside = (owners > 0) & (clothing[roi] | (outer < 0.71))
    if trace is not None:
        if uv[0, 1] > 0:
            trace["lower"] = np.zeros((h, w), bool)
            trace["lower"][roi] = owners > 0
            trace["lower_support"] = np.zeros((h, w), bool)
            trace["lower_support"][roi] = inside
        trace["raw"][roi] |= owners > 0
        trace["supported"][roi] |= inside
    allowed = ~body[roi] | (-side * x[roi] >= .44)
    middle = outer < .68
    if local_depth is not None:
        # Keep the existing draw order in the depth uncertainty band.
        (sr, sl, hr, hl, elbow, wrist), y, evidence = local_depth
        reliable = inside & middle & evidence[roi]
        z = elbow + (wrist-elbow)*np.clip(2*atlas[:,:,1]-1,0,1)
        ys, xs = np.nonzero(reliable & ~allowed)
        t = np.clip(y[roi][ys,xs],0,1)
        u = np.clip(x[roi][ys,xs]+.5,0,1)
        shoulders = sr + (sl-sr)*u
        hips = hr + (hl-hr)*u
        torso_z = shoulders + (hips-shoulders)*t
        if front:
            behind = z[ys,xs] > torso_z + .025
            inside[ys[behind],xs[behind]] = False
            if trace is not None:
                trace["depth_behind_body"] = int(behind.sum())
        else:
            nearer = z[ys,xs] < torso_z - .025
            allowed[ys,xs] = nearer
            if trace is not None:
                trace["depth_promoted"] = int(nearer.sum())
    if front:
        allowed |= middle
    inside &= allowed
    if forearm_z is not None:
        stored = forearm_z[roi]
        if local_depth is None:
            # An intervening upper arm replaces the previous owner.
            stored[inside] = np.inf
        else:
            behind = inside & reliable & (z > stored + .025)
            inside &= ~behind
            stored[inside & reliable] = z[inside & reliable]
            if trace is not None:
                trace["depth_behind_arm"] = int(behind.sum())
    if not np.any(inside):
        return
    if core is not None:
        # Later strips own overlaps. Upper arm texels may seed colour only.
        core[roi][inside] = 0
        core[roi][inside & (outer < .60)] = side * (2 if uv[0,1] > 0 else 1)
    if trace is not None:
        if uv[0, 1] > 0:
            trace["lower_paint"] = np.zeros((h, w), bool)
            trace["lower_paint"][roi] = inside
        trace["painted"][roi] |= inside
        trace["owner"][roi][inside] = side
    np.clip(atlas, 0, 1, out=atlas)
    atlas *= np.float32([fabric.shape[1] - 1, fabric.shape[0] - 1])
    patch = cv2.remap(
        fabric, atlas, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
    )
    layer[roi][inside, :3] = patch[inside]
    layer[roi][inside, 3] = 255
