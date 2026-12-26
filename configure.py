"""Create the live credentials file once. Never rotate an existing database key."""

import getpass
import os
import secrets

from argon2 import PasswordHasher

from ledger import BASE


def credential(role):
    while True:
        pwd = getpass.getpass(role + " password (14+ characters): ")
        if len(pwd) >= 14 and getpass.getpass("Repeat password: ") == pwd:
            return PasswordHasher().hash(pwd)
        print("Too short or did not match.")


if __name__ == "__main__":
    os.umask(0o077)
    if (BASE / ".env").exists() or (BASE / "data/gatewise.db").exists():
        raise SystemExit(
            "Configuration or live database already exists. Preserve the original DB_KEY."
        )
    values = {
        "MODE": "live",
        "DB_KEY": secrets.token_hex(32),
        "ADMIN_HASH": credential("Admin"),
        "VIEWER_HASH": credential("Viewer"),
    }
    with (BASE / ".env").open("x") as f:
        for line in (BASE / ".env.example").read_text().splitlines():
            k = line.partition("=")[0]
            print(f"{k}='{values[k]}'" if k in values else line, file=f)
    print(
        "Keep .env private and back up the key separately. Review the site checklist before enabling cameras."
    )
