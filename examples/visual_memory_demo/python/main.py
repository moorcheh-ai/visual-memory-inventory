"""Arduino App Lab entrypoint for Visual Memory.

Wires the `visual_memory` Custom Brick to:
1. The MCU sketch via `Bridge.call("set_access_state", authorized)`
2. The FastAPI web UI on port 8501 (sharing the Brick's camera/recognition loop)
"""

from __future__ import annotations

import os
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
BRICKS_DIR = ROOT / "bricks"
if str(BRICKS_DIR) not in sys.path:
    sys.path.insert(0, str(BRICKS_DIR))

import uvicorn
from arduino.app_utils import App, Bridge
from moorcheh.visual_memory import VisualMemory

from moorcheh.visual_memory._runtime.access_app import server as web_server
from moorcheh.visual_memory._runtime.access_app.config import HOST, PORT
from moorcheh.visual_memory._runtime.access_app.license import is_installed, sync_existing_license

sync_existing_license()

vm = VisualMemory()


def _on_access_change(authorized: bool, label: str, score: float | None) -> None:
    print(f"[app] access_change authorized={authorized} label={label} score={score}")
    try:
        Bridge.call("set_access_state", bool(authorized), timeout=2.0)
    except Exception as exc:  # noqa: BLE001
        print(f"[app] Bridge call skipped/failed: {exc}")


def _on_guidance(guide: str) -> None:
    print(f"[app] guidance: {guide}")


def _usable_hostname(value: str) -> str:
    name = value.strip().split(".")[0]
    if not name or name in {"main", "localhost"} or "visual-memory" in name:
        return ""
    if len(name) == 12 and all(ch in "0123456789abcdef" for ch in name.lower()):
        return ""
    return name


def _board_hostname() -> str:
    for key in ("BOARD_HOSTNAME", "HOSTNAME"):
        name = _usable_hostname(os.environ.get(key) or "")
        if name:
            return name
    return _usable_hostname(socket.gethostname()) or "moorcheh-edge"


def _announce_ui_when_ready(port: int) -> None:
    deadline = time.time() + 20.0
    while time.time() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.4):
                break
        except OSError:
            time.sleep(0.2)
    local_url = f"http://localhost:{port}/"
    board_url = f"http://{_board_hostname()}.local:{port}/"
    print("[app] Visual Memory is ready.")
    print(f"[app] Open {board_url}")
    print(f"[app] On the board, open {local_url}")
    if not is_installed():
        print("[app] Paste your Moorcheh Edge license on that page.")


def _start_web_ui() -> None:
    web_server.attach_loop(vm.recognition_loop)
    host = os.environ.get("FACE_ACCESS_HOST", HOST)
    port = int(os.environ.get("FACE_ACCESS_PORT", str(PORT)))
    threading.Thread(
        target=_announce_ui_when_ready,
        args=(port,),
        name="visual-memory-ui-ready",
        daemon=True,
    ).start()
    uvicorn.run(web_server.app, host=host, port=port, reload=False, log_level="warning")


def _start_recognition_when_licensed() -> None:
    from moorcheh.visual_memory._runtime.access_app.license import is_installed as license_ready

    while not license_ready():
        threading.Event().wait(1.0)
    print("[app] License found. Starting recognition.")
    while not vm.start():
        time.sleep(2.0)


vm.on_access_change(_on_access_change)
vm.on_guidance(_on_guidance)

ui_thread = threading.Thread(target=_start_web_ui, name="visual-memory-ui", daemon=True)
ui_thread.start()

recog_thread = threading.Thread(
    target=_start_recognition_when_licensed,
    name="visual-memory-license-wait",
    daemon=True,
)
recog_thread.start()

App.run()
