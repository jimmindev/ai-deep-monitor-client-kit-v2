from __future__ import annotations

import argparse
import ctypes
import hashlib
import hmac
import importlib.util
import json
import os
import platform
import re
import secrets
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path, PurePosixPath


PROJECT_ROOT = Path(__file__).resolve().parent.parent
SOURCE_POLICY_PATH = PROJECT_ROOT / "api" / "terminal_policy.py"
PACKAGED_POLICY_PATH = Path(__file__).resolve().parent / "terminal_policy.py"
DEFAULT_POLICY_PATH = (
    SOURCE_POLICY_PATH if SOURCE_POLICY_PATH.is_file() else PACKAGED_POLICY_PATH
)
POLICY_PATH = Path(
    os.getenv(
        "AI_DEEP_TERMINAL_POLICY_PATH",
        str(DEFAULT_POLICY_PATH),
    )
).resolve()
_POLICY_SPEC = importlib.util.spec_from_file_location("ai_deep_terminal_policy", POLICY_PATH)
if not _POLICY_SPEC or not _POLICY_SPEC.loader:
    raise RuntimeError("La politique de sécurité du terminal est introuvable.")
_POLICY_MODULE = importlib.util.module_from_spec(_POLICY_SPEC)
_POLICY_SPEC.loader.exec_module(_POLICY_MODULE)
POLICY_VERSION = _POLICY_MODULE.POLICY_VERSION
TerminalPolicyViolation = _POLICY_MODULE.TerminalPolicyViolation
validate_terminal_command = _POLICY_MODULE.validate_terminal_command


AGENT_VERSION = "3.6.9"
HOST_TIME_DIR = Path(os.getenv("AI_DEEP_HOST_TIME_DIR", "/var/lib/ai-deep-monitor-host-time"))
MAX_DATABASE_MIGRATION_SECONDS = 6 * 60 * 60
MIGRATION_STATUS_INTERVAL_SECONDS = 30
MAX_COMMAND_BYTES = 4_000
MAX_OUTPUT_BYTES = 400_000
MAX_LISTING_ENTRIES = 5_000
MAX_TIMEOUT_SECONDS = 20.0
MAX_JOB_AGE_SECONDS = 30
STALE_JOB_SECONDS = 300
MAX_UPDATE_SECONDS = 3_600
VERSION_PATTERN = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
STOP = False


class UpdateStepError(RuntimeError):
    def __init__(self, message: str, error_code: str):
        super().__init__(message)
        self.error_code = error_code


def linux_adapter_identity(name: str, sysfs_root: Path = Path("/sys/class/net")) -> dict:
    """Best-effort, read-only hardware identity from the host's sysfs/udev data."""
    device = sysfs_root / name / "device"
    if not device.exists():
        return {"description": "", "driver": ""}
    properties = {}
    try:
        result = subprocess.run(
            ["udevadm", "info", "--query=property", "--path", str(device)],
            capture_output=True, text=True, timeout=3, check=False,
        )
        if result.returncode == 0:
            properties = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        driver = (device / "driver").resolve(strict=True).name
    except OSError:
        driver = properties.get("ID_NET_DRIVER", "")
    vendor = properties.get("ID_VENDOR_FROM_DATABASE") or properties.get("ID_VENDOR", "")
    model = properties.get("ID_MODEL_FROM_DATABASE") or properties.get("ID_MODEL", "")
    if not model:
        try:
            compatible = (device / "of_node" / "compatible").read_bytes().split(b"\0")[0].decode("ascii")
            # Device-tree names such as brcm,bcm43438-fmac identify the chip.
            if "," in compatible:
                maker, chip = compatible.split(",", 1)
                model = chip.replace("-fmac", "").upper()
                vendor = vendor or {"brcm": "Broadcom", "rpi": "Raspberry Pi"}.get(maker, maker)
        except (OSError, UnicodeError):
            pass
    return {"description": " ".join(part for part in (vendor, model) if part) if model else "", "driver": driver}


def collect_network_interfaces() -> dict:
    """Read-only host inventory; never changes adapter configuration."""
    try:
        if os.name == "nt":
            script = r"""
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [Console]::OutputEncoding
$ErrorActionPreference = 'Stop'
$routes = @(Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue | Sort-Object @{Expression={$_.RouteMetric + (Get-NetIPInterface -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4).InterfaceMetric}})
$primary = if ($routes.Count) { $routes[0].InterfaceIndex } else { -1 }
$result = @(Get-NetAdapter -IncludeHidden | ForEach-Object {
 $adapter = $_
 $gateways = @(Get-NetRoute -InterfaceIndex $adapter.ifIndex -ErrorAction SilentlyContinue | Where-Object {$_.DestinationPrefix -in @('0.0.0.0/0', '::/0')} | Select-Object -ExpandProperty NextHop)
 $dns = @(Get-DnsClientServerAddress -InterfaceIndex $adapter.ifIndex -ErrorAction SilentlyContinue | Select-Object -ExpandProperty ServerAddresses)
 $addresses = @(Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -ErrorAction SilentlyContinue | Where-Object {$_.AddressState -ne 'Invalid'} | ForEach-Object { "$($_.IPAddress)/$($_.PrefixLength)" })
 [PSCustomObject]@{ id = [string]$adapter.InterfaceGuid; physical = [bool]$adapter.HardwareInterface; name = $adapter.Name; description = $adapter.InterfaceDescription; mac = $adapter.MacAddress; status = [string]$adapter.Status; addresses = $addresses; gateway = @($gateways); dns = @($dns | Select-Object -Unique); primary = ($adapter.ifIndex -eq $primary); speed = [string]$adapter.LinkSpeed }
})
ConvertTo-Json -InputObject $result -Depth 5 -Compress
"""
            run = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
            interfaces = json.loads(run.stdout.lstrip("\ufeff"))
        else:
            def ip_json(*args):
                return json.loads(subprocess.run(["ip", "-j", *args], capture_output=True, text=True, timeout=5, check=True).stdout)
            links = ip_json("address", "show")
            routes = sorted(ip_json("route", "show", "default"), key=lambda route: route.get("metric", 0))
            primary = routes[0].get("dev") if routes else None
            dns = [line.split()[1] for line in Path("/etc/resolv.conf").read_text().splitlines() if line.startswith("nameserver ")]
            interfaces = [{"physical": Path("/sys/class/net", link["ifname"], "device").exists(), "id": link["ifname"], "name": link["ifname"], **linux_adapter_identity(link["ifname"]), "mac": link.get("address", ""), "status": link.get("operstate", "UNKNOWN"), "addresses": [f"{a['local']}/{a['prefixlen']}" for a in link.get("addr_info", [])], "gateway": [r["gateway"] for r in routes if r.get("dev") == link["ifname"] and r.get("gateway")], "dns": dns if link["ifname"] == primary else [], "primary": link["ifname"] == primary, "speed": ""} for link in links]
        return {"interfaces": sorted(interfaces, key=lambda item: (not item["primary"], item["name"])), "collected_at": time.time(), "error": None}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"interfaces": [], "collected_at": time.time(), "error": "Détection réseau indisponible sur cet hôte."}


def collect_storage_disks() -> dict:
    """Inventory host disks without mounting or modifying any filesystem."""
    if os.name == "nt":
        return {"disks": [], "collected_at": time.time(), "error": None}
    try:
        result = subprocess.run(
            ["lsblk", "--json", "--bytes", "--output", "NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,MOUNTPOINT,MODEL,TRAN"],
            capture_output=True, text=True, timeout=8, check=True,
        )
        disks = []

        def visit(device, parent=None):
            parent = parent or {}
            kind = str(device.get("type") or "")
            if kind in {"disk", "part", "crypt", "lvm"}:
                mount = str(device.get("mountpoint") or "")
                capacity = None
                if mount and Path(mount).is_dir():
                    try:
                        usage = shutil.disk_usage(mount)
                        capacity = {"total_bytes": usage.total, "free_bytes": usage.free}
                    except OSError:
                        pass
                disks.append({
                    "path": str(device.get("path") or ""),
                    "name": str(device.get("name") or ""),
                    "type": kind,
                    "size_bytes": int(device.get("size") or 0),
                    "filesystem": str(device.get("fstype") or ""),
                    "label": str(device.get("label") or ""),
                    "model": str(device.get("model") or parent.get("model") or "").strip(),
                    "transport": str(device.get("tran") or parent.get("tran") or ""),
                    "parent_path": str(parent.get("path") or ""),
                    "mount_path": mount,
                    **(capacity or {}),
                })
            for child in device.get("children") or []:
                visit(child, {**device,
                              "model": device.get("model") or parent.get("model"),
                              "tran": device.get("tran") or parent.get("tran")})

        for device in json.loads(result.stdout).get("blockdevices") or []:
            visit(device)
        return {"disks": disks, "collected_at": time.time(), "error": None}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"disks": [], "collected_at": time.time(), "error": "Inventaire des disques indisponible sur cet hôte."}


def _empty_gpu_snapshot(name: str = "Non détecté") -> dict:
    return {
        "available": False,
        "name": name,
        "usedPercent": None,
        "memoryUsedBytes": 0,
        "memoryTotalBytes": 0,
        "source": "host-agent",
    }


def _mac_gpu_snapshot() -> dict:
    snapshot = _empty_gpu_snapshot()
    try:
        result = subprocess.run(
            ["/usr/sbin/system_profiler", "SPDisplaysDataType", "-json"],
            capture_output=True, text=True, encoding="utf-8", timeout=5, check=True,
        )
        payload = json.loads(result.stdout)
    except (OSError, subprocess.SubprocessError, ValueError):
        return snapshot
    devices = payload.get("SPDisplaysDataType") if isinstance(payload, dict) else None
    if not isinstance(devices, list):
        return snapshot
    names = []
    for device in devices:
        name = device.get("sppci_model") if isinstance(device, dict) else None
        if isinstance(name, str) and re.match(r"^(?:Apple M\d|AMD\b|Radeon\b)", name.strip(), re.IGNORECASE):
            names.append(name.strip())
    if names:
        return snapshot | {"available": True, "name": " · ".join(names), "source": "host-macos-system-profiler"}
    return snapshot


