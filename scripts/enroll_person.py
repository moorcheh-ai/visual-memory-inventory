"""Enroll one person from one or more photos into Moorcheh Edge (:8083)
and add them to the shift roster so they can Check in / Check out.

Run from repo root (Edge faces container must be up):
  python scripts/enroll_person.py "Majid" known_faces/Majid/Majid-1.png \
      --role "Associate" --department "Aisle 2" --shift-end "5:00 PM" --next-person "Tara Khani"

Photos are copied to known_faces/<name>/ and embedded, same as the /enroll page.
Role fields are optional; they are written to records/roster.json.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from access_app.enroll_service import enroll_person_images
from access_app.records import upsert_roster_entry


def main() -> int:
    parser = argparse.ArgumentParser(description="Enroll a person's face + roster entry")
    parser.add_argument("name", help="Display name, e.g. Majid")
    parser.add_argument("photos", nargs="+", help="One or more photo paths")
    parser.add_argument("--role", default="", help='e.g. "Shift Lead"')
    parser.add_argument("--department", default="", help='e.g. "Aisle 2"')
    parser.add_argument("--shift-end", default="", help='e.g. "5:00 PM"')
    parser.add_argument("--next-person", default="", help='e.g. "Tara Khani"')
    parser.add_argument("--can-override", action="store_true")
    args = parser.parse_args()

    files: list[tuple[str, bytes]] = []
    for arg in args.photos:
        path = Path(arg).expanduser()
        if not path.is_file():
            print(f"Not found: {path}")
            return 1
        files.append((path.name, path.read_bytes()))

    result = enroll_person_images(args.name, files)
    print(f"Name: {result['name']}")
    print(f"Enrolled: {result['enrolled']} of {len(files)} photo(s)")
    for note in result["skipped"]:
        print(f"Skipped: {note}")
    if not result["enrolled"]:
        return 1

    entry = upsert_roster_entry(
        result["name"],
        role=args.role,
        department=args.department,
        shift_end=args.shift_end,
        next_person=args.next_person,
        can_override=args.can_override,
    )
    print(
        f"Roster: {entry['name']} | {entry['role']} | {entry['department']} | "
        f"ends {entry['shift_end']} | next: {entry.get('next_person') or '-'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
