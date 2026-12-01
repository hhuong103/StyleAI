"""Render Mira's photographic cutout through eight 2D poses as alpha VP9."""
import math
from pathlib import Path
import subprocess

import cv2
import numpy as np


DEST = Path(__file__).resolve().parents[1] / "apps/web/public/images/vell-assistant/mira-video"
WIDTH, HEIGHT, FPS = 512, 640, 24
SCALE = 0.365
OFFSET = np.array([44, 68])


def point(x, y):
    return np.array([x, y]) * SCALE + OFFSET


def smoothstep(value):
    t = np.clip(value, 0, 1)
    return t * t * (3 - 2 * t)


def arm_pose(image, arm, torso, x, y, lift, flex):
    shoulder = point(665, 326)
    elbow = point(680, 545)
    inverse = cv2.getRotationMatrix2D(tuple(shoulder), -lift, 1).astype(np.float32)
    arm_x = inverse[0, 0] * x + inverse[0, 1] * y + inverse[0, 2]
    arm_y = inverse[1, 0] * x + inverse[1, 1] * y + inverse[1, 2]
    ex, ey = elbow.astype(np.float32)
    angle = math.radians(flex) * smoothstep((arm_y - ey + 9) / 26)
    cos, sin = np.cos(angle), np.sin(angle)
    ax, ay = arm_x - ex, arm_y - ey
    sleeve = cv2.remap(arm, ex + ax * cos - ay * sin,
                       ey + ax * sin + ay * cos, cv2.INTER_LINEAR)
    body = cv2.remap(torso, x, y, cv2.INTER_LINEAR)
    posed = sleeve + body * (1 - sleeve[:, :, 3:4])
    blend = smoothstep(lift / 2)
    return image * (1 - blend) + posed * blend


