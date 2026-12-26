"""Synthetic fixture. No real identities. The two reference stills never enter live mode."""

import cv2 as cv

from ledger import BASE
from vision import crop


def populate(db, now):
    sheet = cv.imread(str(BASE / "static/people.png"))
    h, w = sheet.shape[:2]
    photos = [
        crop(sheet, (j * w / 4, i * h / 4, (j + 1) * w / 4, (i + 1) * h / 4))
        for i in range(4)
        for j in range(4)
    ]
    entry = cv.imread(str(BASE / "static/entry.png"))
    exit_frame = cv.imread(str(BASE / "static/exit.png"))
    photos.extend(
        [
            crop(exit_frame, (823, 105, 1047, 329)),
            crop(entry, (1127, 175, 1240, 288)),
            crop(entry, (506, 225, 688, 407)),
        ]
    )
    for i, photo in enumerate(photos, 1):
        pid = db.enroll(photo)
        if i == 19:
            continue
        first = now - 21100 + (i * 527) % 5300
        db.record(pid, "Entry", first)
        if i <= 14:
            db.record(pid, "Exit", first + 2600 + i * 354, 0.68)
            db.record(pid, "Entry", now - 10900 + i * 492, 0.73)
        if i in (2, 4, 5, 8, 9, 11, 14, 17):
            db.record(pid, "Exit", now - 3400 + i * 191, 0.71)
    db.record("PERSON-0019", "Entry", now - 16)
    db.alert("Low confidence match", now - 216, None, "Exit", 0.39, photos[3])
    db.alert("Duplicate entry", now - 1070, "PERSON-0006", "Entry", 0.76)
    db.alert("Unpaired crossing", now - 2842, None, "Entry", None, photos[9])
