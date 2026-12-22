"""Regenerate the standalone Brick runtime from the working application sources."""
from pathlib import Path
import re
import shutil
import subprocess
import textwrap

ROOT = Path(__file__).resolve().parents[1]
BRICK_VERSION = "1.0.0"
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
            if relative == "access_app/static/license.js":
                js = dest.read_text(encoding="utf-8").replace(
                    "if (!res.ok) {", "if (!res.ok || data.ok === false) {"
                ).replace('data.detail || "Could not save the license."', 'data.error || data.detail || "Could not save the license."')
                dest.write_text(js, encoding="utf-8", newline="\n")
            continue
        content = rewrite(source.read_text(encoding="utf-8"))
        content = re.sub(r"ROOT = Path\(__file__\)\.resolve\(\)\.parent\.parent",
                         "from moorcheh.visual_memory.paths import runtime_root\nROOT = runtime_root()", content)
        if name == "access_app" and source.name == "license.py":
            content = content.replace("def save_license(token:", """def _sync_to_edge_service(token: str) -> bool:
    from urllib.request import Request
    endpoint = os.environ.get("MOORCHEH_LICENSE_SYNC_URL", "http://moorcheh-license-init:8099/cgi-bin/license")
    request = Request(endpoint, data=token.encode("utf-8"), method="POST",
                      headers={"Content-Type": "text/plain"})
    try:
        with urlopen(request, timeout=5) as response:
            return 200 <= response.status < 300
    except (URLError, OSError):
        return False


def save_license(token:""")
            content = content.replace("    restarted = restart_edge_containers()", """    synced = _sync_to_edge_service(value)
    if not synced:
        return {"ok": False, "installed": True, "needs_rerun": True,
                "error": "Could not sync the license to the Edge service. Check the service and save again."}
    restarted = restart_edge_containers()""")
            content = content.replace("    return True\n\n\ndef _edge_healthy", "    return _sync_to_edge_service(token)\n\n\ndef _edge_healthy")
        dest.write_text(content, encoding="utf-8", newline="\n")

brick = rewrite((ROOT / "bricks/visual_memory/__init__.py").read_text(encoding="utf-8"))
brick = re.sub(r"# Ensure the App root.*?\n\n\ndef _ensure_headless_cv2", "def _ensure_headless_cv2", brick, flags=re.S)
brick = brick.replace(
    "        sync_existing_license()\n        if not is_installed():",
    "        synced = sync_existing_license()\n        if not synced or not is_installed():",
)
brick = brick.replace(
    "        self._loop.start()\n",
    "        self._loop.start()\n        return True\n",
)
brick = brick.replace(
    "        if self._started:\n            return\n",
    "        if self._started:\n            return True\n",
)
(PKG / "__init__.py").write_text(brick, encoding="utf-8", newline="\n")
example = ROOT / "examples/visual_memory_demo"
(example / "python").mkdir(parents=True, exist_ok=True)
main = rewrite((ROOT / "python/main.py").read_text(encoding="utf-8"))
main = main.replace("from visual_memory import VisualMemory", "from moorcheh.visual_memory import VisualMemory")
main = main.replace("    vm.start()\n", "    while not vm.start():\n        time.sleep(2.0)\n")
main = main.replace("from moorcheh.visual_memory._runtime.access_app import server", "from moorcheh.visual_memory._runtime.access_app import server")
(example / "python/main.py").write_text(main, encoding="utf-8", newline="\n")
shutil.copyfile(ROOT / "python/requirements.txt", example / "python/requirements.txt")
yaml = (ROOT / "app.yaml").read_text(encoding="utf-8").replace("- visual_memory:", "- moorcheh:visual_memory:")
(example / "app.yaml").write_text(yaml, encoding="utf-8", newline="\n")
shutil.copytree(ROOT / "sketch", example / "sketch", dirs_exist_ok=True)

original = (ROOT / "bricks/visual_memory/brick_compose.yaml").read_text(encoding="utf-8")
edge = original[original.index("  moorcheh-edge-faces:"):]
edge = edge.replace(
    "moorcheh/moorcheh-edge:latest",
    "moorcheh/moorcheh-edge:latest@sha256:41d418878cfa76015f8954f08850f73de63658fd285a9744c37105a9b2d9ef6e",
)
service = (ROOT / "scripts/brick_license_service.sh").read_text(encoding="utf-8")
service = textwrap.indent(service.replace("$", "$$"), "        ")
compose = """services:
  moorcheh-license-init:
    image: busybox:latest@sha256:850f8d5ddea5167d5818f023fbbf809d9dcffc9d3c844e597e26b27b401ab7d5
    user: "0:0"
    restart: unless-stopped
    volumes:
      - /home/arduino/.moorcheh-edge:/license
    healthcheck:
      test: ["CMD-SHELL", "test -f /license/license.key && test -x /www/cgi-bin/license"]
      interval: 1s
      timeout: 2s
      retries: 20
    entrypoint:
      - /bin/sh
      - -c
      - |
""" + service + "\n" + edge
(PKG / "brick_compose.yaml").write_text(compose, encoding="utf-8", newline="\n")
shutil.copyfile(ROOT / "bricks/visual_memory/requirements.txt", PKG / "requirements.txt")
config = (ROOT / "bricks/visual_memory/brick_config.yaml").read_text(encoding="utf-8")
config = config.replace("id: visual_memory", """id: moorcheh:visual_memory
version: BRICK_VERSION_PLACEHOLDER
author: Moorcheh AI
author_handle: moorcheh-ai
brick_repo: https://github.com/moorcheh-ai/visual-memory-inventory
license: MIT""", 1)
config = config.replace("BRICK_VERSION_PLACEHOLDER", BRICK_VERSION)
(PKG / "brick_config.yaml").write_text(config, encoding="utf-8", newline="\n")
