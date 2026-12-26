"""Deterministic test fixture for two synchronized views. Ground-truth detections only."""

import secrets
import subprocess
import time
from math import pi, sin

import cv2 as cv
import numpy as np

from ledger import BASE, DEFAULTS, Store
from vision import Fusion, Tracker

# t0, t1, origin side, lane, test identity, approaches then reverses
W, H = 480, 330
WALKS = [
    (0, 3, 1, 0.32, 0, False),
    (0.3, 3.4, 1, 0.7, 1, False),
    (3.6, 6.6, -1, 0.32, 0, False),
    (3.6, 6.6, 1, 0.7, 2, False),
    (7, 10, 1, 0.32, 0, False),
    (7, 10, 1, 0.7, 3, True),
]


def scene(t, cam, walks=WALKS):
    for start, end, step, lane, identity, reverse in walks:
        if not start <= t <= end:
            continue
        progress = (t - start) / (end - start)
        if reverse:
            progress = 0.47 * sin(progress * pi)
        v = 0.6 + (progress - 0.5) * 0.67 * step * (1 - 2 * cam)
        x = int((1 - lane if cam else lane) * W)
        y = int(v * H)
        size = int(45 + v * 98)
        box = np.array([x - 0.21 * size, y - size, x + 0.21 * size, y])
        yield box, identity, (step > 0) != bool(cam)


def run(walks=WALKS):
    ts = [Tracker(), Tracker()]
    fusion = Fusion()
    out = []
    for k in range(121):
        for i in range(2):
            dets = [
                (box, (1, np.eye(4, dtype=np.float32)[j], None) if front else None)
                for box, j, front in scene(k / 12, i, walks)
            ]
            fusion.queue.extend(
                ts[i].step(
                    dets, k / 12, i, dict(DEFAULTS["cameras"][i], line=0.6), (H, W)
                )
            )
        out += list(fusion.flush(k / 12, 1))
    return out + list(fusion.flush(12, 1))


def simulate():
    db = Store(":memory:", secrets.token_hex(32))
    start = time.time() - 12
    with db.tx():
        db.run("UPDATE shifts SET start=?", start)
        events = []
        for p in run():
            pid = db.observe(p.key, p.direction, start + p.at, p.vec, None, p.problem)
            events.append(dict(pid=pid, at=p.at, direction=p.direction))
        s = db.snapshot(time.time())
    db.db.close()
    return dict(
        events=events, entries=s["entries"], exits=s["exits"], inside=s["inside"]
    )


def render():
    # Developer-only video fixture builder. No external assets or services.
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{2 * W}x{H}",
        "-framerate",
        "12",
        "-i",
        "-",
        "-an",
        "-c:v",
        "libvpx-vp9",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "26",
        "-b:v",
        "0",
        str(BASE / "static/walk.webm"),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for k in range(121):
        cams = []
        for i in range(2):
            img = np.full((H, W, 3), (57, 41, 25), np.uint8)
            for x in range(0, W, 30):
                cv.line(img, (x, 0), (x, H), (68, 52, 36))
            for y in range(0, H, 30):
                cv.line(img, (0, y), (W, y), (68, 52, 36))
            line = (142, 246, 74) if not i else (255, 206, 98)
            for x in range(0, W, 18):
                cv.line(img, (x, 198), (x + 10, 198), line, 2)
            cv.putText(
                img,
                "01 / ENTRY" if not i else "02 / EXIT",
                (12, 24),
                cv.FONT_HERSHEY_SIMPLEX,
                0.54,
                line,
                1,
                cv.LINE_AA,
            )
            for box, j, front in scene(k / 12, i):
                x, y = int((box[0] + box[2]) / 2), int(box[3])
                size = y - box[1]

                def pt(dx, dy):
                    return int(x + dx * size), int(y - dy * size)

                color = [
                    (134, 188, 252),
                    (223, 132, 170),
                    (222, 187, 73),
                    (195, 210, 168),
                ][j]
                for d in [-1, 1]:
                    a = d * sin(k * 0.74 + j)
                    cv.line(
                        img,
                        pt(d * 0.08, 0.45),
                        pt(d * 0.1, 0.04 + 0.075 * (1 + a)),
                        (180, 165, 148),
                        int(size * 0.1),
                        cv.LINE_AA,
                    )
                    cv.line(
                        img,
                        pt(d * 0.12, 0.69),
                        pt(d * 0.19, 0.41 + 0.1 * a),
                        color,
                        int(size * 0.075),
                        cv.LINE_AA,
                    )
                cv.rectangle(img, pt(-0.125, 0.75), pt(0.125, 0.4), color, -1)
                cv.circle(
                    img,
                    pt(0, 0.875),
                    int(size * 0.103),
                    (170, 202, 234) if front else (84, 77, 72),
                    -1,
                    cv.LINE_AA,
                )
                if front:
                    for d in [-1, 1]:
                        cv.circle(img, pt(0.045 * d, 0.88), 2, (45, 40, 39), -1)
                cv.rectangle(
                    img, tuple(box[:2].astype(int)), tuple(box[2:].astype(int)), line, 1
                )
            cams.append(img)
        proc.stdin.write(np.hstack(cams).tobytes())
    proc.stdin.close()
    assert proc.wait() == 0


if __name__ == "__main__":
    render()
    print(simulate())