def _linux_gpu_snapshot(*, amd_only: bool = False) -> dict:
    snapshot = _empty_gpu_snapshot()
    names = []
    usage_values = []
    memory_values = []
    vendor_names = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
        device = card / "device"
        if not re.fullmatch(r"card[0-9]+", card.name) or not device.is_dir():
            continue
        try:
            vendor = (device / "vendor").read_text(encoding="ascii").strip().lower()
        except OSError:
            vendor = ""
        if vendor == "0x1af4" or (amd_only and vendor != "0x1002"):
            continue
        names.append(vendor_names.get(vendor, f"GPU {vendor or 'Linux'}"))
        try:
            usage_values.append(float((device / "gpu_busy_percent").read_text(encoding="ascii").strip()))
        except (OSError, ValueError):
            pass
        if vendor == "0x1002":
            try:
                used = int((device / "mem_info_vram_used").read_text(encoding="ascii"))
                total = int((device / "mem_info_vram_total").read_text(encoding="ascii"))
                memory_values.append((used, total))
            except (OSError, ValueError):
                pass
    if not names:
        return snapshot
    complete_memory = len(memory_values) == len(names)
    return snapshot | {
        "available": True,
        "name": " · ".join(dict.fromkeys(names)),
        "usedPercent": round(sum(usage_values) / len(usage_values), 2) if usage_values else None,
        "memoryUsedBytes": sum(used for used, _ in memory_values) if complete_memory else 0,
        "memoryTotalBytes": sum(total for _, total in memory_values) if complete_memory else 0,
        "source": "host-linux-sysfs",
    }


def collect_gpu_snapshot() -> dict:
    """Collect GPU facts on the host, outside the application container."""
    host_system = platform.system()
    if host_system == "Darwin":
        return _mac_gpu_snapshot()
    nvidia_smi = shutil.which("nvidia-smi")
    if os.name == "nt" and not nvidia_smi:
        candidates = [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
            / "NVIDIA Corporation/NVSMI/nvidia-smi.exe",
            Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/nvidia-smi.exe",
        ]
        nvidia_smi = next((str(path) for path in candidates if path.is_file()), None)

    if nvidia_smi:
        try:
            kwargs = {
                "capture_output": True,
                "text": True,
                "timeout": 5,
                "check": True,
            }
            if os.name == "nt":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
            result = subprocess.run(
                [
                    nvidia_smi,
                    "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                **kwargs,
            )
            rows = [row for row in result.stdout.splitlines() if row.strip()]
            parsed = [[item.strip() for item in row.split(",")] for row in rows]
            names = [row[0] for row in parsed if len(row) >= 4]
            used = [float(row[1]) for row in parsed if len(row) >= 4]
            memory_used = [int(float(row[2])) for row in parsed if len(row) >= 4]
            memory_total = [int(float(row[3])) for row in parsed if len(row) >= 4]
            if names:
                snapshot = {
                    "available": True,
                    "name": " · ".join(names),
                    "usedPercent": round(sum(used) / len(used), 2),
                    "memoryUsedBytes": sum(memory_used) * 1024 * 1024,
                    "memoryTotalBytes": sum(memory_total) * 1024 * 1024,
                    "source": "host-nvidia-smi",
                }
                amd = _linux_gpu_snapshot(amd_only=True) if host_system == "Linux" else None
                if amd and amd["available"]:
                    snapshot["name"] = " · ".join([*names, amd["name"]])
                    snapshot["usedPercent"] = None
                    for key in ("memoryUsedBytes", "memoryTotalBytes"):
                        snapshot[key] = snapshot[key] + amd[key] if amd["memoryTotalBytes"] else 0
                return snapshot
        except (OSError, subprocess.SubprocessError, ValueError, IndexError):
            pass

    if os.name == "nt":
        try:
            powershell = shutil.which("pwsh") or shutil.which("powershell.exe")
            if powershell:
                script = (
                    "Get-CimInstance Win32_VideoController | "
                    "Select-Object Name,AdapterRAM | ConvertTo-Json -Compress"
                )
                result = subprocess.run(
                    [powershell, "-NoProfile", "-NonInteractive", "-Command", script],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=8,
                    check=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                payload = json.loads(result.stdout.lstrip("\ufeff"))
                devices = payload if isinstance(payload, list) else [payload]
                names = [str(device.get("Name") or "").strip() for device in devices]
                names = [name for name in names if name]
                memory_total = sum(int(device.get("AdapterRAM") or 0) for device in devices)
                if names:
                    return {
                        "available": True,
                        "name": " · ".join(names),
                        "usedPercent": None,
                        "memoryUsedBytes": 0,
                        "memoryTotalBytes": memory_total,
                        "source": "host-windows-cim",
                    }
        except (OSError, subprocess.SubprocessError, ValueError, TypeError, json.JSONDecodeError):
            pass
    elif host_system == "Linux":
        return _linux_gpu_snapshot()

    return _empty_gpu_snapshot()


def canonical(payload: dict) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def sign(key: bytes, payload: dict) -> str:
    return hmac.new(key, canonical(payload), hashlib.sha256).hexdigest()


def validate_time_configuration(timezone: str, ntp_server: str, zoneinfo_root: Path = Path("/usr/share/zoneinfo")) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_+.-]+(?:/[A-Za-z0-9_+.-]+)*", timezone or "") or any(part in {".", ".."} for part in timezone.split("/")) or not (zoneinfo_root / timezone).is_file():
        raise ValueError("Fuseau horaire invalide ou absent sur l’hôte.")
    if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.:-]{0,251}[A-Za-z0-9])?", ntp_server or ""):
        raise ValueError("Adresse du serveur NTP invalide.")


def configure_host_time(timezone: str, ntp_server: str) -> dict:
    """Forward a time-only request to the isolated root service."""
    validate_time_configuration(timezone, ntp_server)
    if detect_host_family() not in {"linux", "jetson"} or not time_helper_ready():
        raise ValueError("Le service de réglage de l’heure hôte est indisponible. Réinstallez l’agent Linux.")
    key = load_or_create_key(HOST_TIME_DIR)
    request_id = secrets.token_hex(16)
    request = {"id": request_id, "issued_at": time.time(), "timezone": timezone, "ntp_server": ntp_server}
    incoming = HOST_TIME_DIR / "incoming" / f"{request_id}.json"
    outgoing = HOST_TIME_DIR / "outgoing" / f"{request_id}.json"
    write_atomic(incoming, {"payload": request, "signature": sign(key, request)})
    deadline = time.monotonic() + 14
    while time.monotonic() < deadline:
        if outgoing.exists():
            envelope = json.loads(outgoing.read_text(encoding="utf-8"))
            response = envelope.get("payload")
            if not isinstance(response, dict) or response.get("id") != request_id or not hmac.compare_digest(str(envelope.get("signature") or ""), sign(key, response)):
                raise ValueError("Réponse du service horaire invalide.")
            return response
        time.sleep(0.1)
    incoming.unlink(missing_ok=True)
    raise ValueError("Le service de réglage de l’heure n’a pas répondu.")


def read_host_time() -> dict:
    """Read the host clock and systemd state without changing either."""
    values = {}
    try:
        result = subprocess.run(
            ["timedatectl", "show", "--property=Timezone", "--property=NTP", "--property=NTPSynchronized"],
            capture_output=True, text=True, timeout=3, check=True,
        )
        values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    except (OSError, subprocess.SubprocessError):
        pass
    server = None
    try:
        result = subprocess.run(
            ["timedatectl", "show-timesync", "--property=ServerName", "--value"],
            capture_output=True, text=True, timeout=3, check=True,
        )
        server = result.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        pass
    def boolean(key):
        return {"yes": True, "no": False}.get(values.get(key))
    return {"ok": True, "epoch_ms": time.time() * 1000,
            "timezone": values.get("Timezone") or None,
            "ntp_enabled": boolean("NTP"), "synchronized": boolean("NTPSynchronized"),
            "ntp_server": server}


def time_helper_ready() -> bool:
    try:
        return time.time() - (HOST_TIME_DIR / "ready").stat().st_mtime < 10
    except OSError:
        return False


def write_atomic(path: Path, data: dict) -> None:
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(temporary, path)


def load_or_create_key(base: Path) -> bytes:
    key_path = base / ".agent-key"
    if key_path.exists():
        raw = key_path.read_text(encoding="ascii").strip()
        key = bytes.fromhex(raw)
        if len(key) < 32:
            raise RuntimeError("La clé de l'agent hôte est invalide.")
        return key

    key = secrets.token_bytes(48)
    descriptor = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
    with os.fdopen(descriptor, "w", encoding="ascii") as handle:
        handle.write(key.hex())
    return key


def is_privileged() -> bool:
    if os.name == "nt":
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            return False
    return hasattr(os, "geteuid") and os.geteuid() == 0


def detect_host_family() -> str:
    if os.name == "nt":
        return "windows"
    if platform.system() == "Darwin":
        return "macos"
    model = ""
    try:
        model = (Path("/proc/device-tree/model").read_bytes()).decode(
            "utf-8", errors="ignore"
        ).replace("\x00", " ").lower()
    except OSError:
        pass
    if Path("/etc/nv_tegra_release").is_file() or any(
        marker in model for marker in ("jetson", "nvidia")
    ):
        return "jetson"
    return "linux"


def platform_label(host_family: str) -> str:
    base = f"{platform.system()} {platform.release()}"
    if host_family == "jetson":
        return f"NVIDIA Jetson · {base}"
    return base