def main():
    photo = cv2.imread(str(DEST / "portrait.png"), cv2.IMREAD_UNCHANGED)[:, :, [2, 1, 0, 3]]
    photo = photo.astype(np.float32) / 255
    photo[:, :, :3] *= photo[:, :, 3:4]
    image = cv2.warpAffine(photo, np.array([[SCALE, 0, OFFSET[0]], [0, SCALE, OFFSET[1]]]), (WIDTH, HEIGHT))
    yy, xx = np.mgrid[:HEIGHT, :WIDTH].astype(np.float32)
    photo_y = (yy - np.float32(OFFSET[1])) / SCALE
    # Shift the full silhouette across each row, tapering toward the feet.
    # The profile photo has no clean arm layer or hidden jacket pixels.
    body_lean = smoothstep((1150 - photo_y) / 900)
    photo_x = (xx - np.float32(OFFSET[0])) / SCALE
    # Trace the sleeve's inner edge through the gaps beside the jacket and hand.
    seam = np.interp(photo_y, [285, 325, 425, 475, 525, 575, 625, 675,
                              725, 775, 825, 875, 895, 915],
                     [630, 650, 641, 637, 636, 645, 654, 660,
                      668, 671, 668, 663, 661, 657])
    split = smoothstep((photo_x - seam + 2) / 4)
    arm_mask = split * smoothstep((photo_y - 270) / 38)
    arm_mask *= smoothstep((928 - photo_y) / 12)
    arm = image * arm_mask.astype(np.float32)[..., None]
    # Keep an overlapping cap at the shoulder, but remove the original sleeve
    # beneath it so it cannot remain visible along the side during a lift.
    removal = split * smoothstep((photo_y - 335) / 92)
    removal *= smoothstep((928 - photo_y) / 12)
    clean_torso = image * (1 - removal.astype(np.float32)[..., None])

    def spot(x, y, sx, sy):
        cx, cy = point(x, y)
        return np.exp(-((xx - cx) / sx) ** 2 - ((yy - cy) / sy) ** 2)

    head = spot(510, 117, 100, 69)
    torso = spot(510, 480, 115, 94)
    eyes = spot(483, 123, 8, 2.6) + spot(546, 122, 8, 2.6)
    _, ey = point(510, 123)
    _, my = point(514, 186)
    mouth = spot(514, 186, 11, 4)
    feet = np.clip((yy - point(0, 795)[1]) / 275, 0, 1) ** 1.24
    side = np.tanh((xx - point(510, 0)[0]) / 5)

    def frame(clip, phase):
        envelope = math.sin(math.pi * phase) ** 2
        beat = 2 * math.pi * phase
        shift = tilt = nod = lean = talking = lift = flex = 0
        dx = xx.copy()
        dy = yy.copy()
        if clip == "greeting":
            lift = 12 * envelope
            flex = (27 + 5 * math.sin(beat * 2)) * envelope
            lean = 5 * envelope
            nod = 4 * math.sin(beat) * envelope
            tilt = 3 * envelope
        elif clip == "presenting":
            lift = 19 * envelope
            flex = 32 * envelope
            lean = 9 * envelope
            nod = 3 * math.sin(beat) * envelope
            shift = 4 * envelope
        elif clip == "speaking":
            lean = 3 * math.sin(beat * 2) * envelope
            talking = 0.32 * math.sin(beat * 17) ** 2
            nod = math.sin(beat * 3) * envelope
        elif clip == "thinking":
            lean = -4 * envelope
            tilt, shift = -5 * envelope, -4 * envelope
        elif clip == "listening":
            tilt = -5 * envelope
            nod = 4 * math.sin(beat * 2) * envelope
        elif clip.startswith("walk"):
            direction = 1 if clip == "walk-right" else -1
            gait = math.sin(beat * 2)
            dx -= direction * (side * gait * 13 * feet + 2 * envelope * torso)
            dy += (np.maximum(0, side * gait) * 11 * feet
                   + abs(gait) * 2 * torso) * envelope
            lean = direction * gait * 3 * envelope
        dx -= body_lean * lean
        dx -= head * (shift + tilt * (yy - point(510, 160)[1]) / 40)
        dy -= head * nod + torso * (1 - math.cos(beat * 2))
        blink = max(math.exp(-((phase - center) / 0.012) ** 2) for center in (0.32, 0.74))
        dy += (yy - ey) * eyes * blink * 1.8
        dy -= (yy - my) * mouth * talking
        rendered = cv2.remap(image, dx, dy, cv2.INTER_LINEAR)
        if lift > 0:
            rendered = arm_pose(rendered, arm, clean_torso, dx, dy, lift, flex)
        alpha = rendered[:, :, 3:4]
        rendered[:, :, :3] /= np.maximum(alpha, 0.0001)
        return np.ascontiguousarray(np.clip(rendered * 255, 0, 255).astype(np.uint8))

    cv2.imwrite(str(DEST / "poster.webp"), frame("idle", 0)[:, :, [2, 1, 0, 3]], [cv2.IMWRITE_WEBP_QUALITY, 92])
    for clip, seconds in {"idle": 6, "greeting": 4, "listening": 5, "thinking": 5,
                          "speaking": 6, "walk-left": 2, "walk-right": 2,
                          "presenting": 4}.items():
        output = DEST / f"{clip}.webm"
        temporary = output.with_suffix(".rendering.webm")
        command = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
            "-pixel_format", "rgba", "-video_size", f"{WIDTH}x{HEIGHT}",
            "-framerate", str(FPS), "-i", "-", "-an", "-c:v", "libvpx-vp9",
            "-pix_fmt", "yuva420p", "-auto-alt-ref", "0", "-deadline", "realtime",
            "-cpu-used", "6", "-crf", "26", "-b:v", "0", str(temporary),
        ]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
            for i in range(seconds * FPS):
                process.stdin.write(frame(clip, i / (seconds * FPS - 1)).tobytes())
            process.stdin.close()
            if process.wait():
                raise RuntimeError(f"FFmpeg failed for {clip}")
        temporary.replace(output)
        print(clip, flush=True)


if __name__ == "__main__":
    main()
