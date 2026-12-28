"""Generate local-only secrets without overwriting an existing installation."""

import os, secrets
from pathlib import Path

with os.fdopen(os.open(".env", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
    for line in Path(".env.example").read_text().splitlines():
        if line.endswith("=") and not line.startswith(("WHISPER", "EMBED")):
            line += secrets.token_hex(32)
        print(line, file=f)
