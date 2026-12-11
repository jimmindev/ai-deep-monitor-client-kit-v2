#!/usr/bin/env bash
set -euo pipefail

kit=${1:-}
action=${2:-install}
case "$kit" in
    apc|claude) ;;
    *) printf '%s\n' 'Usage: install.sh apc|claude [install|check|update]' >&2; exit 2 ;;
esac
case "$action" in
    install|check|update) ;;
    *) printf '%s\n' 'Action attendue : install, check ou update.' >&2; exit 2 ;;
esac

if ! command -v python3 >/dev/null; then
    if command -v apt-get >/dev/null; then
        sudo apt-get update
        sudo apt-get install -y python3
    elif command -v dnf >/dev/null; then
        sudo dnf install -y python3
    else
        printf '%s\n' 'Installez Python 3.10+ avec le gestionnaire de paquets de votre système.' >&2
        exit 1
    fi
fi
python3 -c 'import sys; sys.exit("Python 3.10 ou plus récent est nécessaire.") if sys.version_info < (3, 10) else None'
if [[ $kit == apc && $action != check ]]; then
    if ! docker compose version >/dev/null; then
        printf '%s\n' 'Démarrez Docker et installez Docker Compose avant de lancer le kit APC.' >&2
        exit 1
    fi
fi

launcher=$(mktemp)
trap 'rm -f -- "$launcher"' EXIT
python3 - "$launcher" <<'PY'
import hashlib
from pathlib import Path
import sys
from urllib.request import urlopen
url = "https://raw.githubusercontent.com/jimmindev/ai-deep-monitor-client-kit-v2/c1e596474ac70c588e9273359f7432f775baa851/scripts/standalone-kit/distribution.py"
with urlopen(url, timeout=30) as response:
    payload = response.read(64 * 1024)
if hashlib.sha256(payload).hexdigest() != 'fcb67d0e762a82a055d0760921035fbc9bc2931f8a3ee600f2221a77413dec6d':
    sys.exit("Empreinte du lanceur GHCR incorrecte.")
Path(sys.argv[1]).write_bytes(payload)
PY
python3 "$launcher" "$kit" "$action"
