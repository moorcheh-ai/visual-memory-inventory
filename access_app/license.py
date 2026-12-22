"""Moorcheh Edge offline license helpers for first-run setup."""

from __future__ import annotations

import os
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from access_app.config import BASE_URL, DATA_DIR, OBJECTS_URL, ROOT

PLACEHOLDER = "UNLICENSED"
LICENSE_URL = "https://moorcheh.ai/products/edge/license"
BRICK_LICENSE_PATH = ROOT / "bricks" / "visual_memory" / "license.key"
APP_LICENSE_PATH = ROOT / "license.key"
DATA_LICENSE_PATH = DATA_DIR / "license.key"
HOST_LICENSE_PATH = Path.home() / ".moorcheh-edge" / "license.key"
COMPOSE_LICENSE_PATHS = (BRICK_LICENSE_PATH, APP_LICENSE_PATH)


def license_paths() -> list[Path]:
    paths: list[Path] = []
    env_path = (os.environ.get("MOORCHEH_LICENSE_PATH") or "").strip()
    if env_path:
        raw = Path(env_path).expanduser()
        if raw.is_absolute():
            paths.append(raw)
        else:
            paths.append((ROOT / raw).resolve())
            paths.append((BRICK_LICENSE_PATH.parent / raw).resolve())
    paths.extend([BRICK_LICENSE_PATH, APP_LICENSE_PATH, DATA_LICENSE_PATH, HOST_LICENSE_PATH])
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


def ensure_placeholder() -> Path:
    """Make sure the compose-mounted license file exists as a file, not a folder."""
    for path in COMPOSE_LICENSE_PATHS:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_dir():
            raise RuntimeError(
                f"License path is a folder. Delete {path} and start the app again."
            )
        if not path.is_file():
            path.write_text(PLACEHOLDER + "\n", encoding="utf-8")
    return BRICK_LICENSE_PATH


def _write_in_place(path: Path, token: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        raise RuntimeError(f"Cannot save license because {path} is a folder.")
    # Write in place so a Docker bind-mount keeps seeing the same file.
    with path.open("w", encoding="utf-8") as handle:
        handle.write(token.strip() + "\n")


def save_license(token: str) -> dict[str, str | bool]:
    value = (token or "").strip()
    if not is_valid_token(value):
        raise ValueError("Paste the full Moorcheh Edge license token.")

    ensure_placeholder()
    targets = [BRICK_LICENSE_PATH, APP_LICENSE_PATH, DATA_LICENSE_PATH]
    try:
        HOST_LICENSE_PATH.parent.mkdir(parents=True, exist_ok=True)
        targets.append(HOST_LICENSE_PATH)
    except OSError:
        pass

    written: list[str] = []
    errors: list[str] = []
    for path in targets:
        try:
            _write_in_place(path, value)
            written.append(str(path))
        except OSError as exc:
            errors.append(f"{path}: {exc}")

    if not any(str(path) in written for path in COMPOSE_LICENSE_PATHS):
        raise RuntimeError("Could not save the license file the Edge containers read.")

    restarted = restart_edge_containers()
    edge_ok = wait_for_edge(timeout_s=20.0 if restarted else 4.0)
    return {
        "ok": True,
        "installed": True,
        "restarted": restarted,
        "edge_ok": edge_ok,
        "needs_rerun": not edge_ok,
        "path": str(BRICK_LICENSE_PATH),
    }


def sync_existing_license() -> bool:
    """Copy a previously installed host license into the app file Edge mounts."""
    ensure_placeholder()
    token = current_token()
    if not token:
        return False
    for path in COMPOSE_LICENSE_PATHS:
        if read_license(path) != token:
            _write_in_place(path, token)
    return True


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
        "path": str(BRICK_LICENSE_PATH),
    }