def available_shells() -> list[str]:
    if os.name == "nt":
        if shutil.which("pwsh") or shutil.which("powershell.exe"):
            return ["powershell"]
        return []
    shells = []
    if shutil.which("bash"):
        shells.append("bash")
    if shutil.which("sh"):
        shells.append("sh")
    return shells


def shell_argv(shell: str, command: str) -> list[str]:
    if os.name == "nt":
        if shell == "powershell":
            executable = shutil.which("pwsh") or shutil.which("powershell.exe")
            if not executable:
                raise ValueError("PowerShell n'est pas disponible sur cet hôte.")
            return [
                executable,
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                command,
            ]
    elif shell == "bash" and shutil.which("bash"):
        return [shutil.which("bash"), "--noprofile", "--norc", "-c", command]
    elif shell == "sh" and shutil.which("sh"):
        return [shutil.which("sh"), "-c", command]
    raise ValueError("Shell demandé non disponible.")


def trusted_search_path() -> str:
    if os.name != "nt":
        return "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    candidates = [
        system_root / "System32",
        system_root,
        system_root / "System32" / "Wbem",
        system_root / "System32" / "WindowsPowerShell" / "v1.0",
        program_files / "Docker" / "Docker" / "resources" / "bin",
    ]
    return os.pathsep.join(str(path) for path in candidates if path.is_dir())


def trusted_powershell_module_path() -> str:
    if os.name != "nt":
        return ""
    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    candidates = [
        system_root / "System32" / "WindowsPowerShell" / "v1.0" / "Modules",
        program_files / "WindowsPowerShell" / "Modules",
        program_files / "PowerShell" / "7" / "Modules",
    ]
    return os.pathsep.join(str(path) for path in candidates if path.is_dir())


def child_environment() -> dict[str, str]:
    allowed = (
        "COMSPEC",
        "LANG",
        "LC_ALL",
        "PATHEXT",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "WINDIR",
    )
    environment = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in allowed
    }
    workdir = str(safe_working_directory())
    environment["PATH"] = trusted_search_path()
    environment["HOME"] = workdir
    environment["USERPROFILE"] = workdir
    if os.name == "nt":
        environment["PSMODULEPATH"] = trusted_powershell_module_path()
    return environment


def safe_working_directory() -> Path:
    directory = Path(tempfile.gettempdir()) / "ai-deep-terminal"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def default_listing_directory() -> Path:
    home = os.environ.get("HOME") or os.environ.get("USERPROFILE")
    if home:
        candidate = Path(home).resolve()
        if candidate.is_dir():
            return candidate
    return safe_working_directory().resolve()


def _path_is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def protected_terminal_paths(extra: tuple[Path, ...] | None = None) -> list[Path]:
    protected = [
        Path("/dev"), Path("/proc"), Path("/run"), Path("/sys"),
        Path("/etc/docker"), Path("/var/lib/containerd"), Path("/var/lib/docker"),
    ]
    if os.name == "nt":
        program_data = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData"))
        protected.extend((program_data / "Docker", program_data / "DockerDesktop", program_data / "containerd"))
    protected.extend(extra or ())
    return protected


def resolve_terminal_directory(
    requested: str | None,
    *,
    current: Path | None = None,
    protected_paths: tuple[Path, ...] | None = None,
) -> Path:
    navigation_root = default_listing_directory().resolve(strict=True)
    target = Path(str(requested or "").strip()) if requested else (current or navigation_root)
    if not target.is_absolute():
        target = (current or navigation_root) / target
    try:
        resolved = target.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise TerminalPolicyViolation("filesystem", "Ce répertoire est introuvable ou inaccessible.") from exc
    if not resolved.is_dir() or not _path_is_within(resolved, navigation_root):
        raise TerminalPolicyViolation("filesystem", "La navigation est limitée au dossier personnel de l'utilisateur du terminal.")
    for root in protected_terminal_paths(protected_paths):
        try:
            protected_root = root.resolve(strict=False)
        except (OSError, RuntimeError):
            protected_root = root.absolute()
        if _path_is_within(resolved, protected_root):
            raise TerminalPolicyViolation("filesystem", "Ce répertoire protégé n'est pas accessible depuis le terminal.")
    return resolved


def run_safe_listing(
    command: str,
    shell: str,
    protected_paths: tuple[Path, ...] | None = None,
    working_directory: Path | None = None,
) -> dict:
    """List direct child names without exposing metadata or file contents."""
    words = command.strip().split()
    target_text = words[1] if len(words) == 2 else "."
    target = Path(target_text)
    if not target.is_absolute():
        target = (working_directory or default_listing_directory()) / target

    try:
        resolved = target.resolve(strict=True)
    except (OSError, RuntimeError):
        return {
            "ok": False,
            "stdout": "",
            "stderr": f"ls: chemin introuvable ou inaccessible : {target_text}\n",
            "exit_code": 2,
            "timed_out": False,
            "truncated": False,
            "shell": shell,
        }

    for root in protected_terminal_paths(protected_paths):
        try:
            protected_root = root.resolve(strict=False)
        except (OSError, RuntimeError):
            protected_root = root.absolute()
        if _path_is_within(resolved, protected_root):
            raise TerminalPolicyViolation(
                "filesystem",
                "Ce répertoire protégé ne peut pas être listé.",
            )

    names: list[str] = []
    truncated = False
    try:
        if resolved.is_dir():
            with os.scandir(resolved) as entries:
                for entry in entries:
                    if entry.name.startswith("."):
                        continue
                    try:
                        attributes = getattr(
                            entry.stat(follow_symlinks=False),
                            "st_file_attributes",
                            0,
                        )
                    except OSError:
                        continue
                    if attributes & 0x06:  # Windows: hidden or system.
                        continue
                    suffix = "/" if entry.is_dir(follow_symlinks=False) else ""
                    names.append(f"{entry.name}{suffix}")
                    if len(names) >= MAX_LISTING_ENTRIES:
                        truncated = True
                        break
        else:
            names.append(resolved.name)
    except (OSError, PermissionError):
        return {
            "ok": False,
            "stdout": "",
            "stderr": f"ls: lecture impossible : {target_text}\n",
            "exit_code": 2,
            "timed_out": False,
            "truncated": False,
            "shell": shell,
        }

    names.sort(key=str.casefold)
    output = "\n".join(names)
    if output:
        output += "\n"
    encoded = output.encode("utf-8")
    if len(encoded) > MAX_OUTPUT_BYTES:
        output = encoded[:MAX_OUTPUT_BYTES].decode("utf-8", errors="ignore")
        truncated = True

    return {
        "ok": True,
        "stdout": output,
        "stderr": "Liste tronquée.\n" if truncated else "",
        "exit_code": 0,
        "timed_out": False,
        "truncated": truncated,
        "shell": shell,
        "cwd": str(working_directory or default_listing_directory()),
    }


def run_safe_cd(command: str, shell: str, *, working_directory: Path, protected_paths: tuple[Path, ...] | None = None) -> dict:
    words = command.strip().split()
    resolved = resolve_terminal_directory(words[1], current=working_directory, protected_paths=protected_paths)
    return {
        "ok": True, "stdout": f"{resolved}\n", "stderr": "", "exit_code": 0,
        "timed_out": False, "truncated": False, "shell": shell, "cwd": str(resolved),
    }


def hardened_execution_command(command: str, host_family: str) -> str:
    words = command.strip().split()
    lowered = [item.lower() for item in words]
    if len(lowered) >= 2 and lowered[0] in {"docker", "docker.exe"} and lowered[1] == "ps":
        all_flag = " -a" if any(item in {"-a", "--all"} for item in lowered[2:]) else ""
        return (
            f'docker ps{all_flag} --format '
            '"table {{.ID}}\\t{{.Names}}\\t{{.Image}}\\t{{.Status}}\\t{{.Ports}}"'
        )
    if host_family in {"linux", "jetson"} and lowered in (["ps", "-ef"], ["ps", "aux"]):
        # Ne jamais exposer argv : un secret transmis à un processus hôte ou à
        # un conteneur pourrait sinon apparaître dans la colonne COMMAND.
        return "ps -eo pid=PID,ppid=PPID,user=USER,stat=STAT,comm=PROCESS --sort=comm"
    if host_family == "jetson" and command.strip().lower() == "jetson-info":
        return (
            "printf 'Modèle : '; tr -d '\\000' < /proc/device-tree/model; printf '\\n'; "
            "printf 'Version L4T : '; head -n 1 /etc/nv_tegra_release; "
            "printf 'Noyau : '; uname -r"
        )
    if host_family == "jetson" and command.strip().lower() == "jetson-stats":
        return (
            "command -v tegrastats >/dev/null || { "
            "echo 'tegrastats est indisponible sur cet hôte.' >&2; exit 127; }; "
            "tegrastats --interval 1000 & stats_pid=$!; sleep 3; "
            "kill \"$stats_pid\" 2>/dev/null; wait \"$stats_pid\" 2>/dev/null; exit 0"
        )
    return command


def terminate_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except (ProcessLookupError, PermissionError):
            return
        try:
            process.wait(timeout=5)
            return
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            process.kill()


