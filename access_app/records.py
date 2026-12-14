"""Demo shift roster and inspection records.

Records live in records/*.json (demo data, labeled as such in the UI).
Search runs through Moorcheh Edge text store `records` when it is up.
If Edge is down, a keyword search over the same records is used instead.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Any

from access_app.config import RECORDS_STORE, RECORDS_URL

ROOT = Path(__file__).resolve().parent.parent
RECORDS_DIR = ROOT / "records"
ROSTER_PATH = RECORDS_DIR / "roster.json"
INSPECTIONS_PATH = RECORDS_DIR / "inspections.json"

_WORD = re.compile(r"[a-z0-9]+")
_AISLE = re.compile(r"aisle\s*(\d+)", re.IGNORECASE)
_RETRY_EDGE_S = 30.0
_edge = {"ready": None, "checked_at": 0.0}


def _load_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_roster() -> list[dict[str, Any]]:
    return _load_json(ROSTER_PATH, [])


def upsert_roster_entry(
    name: str,
    role: str = "",
    department: str = "",
    shift_end: str = "",
    next_person: str = "",
    can_override: bool = False,
) -> dict[str, Any]:
    """Add or update a roster entry so a newly enrolled face can check in / out.

    Matches an existing entry by name or alias (case-insensitive). Empty fields
    keep the existing value (or a sensible default for a new entry).
    """
    name = " ".join((name or "").split())
    roster = load_roster()
    key = name.lower()
    entry: dict[str, Any] | None = None
    for item in roster:
        names = [str(item.get("name", "")), *item.get("aliases", [])]
        if any(key == n.lower() for n in names):
            entry = item
            break
    if entry is None:
        entry = {
            "name": name,
            "aliases": [],
            "role": "Associate",
            "can_override": False,
            "department": "the sales floor",
            "shift_end": "5:00 PM",
            "next_person": "",
        }
        roster.append(entry)
    if role:
        entry["role"] = role
    if department:
        entry["department"] = department
    if shift_end:
        entry["shift_end"] = shift_end
    if next_person:
        entry["next_person"] = next_person
    if can_override:
        entry["can_override"] = True
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    ROSTER_PATH.write_text(
        json.dumps(roster, indent=4, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return entry


def upsert_roster_entry(
    name: str,
    role: str = "",
    department: str = "",
    shift_end: str = "",
    next_person: str = "",
    can_override: bool = False,
) -> dict[str, Any]:
    """Add or update a roster entry so a newly enrolled face can check in / out.

    Matches an existing entry by name or alias (case-insensitive). Empty fields
    keep the existing value (or a sensible default for a new entry).
    """
    name = " ".join((name or "").split())
    roster = load_roster()
    key = name.lower()
    entry: dict[str, Any] | None = None
    for item in roster:
        names = [str(item.get("name", "")), *item.get("aliases", [])]
        if any(key == n.lower() for n in names):
            entry = item
            break
    if entry is None:
        entry = {
            "name": name,
            "aliases": [],
            "role": "Associate",
            "can_override": False,
            "department": "the sales floor",
            "shift_end": "5:00 PM",
            "next_person": "",
        }
        roster.append(entry)
    if role:
        entry["role"] = role
    if department:
        entry["department"] = department
    if shift_end:
        entry["shift_end"] = shift_end
    if next_person:
        entry["next_person"] = next_person
    if can_override:
        entry["can_override"] = True
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    ROSTER_PATH.write_text(
        json.dumps(roster, indent=4, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return entry


def load_inspections() -> list[dict[str, Any]]:
    return _load_json(INSPECTIONS_PATH, [])


def find_person(label: str | None) -> dict[str, Any] | None:
    """Match a face label (enrolled name or first name) to a roster entry."""
    key = " ".join((label or "").lower().split())
    if not key or key == "unknown":
        return None
    for entry in load_roster():
        names = [str(entry.get("name", "")), *entry.get("aliases", [])]
        if any(key == name.lower() for name in names):
            return entry
    return None


def record_text(rec: dict[str, Any]) -> str:
    return (
        f"Inspection of {rec['aisle']} by {rec['inspector']} at {rec['time']} "
        f"on {rec['date']}. {rec['note']}"
    )


def _edge_ready() -> bool:
    """Upload inspection records into the Edge `records` store once. Retry later if down."""
    now = time.time()
    if _edge["ready"] is True:
        return True
    if _edge["ready"] is False and now - _edge["checked_at"] < _RETRY_EDGE_S:
        return False
    _edge["checked_at"] = now
    try:
        from moorcheh_edge import MoorchehEdgeApiClient
        from moorcheh_edge.embeddings import DEFAULT_MODEL, get_embedder

        recs = load_inspections()
        client = MoorchehEdgeApiClient(RECORDS_URL, store=RECORDS_STORE)
        client.health()
        texts = [record_text(r) for r in recs]
        ids = [str(r["id"]) for r in recs]
        vectors = get_embedder().embed_documents(texts, item_ids=ids)
        items = [
            {"id": i, "text": t, "vector": v}
            for i, t, v in zip(ids, texts, vectors, strict=True)
        ]
        client.upload(
            {"store_mode": "text", "embedding_model": DEFAULT_MODEL, "items": items}
        )
        _edge["ready"] = True
    except Exception as exc:  # noqa: BLE001
        print(f"[records] Edge records store unavailable, using local search: {exc}")
        _edge["ready"] = False
    return bool(_edge["ready"])


def _keyword_rank(question: str, recs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    words = set(_WORD.findall(question.lower()))
    scored = []
    for rec in recs:
        overlap = len(words & set(_WORD.findall(record_text(rec).lower())))
        scored.append((overlap, rec))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [rec for score, rec in scored if score > 0] or recs


def search_inspections(question: str, top_k: int = 3) -> list[dict[str, Any]]:
    """Best-matching inspection records for a question, most relevant first."""
    recs = load_inspections()
    if not recs:
        return []
    ranked: list[dict[str, Any]] = []
    if _edge_ready():
        try:
            from moorcheh_edge import MoorchehEdgeApiClient
            from moorcheh_edge.embeddings import get_embedder

            client = MoorchehEdgeApiClient(RECORDS_URL, store=RECORDS_STORE)
            vector = get_embedder().embed_query(question)
            hits = client.search({"query": vector, "top_k": top_k}).get("results", [])
            by_id = {str(r["id"]): r for r in recs}
            by_text = {record_text(r): r for r in recs}
            for hit in hits:
                rec = by_id.get(str(hit.get("id"))) or by_text.get(str(hit.get("text")))
                if rec and rec not in ranked:
                    ranked.append(rec)
        except Exception as exc:  # noqa: BLE001
            print(f"[records] Edge search failed, using local search: {exc}")
    if not ranked:
        ranked = _keyword_rank(question, recs)

    aisle = _AISLE.search(question)
    if aisle:
        wanted = f"aisle {aisle.group(1)}"
        same_aisle = [r for r in ranked if r["aisle"].lower() == wanted]
        if not same_aisle:
            same_aisle = [r for r in recs if r["aisle"].lower() == wanted]
        if same_aisle:
            ranked = same_aisle
    return ranked
