"""Build with Python 3.12 and NSIS 3.11 from the project directory."""

import hashlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parent
output = Path.cwd() / "Gatewise-Setup-x64.exe"
with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    payload = tmp / "payload"
    payload.mkdir()
    runtime = payload / "runtime"
    if len(sys.argv) > 1:
        shutil.copytree(
            sys.argv[1], runtime, ignore=shutil.ignore_patterns("__pycache__")
        )
    else:
        archive = tmp / "python.zip"
        urllib.request.urlretrieve(
            "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip",
            archive,
        )
        assert (
            hashlib.sha256(archive.read_bytes()).hexdigest()
            == "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
        )
        with zipfile.ZipFile(archive) as z:
            z.extractall(runtime)
        pip = [sys.executable, "-m", "pip"]
        flags = [
            "--platform",
            "win_amd64",
            "--python-version",
            "312",
            "--only-binary=:all:",
        ]
        subprocess.run(
            pip
            + [
                "install",
                "--no-compile",
                "--target",
                runtime / "packages",
                *flags,
                "-r",
                here / "requirements.lock",
            ],
            check=True,
        )
        subprocess.run(
            pip + ["download", "-d", tmp, *flags, "msvc-runtime==14.44.35112"],
            check=True,
        )
        with zipfile.ZipFile(next(tmp.glob("msvc_runtime*.whl"))) as z:
            for name in z.namelist():
                if name.endswith(".dll") or name.endswith("/LICENSE"):
                    (runtime / Path(name).name).write_bytes(z.read(name))
    (runtime / "python312._pth").write_text(
        "python312.zip\n.\npackages\n..\nimport site\n"
    )
    for folder in ["static", "models"]:
        shutil.copytree(root / folder, payload / folder)
    for file in [
        "app.py",
        "configure.py",
        "ledger.py",
        "delivery.py",
        "reporting.py",
        "demo.py",
        "simulation.py",
        "vision.py",
        "schema.sql",
        ".env.example",
        "docs/ADMIN.md",
        "docs/USER.md",
        "windows/desktop.py",
        "windows/Windows.txt",
        "windows/check.py",
    ]:
        shutil.copy(root / file, payload)
    deletes = tmp / "remove.nsh"
    deletes.write_text(
        "".join(
            f'Delete "$INSTDIR\\{f.name}"\n' for f in payload.iterdir() if f.is_file()
        )
    )
    subprocess.run(
        [
            "makensis",
            f"-DPAYLOAD={payload}",
            f"-DOUTPUT={output}",
            f"-DDELETE_LIST={deletes}",
            here / "setup.nsi",
        ],
        check=True,
    )
