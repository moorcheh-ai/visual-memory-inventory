"""Load roster, inspections, or catalog from a JSON/CSV file.

Run from repo root:
  python scripts/load_records.py roster shifts.csv
  python scripts/load_records.py inspections inspections.json
  python scripts/load_records.py catalog catalog.json
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from access_app.records import import_inspections_bytes, import_roster_bytes
from core.retail_guide import import_catalog_bytes


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in {"roster", "inspections", "catalog"}:
        print("Usage: python scripts/load_records.py roster|inspections|catalog path")
        return 2
    kind, path = sys.argv[1], Path(sys.argv[2]).expanduser()
    if not path.is_file():
        print(f"Not found: {path}")
        return 1
    raw = path.read_bytes()
    if kind == "roster":
        rows = import_roster_bytes(raw, path.name)
        print(f"Roster: {len(rows)} people")
    elif kind == "inspections":
        rows = import_inspections_bytes(raw, path.name)
        print(f"Inspections: {len(rows)} records")
    else:
        catalog = import_catalog_bytes(raw, path.name)
        print(f"Catalog: {len(catalog)} items")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
