"""Physical confirm signal for Step 3.

ACTUATE_MODE=log (default): the confirm is only written to the override log.
ACTUATE_MODE=bridge: flash the MCU LED matrix through the App Lab bridge.
The bridge call is not wired yet. Until it is, bridge mode reports that clearly.
"""

from __future__ import annotations

from moorcheh.visual_memory._runtime.access_app.config import ACTUATE_MODE


def confirm_signal() -> str:
    if ACTUATE_MODE != "bridge":
        return "Logged. MCU LED not wired (ACTUATE_MODE=log)."
    try:
        _flash_bridge_led_green()
        return "LED matrix flashed green via MCU bridge."
    except Exception as exc:  # noqa: BLE001
        return f"MCU bridge not available: {exc}"


def _flash_bridge_led_green() -> None:
    raise NotImplementedError("App Lab bridge call is not wired yet")
