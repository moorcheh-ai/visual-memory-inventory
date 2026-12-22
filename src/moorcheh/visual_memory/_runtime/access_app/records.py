"""Shift roster and inspection records loaded from uploaded files.

Local files live in data/roster.json and data/inspections.json (gitignored).
Upload JSON or CSV through the enroll page or the /api/records endpoints.
Search uses Moorcheh Edge when it is up, otherwise the uploaded local records.
"""

from __future__ import annotations

import csv
import io
import json
import re
import time
from pathlib import Path
from typing import Any

from moorcheh.visual_memory._runtime.access_app.config import DATA_DIR, RECORDS_STORE, RECORDS_URL

from moorcheh.visual_memory.paths import runtime_root
ROOT = runtime_root()
RECORDS_DIR = DATA_DIR
ROSTER_PATH = DATA_DIR / "roster.json"
INSPECTIONS_PATH = DATA_DIR / "inspections.json"

_WORD = re.compile(r"[a-z0-9]+")
_AISLE = re.compile(r"aisle\s*(\d+)", re.IGNORECASE)
_RETRY_EDGE_S = 30.0
_edge = {"ready": None, "checked_at": 0.0}

_ROSTER_FIELDS = (
    "name",
    "aliases",
    "role",
    "department",
    "shift_end",
    "next_person",
    "can_override",
)
_INSPECTION_FIELDS = ("id", "aisle", "inspector", "time", "date", "note")


def _load_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: Any) -> None:
    RECORDS_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")


def load_roster() -> list[dict[str, Any]]:
    data = _load_json(ROSTER_PATH, [])
    return data if isinstance(data, list) else []


def load_inspections() -> list[dict[str, Any]]:
    data = _load_json(INSPECTIONS_PATH, [])
    return data if isinstance(data, list) else []


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def _as_aliases(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    text = str(value or "").strip()
    if not text:
        return []
    return [part.strip() for part in re.split(r"[|;,]", text) if part.strip()]


def normalize_roster_entry(raw: dict[str, Any]) -> dict[str, Any]:
    name = " ".join(str(raw.get("name") or "").split())
    if not name:
        raise ValueError("Each roster row needs a name")
    return {
        "name": name,
        "aliases": _as_aliases(raw.get("aliases")),
        "role": str(raw.get("role") or "").strip(),
        "department": str(raw.get("department") or "").strip(),
        "shift_end": str(raw.get("shift_end") or raw.get("shift") or "").strip(),
        "next_person": str(raw.get("next_person") or "").strip(),
        "can_override": _as_bool(raw.get("can_override")),
    }


def normalize_inspection(raw: dict[str, Any], index: int) -> dict[str, Any]:
    aisle = str(raw.get("aisle") or "").strip()
    inspector = str(raw.get("inspector") or "").strip()
    if not aisle or not inspector:
        raise ValueError("Each inspection needs aisle and inspector")
    rec_id = str(raw.get("id") or "").strip() or f"insp-{index + 1}"
    return {
        "id": rec_id,
        "aisle": aisle,
        "inspector": inspector,
        "time": str(raw.get("time") or "").strip(),
        "date": str(raw.get("date") or "").strip(),
        "note": str(raw.get("note") or "").strip(),
    }


def _rows_from_upload(raw: bytes, filename: str) -> list[dict[str, Any]]:
    text = raw.decode("utf-8-sig")
    name = (filename or "").lower()
    if name.endswith(".csv"):
        reader = csv.DictReader(io.StringIO(text))
        return [dict(row) for row in reader]
    data = json.loads(text)
    if isinstance(data, dict):
        for key in ("roster", "people", "inspections", "records", "items"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
    if not isinstance(data, list):
        raise ValueError("Upload a JSON array or a CSV with a header row")
    rows = []
    for item in data:
        if not isinstance(item, dict):
            raise ValueError("Each uploaded row must be an object")
        rows.append(item)
    return rows


def save_roster(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    roster = [normalize_roster_entry(item) for item in entries]
    _write_json(ROSTER_PATH, roster)
    return roster


def save_inspections(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    inspections = [normalize_inspection(item, i) for i, item in enumerate(entries)]
    _write_json(INSPECTIONS_PATH, inspections)
    _edge["ready"] = None
    return inspections


def import_roster_bytes(raw: bytes, filename: str) -> list[dict[str, Any]]:
    return save_roster(_rows_from_upload(raw, filename))


def import_inspections_bytes(raw: bytes, filename: str) -> list[dict[str, Any]]:
    return save_inspections(_rows_from_upload(raw, filename))


def upsert_roster_entry(
    name: str,
    role: str = "",
    department: str = "",
    shift_end: str = "",
    next_person: str = "",
    can_override: bool = False,
    aliases: list[str] | None = None,
) -> dict[str, Any]:
    """Add or update a roster entry from enrolled or uploaded fields only."""
    name = " ".join((name or "").split())
    if not name:
        raise ValueError("Name is required")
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
            "role": "",
            "department": "",
            "shift_end": "",
            "next_person": "",
            "can_override": False,
        }
        roster.append(entry)
    if aliases:
        entry["aliases"] = _as_aliases(aliases)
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
    save_roster(roster)
    return entry


def find_person(label: str | None) -> dict[str, Any] | None:
    """Match a face label (enrolled name or first name) to a roster entry."""
    key = " ".join((label or "").lower().split())
    if not key or key == "unknown":
        return None
    for entry in load_roster():
        names = [str(entry.get("name", "")), *entry.get("aliases", [])]
        if any(key == name.lower() for name in names):
            return entry
        first = str(entry.get("name", "")).split()
        if first and key == first[0].lower():
            return entry
    return None


def record_text(rec: dict[str, Any]) -> str:
    parts = [
        f"Inspection of {rec.get('aisle', '')} by {rec.get('inspector', '')}".strip(),
    ]
    if rec.get("time"):
        parts.append(f"at {rec['time']}")
    if rec.get("date"):
        parts.append(f"on {rec['date']}")
    text = " ".join(parts) + "."
    if rec.get("note"):
        text = f"{text} {rec['note']}"
    return text


def _edge_ready() -> bool:
    """Upload inspection records into the Edge `records` store once. Retry later if down."""
    now = time.time()
    if _edge["ready"] is True:
        return True
    if _edge["ready"] is False and now - _edge["checked_at"] < _RETRY_EDGE_S:
        return False
    _edge["checked_at"] = now
    recs = load_inspections()
    if not recs:
        _edge["ready"] = False
        return False
    try:
        from moorcheh_edge import MoorchehEdgeApiClient
        from moorcheh_edge.embeddings import DEFAULT_MODEL, get_embedder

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
        print(f"[records] Edge records store unavailable, using uploaded records: {exc}")
        _edge["ready"] = False
    return bool(_edge["ready"])


def _keyword_rank(question: str, recs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    words = set(_WORD.findall(question.lower()))
    scored = []
    for rec in recs:
        overlap = len(words & set(_WORD.findall(record_text(rec).lower())))
        scored.append((overlap, rec))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [rec for score, rec in scored if score > 0]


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
            print(f"[records] Edge search failed, using uploaded records: {exc}")
    if not ranked:
        ranked = _keyword_rank(question, recs)

    aisle = _AISLE.search(question)
    if aisle:
        wanted = f"aisle {aisle.group(1)}"
        same_aisle = [r for r in ranked if str(r.get("aisle", "")).lower() == wanted]
        if not same_aisle:
            same_aisle = [r for r in recs if str(r.get("aisle", "")).lower() == wanted]
        if same_aisle:
            ranked = same_aisle
    return ranked
