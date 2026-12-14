"""Enroll one item (e.g. essential oils) from photos or a .zip into the objects Edge (:8081).

Run from repo root (objects Edge container must be up):
  python scripts/enroll_item.py "Essential oil" "the wellness shelf" known_objects/Essential-oil.zip
  python scripts/enroll_item.py "Mug" "the drinkware shelf" a.jpg b.jpg --description "ceramic mug"

Photos (or the images inside a zip) are saved under known_objects/<name>/ and embedded,
same as the Add an item form on the /enroll page. Then pick the item on the Shelf page.
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from access_app.object_enroll import enroll_item_images

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def collect(paths: list[str]) -> list[tuple[str, bytes]]:
    files: list[tuple[str, bytes]] = []
    for arg in paths:
        path = Path(arg).expanduser()
        if not path.is_file():
            raise FileNotFoundError(f"Not found: {path}")
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as archive:
                for info in archive.infolist():
                    name = Path(info.filename).name
                    if info.is_dir() or Path(name).suffix.lower() not in IMAGE_EXT:
                        continue
                    files.append((name, archive.read(info)))
        else:
            files.append((path.name, path.read_bytes()))
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description="Enroll an item from photos or a zip")
    parser.add_argument("name", help='Item name, e.g. "Essential oil"')
    parser.add_argument("shelf", help='Shelf it belongs on, e.g. "the wellness shelf"')
    parser.add_argument("photos", nargs="+", help="Image files and/or .zip files of images")
    parser.add_argument("--description", default="")
    parser.add_argument("--sku", default="")
    parser.add_argument("--count", default="")
    parser.add_argument("--restock", default="")
    args = parser.parse_args()

    try:
        files = collect(args.photos)
    except FileNotFoundError as exc:
        print(exc)
        return 1
    if not files:
        print("No images found.")
        return 1

    result = enroll_item_images(
        args.name,
        args.shelf,
        files,
        description=args.description,
        sku=args.sku,
        count=args.count,
        restock=args.restock,
    )
    print(f"Item: {result['name']}  Shelf: {result['shelf']}")
    print(f"Enrolled: {result['enrolled']} of {len(files)} photo(s)")
    for note in result["skipped"]:
        print(f"Skipped: {note}")
    return 0 if result["enrolled"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
