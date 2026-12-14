"""List / remove enrolled faces or objects in Moorcheh Edge.

Run from repo root (Edge containers must be up):
  python scripts/remove_enrolled.py faces --list
  python scripts/remove_enrolled.py faces  known_face            # remove one name
  python scripts/remove_enrolled.py objects "Essential oil" --purge-files
  python scripts/remove_enrolled.py faces  --all                 # wipe the whole faces store
  python scripts/remove_enrolled.py objects --all

A name matches the item's label (text) or the folder part of its id (<name>/<file>),
case-insensitive. --purge-files also deletes known_faces/<name> or known_objects/<name>
so a later bulk enroll does not bring it back.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from moorcheh_edge import MoorchehEdgeApiClient

from access_app.config import (
    BASE_URL,
    FACE_STORE,
    KNOWN_FACES_DIR,
    KNOWN_OBJECTS_DIR,
    OBJECT_STORE,
    OBJECTS_URL,
)


def make_client(url: str, store: str) -> MoorchehEdgeApiClient:
    try:
        return MoorchehEdgeApiClient(url, store=store)
    except TypeError:  # older moorcheh-edge without the store argument
        return MoorchehEdgeApiClient(url)


def find_items(node: Any) -> list[dict[str, Any]]:
    """Pull the item dicts (with an 'id') out of whatever shape /export returns."""
    if isinstance(node, list):
        if node and all(isinstance(x, dict) and ("id" in x or "text" in x) for x in node):
            return node
        for x in node:
            found = find_items(x)
            if found:
                return found
    elif isinstance(node, dict):
        for value in node.values():
            found = find_items(value)
            if found:
                return found
    return []


def label_of(item: dict[str, Any]) -> str:
    text = str(item.get("text") or item.get("label") or "").strip()
    return text or str(item.get("id", "?")).split("/")[0]


def main() -> int:
    parser = argparse.ArgumentParser(description="List / remove enrolled faces or objects")
    parser.add_argument("kind", choices=["faces", "objects"])
    parser.add_argument("name", nargs="?", help="Label to remove, e.g. Majid or known_face")
    parser.add_argument("--list", action="store_true", help="Show enrolled labels and counts")
    parser.add_argument("--all", action="store_true", help="Wipe the whole store")
    parser.add_argument("--purge-files", action="store_true", help="Also delete the local photo folder")
    args = parser.parse_args()

    if args.kind == "faces":
        client, folder_root = make_client(BASE_URL, FACE_STORE), KNOWN_FACES_DIR
    else:
        client, folder_root = make_client(OBJECTS_URL, OBJECT_STORE), KNOWN_OBJECTS_DIR

    export = client.export_store()
    items = find_items(export)

    if args.list or (not args.name and not args.all):
        if not items:
            print(f"Export returned no items. Raw keys: {list(export) if isinstance(export, dict) else type(export)}")
        counts = Counter(label_of(i) for i in items)
        print(f"{args.kind} store: {len(items)} item(s)")
        for label, n in sorted(counts.items()):
            print(f"  {label}: {n}")
        return 0

    if args.all:
        print(client.clear_store())
        print(f"Cleared the {args.kind} store ({len(items)} item(s)).")
        if args.purge_files:
            for child in folder_root.iterdir():
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
            print(f"Deleted local folders under {folder_root}")
        return 0

    key = args.name.strip().lower()
    ids = [
        str(i["id"])
        for i in items
        if "id" in i
        and (label_of(i).lower() == key or str(i["id"]).split("/")[0].lower() == key)
    ]
    if not ids and folder_root.is_dir():
        # Export has no ids: rebuild them the way enrolling made them (<name>/<file>).
        for child in folder_root.iterdir():
            if child.is_dir() and child.name.lower() == key:
                ids += [f"{key}/{p.name}" for p in child.iterdir() if p.is_file()]
    if not ids:
        print(f"No {args.kind} entry matches '{args.name}'. Use --list to see labels.")
        return 1
    print(client.delete_items({"ids": ids}))
    print(f"Removed {len(ids)} item(s) for '{args.name}' from the {args.kind} store.")
    if args.purge_files:
        for child in folder_root.iterdir():
            if child.is_dir() and child.name.lower() == key:
                shutil.rmtree(child, ignore_errors=True)
                print(f"Deleted {child}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
