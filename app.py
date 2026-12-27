import hashlib
import logging
import os
import secrets
import threading
import time
from collections import deque
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import delivery
import reporting
from ledger import BASE, Store
from vision import Monitor, source, usb_devices

load_dotenv(BASE / ".env")
os.umask(0o077)
DEMO = os.getenv("MODE", "demo") == "demo"
DATA = BASE / os.getenv("DATA_DIR", "data")
DATA.mkdir(exist_ok=True, parents=True)
if DEMO:
    path = DATA / "demo.key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    db = Store(DATA / "demo.db", path.read_text(), True)
else:
    if os.getenv("MODE") != "live":
        raise RuntimeError("MODE must be demo or live")
    if not os.getenv("ADMIN_HASH", "").startswith("$argon2id$"):
        raise RuntimeError("Set ADMIN_HASH first")
    db = Store(DATA / "gatewise.db", os.environ["DB_KEY"])
monitor = Monitor(db)
stop = threading.Event()
log = logging.getLogger("uvicorn.error")


def finish(now):
    if monitor.pending:
        db.alert("Possible missed crossing at cutoff", now)
    db.finish(now)
    monitor.reset()


def scheduler():
    while not stop.is_set():
        try:
            with db.tx():
                now = time.time()
                if db.active()["stop"] <= now:
                    finish(now)
                db.cleanup(now)

        except Exception as exc:
            log.error("Scheduler failed (%s)", type(exc).__name__)
        stop.wait(2)


def notifier():
    while not stop.is_set():
        try:
            if delivery.process(db, time.time()):
                continue
        except Exception as exc:
            log.error("Outbox failed (%s)", type(exc).__name__)
        stop.wait(2)


@asynccontextmanager
async def lifespan(app):
    stop.clear()
    with db.tx():
        if (
            not DEMO
            and all(c["source"] for c in db.cfg()["cameras"])
            and os.getenv("NOTICE_ACCEPTED") != "yes"
        ):
            raise RuntimeError("Site notice review required before resuming cameras")
        if not DEMO and all(c["source"] for c in db.cfg()["cameras"]):
            db.alert("Monitoring restarted - check for missed events", time.time())
        monitor.reset()
    worker = threading.Thread(target=scheduler, daemon=True)
    mailer = threading.Thread(target=notifier, daemon=True)
    mailer.start()
    worker.start()
    yield
    stop.set()
    monitor.shutdown()
    worker.join(timeout=3)
    mailer.join(timeout=3)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


@app.middleware("http")
async def guard(request: Request, call_next):
    path = request.url.path
    actor = "admin" if DEMO else None
    if request.method != "GET" and request.headers.get("x-gatewise") != "1":
        return Response(status_code=403)
    if path.startswith("/api/") and path != "/api/login":
        if not DEMO:
            with db.lock:
                account = db.one(
                    "SELECT actor FROM auth WHERE token=? AND expires>?",
                    digest(request.cookies.get("session", "")),
                    time.time(),
                )
            if not account:
                return JSONResponse({"detail": "Sign in required"}, 401)
            actor = account["actor"]
        if actor != "admin" and (
            (request.method != "GET" and path != "/api/logout")
            or path.startswith(
                (
                    "/api/camera",
                    "/api/config",
                    "/api/audit",
                    "/api/report",
                    "/api/export",
                )
            )
        ):
            return Response(status_code=403)
    request.state.actor = actor
    res = await call_next(request)
    res.headers.update(
        {
            "Cache-Control": "no-store"
            if not path.startswith("/static/")
            else "private,max-age=3600",
            "Referrer-Policy": "no-referrer",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'self'; object-src 'none'; base-uri 'none'",
        }
    )
    if not DEMO:
        res.headers["Strict-Transport-Security"] = "max-age=31536000"
    return res


@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail": str(exc)}, 400)


@app.get("/")
def index():
    return FileResponse(BASE / "static/index.html")


class Credentials(BaseModel):
    role: str
    password: str = Field(max_length=256)


attempts = deque(maxlen=12)
login_lock = threading.Lock()


@app.post("/api/login")
def login(c: Credentials, response: Response):
    with login_lock:
        now = time.time()
        if len(attempts) == 12 and attempts[0] > now - 60:
            raise HTTPException(429, "Try again in one minute")
        attempts.append(now)
        if c.role not in ("viewer", "admin") or DEMO:
            raise HTTPException(401)
        key = os.getenv(c.role.upper() + "_HASH")
        try:
            if not key or not PasswordHasher().verify(key, c.password):
                raise HTTPException(401)
        except VerificationError:
            raise HTTPException(401, "Invalid credentials")
        token = secrets.token_urlsafe(32)
        with db.tx():
            db.run(
                "INSERT INTO auth VALUES(?,?,?)",
                digest(token),
                c.role,
                now + int(os.getenv("SESSION_MINUTES", "30")) * 60,
            )
            db.audit(c.role, "Signed in")
        response.set_cookie(
            "session", token, httponly=True, secure=True, samesite="strict"
        )
    return True


