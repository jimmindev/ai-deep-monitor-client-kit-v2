"""One-time transition from the original APC supervisor to web maintenance."""
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def migrate(root):
    service = root / "kit_service.py"
    if not (root / "service-enabled").is_file() or not service.is_file():
        return
    if "def maintenance_code(" in service.read_text(encoding="utf-8"):
        subprocess.run([sys.executable, service, "info"], check=True)
        return
    print("Activation de la maintenance web après la mise à jour APC…", flush=True)
    for _ in range(360):
        tag = (root / "VERSION").read_text().strip()
        if not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
            raise ValueError("Version APC invalide.")
        candidate = root / tag / "kit_service.py"
        if candidate.is_file() and "def maintenance_code(" in candidate.read_text(encoding="utf-8"):
            subprocess.run([sys.executable, service, "disable"], check=True)
            try:
                subprocess.run([sys.executable, candidate, "enable"], check=True)
            except (OSError, subprocess.CalledProcessError):
                subprocess.run([sys.executable, service, "enable"], check=True)
                raise
            return
        time.sleep(5)
    sys.exit("Mise à jour APC non confirmée. Consultez le fichier service.log.")


if __name__ == "__main__":
    migrate(Path(os.getenv("LOCALAPPDATA") or Path.home() / ".config") / "AI-Deep-Monitor" / "APC-Kit")