def run_limited(
    shell: str,
    command: str,
    timeout: float,
    host_family: str | None = None,
    protected_paths: tuple[Path, ...] | None = None,
    cwd: str | None = None,
    custom_rules: list[dict] | None = None,
) -> dict:
    command = validate_terminal_command(shell, command, custom_rules=custom_rules)
    effective_family = host_family or detect_host_family()
    working_directory = resolve_terminal_directory(cwd, protected_paths=protected_paths)
    if command.lower() in {"jetson-info", "jetson-stats"} and effective_family != "jetson":
        raise TerminalPolicyViolation(
            "jetson",
            "Cette commande est disponible uniquement sur un hôte NVIDIA Jetson.",
        )
    command_name = command.split()[0].lower()
    if command_name in {"cd", "set-location"}:
        return run_safe_cd(command, shell, working_directory=working_directory, protected_paths=protected_paths)
    if command_name == "ls":
        return run_safe_listing(command, shell, protected_paths, working_directory)
    execution_command = hardened_execution_command(command, effective_family)
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    process = subprocess.Popen(
        shell_argv(shell, execution_command),
        cwd=working_directory,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=child_environment(),
        creationflags=creationflags,
        start_new_session=os.name != "nt",
    )
    buckets = {"stdout": bytearray(), "stderr": bytearray()}
    state = {"total": 0, "limit_reached": False}
    lock = threading.Lock()

    def drain(name: str, stream) -> None:
        while True:
            chunk = stream.read(4096)
            if not chunk:
                return
            with lock:
                remaining = MAX_OUTPUT_BYTES - state["total"]
                if remaining > 0:
                    accepted = chunk[:remaining]
                    buckets[name].extend(accepted)
                    state["total"] += len(accepted)
                if len(chunk) > remaining or state["total"] >= MAX_OUTPUT_BYTES:
                    state["limit_reached"] = True
                    return

    readers = [
        threading.Thread(target=drain, args=("stdout", process.stdout), daemon=True),
        threading.Thread(target=drain, args=("stderr", process.stderr), daemon=True),
    ]
    for reader in readers:
        reader.start()

    deadline = time.monotonic() + timeout
    timed_out = False
    while process.poll() is None:
        if state["limit_reached"]:
            terminate_process(process)
            break
        if time.monotonic() >= deadline:
            timed_out = True
            terminate_process(process)
            break
        time.sleep(0.02)

    try:
        process.wait(timeout=1)
    except subprocess.TimeoutExpired:
        terminate_process(process)
    for reader in readers:
        reader.join(timeout=1)

    encoding = "utf-8"
    return {
        "ok": process.returncode == 0 and not timed_out and not state["limit_reached"],
        "stdout": bytes(buckets["stdout"]).decode(encoding, errors="replace"),
        "stderr": bytes(buckets["stderr"]).decode(encoding, errors="replace"),
        "exit_code": process.returncode,
        "timed_out": timed_out,
        "truncated": state["limit_reached"],
        "shell": shell,
        "cwd": str(working_directory),
    }



