"""Spoken stock question on the shelf page. No LLM.

Press Ask, say the question. The clip is transcribed (Whisper). If the words mention
the counted item (any enrolled item) or ask "how many" / "count", the logged count is
spoken. Anything else is ignored: nothing is said.
"""

from __future__ import annotations

import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from moorcheh.visual_memory._runtime.access_app.config import STOCK_RECORD_S
from moorcheh.visual_memory._runtime.access_app.stock import StockCounter, count_phrase, is_stock_question
from moorcheh.visual_memory._runtime.access_app.stock_item import get_stock_item
from moorcheh.visual_memory._runtime.access_app.voice import record_clip, transcribe


class StockAsk:
    def __init__(self, voice: Any, stock: StockCounter) -> None:
        self._voice = voice
        self._stock = stock
        self._lock = threading.Lock()
        self._busy = False
        self._state = "idle"
        self._message = "Press Ask, then say your question."
        self._transcript = ""
        self._answer = ""
        self._updated = time.time()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "state": self._state,
                "busy": self._busy,
                "message": self._message,
                "transcript": self._transcript,
                "answer": self._answer,
                "updated_at": self._updated,
            }

    def _set(self, **fields: Any) -> None:
        with self._lock:
            for key, value in fields.items():
                setattr(self, f"_{key}", value)
            self._updated = time.time()

    def note_answer(self, answer: str) -> None:
        """Show an answer that was spoken without the microphone."""
        self._set(state="answered", transcript="(no microphone)", answer=answer, message="")

    def ask(self) -> tuple[bool, str]:
        with self._lock:
            if self._busy:
                return False, "Already listening."
            self._busy = True
        self._set(
            state="listening",
            message=f"Listening for {STOCK_RECORD_S} seconds...",
            transcript="",
            answer="",
        )
        threading.Thread(target=self._run, name="stock-ask", daemon=True).start()
        return True, "Listening."

    def _run(self) -> None:
        stage = "recording from the microphone"
        try:
            clip = Path(tempfile.gettempdir()) / "shelf-ask.wav"
            record_clip(STOCK_RECORD_S, clip)
            stage = "speech-to-text (Whisper)"
            self._set(state="thinking", message="Transcribing...")
            text = transcribe(clip)
            stage = "answering"
            if not is_stock_question(text):
                # Not about the counted item: stay silent.
                self._set(
                    state="ignored",
                    transcript=text,
                    message=f"Not a question about {get_stock_item().lower()}, so I did not answer."
                    if text
                    else "I did not hear anything.",
                )
                return
            self._stock.wait_settled(self._stock.settle_timeout())
            count = self._stock.count()
            if count is None:
                answer = "I have not counted the shelf yet. Hold on a moment."
            else:
                answer = count_phrase(count)
            self._set(state="answered", transcript=text, answer=answer, message="")
            self._voice.say(answer, force=True)
        except Exception as exc:  # noqa: BLE001
            self._set(state="error", message=f"Failed while {stage}: {exc}")
            print(f"[stock-ask] {exc}")
        finally:
            with self._lock:
                self._busy = False
