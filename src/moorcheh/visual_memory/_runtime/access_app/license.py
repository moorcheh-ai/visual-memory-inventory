"""Moorcheh Edge offline license helpers for first-run setup."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from moorcheh.visual_memory._runtime.access_app.config import BASE_URL, DATA_DIR, OBJECTS_URL

PLACEHOLDER = "UNLICENSED"
LICENSE_URL = "https://moorcheh.ai/products/edge/license"
BOARD_LICENSE_DIR = Path("/home/arduino/.moorcheh-edge")
BOARD_LICENSE_PATH = BOARD_LICENSE_DIR / "license.key"
APP_LICENSE_PATH = DATA_DIR / ".moorcheh-edge-license"


def host_license_path() -> Path:
    """License file the App Lab container can write. Edge reads the board copy."""
    if DATA_DIR.is_dir() or Path("/app/data").is_dir():
        return APP_LICENSE_PATH
    if BOARD_LICENSE_DIR.exists() or Path("/home/arduino").is_dir():
        return BOARD_LICENSE_PATH
    return Path.home() / ".moorcheh-edge" / "license.key"


def license_paths() -> list[Path]:
    paths: list[Path] = [APP_LICENSE_PATH]
    env_path = (os.environ.get("MOORCHEH_LICENSE_PATH") or "").strip()
    if env_path:
        raw = Path(env_path).expanduser()
        if raw.is_absolute():
            paths.append(raw)
    paths.extend([BOARD_LICENSE_PATH, Path.home() / ".moorcheh-edge" / "license.key"])
    unique: list[Path] = []
    seen: set[str] = set()
    for path in paths:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        unique.append(path)
    return unique


def read_license(path: Path) -> str:
    if path.is_dir() or not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def is_valid_token(token: str) -> bool:
    value = (token or "").strip()
    return bool(value) and value != PLACEHOLDER and len(value) >= 20


def current_token() -> str:
    env_token = (os.environ.get("MOORCHEH_LICENSE") or "").strip()
    if is_valid_token(env_token):
        return env_token
    for path in license_paths():
        token = read_license(path)
        if is_valid_token(token):
            return token
    return ""


def is_installed() -> bool:
    return bool(current_token())


def ensure_license_file() -> Path:
    """Create the host license file Edge mounts, without putting it in the app."""
    path = host_license_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        raise RuntimeError(
            f"License path is a folder. Delete {path} and start the app again."
        )
    if not path.is_file():
        path.write_text(PLACEHOLDER + "\n", encoding="utf-8")
    return path


def _write_in_place(path: Path, token: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        raise RuntimeError(f"Cannot save license because {path} is a folder.")
    # Write in place so a Docker bind-mount keeps seeing the same file.
    with path.open("w", encoding="utf-8") as handle:
        handle.write(token.strip() + "\n")


def _sync_to_edge_service(token: str) -> bool:
    from urllib.request import Request
    endpoint = os.environ.get("MOORCHEH_LICENSE_SYNC_URL", "http://moorcheh-license-init:8099/cgi-bin/license")
    request = Request(endpoint, data=token.encode("utf-8"), method="POST",
                      headers={"Content-Type": "text/plain"})
    try:
        with urlopen(request, timeout=5) as response:
            return 200 <= response.status < 300
    except (URLError, OSError):
        return False


def save_license(token: str) -> dict[str, str | bool]:
    value = (token or "").strip()
    if not is_valid_token(value):
        raise ValueError("Paste the full Moorcheh Edge license token.")

    path = ensure_license_file()
    written: list[str] = []
    for candidate in {path, APP_LICENSE_PATH, BOARD_LICENSE_PATH, Path.home() / ".moorcheh-edge" / "license.key"}:
        try:
            _write_in_place(candidate, value)
            written.append(str(candidate))
        except OSError:
            continue

    if not written:
        raise RuntimeError("Could not save the Moorcheh Edge license on this board.")

    synced = _sync_to_edge_service(value)
    if not synced:
        return {"ok": False, "installed": True, "needs_rerun": True,
                "error": "Could not sync the license to the Edge service. Check the service and save again."}
    restarted = restart_edge_containers()
    edge_ok = wait_for_edge(timeout_s=30.0)
    return {
        "ok": True,
        "installed": True,
        "restarted": restarted,
        "edge_ok": edge_ok,
        "needs_rerun": not edge_ok,
        "path": str(path),
    }


def sync_existing_license() -> bool:
    """Keep the mounted host license file in place if a token already exists."""
    try:
        ensure_license_file()
    except OSError:
        return is_installed()
    token = current_token()
    if not token:
        return False
    path = host_license_path()
    if read_license(path) != token:
        _write_in_place(path, token)
    return _sync_to_edge_service(token)


def _edge_healthy(url: str) -> bool:
    try:
        with urlopen(f"{url.rstrip('/')}/health", timeout=2.0) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except (URLError, OSError, TimeoutError):
        return False


def wait_for_edge(timeout_s: float = 20.0) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if _edge_healthy(BASE_URL) and _edge_healthy(OBJECTS_URL):
            return True
        time.sleep(0.5)
    return _edge_healthy(BASE_URL) and _edge_healthy(OBJECTS_URL)


def restart_edge_containers() -> bool:
    docker = shutil.which("docker")
    if not docker:
        return False
    try:
        listed = subprocess.run(
            [docker, "ps", "-a", "--format", "{{.Names}}"],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    names = [
        line.strip()
        for line in (listed.stdout or "").splitlines()
        if "moorcheh-edge-faces" in line or "moorcheh-edge-objects" in line
    ]
    if not names:
        return False
    restarted = False
    for name in names:
        try:
            result = subprocess.run(
                [docker, "restart", name],
                check=False,
                capture_output=True,
                text=True,
                timeout=40,
            )
            restarted = restarted or result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            continue
    return restarted


def status() -> dict[str, str | bool]:
    installed = is_installed()
    return {
        "installed": installed,
        "license_url": LICENSE_URL,
        "edge_ok": _edge_healthy(BASE_URL) and _edge_healthy(OBJECTS_URL) if installed else False,
    }