def maintenance_backup_destination(install_dir: Path, action: str, destination: str, host_family: str) -> dict:
    settings = install_dir / "maintenance-backup-destination.txt"
    env_key = "MAINTENANCE_BACKUP_UNC" if host_family == "windows" else "MAINTENANCE_BACKUP_PATH"
    if action == "read":
        current = settings.read_text(encoding="utf-8").strip() if settings.is_file() else read_env_value(install_dir / ".env", env_key)
        return {"ok": True, "destination": current}

    if host_family == "windows":
        # Only ordinary UNC paths are accepted. Device paths and traversal are excluded.
        if not destination.startswith("\\\\") or "/" in destination:
            return {"ok": False, "reason": "invalid_path"}
        parts = destination[2:].rstrip("\\").split("\\")
        if len(parts) < 2 or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.-]*", parts[0]) or any(
            not part or part in {".", ".."} or part.endswith((".", " "))
            or any(ord(char) < 32 or char in ':*?"<>|' for char in part) for part in parts
        ):
            return {"ok": False, "reason": "invalid_path"}
        destination = "\\\\" + "\\".join(parts)
    else:
        path = PurePosixPath(destination)
        if not path.is_absolute() or ".." in path.parts or any(ord(char) < 32 for char in destination):
            return {"ok": False, "reason": "invalid_path"}
        findmnt = shutil.which("findmnt", path=trusted_search_path())
        if not findmnt:
            return {"ok": False, "reason": "share_not_mounted"}
        try:
            mount = subprocess.run(
                [findmnt, "--first-only", "--noheadings", "--output", "FSTYPE", "--target", destination],
                capture_output=True, text=True, timeout=5, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return {"ok": False, "reason": "share_not_mounted"}
        if mount.returncode or mount.stdout.strip() not in {"cifs", "nfs", "nfs4"}:
            return {"ok": False, "reason": "share_not_mounted"}
    try:
        # Exclusive creation verifies write permission as the account running the agent.
        with tempfile.NamedTemporaryFile(prefix=".aidm-backup-test-", dir=destination) as probe:
            probe.write(b"AI-Deep Monitor")
            probe.flush()
        if action == "save":
            fd, name = tempfile.mkstemp(prefix=".maintenance-backup-", dir=install_dir)
            pending = Path(name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as file:
                    file.write(destination + "\n")
                pending.replace(settings)
            finally:
                pending.unlink(missing_ok=True)
    except OSError:
        return {"ok": False, "reason": "write_failed"}
    return {"ok": True, "destination": destination}


def read_env_value(path: Path, key: str) -> str:
    try:
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            name, value = stripped.split("=", 1)
            if name.strip() == key:
                return value.strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def version_tuple(value: str) -> tuple[int, int, int] | None:
    match = VERSION_PATTERN.fullmatch(str(value or "").strip())
    return tuple(int(part) for part in match.groups()) if match else None


def write_env_value(path: Path, key: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    replaced = False
    updated: list[str] = []
    for line in lines:
        if not line.lstrip().startswith("#") and "=" in line:
            name = line.split("=", 1)[0].strip()
            if name == key:
                updated.append(f"{key}={value}")
                replaced = True
                continue
        updated.append(line)
    if not replaced:
        updated.insert(0, f"{key}={value}")
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    temporary.write_text("\n".join(updated) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def maintenance_environment() -> dict[str, str]:
    environment = dict(os.environ)
    environment["PATH"] = trusted_search_path()
    environment["PYTHONUNBUFFERED"] = "1"
    return environment


def run_maintenance_process(
    argv: list[str],
    *,
    cwd: Path,
    timeout: float = MAX_UPDATE_SECONDS,
    environment_overrides: dict[str, str] | None = None,
    input_data: bytes | None = None,
) -> dict:
    creationflags = 0
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    environment = maintenance_environment()
    if environment_overrides:
        environment.update(environment_overrides)
    process = subprocess.Popen(
        argv,
        cwd=str(cwd),
        stdin=subprocess.PIPE if input_data is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=environment,
        creationflags=creationflags,
        start_new_session=os.name != "nt",
    )
    try:
        stdout, stderr = process.communicate(input=input_data, timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        timed_out = True
        terminate_process(process)
        stdout, stderr = process.communicate()
    combined = (stdout or b"") + b"\n" + (stderr or b"")
    return {
        "ok": process.returncode == 0 and not timed_out,
        "exit_code": process.returncode,
        "timed_out": timed_out,
        # Only a short, redacted diagnostic is ever allowed to leave the agent.
        "output_tail": combined[-MAX_OUTPUT_BYTES:].decode("utf-8", errors="replace"),
    }


def safe_maintenance_diagnostics(result: dict, *, max_lines: int = 12) -> list[str]:
    """Return useful maintenance output without leaking credentials."""
    if result.get("timed_out"):
        return ["Délai maximal dépassé."]

    output = str(result.get("output_tail") or "")[-8_000:]
    output = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output)
    secret_patterns = (
        (r"(?i)(authorization\s*:\s*(?:bearer|basic)\s+)\S+", r"\1[masqué]"),
        (r"(?i)\b(gh[pousr]_[A-Za-z0-9_]+|github_pat_[A-Za-z0-9_]+)\b", "[masqué]"),
        (
            r"(?i)\b([A-Z0-9_]*(?:password|passwd|token|secret|mysql_pwd)[A-Z0-9_]*)\s*([=:])\s*([^\s,;]+)",
            r"\1\2[masqué]",
        ),
    )
    for pattern, replacement in secret_patterns:
        output = re.sub(pattern, replacement, output)

    lines: list[str] = []
    for raw_line in output.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line or (lines and line == lines[-1]):
            continue
        if len(line) > 320:
            line = f"…{line[-319:]}"
        lines.append(line)
    return lines[-max(1, min(max_lines, 20)):]


def safe_maintenance_error(result: dict) -> str:
    """Return one useful maintenance error line without leaking credentials."""
    lines = safe_maintenance_diagnostics(result, max_lines=1)
    return lines[-1] if lines else ""


def failed_step_message(label: str, result: dict) -> str:
    detail = safe_maintenance_error(result)
    exit_code = result.get("exit_code")
    code = f" (code {exit_code})" if exit_code not in (None, 0) else ""
    return f"{label}{code}{f' : {detail}' if detail else '.'}"


def record_update_failure(
    context: dict,
    *,
    code: str,
    step: str,
    reason: str,
    hint: str,
    result: dict | None = None,
) -> None:
    result = result or {}
    details = safe_maintenance_diagnostics(result)
    context.update(
        {
            "failure_code": str(code)[:100],
            "failure_step": str(step)[:120],
            "failure_reason": str(reason)[:500],
            "failure_hint": str(hint)[:500],
            "failure_details": details,
            "failure_exit_code": result.get("exit_code"),
            "failure_timed_out": bool(result.get("timed_out")),
        }
    )


class HostAgent:
    def __init__(
        self,
        base: Path,
        *,
        install_dir: Path | None = None,
        state_dir: Path | None = None,
    ):
        self.base = base.resolve()
        self.incoming = self.base / "incoming"
        self.processing = self.base / "processing"
        self.outgoing = self.base / "outgoing"
        self.lock_path = self.base / ".agent.lock"
        self.updates = self.base / "updates"
        self.update_incoming = self.updates / "incoming"
        self.update_processing = self.updates / "processing"
        self.update_status = self.updates / "status"
        self.agent_id = secrets.token_hex(12)
        self.host_family = detect_host_family()
        self.install_dir = (install_dir or PROJECT_ROOT).resolve()
        self.state_dir = (
            state_dir or (self.install_dir / ".host-agent-state")
        ).resolve()
        self.last_api_health_state = "inconnu"
        self._gpu_snapshot = _empty_gpu_snapshot()
        self._gpu_checked = -120.0
        self.update_thread: threading.Thread | None = None
        self.seen_nonces: dict[str, float] = {}
        for directory in (
            self.base,
            self.incoming,
            self.processing,
            self.outgoing,
            self.update_incoming,
            self.update_processing,
            self.update_status,
            self.state_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(self.state_dir, 0o700)
        # If the host rebooted during maintenance, let the signed job resume.
        # Terminal jobs are short lived and keep their existing cleanup rules.
        for interrupted in self.update_processing.glob("*.json"):
            pending = self.update_incoming / interrupted.name
            if not pending.exists():
                os.replace(interrupted, pending)
            else:
                interrupted.unlink(missing_ok=True)
        self.key = load_or_create_key(self.base)
        self.shells = available_shells()
        if not self.shells:
            raise RuntimeError("Aucun shell compatible n'est disponible.")
        self.acquire_lock()

    def acquire_lock(self) -> None:
        try:
            descriptor = os.open(
                self.lock_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o640,
            )
        except FileExistsError as exc:
            status_path = self.base / "status.json"
            try:
                status_age = time.time() - status_path.stat().st_mtime
            except OSError:
                status_age = float("inf")
            if status_age <= 10:
                raise RuntimeError("Un agent terminal hôte est déjà actif.") from exc
            self.lock_path.unlink(missing_ok=True)
            descriptor = os.open(
                self.lock_path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o640,
            )
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"pid": os.getpid(), "agent_id": self.agent_id}))

    def release_lock(self) -> None:
        try:
            lock = json.loads(self.lock_path.read_text(encoding="utf-8"))
            if lock.get("agent_id") == self.agent_id:
                self.lock_path.unlink(missing_ok=True)
        except (OSError, ValueError, json.JSONDecodeError):
            pass

    def status_payload(self) -> dict:
        update = self.update_capability()
        if time.monotonic() - getattr(self, "_network_checked", -120) >= 60:
            self._network_inventory = collect_network_interfaces()
            self._network_checked = time.monotonic()
        if time.monotonic() - getattr(self, "_storage_checked", -120) >= 5:
            self._storage_inventory = collect_storage_disks()
            self._storage_checked = time.monotonic()
        if time.monotonic() - self._gpu_checked >= 10:
            self._gpu_snapshot = collect_gpu_snapshot()
            self._gpu_checked = time.monotonic()
        return {
            "available": True,
            "target": "host",
            "agent_id": self.agent_id,
            "agent_version": AGENT_VERSION,
            "policy_version": POLICY_VERSION,
            "restricted": True,
            "hostname": socket.gethostname(),
            "network": self._network_inventory,
            "storage": self._storage_inventory,
            "gpu": self._gpu_snapshot,
            "host_family": self.host_family,
            "platform": platform_label(self.host_family),
            "shells": self.shells,
            "privileged": is_privileged(),
            "maintenance_backup_supported": self.host_family in {"windows", "linux", "jetson"},
            "time_status_supported": self.host_family in {"linux", "jetson"},
            "time_config_supported": self.host_family in {"linux", "jetson"} and time_helper_ready(),
            "update_supported": update["supported"],
            "update_access_supported": update["supported"] and (self.install_dir / "repair_update_access.py").is_file(),
            "update_reason": update["reason"],
            "installed_version": update["current_version"],
            "update_running": bool(self.update_thread and self.update_thread.is_alive()),
            "last_seen": time.time(),
        }

    def update_capability(self) -> dict:
        env_path = self.install_dir / ".env"
        compose_path = self.install_dir / "docker-compose.release.yml"
        if os.name == "nt":
            update_script = self.install_dir / "update-client.ps1"
            backup_script = self.install_dir / "backup-client.ps1"
            marker = "SkipAgentInstall"
        else:
            update_script = self.install_dir / "update-client.sh"
            backup_script = self.install_dir / "backup-client.sh"
            marker = "skip-agent-install"
        required = (env_path, compose_path, update_script, backup_script)
        current = read_env_value(env_path, "APP_VERSION")
        if not all(path.is_file() for path in required):
            return {
                "supported": False,
                "reason": "Le kit client de maintenance est incomplet ou trop ancien.",
                "current_version": current,
            }
        try:
            script_content = update_script.read_text(encoding="utf-8-sig")
        except OSError:
            script_content = ""
        if marker not in script_content:
            return {
                "supported": False,
                "reason": "Mettez à jour le kit client pour activer les mises à jour intégrées.",
                "current_version": current,
            }
        if not shutil.which("docker", path=trusted_search_path()):
            return {
                "supported": False,
                "reason": "Docker n’est pas accessible depuis l’agent de maintenance.",
                "current_version": current,
            }
        owner = read_env_value(env_path, "GITHUB_OWNER") or "jimmindev"
        expected_owner = os.getenv("AI_DEEP_MONITOR_GITHUB_OWNER", "jimmindev")
        if owner.lower() != expected_owner.lower():
            return {
                "supported": False,
                "reason": "Le registre d’images configuré n’est pas autorisé.",
                "current_version": current,
            }
        if not version_tuple(current):
            return {
                "supported": False,
                "reason": "La version installée ne permet pas une mise à jour automatique sûre.",
                "current_version": current,
            }
        return {"supported": True, "reason": None, "current_version": current}

    def write_status(self) -> None:
        payload = self.status_payload()
        write_atomic(
            self.base / "status.json",
            {"payload": payload, "signature": sign(self.key, payload)},
        )

    def cleanup(self) -> None:
        cutoff = time.time() - STALE_JOB_SECONDS
        self.seen_nonces = {
            nonce: timestamp
            for nonce, timestamp in self.seen_nonces.items()
            if timestamp >= cutoff
        }
        for directory in (self.incoming, self.processing, self.outgoing):
            for path in directory.glob("*.json"):
                try:
                    if path.stat().st_mtime < cutoff:
                        path.unlink(missing_ok=True)
                except FileNotFoundError:
                    continue

        update_cutoff = time.time() - (30 * 24 * 60 * 60)
        for path in self.update_status.glob("*.json"):
            try:
                if path.stat().st_mtime < update_cutoff:
                    path.unlink(missing_ok=True)
            except FileNotFoundError:
                continue

    def verify_job(self, envelope: dict, *, max_age: float = MAX_JOB_AGE_SECONDS) -> dict:
        payload = envelope.get("payload")
        signature = str(envelope.get("signature") or "")
        if not isinstance(payload, dict) or not hmac.compare_digest(
            signature, sign(self.key, payload)
        ):
            raise ValueError("Signature de travail invalide.")
        issued_at = float(payload.get("issued_at") or 0)
        if abs(time.time() - issued_at) > max_age:
            raise ValueError("Travail expiré.")
        nonce = str(payload.get("nonce") or "")
        if not nonce or nonce in self.seen_nonces:
            raise ValueError("Travail déjà traité ou nonce invalide.")
        self.seen_nonces[nonce] = time.time()
        return payload

    def process_job(self, job_path: Path) -> None:
        job_id = job_path.stem
        started = time.monotonic()
        try:
            envelope = json.loads(job_path.read_text(encoding="utf-8"))
            payload = self.verify_job(envelope)
            if str(payload.get("id")) != job_id:
                raise ValueError("Identifiant de travail incohérent.")
            operation = payload.get("operation")
            if isinstance(operation, dict) and operation.get("kind") == "read_time":
                return self.write_job_response(job_path, job_id, read_host_time(), started)
            if isinstance(operation, dict) and operation.get("kind") == "configure_time":
                response = configure_host_time(str(operation.get("timezone") or ""), str(operation.get("ntp_server") or ""))
                return self.write_job_response(job_path, job_id, response, started)
            if isinstance(operation, dict) and operation.get("kind") == "maintenance_backup":
                action = operation.get("action")
                if self.host_family not in {"windows", "linux", "jetson"} or action not in {"read", "test", "save"}:
                    raise ValueError("Unsupported backup operation")
                response = maintenance_backup_destination(
                    self.install_dir, action, str(operation.get("destination") or ""), self.host_family
                )
                return self.write_job_response(job_path, job_id, response, started)
            command = str(payload.get("command") or "")
            if not command.strip():
                raise ValueError("La commande est vide.")
            if len(command.encode("utf-8")) > MAX_COMMAND_BYTES:
                raise ValueError("La commande dépasse 4 Ko.")
            shell = str(payload.get("shell") or self.shells[0])
            if shell not in self.shells:
                raise ValueError("Shell demandé non disponible.")
            timeout = min(
                max(float(payload.get("timeout") or 10.0), 1.0),
                MAX_TIMEOUT_SECONDS,
            )
            response = run_limited(
                shell,
                command,
                timeout,
                self.host_family,
                protected_paths=(
                    self.install_dir,
                    self.state_dir,
                    self.base,
                    Path(__file__).resolve().parent,
                    POLICY_PATH.parent,
                ),
                cwd=str(payload.get("cwd") or "")[:1024],
                custom_rules=(payload.get("custom_rules") if isinstance(payload.get("custom_rules"), list) else []),
            )
        except TerminalPolicyViolation as exc:
            response = {
                "ok": False,
                "error": str(exc),
                "error_code": "terminal_policy_denied",
                "policy_category": exc.category,
                "shell": str(payload.get("shell") or "") if "payload" in locals() else "",
            }
        except Exception as exc:
            response = {"ok": False, "error": str(exc)}
        finally:
            job_path.unlink(missing_ok=True)

        response.update(
            {
                "id": job_id,
                "agent_id": self.agent_id,
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
        )
        write_atomic(
            self.outgoing / f"{job_id}.json",
            {"payload": response, "signature": sign(self.key, response)},
        )

    def write_job_response(self, job_path: Path, job_id: str, response: dict, started: float) -> None:
        job_path.unlink(missing_ok=True)
        response.update({"id": job_id, "agent_id": self.agent_id,
                         "duration_ms": int((time.monotonic() - started) * 1000)})
        write_atomic(self.outgoing / f"{job_id}.json",
                     {"payload": response, "signature": sign(self.key, response)})

    def write_update_status(
        self,
        context: dict,
        *,
        phase: str,
        progress: int,
        message: str,
        error_code: str | None = None,
        backup_created: bool | None = None,
        rollback_performed: bool | None = None,
    ) -> None:
        now = time.time()
        payload = {
            **context,
            "phase": phase,
            "progress": min(max(int(progress), 0), 100),
            "message": message[:500],
            "updated_at": now,
        }
        if error_code:
            payload["error_code"] = error_code
        if backup_created is not None:
            payload["backup_created"] = backup_created
        if rollback_performed is not None:
            payload["rollback_performed"] = rollback_performed
        if phase in {"completed", "failed", "rolled_back"}:
            payload["finished_at"] = now
        write_atomic(
            self.update_status / f"{context['id']}.json",
            {"payload": payload, "signature": sign(self.key, payload)},
        )

    def maintenance_commands(self) -> tuple[Path, Path, list[str], list[str]]:
        if os.name == "nt":
            powershell = shutil.which("pwsh") or shutil.which("powershell.exe")
            if not powershell:
                raise RuntimeError("PowerShell est indisponible sur l’hôte.")
            backup = self.install_dir / "backup-client.ps1"
            update = self.install_dir / "update-client.ps1"
            common = [
                powershell,
                "-NoLogo",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
            ]
            return backup, update, common + [
                str(backup),
                "-InstallDir",
                str(self.install_dir),
            ], common + [str(update)]

        bash = shutil.which("bash")
        if not bash:
            raise RuntimeError("Bash est indisponible sur l’hôte.")
        backup = self.install_dir / "backup-client.sh"
        update = self.install_dir / "update-client.sh"
        return backup, update, [
            bash,
            str(backup),
            "--install-dir",
            str(self.install_dir),
        ], [bash, str(update)]

    def rollback_update(self, env_backup: Path) -> bool:
        env_path = self.install_dir / ".env"
        shutil.copy2(env_backup, env_path)
        docker = shutil.which("docker", path=trusted_search_path())
        if not docker:
            return False
        result = run_maintenance_process(
            [
                docker,
                "compose",
                *self.compose_file_arguments(),
                "up",
                "-d",
            ],
            cwd=self.install_dir,
            timeout=600,
        )
        return bool(result["ok"] and self.wait_for_api_health(300))

    def compose_file_arguments(self) -> list[str]:
        env_path = self.install_dir / ".env"
        arguments = ["-f", str(self.install_dir / "docker-compose.release.yml")]
        profile = read_env_value(env_path, "LLAMA_CPP_RUNTIME_PROFILE").lower()
        override_name = {
            "nvidia": "docker-compose.accel.nvidia.yml",
            "jetson": "docker-compose.accel.jetson.yml",
        }.get(profile)
        if override_name:
            override_path = self.install_dir / override_name
            if not override_path.is_file():
                raise RuntimeError(
                    f"Override llama.cpp absent pour le profil {profile}: {override_path}"
                )
            arguments.extend(["-f", str(override_path)])
        storage_override = self.install_dir / "docker-compose.linux-host-storage.yml"
        if os.name != "nt" and storage_override.is_file():
            arguments.extend(["-f", str(storage_override)])
        arguments.extend(["--env-file", str(env_path)])
        return arguments

    def compose_command(
        self,
        *arguments: str,
        timeout: float = 600,
        environment_overrides: dict[str, str] | None = None,
    ) -> dict:
        docker = shutil.which("docker", path=trusted_search_path())
        if not docker:
            return {
                "ok": False,
                "exit_code": 127,
                "timed_out": False,
                "output_tail": "Docker est introuvable dans le chemin système autorisé.",
            }
        return run_maintenance_process(
            [
                docker,
                "compose",
                *self.compose_file_arguments(),
                *arguments,
            ],
            cwd=self.install_dir,
            timeout=timeout,
            environment_overrides=environment_overrides,
        )

    def migrate_database(self, job_id: str, context: dict | None = None) -> dict:
        # Keep old APIs from expiring a legitimate long-running schema update.
        stopped = threading.Event()
        started_at = time.monotonic()

        def report_progress():
            while not stopped.wait(MIGRATION_STATUS_INTERVAL_SECONDS):
                minutes = int((time.monotonic() - started_at) / 60)
                self.write_update_status(
                    context, phase="downloading", progress=60,
                    message=f"Préparation de la base de données ({minutes} min).",
                    backup_created=True,
                )

        reporter = threading.Thread(target=report_progress, daemon=True) if context else None
        if reporter:
            reporter.start()
        try:
            # Stop only this job's container on timeout, never customer volumes.
            container_name = "ai-monitor-schema-" + job_id
            result = self.compose_command(
                "run", "--rm", "--no-deps", "--name", container_name,
                "api", "alembic", "upgrade", "head",
                timeout=MAX_DATABASE_MIGRATION_SECONDS,
            )
            if result.get("timed_out"):
                docker = shutil.which("docker", path=trusted_search_path())
                cleanup = run_maintenance_process(
                    [docker, "rm", "--force", container_name],
                    cwd=self.install_dir, timeout=120,
                ) if docker else {"ok": False}
                result["migration_cleanup_failed"] = not cleanup["ok"]
            return result
        finally:
            stopped.set()
            if reporter:
                reporter.join()

    def pull_images(self, *, timeout: float = MAX_UPDATE_SECONDS) -> dict:
        """Pull private images with short-lived credentials scoped to this job."""
        env_path = self.install_dir / ".env"
        github_user = read_env_value(env_path, "UPDATE_CHECK_USER")
        github_token = read_env_value(env_path, "UPDATE_CHECK_TOKEN")
        llama_image = read_env_value(env_path, "LLAMA_CPP_IMAGE")
        pull_arguments = ["pull"]
        if llama_image.startswith("local/"):
            pull_arguments.extend(["mysql", "sandbox", "api", "collector", "frontend"])

        # Older/public installations may legitimately rely on an existing Docker
        # credential store. Keep that path working, but make a missing credential
        # explicit when the private pull is refused.
        if not github_user or not github_token:
            result = self.compose_command(*pull_arguments, timeout=timeout)
            if not result.get("ok"):
                prefix = (
                    "Identifiants GHCR absents de .env "
                    "(UPDATE_CHECK_USER / UPDATE_CHECK_TOKEN)."
                )
                result["output_tail"] = (
                    prefix + "\n" + str(result.get("output_tail") or "")
                )
            return result

        docker = shutil.which("docker", path=trusted_search_path())
        if not docker:
            return {
                "ok": False,
                "exit_code": 127,
                "timed_out": False,
                "output_tail": "Docker est introuvable dans le chemin système autorisé.",
            }

        # Do not depend on HOME or on the account that originally ran
        # `docker login`. systemd/S4U agents often have a different profile.
        # Docker receives the token over stdin and writes only into this private,
        # disposable configuration directory.
        with tempfile.TemporaryDirectory(
            prefix="ghcr-auth-",
            dir=self.state_dir,
        ) as docker_config:
            if os.name != "nt":
                os.chmod(docker_config, 0o700)
            auth_environment = {"DOCKER_CONFIG": docker_config}
            login_result = run_maintenance_process(
                [
                    docker,
                    "login",
                    "ghcr.io",
                    "--username",
                    github_user,
                    "--password-stdin",
                ],
                cwd=self.install_dir,
                timeout=60,
                environment_overrides=auth_environment,
                input_data=(github_token + "\n").encode("utf-8"),
            )
            if not login_result.get("ok"):
                login_result["output_tail"] = (
                    "Authentification GHCR refusée. "
                    + str(login_result.get("output_tail") or "")
                )
                return login_result
            return self.compose_command(
                *pull_arguments,
                timeout=timeout,
                environment_overrides=auth_environment,
            )

    def verify_pulled_images(self, target_version: str) -> dict:
        """Reject unsigned or untrusted pulled images before schema migration."""
        env_path = self.install_dir / ".env"
        github_user = read_env_value(env_path, "UPDATE_CHECK_USER")
        github_token = read_env_value(env_path, "UPDATE_CHECK_TOKEN")
        if not github_user or not github_token:
            return {
                "ok": False,
                "exit_code": 1,
                "timed_out": False,
                "output_tail": "Identifiants GHCR absents pour la vérification Cosign.",
            }
        if os.name == "nt":
            script = self.install_dir / "verify-images.ps1"
            powershell = shutil.which("pwsh") or shutil.which("powershell.exe")
            command = [
                powershell,
                "-NoLogo", "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-File", str(script),
                "-AppVersion", target_version,
            ] if powershell else []
        else:
            script = self.install_dir / "verify-images.sh"
            bash = shutil.which("bash", path=trusted_search_path())
            command = [bash, str(script), "jimmindev", target_version] if bash else []
        if not script.is_file() or not command:
            return {
                "ok": False,
                "exit_code": 127,
                "timed_out": False,
                "output_tail": "Vérificateur Cosign absent de cette installation.",
            }
        return run_maintenance_process(
            command,
            cwd=self.install_dir,
            timeout=300,
            environment_overrides={"GHCR_USER": github_user, "GHCR_TOKEN": github_token},
        )

    def refresh_client_kit(self, update_prefix: list[str]) -> dict:
        arguments = list(update_prefix)
        if os.name == "nt":
            arguments.extend(
                [
                    "-InstallDir",
                    str(self.install_dir),
                    "-RefreshKitOnly",
                    "-SkipAgentInstall",
                ]
            )
        else:
            arguments.extend(
                [
                    "--install-dir",
                    str(self.install_dir),
                    "--refresh-kit-only",
                    "--skip-agent-install",
                ]
            )
        return run_maintenance_process(
            arguments,
            cwd=self.install_dir,
            timeout=300,
        )

    def wait_for_api_health(self, timeout: float) -> bool:
        docker = shutil.which("docker", path=trusted_search_path())
        if not docker:
            return False
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                result = subprocess.run(
                    [
                        docker,
                        "inspect",
                        "--format",
                        "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}",
                        "ai-monitor-client-v2-api",
                    ],
                    cwd=str(self.install_dir),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    env=maintenance_environment(),
                    timeout=10,
                    check=False,
                    creationflags=(
                        getattr(subprocess, "CREATE_NO_WINDOW", 0)
                        if os.name == "nt"
                        else 0
                    ),
                )
                state = result.stdout.decode("utf-8", errors="replace").strip().lower()
                self.last_api_health_state = state or "état non retourné"
                if result.returncode == 0 and state in {"healthy", "running"}:
                    return True
                if state in {"unhealthy", "exited", "dead"}:
                    return False
            except (OSError, subprocess.TimeoutExpired):
                self.last_api_health_state = "contrôle Docker inaccessible"
            time.sleep(2)
        return False

    def access_repair_helper(self):
        helper = self.install_dir / "repair_update_access.py"
        if not helper.is_file():
            raise RuntimeError("Actualisez le Client Kit pour activer la réparation depuis l’application.")
        spec = importlib.util.spec_from_file_location("ai_deep_repair_access", helper)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def process_access_repair(self, payload: dict, context: dict) -> None:
        """Repair with the current image; no application pull or migration."""
        context.update(action="update_access_repair", current_version=str(payload.get("current_version") or ""),
                       target_version=str(payload.get("current_version") or ""),
                       requested_by=str(payload.get("requested_by") or "")[:100])
        module = self.access_repair_helper()
        docker = shutil.which("docker", path=trusted_search_path())
        if not docker or not hasattr(module, "DOCKER_EXECUTABLE"):
            raise RuntimeError("Actualisez le Client Kit pour activer la réparation depuis l’application.")
        module.DOCKER_EXECUTABLE = docker
        container = module.installation_api(self.install_dir)
        self.write_update_status(context, phase="validating", progress=10,
                                 message="Vérification du nouvel accès GitHub.")
        # The installed API already contains AESGCM. Decrypt inside that image
        # so the stdlib-only host agent needs no new Python dependency. Neither
        # the key nor plaintext credential appears in argv or status/log data.
        decrypt = "import base64,hashlib,hmac,os,sys; from pathlib import Path; from cryptography.hazmat.primitives.ciphers.aead import AESGCM; root=Path(os.getenv('HOST_TERMINAL_JOBS_DIR','/host-terminal/jobs')); key=bytes.fromhex((root/'.agent-key').read_text().strip()); data=base64.b64decode(sys.argv[2],validate=True); token=AESGCM(hmac.new(key,b'/update-access/v1',hashlib.sha256).digest()).decrypt(data[:12],data[12:],sys.argv[1].encode()); sys.stdout.buffer.write(token)"
        try:
            result = subprocess.run([docker, "exec", container["Id"], "python", "-c", decrypt,
                                     context["id"], str(payload.get("encrypted_token") or "")],
                                    capture_output=True, timeout=20, check=False,
                                    creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0) if os.name=="nt" else 0)
            if result.returncode:
                raise RuntimeError("La demande de réparation ne peut pas être déchiffrée.")
            token = result.stdout.decode("utf-8")
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            raise RuntimeError("La demande de réparation ne peut pas être déchiffrée.") from None
        self.write_update_status(context, phase="restarting", progress=40,
                                 message="Rechargement de l’accès aux mises à jour. L’API redémarre brièvement.")
        try:
            module.repair(self.install_dir, str(payload.get("username") or ""), token)
        except module.RepairError:
            raise RuntimeError("La réparation a échoué. Vérifiez l’accès GitHub et la santé de l’API.") from None
        finally:
            token = None
            result = None
        self.write_update_status(context, phase="completed", progress=100,
                                 message="Accès aux mises à jour réparé. La version de l’application est conservée.")

    def process_update_job(self, job_path: Path) -> None:
        job_id = job_path.stem
        env_backup: Path | None = None
        env_changed = False
        keep_env_backup = False
        context = {
            "id": job_id,
            "current_version": "",
            "target_version": "",
            "requested_by": "",
            "backup_created": False,
            "rollback_performed": False,
            "created_at": time.time(),
        }
        try:
            envelope = json.loads(job_path.read_text(encoding="utf-8"))
            payload = self.verify_job(
                envelope,
                max_age=MAX_UPDATE_SECONDS + 600,
            )
            if str(payload.get("id")) != job_id:
                raise ValueError("Identifiant de mise à jour incohérent.")
            if payload.get("action") == "update_access_repair":
                self.process_access_repair(payload, context)
                return
            if payload.get("action") != "application_update":
                raise ValueError("Action de maintenance non autorisée.")
            context.update(
                {
                    "current_version": str(payload.get("current_version") or ""),
                    "target_version": str(payload.get("target_version") or ""),
                    "requested_by": str(payload.get("requested_by") or "")[:100],
                    "created_at": float(payload.get("issued_at") or time.time()),
                }
            )
            self.write_update_status(
                context,
                phase="validating",
                progress=5,
                message="Validation de l’installation et de la version cible.",
            )
            capability = self.update_capability()
            if not capability["supported"]:
                raise RuntimeError(capability["reason"])
            current = capability["current_version"]
            target = context["target_version"]
            if not version_tuple(target) or not version_tuple(current):
                raise ValueError("Version de mise à jour invalide.")
            requested_current = context["current_version"]
            recovering = bool(
                current == target
                and version_tuple(requested_current)
                and version_tuple(requested_current) < version_tuple(target)
            )
            if not recovering:
                if version_tuple(target) <= version_tuple(current):
                    raise ValueError("Une rétrogradation ou réinstallation n’est pas autorisée.")
                if requested_current != current:
                    raise ValueError("La version installée a changé depuis la demande.")

            env_path = self.install_dir / ".env"
            rollback_dir = self.state_dir / "update-rollbacks"
            rollback_dir.mkdir(parents=True, exist_ok=True)
            if os.name != "nt":
                os.chmod(rollback_dir, 0o700)
            env_backup = rollback_dir / f"{job_id}.env"
            if recovering:
                if not env_backup.is_file():
                    raise RuntimeError(
                        "La maintenance interrompue ne peut pas être reprise sans son état privé."
                    )
                context["backup_created"] = True
            else:
                shutil.copy2(env_path, env_backup)
                if os.name != "nt":
                    os.chmod(env_backup, 0o600)

            backup_script, update_script, backup_argv, update_prefix = (
                self.maintenance_commands()
            )
            if not backup_script.is_file() or not update_script.is_file():
                raise RuntimeError("Scripts de maintenance introuvables.")

            self.write_update_status(
                context,
                phase="refreshing_client_kit",
                progress=10,
                message="Téléchargement et vérification du dernier Client Kit.",
                backup_created=context["backup_created"],
            )
            kit_result = self.refresh_client_kit(update_prefix)
            if not kit_result["ok"]:
                kit_reason = failed_step_message(
                    "L’actualisation du Client Kit a échoué",
                    kit_result,
                )
                record_update_failure(
                    context,
                    code="client_kit_update_failed",
                    step="Actualisation du Client Kit",
                    reason=kit_reason,
                    hint=(
                        "Vérifiez l’accès à GitHub Releases, la somme SHA256 publiée "
                        "et les droits d’écriture du dossier d’installation."
                    ),
                    result=kit_result,
                )
                raise UpdateStepError(kit_reason, "client_kit_update_failed")

            # Le Client Kit venant de remplacer les scripts installés, recharge les
            # chemins et les arguments avant de poursuivre la maintenance.
            backup_script, update_script, backup_argv, update_prefix = (
                self.maintenance_commands()
            )
            if not backup_script.is_file() or not update_script.is_file():
                raise RuntimeError(
                    "Les scripts de maintenance actualisés sont introuvables."
                )
            if not recovering:
                self.write_update_status(
                    context,
                    phase="backing_up",
                    progress=15,
                    message="Création de la sauvegarde de sécurité.",
                )
                backup_result = run_maintenance_process(
                    backup_argv,
                    cwd=self.install_dir,
                    timeout=MAX_UPDATE_SECONDS,
                )
                if not backup_result["ok"]:
                    backup_reason = failed_step_message(
                        "La sauvegarde de sécurité a échoué",
                        backup_result,
                    )
                    record_update_failure(
                        context,
                        code="backup_failed",
                        step="Sauvegarde de sécurité",
                        reason=backup_reason,
                        hint=(
                            "Actualisez le Client Kit puis réessayez. Sans partage réseau, la sauvegarde de sécurité "
                            "utilisera un volume Docker. Si plusieurs partages sont montés, indiquez MAINTENANCE_BACKUP_PATH dans .env."
                            if "MAINTENANCE_BACKUP_PATH" in backup_reason
                            else "Vérifiez l’espace disque disponible et l’accès de l’agent à Docker."
                        ),
                        result=backup_result,
                    )
                    raise UpdateStepError(
                        backup_reason,
                        "backup_failed",
                    )
                context["backup_created"] = True

            self.write_update_status(
                context,
                phase="downloading",
                progress=45,
                message=f"Téléchargement et installation de {target}.",
                backup_created=True,
            )
            if not recovering:
                write_env_value(env_path, "APP_VERSION", target)
            env_changed = True
            config_result = self.compose_command("config", "--quiet", timeout=60)
            deployment_ok = bool(config_result["ok"])
            if not deployment_ok:
                record_update_failure(
                    context,
                    code="docker_configuration_failed",
                    step="Validation de la configuration Docker",
                    reason=failed_step_message("La configuration Docker est invalide", config_result),
                    hint="Vérifiez le fichier .env et docker-compose.release.yml de l’installation.",
                    result=config_result,
                )
            if deployment_ok:
                pull_result = self.pull_images(timeout=MAX_UPDATE_SECONDS)
                deployment_ok = bool(pull_result["ok"])
                if not deployment_ok:
                    record_update_failure(
                        context,
                        code="image_download_failed",
                        step="Téléchargement des images Docker",
                        reason=failed_step_message("Le téléchargement des images a échoué", pull_result),
                        hint="Vérifiez Internet, l’accès à GHCR, le token GitHub et l’espace disque disponible.",
                        result=pull_result,
                    )
            if deployment_ok:
                self.write_update_status(
                    context,
                    phase="downloading",
                    progress=53,
                    message="Vérification de la signature des images Docker.",
                    backup_created=True,
                )
                signature_result = self.verify_pulled_images(target)
                deployment_ok = bool(signature_result["ok"])
                if not deployment_ok:
                    record_update_failure(
                        context,
                        code="image_signature_failed",
                        step="Vérification de la signature des images Docker",
                        reason=failed_step_message(
                            "La vérification de signature des images a échoué",
                            signature_result,
                        ),
                        hint="Vérifiez que les deux images proviennent de la release officielle signée.",
                        result=signature_result,
                    )
            migration_result = {}
            if deployment_ok:
                # Run schema preparation independently of API healthchecks. On
                # small hosts a large index can outlast Docker's startup window.
                self.write_update_status(
                    context,
                    phase="downloading",
                    progress=60,
                    message="Préparation de la base de données avec la nouvelle version.",
                    backup_created=True,
                )
                migration_result = self.migrate_database(job_id, context)
                deployment_ok = bool(migration_result["ok"])
                if not deployment_ok:
                    record_update_failure(
                        context,
                        code="database_migration_failed",
                        step="Migration de la base de données",
                        reason=failed_step_message("La migration a échoué", migration_result),
                        hint="Consultez le journal de migration avant de reprendre la maintenance.",
                        result=migration_result,
                    )
            if deployment_ok:
                self.write_update_status(
                    context,
                    phase="restarting",
                    progress=75,
                    message="Redémarrage des services avec la nouvelle version.",
                    backup_created=True,
                )
                start_result = self.compose_command(
                    "up", "-d", "--pull", "never", "--wait", "--wait-timeout", "300", "api",
                    timeout=900,
                )
                if start_result["ok"]:
                    start_result = self.compose_command(
                        "up", "-d", "--no-deps", "--force-recreate", "--pull", "never",
                        "--wait", "--wait-timeout", "300", "collector", "discovery-worker",
                        timeout=900,
                    )
                if start_result["ok"]:
                    start_result = self.compose_command("up", "-d", "--pull", "never", timeout=900)
                deployment_ok = bool(start_result["ok"])
                if not deployment_ok:
                    record_update_failure(
                        context,
                        code="service_start_failed",
                        step="Redémarrage des services Docker",
                        reason=failed_step_message("Le redémarrage des services a échoué", start_result),
                        hint="Vérifiez les ports, la mémoire disponible et l’état du moteur Docker.",
                        result=start_result,
                    )
            if deployment_ok:
                self.write_update_status(
                    context,
                    phase="health_check",
                    progress=92,
                    message="Vérification du bon fonctionnement de la nouvelle version.",
                    backup_created=True,
                )
                deployment_ok = self.wait_for_api_health(300)
                if not deployment_ok:
                    logs_result = self.compose_command(
                        "logs",
                        "--no-color",
                        "--tail",
                        "40",
                        "api",
                        timeout=30,
                    )
                    health_state = self.last_api_health_state
                    record_update_failure(
                        context,
                        code="api_health_failed",
                        step="Contrôle de santé de l’API",
                        reason=(
                            "L’API n’a pas retrouvé un état sain "
                            f"(dernier état Docker : {health_state})."
                        ),
                        hint="Consultez le journal technique ci-dessous pour identifier l’erreur de démarrage de l’API.",
                        result=logs_result,
                    )

            if not deployment_ok and migration_result.get("migration_cleanup_failed"):
                # Do not start another schema writer while cleanup is uncertain.
                keep_env_backup = True
                self.write_update_status(
                    context, phase="failed", progress=100,
                    message="Le conteneur de migration n’a pas pu être arrêté. Intervention requise avant toute reprise.",
                    error_code="database_migration_cleanup_failed", backup_created=True,
                )
                return

            if not deployment_ok:
                failure_step = context.get("failure_step") or "Étape de déploiement inconnue"
                failure_reason = context.get("failure_reason") or "Cause non déterminée."
                self.write_update_status(
                    context,
                    phase="rolling_back",
                    progress=90,
                    message=(
                        f"Échec pendant « {failure_step} » : {failure_reason} "
                        "Restauration de la version précédente."
                    ),
                    error_code="update_failed",
                    backup_created=True,
                )
                rollback_ok = self.rollback_update(env_backup)
                context["rollback_performed"] = rollback_ok
                keep_env_backup = not rollback_ok
                self.write_update_status(
                    context,
                    phase="rolled_back" if rollback_ok else "failed",
                    progress=100,
                    message=(
                        f"Échec pendant « {failure_step} » : {failure_reason} "
                        "La version précédente a été restaurée."
                        if rollback_ok
                        else f"Échec pendant « {failure_step} » : {failure_reason} "
                        "La restauration a également échoué. Intervention requise."
                    ),
                    error_code="update_rolled_back" if rollback_ok else "rollback_failed",
                    backup_created=True,
                    rollback_performed=rollback_ok,
                )
                return

            self.write_update_status(
                context,
                phase="completed",
                progress=100,
                message=f"Mise à jour vers {target} terminée avec succès.",
                backup_created=True,
            )
        except Exception as exc:
            if not context.get("failure_code"):
                exception_result = {"output_tail": str(exc)}
                record_update_failure(
                    context,
                    code=getattr(exc, "error_code", "unexpected_update_error"),
                    step="Validation ou maintenance",
                    reason=safe_maintenance_error(exception_result) or "Erreur inattendue.",
                    hint="Consultez le journal technique puis vérifiez l’état de Docker et de l’installation.",
                    result=exception_result,
                )
            if env_changed and env_backup and context["backup_created"]:
                failure_step = context.get("failure_step") or "Maintenance"
                failure_reason = context.get("failure_reason") or "Cause non déterminée."
                rollback_ok = self.rollback_update(env_backup)
                context["rollback_performed"] = rollback_ok
                keep_env_backup = not rollback_ok
                self.write_update_status(
                    context,
                    phase="rolled_back" if rollback_ok else "failed",
                    progress=100,
                    message=(
                        f"Échec pendant « {failure_step} » : {failure_reason} "
                        "La version précédente a été restaurée."
                        if rollback_ok
                        else f"Échec pendant « {failure_step} » : {failure_reason} "
                        "La restauration automatique est impossible."
                    ),
                    error_code="update_rolled_back" if rollback_ok else "rollback_failed",
                    backup_created=True,
                    rollback_performed=rollback_ok,
                )
            else:
                self.write_update_status(
                    context,
                    phase="failed",
                    progress=100,
                    message=str(exc)[:500] or "La mise à jour a échoué.",
                    error_code=getattr(exc, "error_code", "update_validation_failed"),
                    backup_created=context["backup_created"],
                    rollback_performed=context["rollback_performed"],
                )
        finally:
            job_path.unlink(missing_ok=True)
            # A failed rollback is the one case where the private .env copy is
            # still required for manual recovery. It never enters the shared
            # Docker/API queue and remains protected by the agent state ACLs.
            if env_backup and not keep_env_backup:
                env_backup.unlink(missing_ok=True)

    def run(self) -> None:
        global STOP
        last_maintenance = 0.0
        while not STOP:
            now = time.monotonic()
            if now - last_maintenance >= 2:
                self.write_status()
                self.cleanup()
                last_maintenance = now
            jobs = sorted(
                self.incoming.glob("*.json"),
                key=lambda item: item.stat().st_mtime,
            )
            for job in jobs[:5]:
                claimed = self.processing / job.name
                try:
                    os.replace(job, claimed)
                except FileNotFoundError:
                    continue
                self.process_job(claimed)

            if not self.update_thread or not self.update_thread.is_alive():
                update_jobs = sorted(
                    self.update_incoming.glob("*.json"),
                    key=lambda item: item.stat().st_mtime,
                )
                if update_jobs:
                    job = update_jobs[0]
                    claimed = self.update_processing / job.name
                    try:
                        os.replace(job, claimed)
                    except FileNotFoundError:
                        continue
                    self.update_thread = threading.Thread(
                        target=self.process_update_job,
                        args=(claimed,),
                        name="ai-deep-update",
                        daemon=True,
                    )
                    self.update_thread.start()
            if not jobs:
                time.sleep(0.05)


def request_stop(*_args) -> None:
    global STOP
    STOP = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Agent terminal local AI-Deep Monitor")
    parser.add_argument(
        "--jobs-dir",
        default=str(Path(__file__).resolve().parent.parent / "host_terminal_jobs"),
        help="Dossier de communication local partagé avec Docker.",
    )
    parser.add_argument(
        "--install-dir",
        default=str(PROJECT_ROOT),
        help="Dossier de l’installation AI-Deep Monitor à maintenir.",
    )
    parser.add_argument(
        "--state-dir",
        default="",
        help="Dossier privé utilisé pour les états de restauration.",
    )
    args = parser.parse_args()
    signal.signal(signal.SIGINT, request_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, request_stop)

    agent = HostAgent(
        Path(args.jobs_dir),
        install_dir=Path(args.install_dir),
        state_dir=Path(args.state_dir) if args.state_dir else None,
    )
    try:
        agent.run()
    finally:
        agent.release_lock()


if __name__ == "__main__":
    main()
