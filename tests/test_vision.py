import secrets
import time

import cv2 as cv

import vision
from ledger import BASE, Store


def test_synthetic_hd():
    detector = vision.Detector()
    vectors = []
    for name in ("entry", "exit"):
        img = cv.resize(cv.imread(str(BASE / f"static/{name}.png")), (1280, 720))
        people = detector.detect(img)
        assert len(people) >= 2
        found = [f for box, f in people if f and f[1] is not None]
        assert len(found) == 1
        assert found[0][2].startswith(b"\xff\xd8")
        vectors.append(found[0][1])
    assert vectors[0] @ vectors[1] < 0.60


def test_camera_outage(monkeypatch):
    d = Store(":memory:", secrets.token_hex(32))
    monitor = vision.Monitor(d)

    class NoDevice:
        def __init__(self, *a):
            pass

        def isOpened(self):
            return False

        def release(self):
            monitor.shutdown()

    monkeypatch.setattr(vision.cv, "VideoCapture", NoDevice)
    monkeypatch.setattr(vision.time, "sleep", lambda _: None)
    monitor.read(0, "0", 0, [None, None])
    assert monitor.status[0] == "Offline"
    assert d.issues()[0]["reason"] == "Camera 01 disconnected"


def test_recorded_stationary_feeds(tmp_path, monkeypatch):
    recordings = tmp_path / "recordings"
    recordings.mkdir()
    d = Store(":memory:", secrets.token_hex(32))
    monitor = vision.Monitor(d)
    cfg = d.cfg()
    for i, name in enumerate(("entry", "exit")):
        path = recordings / (name + ".avi")
        frame = cv.resize(cv.imread(str(BASE / f"static/{name}.png")), (768, 432))
        w = cv.VideoWriter(str(path), cv.VideoWriter_fourcc(*"MJPG"), 8, (768, 432))
        assert w.isOpened()
        for j in range(12):
            w.write(frame)
        w.release()
        cfg["cameras"][i]["source"] = path.name

    def resolve(name):
        return str(recordings / name)

    monkeypatch.setattr(vision, "source", resolve)
    with d.tx():
        d.save(cfg)
        monitor.reset()
    start = time.time()
    try:
        while time.time() - start < 7 and monitor.status != ["Finished", "Finished"]:
            time.sleep(0.1)
        assert monitor.status == ["Finished", "Finished"] and all(monitor.frames)
        with d.lock:
            assert d.snapshot(time.time())["events"] == []
            assert not d.issues()
    finally:
        monitor.shutdown()


def test_ambiguity():
    pair = vision.Fusion()
    pair.queue = [
        vision.Passage(cam, "Entry", t, 0.4) for cam, t in [(0, 0), (1, 0.1), (1, 0.2)]
    ]
    assert all(p.problem for p in pair.flush(5, 2))


def test_usb_scan_releases_devices(monkeypatch):
    released = []

    class Device:
        def __init__(self, index):
            self.index = index

        def isOpened(self):
            return self.index in (1, 4)

        def release(self):
            released.append(self.index)

    monkeypatch.setattr(vision.cv, "VideoCapture", Device)
    assert vision.usb_devices() == [1, 4]
    assert released == list(range(6))
