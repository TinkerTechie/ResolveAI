"""Generate local-only secrets without overwriting an existing installation."""

import os
import re
import secrets
import sys
from pathlib import Path

if sys.argv[1:] == ["--add-login"]:
    with Path(".env").open("r+") as f:
        f.seek(0)
        current = f.read()
        if not re.search(r"(?m)^\s*(?:export\s+)?JWT_SECRET\s*=", current):
            f.write("\nJWT_SECRET=" + secrets.token_hex(32) + "\n")
    print("Login configuration checked")
    sys.exit(0)

with os.fdopen(os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
    for line in Path(".env.example").read_text().splitlines():
        if line.endswith("=") and not line.startswith(("WHISPER", "EMBED", "SMTP_", "GOOGLE_")):
            line += secrets.token_hex(32)
        print(line, file=f)
