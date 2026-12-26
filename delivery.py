"""Transactional outbox. Transport acceptance is distinct from verified delivery."""

import os
import secrets
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlparse

import httpx

REQUIRED = {
    "email": ["SMTP_HOST", "SMTP_FROM", "MAIL_TO"],
    "sms": ["TWILIO_SID", "TWILIO_TOKEN", "TWILIO_FROM", "PHONE_TO"],
    "mms": ["TWILIO_SID", "TWILIO_TOKEN", "TWILIO_FROM", "PHONE_TO"],
    "whatsapp": ["WA_TOKEN", "WA_NUMBER_ID", "WA_TO", "WA_TEMPLATE", "WA_VERSION"],
    "teams": ["TEAMS_WEBHOOK"],
}


def available():
    return ["dashboard"] + [
        k
        for k, fields in REQUIRED.items()
        if os.getenv("PUBLIC_URL", "").startswith("https://")
        and all(os.getenv(f) for f in fields)
    ]


def send(row, url, body):
    env = os.environ
    ch = row["channel"]
    if ch == "email":
        msg = EmailMessage()
        msg["Subject"] = "Gatewise | " + row["kind"].title() + " report"
        msg["From"] = env["SMTP_FROM"]
        msg["To"] = env["MAIL_TO"]
        msg["Message-ID"] = f"<gatewise-{row['token'][:16]}@{urlparse(url).hostname}>"
        msg.set_content(body)
        with smtplib.SMTP(
            env["SMTP_HOST"], int(env.get("SMTP_PORT", 587)), timeout=12
        ) as client:
            client.starttls(context=ssl.create_default_context())
            if env.get("SMTP_USER"):
                client.login(env["SMTP_USER"], env["SMTP_PASSWORD"])
            client.send_message(msg)
        return "awaiting", msg["Message-ID"]
    if ch in ("sms", "mms"):
        sid = env["TWILIO_SID"]
        auth = (sid, env["TWILIO_TOKEN"])
        base = "https://api.twilio.com/2010-04-01/Accounts/" + sid + "/Messages"
        if row["receipt"]:
            response = httpx.get(
                base + "/" + row["receipt"] + ".json", auth=auth, timeout=10
            )
            response.raise_for_status()
            status = response.json()["status"]
            if status in ("failed", "undelivered", "canceled"):
                raise ValueError("Undelivered")
            return ("delivered" if status in ("delivered", "read") else "sent"), row[
                "receipt"
            ]
        data = {"To": env["PHONE_TO"], "From": env["TWILIO_FROM"], "Body": body}
        if ch == "mms":
            data["MediaUrl"] = env["PUBLIC_URL"].rstrip("/") + "/static/notice.jpg"
        response = httpx.post(base + ".json", auth=auth, data=data, timeout=12)
        response.raise_for_status()
        return "sent", response.json()["sid"]
    if ch == "whatsapp":
        response = httpx.post(
            f"https://graph.facebook.com/{env['WA_VERSION']}/{env['WA_NUMBER_ID']}/messages",
            headers={"Authorization": "Bearer " + env["WA_TOKEN"]},
            json={
                "messaging_product": "whatsapp",
                "to": env["WA_TO"],
                "type": "template",
                "template": {
                    "name": env["WA_TEMPLATE"],
                    "language": {"code": env.get("WA_LANGUAGE", "en_US")},
                    "components": [
                        {
                            "type": "body",
                            "parameters": [
                                {"type": "text", "text": row["kind"]},
                                {"type": "text", "text": row["summary"]},
                                {"type": "text", "text": url},
                            ],
                        }
                    ],
                },
            },
            timeout=12,
        )
        response.raise_for_status()
        return "awaiting", response.json()["messages"][0]["id"]
    if ch == "teams" and env["TEAMS_WEBHOOK"].startswith("https://"):
        response = httpx.post(env["TEAMS_WEBHOOK"], json={"text": body}, timeout=12)
        response.raise_for_status()
        return "awaiting", "accepted"
    raise ValueError("Channel unavailable")


def process(db, now):
    with db.tx():
        r = db.one(
            """SELECT d.*,r.kind,r.summary,r.shift FROM deliveries d JOIN reports r ON d.report=r.id
        WHERE state!='delivered' AND next<=? ORDER BY next,report LIMIT 1""",
            now,
        )
        if not r:
            return False
        key = (r["report"], r["channel"])
        if db.demo and r["channel"] != "dashboard":
            raise RuntimeError("Demo cannot send")
        if r["channel"] == "dashboard":
            db.run(
                "UPDATE deliveries SET state='delivered',delivered=?,message=?,receipt='inbox' WHERE report=? AND channel=?",
                now,
                r["summary"],
                *key,
            )
            return True
        if r["state"] == "sending":
            db.run(
                "UPDATE deliveries SET state='awaiting',error='Interrupted - verify receipt',next=? WHERE report=? AND channel=?",
                r["expires"],
                *key,
            )
            return True
        if not r["token"] or r["expires"] <= now:
            r.update(
                token=secrets.token_urlsafe(32),
                expires=now + int(os.getenv("LINK_HOURS", "12")) * 3600,
                receipt=None,
            )
        url = os.getenv("PUBLIC_URL", "").rstrip("/") + "/receive/" + r["token"]
        body = f"Gatewise | Shift {r['shift']} {r['kind']}. {r['summary']}. Open and confirm: {url}"
        db.run(
            "UPDATE deliveries SET state='sending',token=?,expires=?,next=?,message=? WHERE report=? AND channel=?",
            r["token"],
            r["expires"],
            now + 90,
            body,
            *key,
        )
    try:
        state, receipt = send(r, url, body)
        due = now + 60 if state == "sent" else r["expires"]
        error = None
    except Exception as exc:
        error = type(exc).__name__
        receipt = None if isinstance(exc, ValueError) else r["receipt"]
        state = "failed"
        due = now + min(3600, 30 * 2 ** min(7, r["attempts"]))
    with db.tx():
        db.run(
            """UPDATE deliveries SET state=?,receipt=?,next=?,attempts=attempts+?,error=?,delivered=?
        WHERE report=? AND channel=? AND state='sending'""",
            state,
            receipt,
            due,
            int(not r["receipt"] or bool(error)),
            error,
            now if state == "delivered" else None,
            *key,
        )
        if error:
            db.audit("system", f"{r['channel']} delivery failed ({error})")
    return True
