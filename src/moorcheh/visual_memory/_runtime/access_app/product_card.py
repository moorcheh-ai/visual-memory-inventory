"""Product card: what the camera identified, and the one spoken line for it.

Facts come from the enrolled catalog (data/catalog.json + known_objects/).
The card stays up for PRODUCT_HOLD_S after the item leaves the frame.
The line is spoken when a new item is identified, or when the same item
returns after being out of view for REPEAT_AFTER_S.
"""

from __future__ import annotations

import time
from typing import Any

from moorcheh.visual_memory._runtime.access_app.config import PRODUCT_HOLD_S
from moorcheh.visual_memory._runtime.access_app.inventory_memory import _slug
from moorcheh.visual_memory._runtime.core.retail_guide import load_catalog

REPEAT_AFTER_S = 8.0
CATALOG_TTL_S = 2.0


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())


def product_line(spec: dict[str, str], name: str) -> str:
    """One sentence with every enrolled detail, for Piper."""
    parts = [f"{_clean(spec.get('say') or name)}."]
    sku = _clean(spec.get("sku"))
    if sku:
        parts.append(f"{sku}.")
    shelf = _clean(spec.get("shelf"))
    if shelf:
        parts.append(f"It belongs on {shelf}.")
    description = _clean(spec.get("description"))
    if description:
        parts.append(description)
    count = _clean(spec.get("count"))
    if count:
        parts.append(f"Expected count {count}.")
    restock = _clean(spec.get("restock"))
    if restock:
        parts.append(restock)
    return " ".join(parts)


class ProductTracker:
    def __init__(self) -> None:
        self._key: str | None = None
        self._last_matched = 0.0
        self._view: dict[str, Any] | None = None
        self._catalog: dict[str, dict[str, str]] = {}
        self._catalog_at = 0.0

    def _catalog_now(self, now: float) -> dict[str, dict[str, str]]:
        if now - self._catalog_at > CATALOG_TTL_S:
            self._catalog = load_catalog()
            self._catalog_at = now
        return self._catalog

    def update(
        self,
        hits: list[dict[str, Any]],
        now: float | None = None,
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Return (card or None, line to speak now or None)."""
        now = time.time() if now is None else now
        matched = [
            h
            for h in hits
            if h.get("matched", True)
            and _clean(h.get("name"))
            and _clean(h.get("name")).lower() != "unknown"
        ]
        if matched:
            best = max(matched, key=lambda h: float(h.get("score") or 0.0))
            name = _clean(best.get("name"))
            key = name.lower()
            spec = self._catalog_now(now).get(key, {})
            line = product_line(spec, name)
            speak = None
            if key != self._key or now - self._last_matched > REPEAT_AFTER_S:
                speak = line
            self._key = key
            self._last_matched = now
            score = best.get("score")
            self._view = {
                "name": _clean(spec.get("say") or name),
                "sku": _clean(spec.get("sku")),
                "shelf": _clean(spec.get("shelf")),
                "description": _clean(spec.get("description")),
                "count": _clean(spec.get("count")),
                "restock": _clean(spec.get("restock")),
                "score": round(float(score), 3) if score is not None else None,
                "keyframe": f"/api/inventory/keyframe/{_slug(key)}.jpg",
                "line": line,
                "last_seen": now,
            }
            return self._view, speak

        if self._key and now - self._last_matched > PRODUCT_HOLD_S:
            self._key = None
            self._view = None
        return self._view, None