@app.post("/api/logout")
def logout(request: Request, response: Response):
    with db.tx():
        db.run(
            "DELETE FROM auth WHERE token=?", digest(request.cookies.get("session", ""))
        )
    response.delete_cookie("session")
    return True


@app.get("/api/state")
def state(request: Request):
    with db.lock:
        info = db.snapshot(time.time())
        cfg = db.cfg()
        info.update(
            demo=DEMO,
            role=request.state.actor,
            alerts=db.issues(),
            cameras=[
                dict(
                    status=monitor.status[i],
                    latency=monitor.latency[i],
                    axis=c["axis"],
                    line=c["line"],
                )
                for i, c in enumerate(cfg["cameras"])
            ],
        )
        if request.state.actor == "admin":
            info["reports"] = db.rows(
                "SELECT r.id,r.kind,r.summary,r.shift,s.start,s.closed FROM reports r JOIN shifts s ON s.id=r.shift ORDER BY r.id DESC"
            )
            info["deliveries"] = db.rows(
                "SELECT report,channel,state,attempts,error,delivered FROM deliveries"
            )
        return info


@app.get("/api/person/{shift}/{pid}")
def person(shift: int, pid: str):
    with db.lock:
        row = db.one(
            "SELECT photo FROM people WHERE shift=? AND pid=? AND shift IN (SELECT id FROM shifts WHERE closed IS NULL)",
            shift,
            pid,
        )
        if not row or not row["photo"]:
            raise HTTPException(404)
        return Response(row["photo"], media_type="image/jpeg")


@app.get("/api/evidence/{aid}")
def evidence(aid: int):
    with db.lock:
        row = db.one("SELECT photo FROM alerts WHERE id=? AND resolved IS NULL", aid)
        if not row or not row["photo"]:
            raise HTTPException(404)
        return Response(row["photo"], media_type="image/jpeg")


@app.get("/api/camera/{i}")
def frame(i: int):
    if i not in (0, 1) or not monitor.frames[i]:
        raise HTTPException(404)
    return Response(monitor.frames[i], media_type="image/jpeg")


class Camera(BaseModel):
    source: str = Field(max_length=2048)
    line: float = Field(ge=0.1, le=0.9)
    axis: str = Field(pattern="^[xy]$")
    reverse: bool
    mirror: bool


class Config(BaseModel):
    cameras: list[Camera] = Field(min_length=2, max_length=2)
    zone: str
    cut: str = Field(pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")
    opening: int = Field(ge=0, le=100000)
    threshold: float = Field(ge=0.35, le=0.95)
    margin: float = Field(ge=0.01, le=0.4)
    pair_seconds: float = Field(ge=0.2, le=6)
    retention: int = Field(ge=1, le=365)
    biometric_hours: int = Field(ge=1, le=168)
    review_days: int = Field(ge=1, le=30)
    channels: list[str]


@app.get("/api/config")
def config():
    with db.lock:
        c = db.cfg()
        for cam in c["cameras"]:
            if cam["source"]:
                cam["source"] = "••••••"
        return dict(
            settings=c, available=["dashboard"] if DEMO else delivery.available()
        )


@app.post("/api/config")
def save(settings: Config):
    c = settings.model_dump()
    try:
        ZoneInfo(c["zone"])
    except (ZoneInfoNotFoundError, ValueError):
        raise ValueError("Unknown IANA time zone")
    if c["review_days"] > c["retention"]:
        raise ValueError("Review days must fit within report retention")
    if "dashboard" not in c["channels"] or not set(c["channels"]) <= set(
        ["dashboard"] if DEMO else delivery.available()
    ):
        raise ValueError("Check channel credentials")
    c["channels"] = sorted(set(c["channels"]))
    with db.tx():
        old = db.cfg()
        for i, cam in enumerate(c["cameras"]):
            value = cam["source"]
            if value == "••••••":
                cam["source"] = old["cameras"][i]["source"]
            elif value:
                if DEMO:
                    raise ValueError("Demo is isolated from real cameras")
                source(value)
        a, b = [cam["source"] for cam in c["cameras"]]
        if bool(a) != bool(b) or a and a == b:
            raise ValueError("Supply two distinct sources or disable both")
        if a and os.getenv("NOTICE_ACCEPTED") != "yes":
            raise ValueError("Complete site notice and consent review first")
        db.save(c)
        if any(old[k] != c[k] for k in ("cameras", "pair_seconds")):
            if monitor.pending:
                db.alert("Possible missed crossing during reconfiguration", time.time())
            monitor.reset()
        db.audit("admin", "Settings updated")
    return True


@app.get("/api/audit")
def audit():
    with db.lock:
        return db.rows("SELECT * FROM audit ORDER BY at DESC LIMIT 200")


class Action(BaseModel):
    shift: int
    pid: str = ""
    direction: str = ""
    at: float | None = None
    exited: float | None = None
    visit: int | None = None
    alert: int | None = None
    resolution: str = Field(
        default="Reviewed", pattern="^(Reviewed|Dismissed|Corrected)$"
    )


@app.post("/api/action")
def action(a: Action):
    with db.tx():
        active = db.active()["id"]
        if a.alert:
            row = db.one(
                "SELECT * FROM alerts WHERE id=? AND resolved IS NULL AND shift=?",
                a.alert,
                a.shift,
            )
            if not row:
                raise ValueError("Already resolved or unavailable")
            if a.direction:
                if active != a.shift:
                    raise ValueError("Closed shifts are read-only")
                pid = a.pid
                if pid == "new" and a.direction == "Entry":
                    pid = db.enroll(row["photo"])
                db.record(pid, a.direction, a.at or row["at"], None, "Manual")
            db.run(
                "UPDATE alerts SET resolved=?,photo=NULL WHERE id=?",
                "Corrected" if a.direction else a.resolution,
                a.alert,
            )
            db.audit(
                "admin",
                "Alert reviewed with correction"
                if a.direction
                else "Alert " + a.resolution.lower(),
            )
        elif active != a.shift:
            raise ValueError("Shift has changed")
        elif a.visit and a.at:
            db.correct(a.pid, a.visit, a.at, a.exited)
            db.audit("admin", "Visit corrected")
        elif a.direction:
            db.record(a.pid, a.direction, a.at or time.time(), None, "Manual")
            db.audit("admin", "Movement recorded manually")
        else:
            raise ValueError("No action selected")
    return True


@app.post("/api/close/{sid}")
def close(sid: int):
    with db.tx():
        if db.active()["id"] != sid:
            raise ValueError("Shift already closed")
        finish(time.time())
        db.audit("admin", "Early close")
    return True


@app.post("/api/demo")
def fixture():
    if not DEMO:
        raise HTTPException(403)
    from demo import populate

    with db.tx():
        if db.snapshot(time.time())["people"]:
            raise ValueError("Close the demo shift first")
        now = time.time()
        db.run("UPDATE shifts SET start=? WHERE closed IS NULL", now - 21600)
        populate(db, now)
    return True


def download(kind, fmt, blob):
    return Response(
        blob,
        media_type="application/pdf" if fmt == "pdf" else "text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="gatewise-{kind}.{fmt}"'
        },
    )


