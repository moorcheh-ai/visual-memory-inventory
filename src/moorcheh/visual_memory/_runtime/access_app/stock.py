"""Live count of the selected enrolled item, with an add/remove history.

The camera loop feeds ONE reading per object scan into `StockCounter.observe`
(not one per video frame). The shown count is taken from the last STOCK_SCANS scans:
the upper part of those readings (detectors miss bottles far more often than they
invent them), and it must hold for STOCK_HOLD_SCANS scans in a row before it is logged.
Every real change is appended to data/stock_log.jsonl and shown in the UI.
"""

from __future__ import annotations

import json
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any

from moorcheh.visual_memory._runtime.access_app.config import (
    STOCK_HOLD_SCANS,
    STOCK_PERCENTILE,
    STOCK_RESTOCK_NOTE,
    STOCK_SCANS,
)
from moorcheh.visual_memory._runtime.access_app.stock_item import GENERIC_WORDS, get_stock_item, item_words, plural, stem

from moorcheh.visual_memory.paths import runtime_root
ROOT = runtime_root()
STOCK_LOG = ROOT / "data" / "stock_log.jsonl"
MAX_EVENTS = 50
def count_phrase(count: int) -> str:
    noun = get_stock_item().lower()
    if not noun:
        return "Select an enrolled item to count."
    if count == 0:
        return f"There are no {plural(noun)} on the shelf."
    if count == 1:
        return f"There is 1 {noun} on the shelf."
    return f"There are {count} {plural(noun)} on the shelf."


def restock_note() -> str:
    """Restock sentence from the selected item's catalog entry, if it has one."""
    item = get_stock_item().lower()
    if not item:
        return STOCK_RESTOCK_NOTE
    try:
        from moorcheh.visual_memory._runtime.core.retail_guide import load_catalog

        note = str(load_catalog().get(item, {}).get("restock") or "").strip()
    except Exception:  # noqa: BLE001
        note = ""
    return note or STOCK_RESTOCK_NOTE


def drop_line(previous: int, now: int) -> str:
    """Spoken alert when the count goes down."""
    line = f"Count dropped from {previous} to {now}."
    note = restock_note()
    return f"{line} {note}" if note else line


def is_stock_question(text: str) -> bool:
    """True when the spoken words name the counted item (any item) or ask for a count."""
    words = {w.strip(".,!?;:'\"").lower() for w in (text or "").split()}
    words.discard("")
    item = get_stock_item()
    if item and {stem(w) for w in words} & item_words():
        return True
    return bool(item) and bool(words & GENERIC_WORDS)


class StockCounter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._item = get_stock_item().lower()
        self._scans: deque[tuple[float, int]] = deque(maxlen=max(2, STOCK_SCANS))
        self._count: int | None = None
        self._raw_now = 0
        self._candidate: int | None = None
        self._candidate_scans = 0
        self._last_alert: dict[str, str] | None = None
        self._events: list[dict[str, Any]] = self._load_events()
        self._updated = time.time()

    @staticmethod
    def _load_events() -> list[dict[str, Any]]:
        if not STOCK_LOG.is_file():
            return []
        events: list[dict[str, Any]] = []
        for line in STOCK_LOG.read_text(encoding="utf-8").splitlines()[-MAX_EVENTS:]:
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
        return events

    def count(self) -> int | None:
        with self._lock:
            return self._count

    def _sync_item(self) -> None:
        """If the counted item was changed, restart the count for the new item."""
        item = get_stock_item().lower()
        with self._lock:
            if item == self._item:
                return
            self._item = item
            self._scans.clear()
            self._count = None
            self._raw_now = 0
            self._candidate = None
            self._candidate_scans = 0
            self._last_alert = None
            self._updated = time.time()

    def clear_history(self) -> None:
        """Erase the add/remove history and its log file. The live count is kept."""
        with self._lock:
            self._events = []
            self._updated = time.time()
            STOCK_LOG.parent.mkdir(parents=True, exist_ok=True)
            STOCK_LOG.write_text("", encoding="utf-8")

    def scan_seconds(self) -> float | None:
        """Average seconds between object scans (how fast the detector is on this board)."""
        with self._lock:
            if len(self._scans) < 2:
                return None
            first, last = self._scans[0][0], self._scans[-1][0]
            return (last - first) / (len(self._scans) - 1)

    def settle_timeout(self) -> float:
        """How long Ask may wait for a change in progress to be logged."""
        period = self.scan_seconds() or 1.0
        return min(12.0, (STOCK_SCANS + STOCK_HOLD_SCANS) * period + 1.0)

    def settled(self) -> bool:
        """True when what the camera sees right now equals the logged count."""
        with self._lock:
            return self._count is not None and self._raw_now == self._count

    def wait_settled(self, timeout_s: float) -> bool:
        """Wait (briefly) for a change in progress to be logged, so Ask reports the real count."""
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            if self.settled():
                return True
            time.sleep(0.2)
        return self.settled()

    def observe(
        self, hits: list[dict[str, Any]], ready: bool, now: float | None = None
    ) -> dict[str, Any] | None:
        """Feed the hits of ONE object scan. `ready` is False while the detector is not working.

        Returns the new history event when the logged count changed on this scan, else None.
        """
        now = time.time() if now is None else now
        self._sync_item()
        if not self._item:
            with self._lock:
                self._raw_now = 0
            return None
        if not ready:
            with self._lock:
                self._scans.clear()
                self._candidate = None
                self._candidate_scans = 0
            return None
        raw = sum(
            1
            for h in hits
            if h.get("matched", True) and str(h.get("name", "")).lower() == self._item
        )
        with self._lock:
            self._raw_now = raw
            self._scans.append((now, raw))
            # Wait for a few scans before trusting anything.
            if len(self._scans) < min(3, self._scans.maxlen):
                return None
            ordered = sorted(value for _, value in self._scans)
            stable = ordered[min(len(ordered) - 1, int(len(ordered) * STOCK_PERCENTILE))]
            if stable == self._candidate:
                self._candidate_scans += 1
            else:
                self._candidate = stable
                self._candidate_scans = 1
            if stable == self._count or self._candidate_scans < STOCK_HOLD_SCANS:
                return None
            previous = self._count
            self._count = stable
            if previous is None:
                kind, delta = "baseline", 0
            elif stable > previous:
                kind, delta = "added", stable - previous
            else:
                kind, delta = "removed", stable - previous
            event = {
                "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "item": get_stock_item(),
                "kind": kind,
                "delta": delta,
                "count": stable,
            }
            self._events.append(event)
            self._events = self._events[-MAX_EVENTS:]
            self._updated = now
            STOCK_LOG.parent.mkdir(parents=True, exist_ok=True)
            with STOCK_LOG.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event) + "\n")
        result = dict(event, previous=previous)
        if kind == "removed" and previous is not None:
            # The count went down: build the alert the loop will speak on its own.
            result["alert"] = drop_line(previous, stable)
            with self._lock:
                self._last_alert = {"time": event["time"], "text": result["alert"]}
        return result

    def snapshot(self) -> dict[str, Any]:
        scan_s = self.scan_seconds()
        with self._lock:
            return {
                "item": get_stock_item(),
                "count": self._count,
                "seeing_now": self._raw_now,
                "last_alert": self._last_alert,
                "scan_seconds": round(scan_s, 2) if scan_s is not None else None,
                "events": list(reversed(self._events[-15:])),
                "updated_at": self._updated,
            }
