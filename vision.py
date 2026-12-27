"""Two-stream capture, local CPU inference, track crossing and conservative fusion."""

import os
import threading
import time
import uuid
from dataclasses import dataclass, field

import numpy as np

os.environ.setdefault("OPENCV_FFMPEG_LOGLEVEL", "-8")
os.environ.setdefault("OPENCV_LOG_LEVEL", "SILENT")
import cv2 as cv
from scipy.optimize import linear_sum_assignment

from ledger import BASE

cv.setNumThreads(2)
if hasattr(cv, "setLogLevel"):
    cv.setLogLevel(0)


def jpeg(img):
    return cv.imencode(".jpg", img, [cv.IMWRITE_JPEG_QUALITY, 86])[1].tobytes()


def crop(img, box, size=144):
    h, w = img.shape[:2]
    x, y, r, b = box
    cut = img[max(0, int(y)) : min(h, int(b)), max(0, int(x)) : min(w, int(r))]
    if cut.size:
        return jpeg(cv.resize(cut, (size, size)))


class Detector:
    def __init__(self):
        root = BASE / "models"
        self.net = cv.dnn.readNet(str(root / "yolox_tiny.onnx"))
        self.face = cv.FaceDetectorYN.create(
            str(root / "face_detection_yunet_2023mar.onnx"), "", (320, 320), 0.76
        )
        self.rec = cv.FaceRecognizerSF.create(
            str(root / "face_recognition_sface_2021dec.onnx"), ""
        )
        self.grid = np.concatenate(
            [
                np.array([(x, y, s) for y in range(416 // s) for x in range(416 // s)])
                for s in (8, 16, 32)
            ]
        )

    def persons(self, img):
        h, w = img.shape[:2]
        scale = 416 / max(h, w)
        a = cv.resize(img, (int(w * scale), int(h * scale)))
        pad = np.full((416, 416, 3), 114, np.uint8)
        pad[: a.shape[0], : a.shape[1]] = a
        self.net.setInput(cv.dnn.blobFromImage(pad))
        out = self.net.forward()[0]
        scores = out[:, 4] * out[:, 5]
        ok = scores > 0.32
        g = self.grid[ok]
        sizes = np.exp(out[ok, 2:4]) * g[:, 2:] / scale
        left = (out[ok, :2] + g[:, :2]) * g[:, 2:] / scale - sizes / 2
        boxes = np.hstack([left, sizes])
        result = []
        for i in cv.dnn.NMSBoxes(boxes.tolist(), scores[ok].tolist(), 0.32, 0.48):
            x, y, dx, dy = boxes[i]
            result.append(
                np.array([max(0, x), max(0, y), min(w, x + dx), min(h, y + dy)])
            )
        return result

    def faces(self, img):
        h, w = img.shape[:2]
        self.face.setInputSize((w, h))
        faces = self.face.detect(img)[1]
        for f in () if faces is None else faces:
            x, y, dx, dy = f[:4]
            photo = crop(
                img, (x - 0.3 * dx, y - 0.35 * dy, x + 1.3 * dx, y + 1.17 * dy)
            )
            aligned = self.rec.alignCrop(img, f)
            sharp = cv.Laplacian(
                cv.cvtColor(aligned, cv.COLOR_BGR2GRAY), cv.CV_64F
            ).var()
            q = float(f[-1] * min(dx, dy) * min(sharp / 80, 1))
            vec = None
            if (
                dx >= 36
                and f[-1] >= 0.83
                and sharp > 22
                and abs(f[8] - x - dx * 0.5) < dx * 0.29
            ):
                v = self.rec.feature(aligned).ravel()
                vec = v / np.linalg.norm(v)
            yield (x + dx / 2, y + dy / 2), (q, vec, photo)

    def detect(self, img):
        # Lift dark scenes locally, while keeping the operator's preview unchanged.
        if img[::20, ::20].mean() < 68:
            lab = cv.cvtColor(img, cv.COLOR_BGR2LAB)
            lab[:, :, 0] = cv.createCLAHE(2.0, (8, 8)).apply(lab[:, :, 0])
            img = cv.cvtColor(lab, cv.COLOR_LAB2BGR)
        boxes = self.persons(img)
        faces = [[] for _ in boxes]
        for i, (l, t, r, b) in enumerate(boxes):
            # Keep full pixel resolution for faces, skip empty background.
            dx = (r - l) * 0.12
            left = max(0, int(l - dx))
            top = max(0, int(t - dx))
            region = img[top : int(t + 0.6 * (b - t)), left : int(r + dx)]
            if min(region.shape[:2]) < 40:
                continue
            for (x, y), info in self.faces(region):
                x += left
                y += top
                inds = [
                    k
                    for k, (x1, y1, x2, y2) in enumerate(boxes)
                    if x1 < x < x2 and y1 < y < y1 + 0.48 * (y2 - y1)
                ]
                if inds == [i]:
                    faces[i].append(info)
        return [(b, f[0] if len(f) == 1 else None) for b, f in zip(boxes, faces)]


@dataclass
class Passage:
    cam: int
    direction: str
    at: float
    lane: float
    vec: object = None
    photo: bytes = None
    problem: str = None
    key: str = field(default_factory=lambda: uuid.uuid4().hex)


class Track:
    def __init__(self, box, at):
        self.box = box
        self.velocity = np.zeros(4)
        self.at = at
        self.side = self.count = self.quality = 0
        self.photo = self.vec = None
        self.conflict = False

    def update(self, box, face, at, cam, cfg, shape):
        self.velocity = 0.55 * self.velocity + 0.45 * (box - self.box) / max(
            0.04, at - self.at
        )
        self.at, self.box = at, box
        if face:
            q, vec, photo = face
            if (
                self.vec is not None
                and vec is not None
                and np.dot(self.vec, vec) < 0.22
            ):
                self.conflict = True
            if vec is not None and (self.vec is None or q > self.quality):
                self.quality, self.vec, self.photo = q, vec, photo
            elif self.photo is None:
                self.photo = photo
        h, w = shape[:2]
        x, y = (box[0] + box[2]) / (2 * w), box[3] / h
        pos, lane = (y, x) if cfg["axis"] == "y" else (x, y)
        dist = pos - cfg["line"]
        if abs(dist) < 0.028:
            self.count = 0
            return
        side = 1 if dist > 0 else -1
        if side == self.side:
            self.count = 0
            return
        self.count += 1
        if self.count < 2:
            return
        old, self.side, self.count = self.side, side, 0
        if not old:
            return
        direction = "Entry" if (side == 1) ^ cfg["reverse"] ^ bool(cam) else "Exit"
        return Passage(
            cam,
            direction,
            at,
            1 - lane if cfg["mirror"] else lane,
            self.vec,
            self.photo,
            "Track identity changed" if self.conflict else None,
        )


class Tracker:
    def __init__(self):
        self.tracks = []

    def step(self, dets, at, cam, cfg, shape):
        self.tracks = [t for t in self.tracks if at - t.at < 1.1]
        cost = np.full((len(self.tracks), len(dets)), 100.0)
        for i, t in enumerate(self.tracks):
            pred = t.box + t.velocity * min(0.4, at - t.at)
            for j, (b, f) in enumerate(dets):
                intersection = np.prod(
                    np.maximum(
                        0, np.minimum(pred[2:], b[2:]) - np.maximum(pred[:2], b[:2])
                    )
                )
                iou = intersection / max(
                    1,
                    np.prod(pred[2:] - pred[:2])
                    + np.prod(b[2:] - b[:2])
                    - intersection,
                )
                dist = np.linalg.norm(pred[:2] + pred[2:] - b[:2] - b[2:]) / (
                    2 * max(5, np.linalg.norm(b[2:] - b[:2]))
                )
                if dist < 0.55 or iou > 0.15:
                    cost[i, j] = 1 - iou + dist
                    if f and f[1] is not None and t.vec is not None:
                        cost[i, j] += 0.5 - float(t.vec @ f[1])
        matches = {
            j: self.tracks[i]
            for i, j in zip(*linear_sum_assignment(cost))
            if cost[i, j] < 1.5
        }
        for j, (box, face) in enumerate(dets):
            t = matches.get(j)
            if t is None:
                t = Track(box, at)
                self.tracks.append(t)
            p = t.update(box, face, at, cam, cfg, shape)
            if p:
                yield p


class Fusion:
    """At expiry pair each crossing at most once. Only the front view proposes an identity."""

    def __init__(self):
        self.queue = []

    def flush(self, now, window):
        self.queue.sort(key=lambda p: p.at)
        while self.queue and self.queue[0].at <= now - window:
            a = self.queue.pop(0)
            options = []
            for b in self.queue:
                if (
                    a.cam != b.cam
                    and a.direction == b.direction
                    and abs(a.lane - b.lane) < 0.28
                    and b.at - a.at <= window
                ):
                    options.append(
                        ((b.at - a.at) / window + abs(a.lane - b.lane) * 3, b)
                    )
            if not options:
                a.problem = "Unpaired crossing"
                yield a
                continue
            options.sort(key=lambda x: x[0])
            b = options[0][1]
            self.queue.remove(b)
            front, back = (a, b) if a.cam == int(a.direction == "Exit") else (b, a)
            if len(options) > 1 and options[1][0] - options[0][0] < 0.16:
                front.problem = "Ambiguous camera pairing"
                for _, other in options:
                    other.problem = "Ambiguous camera pairing"
            elif back.problem:
                front.problem = back.problem
            elif (
                front.vec is not None
                and back.vec is not None
                and front.vec @ back.vec < 0.3
            ):
                front.problem = "Camera identity conflict"
            yield front


def source(value):
    if value.isdecimal():
        return int(value)
    if value.startswith(("rtsp://", "rtsps://", "http://", "https://")):
        return value
    path = (BASE / "recordings" / value).resolve()
    if (
        not value
        or not path.is_relative_to(BASE / "recordings")
        or path.suffix.lower() not in {".mp4", ".mkv", ".mov", ".avi"}
        or not path.is_file()
    ):
        raise ValueError(
            "Select a device number, stream URL or existing recording filename"
        )
    return str(path)


def usb_devices():
    # Probe the same default capture backend as the live worker.
    detected = []
    for i in range(6):
        cap = cv.VideoCapture(i)
        try:
            if cap.isOpened():
                detected.append(i)
        finally:
            cap.release()
    return detected


class Monitor:
    def __init__(self, store):
        self.store = store
        self.threads = []
        self.epoch = 0
        self.pending = 0
        self.status = ["Demo" if store.demo else "Disabled"] * 2
        self.frames = [None, None]
        self.latency = [None, None]

    def launch(self, target, *args):
        t = threading.Thread(target=target, args=args, daemon=True)
        self.threads.append(t)
        t.start()

    def shutdown(self):
        self.epoch += 1
        # Wait for native OpenCV calls before interpreter teardown.
        for thread in self.threads:
            if thread.ident is not None:
                thread.join(timeout=10)
        self.frames = [None, None]

    def reset(self):
        self.threads = [t for t in self.threads if t.is_alive()]
        self.epoch += 1
        self.pending = 0
        self.frames = [None, None]
        self.latency = [None, None]
        if self.store.demo:
            return
        self.status = ["Disabled"] * 2
        cfg = self.store.cfg()
        if all(c["source"] for c in cfg["cameras"]):
            self.status = ["Connecting"] * 2
            self.launch(self.work, self.epoch, cfg)

    def read(self, i, value, epoch, slots):
        while epoch == self.epoch:
            cap = None
            try:
                src = source(value)
                file = isinstance(src, str) and not value.startswith(
                    ("rtsp://", "rtsps://", "http://", "https://")
                )
                if isinstance(src, int) or file:
                    cap = cv.VideoCapture(src)
                else:
                    cap = cv.VideoCapture(
                        src,
                        cv.CAP_FFMPEG,
                        [
                            cv.CAP_PROP_OPEN_TIMEOUT_MSEC,
                            6000,
                            cv.CAP_PROP_READ_TIMEOUT_MSEC,
                            5000,
                        ],
                    )
                if not cap.isOpened():
                    raise IOError()
                start = time.time()
                n = 0
                while self.epoch == epoch:
                    ok, frame = cap.read()
                    if not ok:
                        if file:
                            if epoch == self.epoch:
                                self.status[i] = "Finished"
                            return
                        raise IOError()
                    if file:
                        time.sleep(
                            max(
                                0,
                                start
                                + n / (cap.get(cv.CAP_PROP_FPS) or 25)
                                - time.time(),
                            )
                        )
                    n += 1
                    if frame.shape[1] > 1280:
                        frame = cv.resize(
                            frame, (1280, int(1280 * frame.shape[0] / frame.shape[1]))
                        )
                    slots[i] = (time.time(), frame)
            except Exception:
                with self.store.tx():
                    if epoch == self.epoch and self.status[i] != "Offline":
                        self.status[i] = "Offline"
                        self.frames[i] = None
                        self.store.alert(f"Camera 0{i + 1} disconnected", time.time())
                slots[i] = None
                time.sleep(3)
            finally:
                if cap is not None:
                    cap.release()

    def work(self, epoch, cfg):
        try:
            self.loop(epoch, cfg)
        except Exception:
            with self.store.tx():
                if epoch == self.epoch:
                    self.epoch += 1
                    self.status = ["Error"] * 2
                    self.frames = [None, None]
                    self.store.alert("Vision worker stopped", time.time())

    def loop(self, epoch, cfg):
        model = Detector()
        slots = [None, None]
        trackers = [Tracker(), Tracker()]
        fusion = Fusion()
        last = [time.time()] * 2
        for i, c in enumerate(cfg["cameras"]):
            if epoch != self.epoch:
                return
            self.launch(self.read, i, c["source"], epoch, slots)
        while epoch == self.epoch:
            for i, c in enumerate(cfg["cameras"]):
                item = slots[i]
                if time.time() - last[i] > 8 and self.status[i] not in (
                    "Offline",
                    "Finished",
                ):
                    with self.store.tx():
                        if epoch != self.epoch:
                            return
                        self.status[i] = "Offline"
                        self.frames[i] = None
                        self.store.alert(f"Camera 0{i + 1} disconnected", time.time())
                if not item or item[0] <= last[i]:
                    continue
                at, frame = item
                last[i] = at
                start = time.perf_counter()
                dets = model.detect(frame)
                fusion.queue.extend(trackers[i].step(dets, at, i, c, frame.shape))
                for b, _ in dets:
                    cv.rectangle(
                        frame,
                        tuple(b[:2].astype(int)),
                        tuple(b[2:].astype(int)),
                        (146, 235, 60),
                        2,
                    )
                encoded = jpeg(frame)
                if epoch != self.epoch:
                    return
                if self.status[i] != "Finished":
                    self.status[i] = "Online"
                self.latency[i] = round((time.perf_counter() - start) * 1000)
                self.frames[i] = encoded
                self.pending = len(fusion.queue)
            for p in fusion.flush(time.time(), cfg["pair_seconds"]):
                with self.store.tx():
                    if epoch != self.epoch:
                        return
                    self.store.observe(
                        p.key, p.direction, p.at, p.vec, p.photo, p.problem
                    )
            if epoch == self.epoch:
                self.pending = len(fusion.queue)
            time.sleep(0.012)
