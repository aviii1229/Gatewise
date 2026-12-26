import secrets
import time

import delivery
from ledger import Store


def test_provider_contracts(monkeypatch):
    calls = []

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return dict(messages=[dict(id="123")], sid="abc", status="delivered")

    def request(url, **kw):
        calls.append((url, kw))
        return Reply()

    monkeypatch.setattr(delivery.httpx, "post", request)
    monkeypatch.setattr(delivery.httpx, "get", request)
    for k in [
        "TWILIO_SID",
        "TWILIO_TOKEN",
        "TWILIO_FROM",
        "PHONE_TO",
        "WA_VERSION",
        "WA_NUMBER_ID",
        "WA_TOKEN",
        "WA_TO",
        "WA_TEMPLATE",
    ]:
        monkeypatch.setenv(k, "sample")
    monkeypatch.setenv("TEAMS_WEBHOOK", "https://example.invalid/teams")
    monkeypatch.setenv("PUBLIC_URL", "https://example.invalid")
    for ch in ["sms", "mms", "teams", "whatsapp"]:
        r = dict(channel=ch, receipt=None, kind="attendance", summary="summary")
        state, receipt = delivery.send(
            r, "https://example.invalid/receive/123", "message"
        )
        if ch in ["sms", "mms"]:
            assert state == "sent"
            if ch == "mms":
                assert "MediaUrl" in calls[-1][1]["data"]
            r["receipt"] = receipt
            assert delivery.send(r, "", "")[0] == "delivered"
        else:
            assert state == "awaiting"
    assert len(calls) == 6


def test_email_ack(monkeypatch):
    d = Store(":memory:", secrets.token_hex(32))
    t = time.time()
    with d.tx():
        d.save(dict(d.cfg(), channels=["email"]))
        d.finish(t)
    sent = []

    class SMTP:
        def __init__(self, *a, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

        def starttls(self, context):
            pass

        def send_message(self, m):
            sent.append(m)

    monkeypatch.setattr(delivery.smtplib, "SMTP", SMTP)
    monkeypatch.setenv("PUBLIC_URL", "https://example.invalid")
    monkeypatch.setenv("SMTP_FROM", "test@example.invalid")
    monkeypatch.setenv("SMTP_HOST", "example.invalid")
    monkeypatch.setenv("MAIL_TO", "sample@example.invalid")
    monkeypatch.delenv("SMTP_USER", raising=False)
    for _ in range(5):
        delivery.process(d, t)
    assert len(sent) == 2 and all("/receive/" in m.get_content() for m in sent)
    assert len(d.rows("SELECT * FROM deliveries WHERE state='awaiting'")) == 2
