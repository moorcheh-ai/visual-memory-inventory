"""Mic capture (ALSA arecord) and speech-to-text (faster-whisper, CPU)."""

from __future__ import annotations

import subprocess
from pathlib import Path

from moorcheh.visual_memory._runtime.access_app.config import MIC_DEVICE, WHISPER_MODEL

_model = None


def record_clip(seconds: int, path: Path) -> Path:
    cmd = ["arecord", "-q", "-d", str(int(seconds)), "-f", "S16_LE", "-r", "16000", "-c", "1"]
    if MIC_DEVICE:
        cmd += ["-D", MIC_DEVICE]
    cmd.append(str(path))
    subprocess.run(cmd, check=True, timeout=seconds + 10, capture_output=True, text=True)
    return path


def _whisper():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        _model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
    return _model


def _load_wav(path: Path):
    """Read our own 16 kHz mono 16-bit clip into a float array.

    Passing an array means faster-whisper never calls PyAV (av.open) to decode the file,
    so an old or mismatched PyAV on the board cannot break speech-to-text.
    Returns None if the file is not the expected format.
    """
    import wave

    import numpy as np

    with wave.open(str(path), "rb") as wav:
        if wav.getframerate() != 16000 or wav.getnchannels() != 1 or wav.getsampwidth() != 2:
            return None
        raw = wav.readframes(wav.getnframes())
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe(path: Path) -> str:
    audio = _load_wav(path)
    segments, _info = _whisper().transcribe(
        audio if audio is not None else str(path),
        language="en",
        beam_size=1,
        vad_filter=True,
    )
    return " ".join(segment.text.strip() for segment in segments).strip()
