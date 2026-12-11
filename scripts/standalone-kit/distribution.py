"""Download either standalone kit from GitHub Container Registry."""

import argparse
import base64
import getpass
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zipfile import ZipFile


REGISTRY = "https://ghcr.io"
PACKAGES = {
    "claude": "jimmindev/ai-deep-monitor-kit-claude-ollama",
    "apc": "jimmindev/ai-deep-monitor-kit-apc",
}
BASE = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".config") / "AI-Deep-Monitor"
CREDENTIALS = BASE / "kit-registry.json"
LIMIT = 64 * 1024 * 1024
ACCEPT = "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"


class RegistryRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        if urlsplit(new_url).scheme != "https":
            raise ValueError("Redirection GHCR non sécurisée.")
        redirected = super().redirect_request(request, fp, code, message, headers, new_url)
        if urlsplit(request.full_url).netloc != urlsplit(new_url).netloc:
            redirected.remove_header("Authorization")
        return redirected


def request(path, authorization, accept=None):
    headers = {"Authorization": authorization}
    if accept:
        headers["Accept"] = accept
    with build_opener(RegistryRedirect()).open(Request(REGISTRY + path, headers=headers), timeout=60) as response:
        data = response.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise ValueError("L’artefact GHCR dépasse la taille maximale.")
    return data


def credentials():
    token = os.environ.get("GHCR_TOKEN") or os.environ.get("UPDATE_CHECK_TOKEN")
    if token:
        return (os.environ.get("GHCR_USER") or os.environ.get("UPDATE_CHECK_USER") or "jimmindev", token), False
    if CREDENTIALS.is_file():
        value = json.loads(CREDENTIALS.read_text(encoding="utf-8"))
        return (value["user"], value["token"]), False
    user = input("Compte GitHub de la clé V1/V2 [jimmindev] : ").strip() or "jimmindev"
    token = getpass.getpass("Clé GitHub V1/V2 (read:packages) : ").strip()
    if not token:
        raise ValueError("Clé GHCR manquante.")
    return (user, token), True


def save_credentials(user, token):
    BASE.mkdir(parents=True, exist_ok=True)
    fd, pending = tempfile.mkstemp(dir=BASE)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"user": user, "token": token}, file)
        os.replace(pending, CREDENTIALS)
    finally:
        Path(pending).unlink(missing_ok=True)


class Registry:
    def __init__(self, kit):
        self.package = PACKAGES[kit]
        (user, token), remember = credentials()
        auth = base64.b64encode(f"{user}:{token}".encode()).decode("ascii")
        query = urlencode({"service": "ghcr.io", "scope": f"repository:{self.package}:pull"})
        reply = json.loads(request(f"/token?{query}", f"Basic {auth}"))
        self.authorization = "Bearer " + reply["token"]
        self.manifest = json.loads(request(f"/v2/{self.package}/manifests/latest", self.authorization, ACCEPT))
        config = json.loads(self.blob(self.manifest["config"]))
        self.version = config["config"]["Labels"]["org.opencontainers.image.version"]
        if not re.fullmatch(r"v\d+\.\d+\.\d+(?:-dev\.\d+)?", self.version):
            raise ValueError("Version GHCR invalide.")
        if remember:
            save_credentials(user, token)

    def blob(self, descriptor):
        digest = descriptor["digest"]
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
            raise ValueError("Empreinte GHCR invalide.")
        data = request(f"/v2/{self.package}/blobs/{digest}", self.authorization)
        if len(data) != descriptor["size"] or "sha256:" + hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("Empreinte du contenu GHCR incorrecte.")
        return data

    def archive(self):
        layer, = self.manifest["layers"]
        with tarfile.open(fileobj=io.BytesIO(self.blob(layer)), mode="r:*") as archive:
            member = archive.getmember("kit.zip")
            if not member.isfile() or member.size > LIMIT:
                raise ValueError("Archive GHCR invalide.")
            with archive.extractfile(member) as payload:
                return payload.read()


def extract(payload, destination):
    with ZipFile(io.BytesIO(payload)) as archive:
        entries = archive.infolist()
        if sum(item.file_size for item in entries) > LIMIT:
            raise ValueError("Archive du kit trop volumineuse.")
        for item in entries:
            name = item.filename
            if name.startswith("/") or "\\" in name or ":" in name or ".." in name.split("/"):
                raise ValueError("Chemin invalide dans l’archive.")
        archive.extractall(destination)


def apc_install(registry, apply):
    folder = BASE / "APC-Kit"
    state = folder / "VERSION"
    current = state.read_text(encoding="utf-8").strip() if state.is_file() else ""
    print(f"APC installé : {current or 'aucun'} ; disponible : {registry.version}")
    if apply and current and (folder / "service-enabled").is_file() and (folder / "kit_service.py").is_file():
        subprocess.run([sys.executable, str(folder / "kit_service.py"), "update"], check=True)
        return
    if not apply or current == registry.version:
        return
    if current and tuple(map(int, current[1:].split("."))) > tuple(map(int, registry.version[1:].split("."))):
        raise ValueError("Le paquet APC disponible est plus ancien que le kit installé.")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as temporary:
        stage = Path(temporary)
        extract(registry.archive(), stage)
        working = folder / registry.version
        if not working.exists():
            stage.rename(working)
        if current and re.fullmatch(r"v\d+\.\d+\.\d+", current):
            old_config = folder / current / ".env"
            if old_config.is_file() and not (working / ".env").exists():
                shutil.copyfile(old_config, working / ".env")
        if os.name == "nt":
            command = ["pwsh", "-NoProfile", "-File", "Install.ps1"]
        else:
            command = ["bash", "install-apc.sh"]
        try:
            subprocess.run(command, cwd=working, check=True)
        except subprocess.CalledProcessError:
            if current and (folder / current).is_dir():
                print(f"Installation APC échouée. Restauration de {current}.")
                subprocess.run(command, cwd=folder / current, check=True)
            raise
        if current:
            previous = folder / "PREVIOUS.pending"
            previous.write_text(current, encoding="utf-8")
            previous.replace(folder / "PREVIOUS")
        pending = folder / "VERSION.pending"
        pending.write_text(registry.version, encoding="utf-8")
        pending.replace(state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", choices=PACKAGES)
    parser.add_argument("action", choices=("install", "check", "update", "download", "reset-key"))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.action == "reset-key":
        CREDENTIALS.unlink(missing_ok=True)
        return
    if args.action == "download" and not args.output:
        parser.error("--output est obligatoire pour download")
    registry = Registry(args.kit)
    if args.action == "download":
        args.output.write_bytes(registry.archive())
        print(f"{registry.package}:{registry.version} → {args.output}")
    elif args.kit == "apc":
        apc_install(registry, args.action != "check")
    elif args.action == "check":
        print(registry.version)
    else:
        with tempfile.TemporaryDirectory() as temporary:
            stage = Path(temporary)
            extract(registry.archive(), stage)
            if os.name == "nt":
                command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(stage / "Installer-Windows.ps1")]
            elif sys.platform == "linux":
                command = ["bash", str(stage / "install-linux.sh")]
            else:
                command = ["bash", str(stage / "kit.sh"), "install", "--start"]
            subprocess.run(command, cwd=stage, check=True)


if __name__ == "__main__":
    try:
        main()
    except HTTPError as error:
        sys.exit(f"GHCR a refusé la requête (HTTP {error.code}). Vérifiez la clé et l’accès au paquet.")
    except (OSError, ValueError, KeyError, URLError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
