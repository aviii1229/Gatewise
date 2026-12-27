"""Run with installed runtime/python.exe in an isolated test directory."""

import os
import tempfile
import time

with tempfile.TemporaryDirectory() as path:
    os.environ.update(MODE="demo", DATA_DIR=path, PYTHON_DOTENV_DISABLED="1")
    from app import db
    from simulation import simulate
    from vision import Detector, cv, BASE

    assert db.one("PRAGMA cipher_version")
    detector = Detector()
    assert detector.detect(cv.imread(str(BASE / "static/entry.png")))
    assert simulate()["inside"] == 3
    with db.tx():
        db.finish(time.time())
        assert len(db.rows("SELECT * FROM reports")) == 2
    db.db.close()
    print("Windows model, database, replay and report checks passed")
