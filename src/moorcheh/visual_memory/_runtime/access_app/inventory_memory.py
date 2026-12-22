"""Visual inventory recall: last-seen keyframe + spoken missing-item alert.

YOLO + Moorcheh Edge still do the match. This layer remembers which enrolled
items were just in view, saves a crop, and speaks if one disappears.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from moorcheh.visual_memory._runtime.core.retail_guide import load_catalog

from moorcheh.visual_memory.paths import runtime_root
ROOT = runtime_root()
KEYFRAME_DIR = ROOT / "data" / "inventory_keyframes"
STATE_PATH = ROOT / "data" / "inventory_memory.json"
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")

# Item must be seen this long before a later absence can alert.
SEEN_HOLD_S = 2.0
# After that, gone this long → missing.
GONE_AFTER_S = 4.0
ALERT_COOLDOWN_S = 20.0


def _slug(name: str) -> str:
    return _SAFE.sub("-", (name or "").strip().lower())[:64] or "item"


def _relative(ts: float) -> str:
    age = max(0, int(time.time() - ts))
    if age < 60:
        return f"{age} seconds ago"
    minutes = age // 60
    if minutes < 120:
        return f"{minutes} minutes ago"
    hours = minutes // 60
    return f"{hours} hours ago"


def alert_line(name: str, spec: dict[str, str], last_seen: float) -> str:
    sku = (spec.get("sku") or "").strip()
    label = sku or name
    shelf = (spec.get("shelf") or "").strip()
    restock = (spec.get("restock") or "").strip()
    raw_count = (spec.get("count") or "").strip()
    when = _relative(last_seen) if last_seen else "recently"

    if raw_count.isdigit():
        before = int(raw_count)
        after = max(0, before - 1)
        line = f"Alert: {label} count dropped from {before} to {after}."
    else:
        line = f"Alert: {label} is missing from the shelf. Last seen {when}."
    if shelf:
        line += f" It belongs on {shelf}."
    if restock:
        line += f" {restock}"
    return " ".join(line.split())


class InventoryMemory:
    def __init__(self) -> None:
        KEYFRAME_DIR.mkdir(parents=True, exist_ok=True)
        self._present: dict[str, float] = {}
        self._last_seen: dict[str, float] = {}
        self._labels: dict[str, str] = {}
        self._alerted_at: dict[str, float] = {}
        self._last_alert: dict[str, Any] | None = None
        self._load()

    def _load(self) -> None:
        if not STATE_PATH.is_file():
            return
        try:
            raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return
        if not isinstance(raw, dict):
            return
        last = raw.get("last_seen")
        if isinstance(last, dict):
            self._last_seen = {
                str(k): float(v) for k, v in last.items() if isinstance(v, (int, float))
            }

    def _save(self) -> None:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(
            json.dumps({"last_seen": self._last_seen}, indent=2) + "\n",
            encoding="utf-8",
        )

    def observe(
        self,
        frame: np.ndarray,
        hits: list[dict[str, Any]],
    ) -> dict[str, Any] | None:
        """Update presence from matched hits. Return an alert dict or None."""
        now = time.time()
        visible: set[str] = set()
        catalog = load_catalog()

        for hit in hits:
            if not hit.get("matched"):
                continue
            name = str(hit.get("name") or "").strip()
            if not name or name.lower() == "unknown":
                continue
            key = name.lower()
            visible.add(key)
            self._labels[key] = name
            first = self._present.get(key, now)
            self._present[key] = first
            self._last_seen[key] = now
            box = hit.get("box")
            if box and len(box) == 4:
                self._save_keyframe(frame, key, box)

        alert: dict[str, Any] | None = None
        for key, first_seen in list(self._present.items()):
            if key in visible:
                continue
            last = self._last_seen.get(key, first_seen)
            held = last - first_seen
            gone = now - last
            if held < SEEN_HOLD_S or gone < GONE_AFTER_S:
                continue
            last_alert = self._alerted_at.get(key, 0.0)
            if now - last_alert < ALERT_COOLDOWN_S:
                continue
            spec = catalog.get(key, {})
            display = str(spec.get("say") or self._labels.get(key) or key)
            line = alert_line(display, spec, last)
            self._alerted_at[key] = now
            del self._present[key]
            alert = {
                "name": display,
                "sku": str(spec.get("sku") or ""),
                "shelf": str(spec.get("shelf") or ""),
                "line": line,
                "last_seen": last,
                "last_seen_ago": _relative(last),
                "keyframe": f"/api/inventory/keyframe/{_slug(key)}.jpg",
            }
            self._last_alert = alert
            break

        self._save()
        return alert

    def _save_keyframe(
        self,
        frame: np.ndarray,
        name: str,
        box: tuple[int, int, int, int] | list[int],
    ) -> None:
        h, w = frame.shape[:2]
        x1, y1, x2, y2 = [int(v) for v in box]
        pad = 12
        x1, y1 = max(0, x1 - pad), max(0, y1 - pad)
        x2, y2 = min(w, x2 + pad), min(h, y2 + pad)
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            return
        path = KEYFRAME_DIR / f"{_slug(name)}.jpg"
        ok, encoded = cv2.imencode(".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        if ok:
            path.write_bytes(encoded.tobytes())

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        present = []
        for key, first in sorted(self._present.items()):
            last = self._last_seen.get(key, first)
            present.append(
                {
                    "name": self._labels.get(key, key),
                    "held_s": round(last - first, 1),
                    "last_seen_ago": _relative(last),
                    "keyframe": f"/api/inventory/keyframe/{_slug(key)}.jpg",
                }
            )
        return {
            "present": present,
            "alert": self._last_alert,
            "now": now,
        }
