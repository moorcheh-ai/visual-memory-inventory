"""Face-gated question and confirm flow (Steps 2 and 3 of the demo).

Flow:
1. Ask: needs a recognized, rostered face. Records a clip, transcribes it.
2. Answer: the matching inspection, plus the person's clearance. Spoken aloud.
3. Confirm: only the same person, only when clearance allows it.
   Writes data/override_log.jsonl and sends the confirm signal.
"""

from __future__ import annotations

import json
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from moorcheh.visual_memory._runtime.access_app.actuate import confirm_signal
from moorcheh.visual_memory._runtime.access_app.config import DATA_DIR, RECORD_SECONDS
from moorcheh.visual_memory._runtime.access_app.records import find_person, search_inspections
from moorcheh.visual_memory._runtime.access_app.voice import record_clip, transcribe

OVERRIDE_LOG = DATA_DIR / "override_log.jsonl"


def build_answer(person: dict[str, Any], question: str) -> tuple[str, bool]:
    """Return (spoken answer, can_override)."""
    recs = search_inspections(question)
    if not recs:
        return ("I could not find an inspection record for that aisle.", False)
    rec = recs[0]
    inspector = find_person(rec["inspector"])
    inspector_role = str((inspector or {}).get("role") or "").strip()
    first_name = str(person["name"]).split()[0]
    can_override = bool(person.get("can_override"))
    if can_override:
        clearance = "Your clearance level allows restock overrides. Confirm to update."
    else:
        clearance = "Your clearance level does not allow restock overrides."
    who = f"Welcome, {first_name}"
    role = str(person.get("role") or "").strip()
    if role:
        who = f"{who}, {role}"
    inspected = f"{rec['inspector']} inspected {rec['aisle']}"
    if inspector_role:
        inspected = f"{inspector_role}, {inspected}"
    if rec.get("time"):
        inspected = f"{inspected} at {rec['time']}"
    answer = f"{who}. {inspected}. {clearance}"
    return answer, can_override


def _same_person(a: str | None, b: str | None) -> bool:
    return bool(a) and bool(b) and a.strip().lower() == b.strip().lower()


class Assistant:
    def __init__(self, voice: Any) -> None:
        self._voice = voice
        self._lock = threading.Lock()
        self._busy = False
        self._state = "idle"
        self._message = "Press Ask, then speak your question."
        self._transcript = ""
        self._answer = ""
        self._pending_identity: str | None = None
        self._last_log = ""
        self._updated = time.time()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self._state,
                "busy": self._busy,
                "message": self._message,
                "transcript": self._transcript,
                "answer": self._answer,
                "awaiting_confirm": self._state == "awaiting_confirm",
                "pending_identity": self._pending_identity,
                "last_log": self._last_log,
                "updated_at": self._updated,
            }

    def _set(self, **fields: Any) -> None:
        with self._lock:
            for key, value in fields.items():
                setattr(self, f"_{key}", value)
            self._updated = time.time()

    def ask(self, identity: str | None) -> tuple[bool, str]:
        with self._lock:
            if self._busy:
                return False, "Already listening."
        if not identity:
            msg = "Step in front of the camera so I know who is asking."
            self._set(state="needs_face", message=msg)
            self._voice.say(msg)
            return False, msg
        if find_person(identity) is None:
            msg = "Your face is recognized, but you are not on the shift roster."
            self._set(state="error", message=msg)
            self._voice.say(msg)
            return False, msg
        person = find_person(identity)
        with self._lock:
            self._busy = True
        self._set(
            state="listening",
            message=f"Listening for {RECORD_SECONDS} seconds…",
            transcript="",
            answer="",
            pending_identity=None,
        )
        threading.Thread(
            target=self._run_question,
            args=(identity, person),
            name="assistant-ask",
            daemon=True,
        ).start()
        return True, "Listening."

    def _run_question(self, identity: str, person: dict[str, Any]) -> None:
        try:
            clip = Path(tempfile.gettempdir()) / "visual-memory-ask.wav"
            record_clip(RECORD_SECONDS, clip)
            self._set(state="thinking", message="Transcribing…")
            text = transcribe(clip)
            if not text:
                msg = "I did not catch that. Press Ask and try again."
                self._set(state="error", message=msg)
                self._voice.say(msg)
                return
            answer, can_override = build_answer(person, text)
            self._set(
                state="awaiting_confirm" if can_override else "answered",
                transcript=text,
                answer=answer,
                pending_identity=identity if can_override else None,
                message=(
                    "Say \"Confirm override\" or press Confirm override."
                    if can_override
                    else "No override permission for this person."
                ),
            )
            self._voice.say(answer)
        except Exception as exc:  # noqa: BLE001
            msg = f"Assistant error: {exc}"
            self._set(state="error", message=msg)
            print(f"[assistant] {msg}")
        finally:
            with self._lock:
                self._busy = False

    def confirm(self, identity: str | None) -> tuple[bool, str]:
        with self._lock:
            state = self._state
            pending = self._pending_identity
            transcript = self._transcript
            answer = self._answer
        if state != "awaiting_confirm":
            return False, "Nothing to confirm. Ask a question first."
        if not _same_person(identity, pending):
            return False, "Only the person who asked can confirm this override."

        actuation = confirm_signal()
        entry = {
            "time": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "person": pending,
            "question": transcript,
            "answer": answer,
            "actuation": actuation,
        }
        OVERRIDE_LOG.parent.mkdir(parents=True, exist_ok=True)
        with OVERRIDE_LOG.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

        msg = "Override confirmed. Restock order updated in the log."
        self._set(
            state="confirmed",
            message=msg,
            pending_identity=None,
            last_log=f"{entry['time']} · {actuation}",
        )
        self._voice.say(msg)
        return True, msg
