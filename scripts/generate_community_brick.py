"""Regenerate the standalone Brick runtime from the working application sources."""
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]
BRICK_VERSION = "1.0.1"
PKG = ROOT / "src/moorcheh/visual_memory"
RUNTIME = PKG / "_runtime"
RUNTIME.mkdir(parents=True, exist_ok=True)
(RUNTIME / "__init__.py").write_text("", encoding="utf-8")

def rewrite(text):
    return re.sub(r"\b(access_app|core)(?=\.|\s+import\b)", r"moorcheh.visual_memory._runtime.\1", text)

tracked = subprocess.check_output(
    ["git", "ls-files", "-z", "--", "access_app", "core"], cwd=ROOT
).decode().split("\0")
for name in ("access_app", "core"):
    target = RUNTIME / name
    target.mkdir(parents=True, exist_ok=True)
    for relative in tracked:
        if not relative.startswith(name + "/"):
            continue
        source = ROOT / relative
        if not source.is_file() or "__pycache__" in source.parts or source.suffix == ".pyc":
            continue
        dest = target / source.relative_to(ROOT / name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix != ".py":
            shutil.copyfile(source, dest)
            if source.suffix == ".css":
                dest.write_text(dest.read_text(encoding="utf-8").rstrip() + "\n", encoding="utf-8", newline="\n")
            continue
        content = rewrite(source.read_text(encoding="utf-8"))
        content = re.sub(r"ROOT = Path\(__file__\)\.resolve\(\)\.parent\.parent",
                         "from moorcheh.visual_memory.paths import runtime_root\nROOT = runtime_root()", content)
        dest.write_text(content, encoding="utf-8", newline="\n")

brick = rewrite((ROOT / "bricks/visual_memory/__init__.py").read_text(encoding="utf-8"))
brick = re.sub(r"# Ensure the App root.*?\n\n\ndef _ensure_headless_cv2", "def _ensure_headless_cv2", brick, flags=re.S)
(PKG / "__init__.py").write_text(brick, encoding="utf-8", newline="\n")
example = ROOT / "examples/visual_memory_demo"
(example / "python").mkdir(parents=True, exist_ok=True)
main = rewrite((ROOT / "python/main.py").read_text(encoding="utf-8"))
main = main.replace("from visual_memory import VisualMemory", "from moorcheh.visual_memory import VisualMemory")
(example / "python/main.py").write_text(main, encoding="utf-8", newline="\n")
shutil.copyfile(ROOT / "python/requirements.txt", example / "python/requirements.txt")
yaml = (ROOT / "app.yaml").read_text(encoding="utf-8").replace("- visual_memory:", "- moorcheh:visual_memory:")
yaml = yaml.replace("name: Visual Memory\n", "name: Visual Memory Inventory\n", 1)
(example / "app.yaml").write_text(yaml, encoding="utf-8", newline="\n")
shutil.copytree(ROOT / "sketch", example / "sketch", dirs_exist_ok=True)

original = (ROOT / "bricks/visual_memory/brick_compose.yaml").read_text(encoding="utf-8")
compose = original.replace(
    "moorcheh/moorcheh-edge:latest",
    "moorcheh/moorcheh-edge:latest@sha256:41d418878cfa76015f8954f08850f73de63658fd285a9744c37105a9b2d9ef6e",
)
compose = compose.replace("image: busybox:latest", "image: busybox:latest@sha256:850f8d5ddea5167d5818f023fbbf809d9dcffc9d3c844e597e26b27b401ab7d5")
compose = compose.replace("          rm -rf /license/license.key", '          echo "License path is a directory; move it aside before starting." >&2\n          exit 1')
(PKG / "brick_compose.yaml").write_text(compose, encoding="utf-8", newline="\n")
shutil.copyfile(ROOT / "bricks/visual_memory/requirements.txt", PKG / "requirements.txt")
config = (ROOT / "bricks/visual_memory/brick_config.yaml").read_text(encoding="utf-8")
config = config.replace("id: visual_memory", """id: moorcheh:visual_memory
version: BRICK_VERSION_PLACEHOLDER
author: Moorcheh AI
author_handle: Neelpatel1604
brick_repo: https://github.com/moorcheh-ai/visual-memory-inventory
license: MIT""", 1)
config = config.replace("BRICK_VERSION_PLACEHOLDER", BRICK_VERSION)
(PKG / "brick_config.yaml").write_text(config, encoding="utf-8", newline="\n")