@app.get("/api/export/{kind}/{fmt}")
def export(kind: str, fmt: str):
    if kind not in ("attendance", "exceptions") or fmt not in ("csv", "pdf"):
        raise HTTPException(404)
    with db.tx():
        now = time.time()
        data = db.snapshot(now)
        data["shift"]["closed"] = now
        byid = {p["pid"]: p for p in data["people"]}
        issues = [a for a in db.issues() if a["shift"] == data["shift"]["id"]]
        for a in issues:
            p = byid.get(a["pid"], {})
            a.update(
                confirmed=p.get("confirmed", 0),
                last_entry=p.get("last_entry"),
                last_exit=p.get("last_exit"),
                status=p.get("status", "Unknown"),
            )
        _, pdf, csv = reporting.render(db, data, issues, kind)
        db.audit("admin", "Interim report exported")
        return download(kind, fmt, pdf if fmt == "pdf" else csv)


@app.get("/api/report/{rid}/{fmt}")
def report(rid: int, fmt: str):
    if fmt not in ("csv", "pdf"):
        raise HTTPException(404)
    with db.tx():
        r = db.one("SELECT * FROM reports WHERE id=?", rid)
        if not r:
            raise HTTPException(404)
        db.audit("admin", "Report downloaded")
        return download(r["kind"], fmt, r[fmt])


def receipt(token):
    r = db.one(
        "SELECT * FROM deliveries WHERE token=? AND expires>?", token, time.time()
    )
    if not r:
        raise HTTPException(410, "Link expired")
    return r


@app.get("/receive/{token}")
def receive(token: str):
    with db.lock:
        receipt(token)
    return HTMLResponse(
        """<meta name="viewport" content="width=device-width"><title>Gatewise report</title><link rel="stylesheet" href="/static/style.css"><main><h1>Gatewise</h1><p>This confidential PDF contains temporary IDs and may include photographs. Open only if you are the authorized recipient.</p><button class="primary" id="receive">Confirm receipt and download PDF</button></main><script src="/static/receive.js"></script>"""
    )


@app.post("/receive/{token}")
def confirm(token: str):
    with db.tx():
        row = receipt(token)
        r = db.one("SELECT * FROM reports WHERE id=?", row["report"])
        db.run(
            "UPDATE deliveries SET state='delivered',delivered=coalesce(delivered,?),error=NULL WHERE token=?",
            time.time(),
            token,
        )
        db.audit("recipient", "Report receipt confirmed")
        return download(r["kind"], "pdf", r["pdf"])


@app.post("/api/simulate")
def simulate():
    if not DEMO:
        raise HTTPException(403)
    from simulation import simulate

    return simulate()


scan_lock = threading.Lock()


@app.post("/api/cameras/scan")
def scan():
    if DEMO or os.getenv("NOTICE_ACCEPTED") != "yes":
        raise HTTPException(
            403, "USB discovery requires live mode and site notice review."
        )
    with scan_lock:
        with db.lock:
            if any(cam["source"] for cam in db.cfg()["cameras"]):
                raise ValueError(
                    "Clear and save both sources before scanning to avoid interrupting monitoring."
                )
        return usb_devices()
