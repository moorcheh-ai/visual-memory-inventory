"""Writable runtime storage, separate from the installed Brick source."""
import os
from pathlib import Path

def runtime_root() -> Path:
    override = os.environ.get("VISUAL_MEMORY_DATA_ROOT")
    if override:
        return Path(override).expanduser()
    if Path("/app").is_dir():
        return Path("/app")
    return Path.home() / ".local" / "share" / "moorcheh-visual-memory"
