"""Attendance ledger. All mutators run inside Store.tx(), including shift rollover."""

import json
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import sqlcipher3 as sql

BASE = Path(__file__).resolve().parent
DEFAULTS = dict(
    zone="UTC",
    cut="22:00",
    opening=0,
    retention=30,
    biometric_hours=24,
    review_days=3,
    channels=["dashboard"],
    threshold=0.60,
    margin=0.08,
    pair_seconds=2.0,
    cameras=[
        dict(source="", line=0.67, axis="y", reverse=False, mirror=bool(i))
        for i in range(2)
    ],
)


def cutoff(now, cfg):
    local = datetime.fromtimestamp(now, ZoneInfo(cfg["zone"]))
    hour, minute = map(int, cfg["cut"].split(":"))
    end = local.replace(hour=hour, minute=minute, second=0, microsecond=0, fold=0)
    if end.timestamp() <= now:
        end += timedelta(days=1)
    return end.timestamp()


class Store:
    def __init__(self, path, key, demo=False):
        if len(bytes.fromhex(key)) != 32 or len(key) != 64:
            raise ValueError("DB_KEY must be 64 hex characters")
        self.lock = threading.RLock()
        self.db = sql.connect(str(path), check_same_thread=False, isolation_level=None)
        self.db.row_factory = sql.Row
        self.db.execute(f"""PRAGMA key="x'{key}'" """)
        assert self.db.execute("PRAGMA cipher_version").fetchone()
        self.db.executescript((BASE / "schema.sql").read_text())
        self.demo = demo
        with self.tx():
            self.run("INSERT OR IGNORE INTO config VALUES(?,?)", "mode", str(demo))
            if self.one("SELECT value FROM config WHERE key='mode'")["value"] != str(
                demo
            ):
                raise ValueError("Wrong database mode")
            self.run(
                "INSERT OR IGNORE INTO config VALUES(?,?)",
                "settings",
                json.dumps(DEFAULTS),
            )
            if not self.active():
                now = time.time()
                self.start(now - 6 * 3600 if demo else now)
                if demo:
                    from demo import populate

                    populate(self, now)

    @contextmanager
    def tx(self):
        with self.lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield self
                self.db.commit()
            except BaseException:
                self.db.rollback()
                raise

    def run(self, q, *a):
        return self.db.execute(q, a)

    def one(self, q, *a):
        r = self.run(q, *a).fetchone()
        return dict(r) if r else None

    def rows(self, q, *a):
        return [dict(r) for r in self.run(q, *a)]

    def audit(self, actor, what):
        self.run("INSERT INTO audit VALUES(?,?,?)", time.time(), actor, what)

    def cfg(self):
        return json.loads(
            self.one("SELECT value FROM config WHERE key='settings'")["value"]
        )

    def save(self, c):
        self.run("UPDATE config SET value=? WHERE key='settings'", json.dumps(c))
        self.run(
            "UPDATE shifts SET stop=? WHERE closed IS NULL", cutoff(time.time(), c)
        )

    def active(self):
        return self.one("SELECT * FROM shifts WHERE closed IS NULL")

    def start(self, at):
        c = self.cfg()
        self.run(
            "INSERT INTO shifts(start,stop,opening,zone) VALUES(?,?,?,?)",
            at,
            cutoff(max(at, time.time()), c),
            c["opening"],
            c["zone"],
        )

    def alert(self, reason, at, pid=None, direction=None, score=None, photo=None):
        shift = self.active()["id"]
        i = self.run(
            "INSERT INTO alerts(shift,pid,reason,direction,at,score,photo) VALUES(?,?,?,?,?,?,?)",
            shift,
            pid,
            reason,
            direction,
            at,
            score,
            photo,
        ).lastrowid
        if not pid and direction:
            self.run("UPDATE alerts SET pid=? WHERE id=?", f"REVIEW-{i:04}", i)
        return i

    def identify(self, vec):
        if vec is None:
            return None, None, False
        scores = sorted(
            [
                (
                    float(np.dot(np.frombuffer(r["embedding"], dtype=np.float32), vec)),
                    r["pid"],
                )
                for r in self.rows(
                    "SELECT pid,embedding FROM people WHERE shift=? AND embedding IS NOT NULL",
                    self.active()["id"],
                )
            ],
            reverse=True,
        )
        if not scores:
            return None, None, True
        cfg = self.cfg()
        best, pid = scores[0]
        if best >= cfg["threshold"] and (
            len(scores) == 1 or best - scores[1][0] >= cfg["margin"]
        ):
            return pid, best, True
        return None, best, best < min(0.30, cfg["threshold"] - cfg["margin"])

    def observe(self, event, direction, at, vec, photo, problem=None):
        s = self.active()
        if not s["start"] <= at <= s["stop"]:
            return
        if not self.run(
            "INSERT OR IGNORE INTO seen VALUES(?,?)", s["id"], event
        ).rowcount:
            return
        pid, score, sure = self.identify(vec)
        reason = problem or (
            "Unrecognized face"
            if vec is None
            else "Low confidence match"
            if not sure
            else "Exit without entry"
            if direction == "Exit" and not pid
            else None
        )
        if reason:
            self.alert(reason, at, pid, direction, score, photo)
            return
        if not pid:
            pid = self.enroll(photo, vec)
            score = None
        return self.record(pid, direction, at, score)

    def enroll(self, photo, vec=None):
        s = self.active()["id"]
        n = self.one("SELECT count(*) n FROM people WHERE shift=?", s)["n"] + 1
        pid = f"PERSON-{n:04}"
        self.run(
            "INSERT INTO people VALUES(?,?,?,?)",
            s,
            pid,
            photo,
            vec.astype(np.float32).tobytes() if vec is not None else None,
        )
        return pid

    def record(self, pid, direction, at, score=None, source=None):
        s = self.active()
        if direction not in ("Entry", "Exit") or not s["start"] <= at <= min(
            time.time() + 1, s["stop"]
        ):
            raise ValueError("Time or direction outside current shift")
        if not self.one("SELECT 1 FROM people WHERE shift=? AND pid=?", s["id"], pid):
            raise ValueError("Unknown ID")
        last = self.one(
            "SELECT * FROM visits WHERE shift=? AND pid=? ORDER BY id DESC LIMIT 1",
            s["id"],
            pid,
        )
        reason = None
        if last and at < (last["exited"] or last["entered"]):
            reason = "Out-of-order detection"
        elif direction == "Entry":
            if last and last["exited"] is None:
                reason = "Duplicate entry"
            else:
                self.run(
                    "INSERT INTO visits(shift,pid,entered,entry_score,origin) VALUES(?,?,?,?,?)",
                    s["id"],
                    pid,
                    at,
                    score,
                    source or "Camera 01",
                )
        elif not last:
            reason = "Exit without entry"
        elif last["exited"] is not None:
            reason = "Duplicate exit"
        else:
            self.run(
                "UPDATE visits SET exited=?,exit_score=?,finish=? WHERE id=?",
                at,
                score,
                source or "Camera 02",
                last["id"],
            )
        if reason:
            if source == "Manual":
                raise ValueError(reason)
            self.alert(reason, at, pid, direction, score)
        else:
            return pid

    def correct(self, pid, vid, entry, exit_at):
        s = self.active()
        if (
            not s["start"]
            <= entry
            <= (exit_at or time.time())
            <= min(time.time() + 1, s["stop"])
        ):
            raise ValueError("Invalid visit time")
        visits = self.rows(
            "SELECT * FROM visits WHERE shift=? AND pid=? ORDER BY id", s["id"], pid
        )
        if not any(v["id"] == vid for v in visits):
            raise ValueError("Unknown visit")
        previous = 0
        for v in visits:
            a, b = (entry, exit_at) if v["id"] == vid else (v["entered"], v["exited"])
            if a < previous:
                raise ValueError("Visits cannot overlap or change order")
            previous = b or float("inf")
        self.run(
            "UPDATE visits SET entered=?,exited=?,origin='Manual',finish='Manual',entry_score=NULL,exit_score=NULL WHERE id=?",
            entry,
            exit_at,
            vid,
        )

    def snapshot(self, now):
        s = self.active()
        sid = s["id"]
        people = {
            r["pid"]: dict(
                **r, visits=[], confirmed=0, ongoing=0, status="Outside", last_exit=None
            )
            for r in self.rows(
                "SELECT pid,photo IS NOT NULL AS photo FROM people WHERE shift=? ORDER BY pid",
                sid,
            )
        }
        events = []
        for v in self.rows(
            "SELECT * FROM visits WHERE shift=? ORDER BY entered,id", sid
        ):
            p = people[v["pid"]]
            p["visits"].append(v)
            p["last_entry"] = v["entered"]
            for direction, t, src, score in [
                ("Entry", v["entered"], v["origin"], v["entry_score"]),
                ("Exit", v["exited"], v["finish"], v["exit_score"]),
            ]:
                if t is not None:
                    events.append(
                        dict(
                            pid=p["pid"],
                            direction=direction,
                            at=t,
                            source=src,
                            score=score,
                        )
                    )
            if v["exited"] is None:
                p.update(
                    status="Inside", ongoing=max(0, min(now, s["stop"]) - v["entered"])
                )
            else:
                p["confirmed"] += v["exited"] - v["entered"]
                p["last_exit"] = v["exited"]
        events.sort(key=lambda e: e["at"], reverse=True)
        entries = sum(e["direction"] == "Entry" for e in events)
        exits = len(events) - entries
        inside = sum(p["status"] == "Inside" for p in people.values())
        return dict(
            shift=s,
            people=list(people.values()),
            events=events,
            entries=entries,
            exits=exits,
            inside=s["opening"] + entries - exits,
            outside=len(people) - inside,
            recorded=inside,
            now=now,
        )

    def issues(self):
        return self.rows(
            "SELECT id,shift,pid,reason,direction,at,score,photo IS NOT NULL AS photo,last_entry,last_exit,confirmed,status FROM alerts WHERE resolved IS NULL ORDER BY at DESC"
        )

    def finish(self, now):
        from reporting import render

        s = self.active()
        sid = s["id"]
        end = min(now, s["stop"])
        data = self.snapshot(end)
        data["shift"]["closed"] = end
        byid = {p["pid"]: p for p in data["people"]}
        for p in byid.values():
            if p["status"] == "Inside":
                self.alert(
                    "Missing exit",
                    p["last_entry"],
                    p["pid"],
                    "Entry",
                    p["visits"][-1]["entry_score"],
                )
        if data["inside"] != data["recorded"]:
            self.alert("Occupancy mismatch", end)
        alerts = []
        for a in self.issues():
            if a["shift"] != sid:
                continue
            p = byid.get(a["pid"], {})
            a.update(
                last_entry=p.get("last_entry"),
                last_exit=p.get("last_exit"),
                confirmed=p.get("confirmed", 0),
                status="Uncertain"
                if p.get("status") == "Inside"
                else p.get("status", "Unknown"),
            )
            a["at"] = max(a["at"], a["last_entry"] or 0, a["last_exit"] or 0)
            self.run(
                "UPDATE alerts SET last_entry=?,last_exit=?,confirmed=?,status=?,at=? WHERE id=?",
                a["last_entry"],
                a["last_exit"],
                a["confirmed"],
                a["status"],
                a["at"],
                a["id"],
            )
            alerts.append(a)
        for kind in ["attendance", "exceptions"]:
            summary, pdf, csv = render(self, data, alerts, kind)
            rid = self.run(
                "INSERT INTO reports(shift,kind,summary,pdf,csv) VALUES(?,?,?,?,?)",
                sid,
                kind,
                summary,
                pdf,
                csv,
            ).lastrowid
            for channel in self.cfg()["channels"]:
                self.run(
                    "INSERT INTO deliveries(report,channel,state) VALUES(?,?,'queued')",
                    rid,
                    channel,
                )
        self.run("UPDATE shifts SET closed=? WHERE id=?", end, sid)
        self.start(now)
        self.audit("system", "Shift closed and two reports prepared")

    def cleanup(self, now):
        c = self.cfg()
        self.run("DELETE FROM auth WHERE expires<?", now)
        self.run("DELETE FROM audit WHERE at<?", now - 86400 * c["retention"])
        for s in self.rows("SELECT * FROM shifts WHERE closed IS NOT NULL"):
            sid = s["id"]
            age = now - s["closed"]
            if age >= 3600 * c["biometric_hours"]:
                self.run(
                    "UPDATE people SET embedding=NULL,photo=NULL WHERE shift=? AND (embedding IS NOT NULL OR photo IS NOT NULL)",
                    sid,
                )
                self.run(
                    "UPDATE alerts SET photo=NULL WHERE shift=? AND photo IS NOT NULL",
                    sid,
                )
            if self.one(
                "SELECT 1 FROM deliveries JOIN reports ON report=reports.id WHERE shift=? AND state!='delivered'",
                sid,
            ):
                continue
            if self.one("SELECT 1 FROM people WHERE shift=?", sid) or self.one(
                "SELECT 1 FROM seen WHERE shift=?", sid
            ):
                self.run("DELETE FROM people WHERE shift=?", sid)
                self.run("DELETE FROM seen WHERE shift=?", sid)
                self.audit("system", "Operational records purged after delivery")
            self.run(
                "DELETE FROM alerts WHERE shift=? AND (resolved IS NOT NULL OR ?)",
                sid,
                age >= c["review_days"] * 86400,
            )
            self.run(
                "UPDATE alerts SET photo=NULL WHERE shift=? AND photo IS NOT NULL", sid
            )
            if age >= 86400 * c["retention"]:
                self.run("DELETE FROM shifts WHERE id=?", sid)
