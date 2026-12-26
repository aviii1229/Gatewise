import datetime
import secrets
import time

import numpy as np
import pytest

import delivery
import simulation
from ledger import Store, cutoff
from vision import Fusion, Passage, Tracker


@pytest.fixture
def db():
    d = Store(":memory:", secrets.token_hex(32))
    with d.tx():
        d.run("UPDATE shifts SET start=?", time.time() - 50000)
    return d


def vec(i):
    return np.eye(4, dtype=np.float32)[i]


def test_repeat_and_duplicates(db):
    now = time.time()
    with db.tx():
        t = now - 32400
        for i, (a, b) in enumerate([(0, 2), (2.5, 5.5), (6, 9)]):
            assert (
                db.observe("in" + str(i), "Entry", t + a * 3600, vec(0), None)
                == "PERSON-0001"
            )
            db.observe("in" + str(i), "Entry", t + a * 3600, vec(0), None)
            db.observe("double" + str(i), "Entry", t + a * 3600, vec(0), None)
            db.observe("out" + str(i), "Exit", t + b * 3600, vec(0), None)
        db.observe("extra", "Exit", now, vec(0), None)
        s = db.snapshot(now)
        assert s["people"][0]["confirmed"] == 28800
        assert s["inside"] == 0 and s["entries"] == s["exits"] == 3
        assert len(db.issues()) == 4


def test_ambiguous_unknown_and_open(db):
    t = time.time() - 30
    with db.tx():
        db.observe("a", "Entry", t, vec(0), None)
        db.observe("b", "Exit", t + 1, np.array([0.4, 0.9165, 0, 0], np.float32), None)
        db.observe("c", "Exit", t + 2, vec(2), None)
        db.observe("d", "Entry", t + 3, None, None)
        s = db.snapshot(t + 10)
        assert s["people"][0]["confirmed"] == 0 and s["people"][0]["ongoing"] == 10
        assert s["inside"] == 1 and len(s["people"]) == 1
        db.finish(t + 20)
        assert {a["reason"] for a in db.issues()} == {
            "Low confidence match",
            "Exit without entry",
            "Unrecognized face",
            "Missing exit",
        }
        assert (
            next(a for a in db.issues() if a["reason"] == "Missing exit")["status"]
            == "Uncertain"
        )


def test_time():
    t = datetime.datetime(2026, 6, 4, 21, 10, tzinfo=datetime.timezone.utc)
    assert cutoff(t.timestamp(), dict(cut="06:00", zone="UTC")) == t.timestamp() + 31800


def test_restarts(tmp_path):
    path = tmp_path / "test.db"
    key = secrets.token_hex(32)
    d = Store(path, key)
    with d.tx():
        d.observe("a", "Entry", time.time(), vec(0), None)
    d.db.close()
    assert b"PERSON-" not in path.read_bytes()
    d = Store(path, key)
    with d.tx():
        assert d.observe("b", "Exit", time.time(), vec(0), None) == "PERSON-0001"
        assert d.snapshot(time.time())["inside"] == 0


def test_two_streams():
    s = simulation.simulate()
    assert s["entries"] == 4 and s["exits"] == 1 and s["inside"] == 3
    assert [e["pid"][-1] for e in s["events"]] == list("12131")


def test_reverse_and_wait():
    assert not simulation.run([(0, 9, 1, 0.43, 0, True)])
    tracker = Tracker()
    cfg = dict(axis="y", mirror=False, reverse=False, line=0.55)
    for k in range(100):
        y = 55 + (k % 5 - 2)
        assert (
            list(
                tracker.step(
                    [(np.array([22, y - 40, 48, y]), None)], k / 10, 0, cfg, (100, 100)
                )
            )
            == []
        )


def test_missing_camera(db):
    q = Fusion()
    q.queue.append(Passage(0, "Entry", time.time() - 10, 0.4, vec(0)))
    (p,) = list(q.flush(time.time(), 2))
    with db.tx():
        db.observe(p.key, p.direction, p.at, p.vec, p.photo, p.problem)
        assert db.issues()[0]["reason"] == "Unpaired crossing"
        assert db.snapshot(time.time())["entries"] == 0


def test_delivery_and_cleanup(db, monkeypatch):
    now = time.time()
    with db.tx():
        db.save(dict(db.cfg(), channels=["dashboard", "email"]))
        db.observe("a", "Entry", now - 60, vec(0), None)
        db.finish(now)

    def fail(*args):
        raise ConnectionError()

    monkeypatch.setattr(delivery, "send", fail)
    for _ in range(4):
        assert delivery.process(db, now)
    with db.tx():
        db.cleanup(now + 10)
        assert db.one("SELECT embedding FROM people")["embedding"]
        assert (
            db.one("SELECT count(*) n FROM deliveries WHERE state='failed'")["n"] == 2
        )
    sent = []

    def ok(row, url, body):
        sent.append(row["report"])
        return "delivered", "testing"

    monkeypatch.setattr(delivery, "send", ok)
    for _ in range(5):
        delivery.process(db, now + 100)
    assert len(set(sent)) == len(sent) == 2
    with db.tx():
        db.cleanup(now + 110)
        assert not db.one("SELECT 1 FROM visits") and not db.one("SELECT 1 FROM people")
        assert len(db.issues()) == 1 and db.issues()[0]["status"] == "Uncertain"
        assert len(db.rows("SELECT * FROM reports")) == 2
        assert db.one("SELECT pdf FROM reports WHERE kind='attendance'")[
            "pdf"
        ].startswith(b"%PDF")
        db.cleanup(now + 31 * 86400)
        assert not db.issues() and not db.one("SELECT * FROM reports")


def test_empty(db):
    with db.tx():
        db.finish(time.time())
        assert (
            "reconciled"
            in db.one("SELECT summary FROM reports WHERE kind='exceptions'")["summary"]
        )


def test_overlaps(db):
    t = time.time() - 100
    with db.tx():
        pid = db.enroll(None)
        db.record(pid, "Entry", t)
        db.record(pid, "Exit", t + 5)
        db.record(pid, "Entry", t + 20)
        with pytest.raises(ValueError):
            db.correct(pid, 1, t, t + 25)
        db.correct(pid, 1, t, t + 12)
        assert db.snapshot(t + 26)["people"][0]["confirmed"] == 12


def test_overdue_delivery_minimization(db):
    now = time.time()
    with db.tx():
        db.observe("a", "Entry", now - 100, vec(0), None)
        db.finish(now)
        db.cleanup(now + 86500)
        assert db.one("SELECT embedding FROM people")["embedding"] is None
        assert db.one("SELECT 1 FROM visits")
        assert db.one("SELECT 1 FROM reports")
