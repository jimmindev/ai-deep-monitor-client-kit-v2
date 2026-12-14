"""Build separate, credential-free client launchers with their own guides."""
import argparse
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


def build(kit, guide, output):
    source = Path(__file__).parent
    with ZipFile(output / f"Installer-{kit}.zip", "w", ZIP_DEFLATED) as archive:
        shell = (source / "install.sh").read_text(encoding="utf-8")
        powershell = (source / "install.ps1").read_text(encoding="utf-8-sig")
        if kit == "apc":
            shell += 'if [[ $kit == apc && $action == install ]]; then python3 "$(dirname "$0")/upgrade_apc_service.py"; fi\n'
            powershell += """if ($Kit -eq 'apc' -and $Action -eq 'install') {
    py -3.12 "$PSScriptRoot/upgrade_apc_service.py"
    if ($LASTEXITCODE) { throw 'Activation de la maintenance APC impossible.' }
}
"""
        archive.writestr("install.sh", shell)
        archive.writestr("install.ps1", powershell.replace("\n", "\r\n").encode("utf-8-sig"))
        archive.writestr("Installer.cmd", (
            '@echo off\r\n'
            f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Kit {kit}\r\n'
            'set "result=%errorlevel%"\r\npause\r\nexit /b %result%\r\n'
        ))
        archive.write(guide, "INSTALLATION.md")
        if kit == "apc":
            archive.write(source / "upgrade_apc_service.py", "upgrade_apc_service.py")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repos", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    build("claude", args.repos / "ai-deep-monitor-kit-claude-ollama/TUTORIEL-INSTALLATION.md", args.output)
    build("apc", args.repos / "ai-deep-monitor-kit-apc/README.md", args.output)
