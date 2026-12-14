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

export PATH="$HOME/.local/bin:$PATH"
os=$(uname -s)
if [[ $EUID -eq 0 ]]; then
    echo "Utilisez votre compte habituel sans sudo." >&2
    exit 1
fi
if [[ $os == Darwin ]]; then
    export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' 2>/dev/null; then
    if [[ $os == Darwin ]] && command -v brew >/dev/null; then
        brew install python
    elif command -v apt-get >/dev/null; then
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
base="$HOME/.config/AI-Deep-Monitor"
root="$base/APC-Kit"
if [[ $kit == claude ]]; then root="$base/Claude-Ollama-Kit"; fi
if [[ $action == update && -f $root/service-enabled && -f $root/kit_service.py ]]; then
    exec python3 "$root/kit_service.py" update
fi
if [[ $action != check && $os == Linux ]]; then
    systemctl --user show-environment >/dev/null || { echo "Ouvrez une session utilisateur avec systemd actif." >&2; exit 1; }
fi
if [[ $action != check && $os == Darwin ]]; then
    launchctl print "gui/$(id -u)" >/dev/null || { echo "Ouvrez une session graphique macOS." >&2; exit 1; }
fi
if [[ $kit == apc && $action != check ]]; then
    if [[ $os == Darwin ]] && ! docker info >/dev/null 2>&1; then
        open -a Docker || { echo "Installez et démarrez Docker Desktop." >&2; exit 1; }
        for _ in {1..45}; do docker info >/dev/null 2>&1 && break; sleep 2; done
    fi
    if ! docker compose version >/dev/null || [[ $(docker info --format '{{.OSType}}') != linux ]]; then
        echo "Docker Engine Linux et Compose v2 doivent être accessibles sans sudo. Vérifiez docker info." >&2
        exit 1
    fi
elif [[ $kit == claude && $os == Darwin && $action != check ]]; then
    for tool in ollama claude; do
        if ! command -v "$tool" >/dev/null; then
            command -v brew >/dev/null || { echo "Installez Homebrew pour ajouter $tool." >&2; exit 1; }
            if [[ $tool == ollama ]]; then brew install ollama; else brew install --cask claude-code; fi
        fi
        "$tool" --version
    done
    export OLLAMA_HOST=http://127.0.0.1:11434
    ready() { curl --noproxy '*' -fsS --max-time 3 "$OLLAMA_HOST/api/version" >/dev/null 2>&1; }
    if ! ready; then
        if [[ -d /Applications/Ollama.app ]]; then open -a Ollama; else brew services start ollama; fi
        for _ in {1..30}; do ready && break; sleep 1; done
        ready || { echo "Ollama ne répond pas sur le port 11434." >&2; exit 1; }
    fi
    count=$(curl --noproxy '*' -fsS --max-time 10 "$OLLAMA_HOST/api/tags" | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["models"]))')
    if [[ $count == 0 ]]; then ollama pull qwen3.5:9b; fi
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
