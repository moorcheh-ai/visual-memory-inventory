"""Arduino App Lab entrypoint for Visual Memory.

Wires the `visual_memory` Custom Brick to:
1. The MCU sketch via `Bridge.call("set_access_state", authorized)`
2. The FastAPI web UI on port 8501 (sharing the Brick's camera/recognition loop)
"""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
BRICKS_DIR = ROOT / "bricks"
if str(BRICKS_DIR) not in sys.path:
    sys.path.insert(0, str(BRICKS_DIR))

import uvicorn
from arduino.app_utils import App, Bridge
from visual_memory import VisualMemory

from access_app import server as web_server
from access_app.config import HOST, PORT
from access_app.license import ensure_placeholder, is_installed, sync_existing_license

ensure_placeholder()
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


def _start_web_ui() -> None:
    web_server.attach_loop(vm.recognition_loop)
    host = os.environ.get("FACE_ACCESS_HOST", HOST)
    port = int(os.environ.get("FACE_ACCESS_PORT", str(PORT)))
    print(f"[app] Visual Memory UI listening on http://0.0.0.0:{port}/")
    if not is_installed():
        print("[app] License missing. Open the Visual Memory window and paste your Moorcheh Edge license.")
    uvicorn.run(web_server.app, host=host, port=port, reload=False, log_level="warning")


def _start_recognition_when_licensed() -> None:
    from access_app.license import is_installed as license_ready

    while not license_ready():
        threading.Event().wait(1.0)
    print("[app] License found. Starting recognition.")
    vm.start()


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
