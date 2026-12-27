"""Installed alongside app.py. One Windows background process per installation."""

import ctypes
import msvcrt
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
URL = "http://127.0.0.1:8765/"
STOP = ROOT / "stop.request"
LOCK = ROOT / "instance.lock"


def message(text):
    ctypes.windll.user32.MessageBoxW(None, text, "Gatewise", 0x40)


def claim(handle):
    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def main():
    command = sys.argv[1] if len(sys.argv) > 1 else "open"
    handle = LOCK.open("a+b")
    acquired = claim(handle)
    if command in ("stop", "setup"):
        if not acquired:
            STOP.touch()
            for _ in range(300):
                time.sleep(0.1)
                if claim(handle):
                    break
            else:
                message("Still stopping. Please wait and retry.")
                return 1
        if command == "stop":
            return 0
        if (ROOT / ".env").exists():
            message("Live configuration already exists. Open Gatewise to resume.")
        else:
            print("Live setup creates new local administrator and viewer passwords.")
            consent = input(
                "Have you completed the site notice and consent review? Type YES to enable live cameras: "
            )
            if consent != "YES":
                print("Live setup cancelled.")
                return 1
            import runpy

            runpy.run_path(str(ROOT / "configure.py"), run_name="__main__")
            cfg = ROOT / ".env"
            cfg.write_text(
                cfg.read_text().replace("NOTICE_ACCEPTED=no", "NOTICE_ACCEPTED=yes")
            )
        handle.close()
        subprocess.Popen([str(ROOT / "runtime/pythonw.exe"), str(ROOT / "desktop.py")])
        return 0
    if not acquired:
        if command == "open":
            webbrowser.open(URL)
        return 0
    STOP.unlink(missing_ok=True)
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["MODE"] = "live" if (ROOT / ".env").exists() else "demo"
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", 8765))
        import uvicorn
        from app import app

        server = uvicorn.Server(
            uvicorn.Config(app, log_config=None, access_log=False, proxy_headers=False)
        )

        def control():
            opened = False
            while not server.should_exit:
                if STOP.exists():
                    server.should_exit = True
                    return
                if server.started and not opened and command == "open":
                    opened = True
                    webbrowser.open(URL)
                time.sleep(0.3)

        threading.Thread(target=control, daemon=True).start()
        server.run(sockets=[sock])
        if not server.started:
            raise RuntimeError("Application startup failed")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        import traceback

        (ROOT / "startup-error.txt").write_text(
            type(exc).__name__
            + "\n"
            + "\n".join(
                f"{Path(f.filename).name} line {f.lineno}"
                for f in traceback.extract_tb(exc.__traceback__)
            )
        )
        message(
            "Startup failed. Check port 8765, configuration and startup-error.txt in the Gatewise folder."
        )
        sys.exit(1)
