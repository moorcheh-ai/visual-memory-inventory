"""Face-gated check in / check out (demo).

A recognized, rostered person presses Check in or Check out. The shift details
(department, shift end, next person) come from records/roster.json demo data.
No time-window rules and no late/early marking in this demo.
Every action is appended to attendance_log.jsonl.
"""

from __future__ import annotations

import json
import threading
import time
from typing import Any

from access_app.records import ROOT, find_person

ATTENDANCE_LOG = ROOT / "attendance_log.jsonl"


def _first_name(person: dict[str, Any]) -> str:
    return str(person["name"]).split()[0]


def checkin_line(person: dict[str, Any]) -> str:
    department = person.get("department") or "your assigned area"
    parts = [
        f"Welcome, {_first_name(person)}, you will be handling {department}.",
    ]
    shift_end = person.get("shift_end")
    next_name = person.get("next_person")
    if shift_end and next_name:
        parts.append(
            f"Your shift ends at {shift_end} and {next_name} will take it from there."
        )
    elif shift_end:
        parts.append(f"Your shift ends at {shift_end}.")
    return " ".join(parts)


def checkout_line(person: dict[str, Any]) -> str:
    return f"Goodbye, {_first_name(person)}. You are checked out. Thank you for your shift."


class Attendance:
    def __init__(self, voice: Any) -> None:
        self._voice = voice
        self._lock = threading.Lock()
        self._events: list[dict[str, Any]] = self._load()

    @staticmethod
    def _load() -> list[dict[str, Any]]:
        if not ATTENDANCE_LOG.is_file():
            return []
        events: list[dict[str, Any]] = []
        for line in ATTENDANCE_LOG.read_text(encoding="utf-8").splitlines():
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
        return events

    def clear(self) -> None:
        """Wipe all check in / out history. Everyone is 'out' again."""
        with self._lock:
            self._events = []
            ATTENDANCE_LOG.write_text("", encoding="utf-8")

    def _status_of(self, name: str) -> str:
        """'in' or 'out', from the person's latest event."""
        for event in reversed(self._events):
            if event["person"] == name:
                return "in" if event["action"] == "checkin" else "out"
        return "out"

    def snapshot(self, identity: str | None) -> dict[str, Any]:
        person = find_person(identity)
        with self._lock:
            status = self._status_of(person["name"]) if person else None
            recent = list(reversed(self._events[-12:]))
        return {
            "identity": identity,
            "person": (
                {
                    "name": person["name"],
                    "role": person.get("role", ""),
                    "department": person.get("department", ""),
                    "shift_end": person.get("shift_end", ""),
                    "next_person": person.get("next_person", ""),
                }
                if person
                else None
            ),
            "status": status,
            "recent": recent,
        }

    def act(self, action: str, identity: str | None) -> tuple[bool, str]:
        if action not in {"checkin", "checkout"}:
            return False, "Unknown action."
        if not identity:
            msg = "Step in front of the camera so I can recognize you."
            self._voice.say(msg, force=True)
            return False, msg
        person = find_person(identity)
        if person is None:
            msg = "Your face is recognized, but you are not on the shift roster."
            self._voice.say(msg, force=True)
            return False, msg

        name = str(person["name"])
        with self._lock:
            status = self._status_of(name)
            if action == "checkin" and status == "in":
                msg = f"{_first_name(person)}, you are already checked in."
                spoken = msg
                ok = False
            elif action == "checkout" and status == "out":
                msg = f"{_first_name(person)}, you are not checked in."
                spoken = msg
                ok = False
            else:
                spoken = checkin_line(person) if action == "checkin" else checkout_line(person)
                msg = spoken
                ok = True
                event = {
                    "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "person": name,
                    "role": person.get("role", ""),
                    "action": action,
                }
                self._events.append(event)
                with ATTENDANCE_LOG.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(event) + "\n")
        self._voice.say(spoken, force=True)
        return ok, msg
