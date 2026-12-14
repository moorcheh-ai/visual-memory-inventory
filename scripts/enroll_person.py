"""Enroll one person from one or more photos into Moorcheh Edge (:8083).

Run from repo root (Edge faces container must be up):
  python scripts/enroll_person.py "Tara" /home/arduino/tara.png
  python scripts/enroll_person.py "Neel" photo1.jpg photo2.jpg

Photos are copied to known_faces/<name>/ and embedded, same as the /enroll page.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from access_app.enroll_service import enroll_person_images


def main() -> int:
    if len(sys.argv) < 3:
        print('Usage: python scripts/enroll_person.py "Name" photo1 [photo2 ...]')
        return 2
    name = sys.argv[1]
    files: list[tuple[str, bytes]] = []
    for arg in sys.argv[2:]:
        path = Path(arg).expanduser()
        if not path.is_file():
            print(f"Not found: {path}")
            return 1
        files.append((path.name, path.read_bytes()))

    result = enroll_person_images(name, files)
    print(f"Name: {result['name']}")
    print(f"Enrolled: {result['enrolled']} of {len(files)} photo(s)")
    for note in result["skipped"]:
        print(f"Skipped: {note}")
    return 0 if result["enrolled"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
