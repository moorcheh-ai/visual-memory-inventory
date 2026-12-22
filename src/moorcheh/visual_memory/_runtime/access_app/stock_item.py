"""Which enrolled item the shelf monitor counts (not hardcoded to juice).

There is no built-in item. STOCK_ITEM may set one at boot; otherwise the shelf page
(or POST /api/stock/item) must choose an enrolled item. The choice is remembered
in data/stock_item.json across restarts.
"""

from __future__ import annotations

import json
import re
import threading

from moorcheh.visual_memory._runtime.access_app.config import DATA_DIR, STOCK_ITEM as DEFAULT_ITEM

STATE_PATH = DATA_DIR / "stock_item.json"

_lock = threading.Lock()
_current: str | None = None

# Spoken words that mean "how many are on the shelf" even without naming the item.
GENERIC_WORDS = {"count", "stock", "many", "left", "remaining", "inventory", "shelf"}


def _load() -> str:
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        name = str(data.get("item") or "").strip()
        if name:
            return name
    except (OSError, ValueError):
        pass
    return DEFAULT_ITEM


def get_stock_item() -> str:
    global _current
    with _lock:
        if _current is None:
            _current = _load()
        return _current


def set_stock_item(name: str) -> str:
    global _current
    name = " ".join((name or "").split())
    if not name:
        raise ValueError("Item name is required")
    with _lock:
        _current = name
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(json.dumps({"item": name}) + "\n", encoding="utf-8")
    return name


def stem(word: str) -> str:
    word = word.lower()
    if len(word) > 3 and word.endswith("es"):
        return word[:-2]
    if len(word) > 2 and word.endswith("s"):
        return word[:-1]
    return word


def item_words(name: str | None = None) -> set[str]:
    """Stemmed words of the counted item name, e.g. 'Essential oil' -> {'essential', 'oil'}."""
    name = name if name is not None else get_stock_item()
    return {stem(w) for w in re.findall(r"[A-Za-z0-9]+", name)}


def plural(noun: str) -> str:
    noun = noun.strip()
    if noun.lower().endswith(("s", "x", "ch", "sh")):
        return noun + "es"
    return noun + "s"
