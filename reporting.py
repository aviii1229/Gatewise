"""Render from one transactional snapshot. Report bytes stay in SQLCipher."""

import csv
from datetime import datetime
from io import BytesIO, StringIO
from pathlib import Path
from zoneinfo import ZoneInfo

import reportlab
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

fonts = Path(reportlab.__file__).parent / "fonts"
pdfmetrics.registerFont(TTFont("Vera", str(fonts / "Vera.ttf")))
pdfmetrics.registerFont(TTFont("VeraBold", str(fonts / "VeraBd.ttf")))


def duration(t):
    t = int(t)
    return f"{t // 3600:02}:{t // 60 % 60:02}:{t % 60:02}"


def render(db, data, alerts, kind):
    shift = data["shift"]
    sid = shift["id"]

    def stamp(t):
        return (
            datetime.fromtimestamp(t, ZoneInfo(shift["zone"])).strftime(
                "%Y-%m-%d %H:%M:%S %z"
            )
            if t
            else "-"
        )

    def short(t):
        return stamp(t)[5:19] if t else "-"

    def image(pid):
        row = db.one("SELECT photo FROM people WHERE shift=? AND pid=?", sid, pid)
        return row and row["photo"]

    attendance = kind == "attendance"
    title = "Attendance & occupancy" if attendance else "Exceptions & discrepancies"
    summary = (
        f"{len(data['people'])} people    /    {data['entries']} entries    /    {data['exits']} exits    /    {data['inside']} recorded inside"
        if attendance
        else (
            f"{len(alerts)} open exceptions requiring verification"
            if alerts
            else "All recorded entry and exit events are reconciled."
        )
    )
    buf = BytesIO()
    c = Canvas(buf, pagesize=(612, 792))
    c.setTitle("Gatewise | " + title)
    table = StringIO()
    writer = csv.writer(table)

    def line(x, y, txt, size=9, bold=False, color="#233449"):
        c.setFillColor(color)
        face = "VeraBold" if bold else "Vera"
        width = pdfmetrics.stringWidth(str(txt), face, size)
        c.setFont(face, min(size, size * (578 - x) / max(1, width)))
        c.drawString(x, y, str(txt))

    scope = f"Shift {sid}    /    {stamp(shift['start'])} to {stamp(shift['closed'])}    /    {duration(shift['closed'] - shift['start'])}"

    def page():
        line(
            34,
            753,
            "GATEWISE     /     " + ("SYNTHETIC DEMO" if db.demo else "RESTRICTED"),
            10,
            True,
            "#00846d",
        )
        line(34, 718, title, 22, True)
        line(34, 695, scope)
        line(34, 671, summary, 12, True)
        line(
            34,
            647,
            f"Opening occupancy {shift['opening']}    /    {shift['zone']}    /    Open visits are uncertain and excluded from confirmed totals.",
        )
        line(
            34,
            23,
            "Authorized recipients only    /    Match scores are cosine similarities, not probabilities.",
        )
        line(550, 23, c.getPageNumber())
        return 620

    y = page()
    prefix = [
        sid,
        stamp(shift["start"]),
        stamp(shift["closed"]),
        duration(shift["closed"] - shift["start"]),
        summary,
        shift["opening"],
    ]
    writer.writerow(
        ["shift", "start", "end", "length", "summary", "opening"]
        + (
            [
                "person",
                "entries",
                "exits",
                "confirmed_total",
                "visit",
                "entry",
                "exit",
                "duration",
                "status",
                "entry_source",
                "exit_source",
            ]
            if attendance
            else [
                "person",
                "reason",
                "direction",
                "last_entry",
                "last_exit",
                "last_detection",
                "confirmed_total",
                "status",
                "similarity",
                "manual_review",
            ]
        )
    )
    items = data["people"] if attendance else alerts
    if not items:
        writer.writerow(prefix)
    for item in items:
        pid = item["pid"]
        photo = image(pid)
        if not attendance and item["photo"]:
            photo = db.one("SELECT photo FROM alerts WHERE id=?", item["id"])["photo"]
        if y < 132:
            c.showPage()
            y = page()
        c.setStrokeColor("#d7e2e3")
        c.line(34, y, 578, y)
        y -= 21
        if photo:
            c.drawImage(ImageReader(BytesIO(photo)), 34, y - 33, 44, 44)
        line(92, y, pid or "System", 11, True)
        total = duration(item["confirmed"])
        if attendance:
            visits = item["visits"]
            n = len(visits)
            out = sum(v["exited"] is not None for v in visits)
            line(
                208,
                y,
                f"{n} in   /   {out} out      Confirmed {total}      "
                + ("Open - verify" if n > out else "Outside"),
                10,
                True,
                "#007967",
            )
            y -= 18
            for j, v in enumerate(visits, 1):
                if y < 50:
                    c.showPage()
                    y = page()
                    line(92, y, pid + " continued", 10, True)
                    y -= 17
                length = duration(v["exited"] - v["entered"]) if v["exited"] else "Open"
                line(
                    92,
                    y,
                    f"Visit {j}     In {short(v['entered'])}     Out {short(v['exited'])}     {length}",
                )
                writer.writerow(
                    prefix
                    + [
                        pid,
                        n,
                        out,
                        total,
                        j,
                        stamp(v["entered"]),
                        stamp(v["exited"]),
                        length,
                        "Uncertain" if n > out else "Outside",
                        v["origin"],
                        v["finish"],
                    ]
                )
                y -= 15
            y -= 14
        else:
            score = round(item["score"], 3) if item["score"] is not None else "N/A"
            line(208, y, item["reason"] + "  /  Review required", 10, True, "#aa480c")
            line(
                92,
                y - 17,
                f"In {short(item['last_entry'])}    Out {short(item['last_exit'])}    Detected {short(item['at'])}    {item['direction'] or ''}",
            )
            line(
                92,
                y - 33,
                f"Confirmed {total}    /    {item['status']}    /    Similarity {score}",
            )
            writer.writerow(
                prefix
                + [
                    pid,
                    item["reason"],
                    item["direction"],
                    stamp(item["last_entry"]),
                    stamp(item["last_exit"]),
                    stamp(item["at"]),
                    total,
                    item["status"],
                    score,
                    "Yes",
                ]
            )
            y -= 55
    c.save()
    return summary, buf.getvalue(), table.getvalue().encode("utf-8-sig")
