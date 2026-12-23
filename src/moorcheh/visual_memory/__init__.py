"""Visual Memory Custom Brick for Arduino App Lab.

Wraps the on-device face access + object/shelf recognition pipeline powered by
Moorcheh Edge so any App Lab Python script can subscribe to recognition events,
enroll people/items, or attach a web UI / MCU Bridge handler.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

def _ensure_headless_cv2() -> None:
    """Select the DNN-enabled wheel before importing OpenCV in a host app."""
    import hashlib
    import platform
    import tempfile
    import zipfile

    loaded = sys.modules.get("cv2")
    if loaded is not None:
        if getattr(loaded, "__version__", None) != "4.13.0" or not hasattr(loaded, "dnn"):
            raise RuntimeError(
                "Visual Memory requires OpenCV 4.13 with DNN. Import Visual Memory "
                "before importing cv2 in the host app."
            )
        return

    machine = platform.machine().lower()
    if sys.platform != "linux" or machine not in ("aarch64", "x86_64"):
        import cv2
        if cv2.__version__ != "4.13.0" or not hasattr(cv2, "dnn"):
            raise RuntimeError("Visual Memory requires OpenCV 4.13 with DNN.")
        return

    # Match the cache used by the App Lab example. Never uninstall packages
    # from the shared App Lab environment.
    root = Path("/app") if Path("/app").is_dir() else Path.home() / ".local/share/moorcheh-visual-memory"
    cache = root / ".cache" / "visual-memory-opencv"
    target = cache / f"wheel-{sys.implementation.cache_tag}-{machine}-4.13.0.92"
    if not (target / "cv2" / "__init__.py").is_file():
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=cache) as temporary:
            temporary = Path(temporary)
            with urlopen("https://pypi.org/pypi/opencv-python-headless/4.13.0.92/json", timeout=60) as response:
                release = json.load(response)
            wheels = [
                item for item in release["urls"]
                if item["filename"].endswith(f"_{machine}.whl")
                and "-cp37-abi3-" in item["filename"]
                and "manylinux" in item["filename"]
            ]
            if not wheels:
                raise RuntimeError(f"No OpenCV 4.13 Linux wheel for {machine}.")
            wheel = wheels[0]
            archive = temporary / "opencv.whl"
            with urlopen(wheel["url"], timeout=120) as response, archive.open("wb") as output:
                shutil.copyfileobj(response, output)
            with archive.open("rb") as downloaded:
                if hashlib.file_digest(downloaded, "sha256").hexdigest() != wheel["digests"]["sha256"]:
                    raise RuntimeError("OpenCV wheel checksum mismatch.")
            overlay = temporary / "overlay"
            overlay.mkdir()
            with zipfile.ZipFile(archive) as package:
                for entry in package.namelist():
                    path = Path(entry)
                    if path.is_absolute() or ".." in path.parts:
                        raise RuntimeError("Unsafe OpenCV wheel path.")
                package.extractall(overlay)
            if not (overlay / "cv2" / "__init__.py").is_file():
                raise RuntimeError("OpenCV wheel is missing cv2.")
            try:
                overlay.rename(target)
            except OSError:
                if not (target / "cv2" / "__init__.py").is_file():
                    raise

    sys.path.insert(0, str(target))
    import cv2
    if (not Path(cv2.__file__).resolve().is_relative_to(target.resolve())
            or cv2.__version__ != "4.13.0" or not hasattr(cv2, "dnn")):
        raise RuntimeError(f"Visual Memory could not load its DNN-enabled OpenCV: {cv2.__file__}.")


_ensure_headless_cv2()

try:
    from arduino.app_utils import brick
except ImportError:  # pragma: no cover - allows local testing outside App Lab
    class _FallbackBrick:
        def __call__(self, cls: Any) -> Any:
            return cls

        @staticmethod
        def loop(fn: Callable[..., Any]) -> Callable[..., Any]:
            return fn

    brick = _FallbackBrick()  # type: ignore[assignment]

from moorcheh.visual_memory._runtime.access_app.config import (
    BASE_URL,
    FACE_STORE,
    OBJECT_STORE,
    OBJECTS_URL,
)
from moorcheh.visual_memory._runtime.access_app.enroll_service import enroll_person_images, list_known_people
from moorcheh.visual_memory._runtime.access_app.object_enroll import enroll_item_images, list_known_items
from moorcheh.visual_memory._runtime.access_app.recognition_loop import AccessState, RecognitionLoop


def _ensure_edge_store(base_url: str, store_name: str, timeout: float = 3.0) -> bool:
    """Create the Moorcheh Edge store if it does not already exist."""
    url = f"{base_url.rstrip('/')}/stores"
    payload = json.dumps({"name": store_name}).encode("utf-8")
    req = Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"[visual_memory] Store {store_name} creation failed: HTTP {exc.code} {detail}")
        return False
    except (URLError, OSError) as exc:
        print(f"[visual_memory] Store {store_name} creation failed: {exc}")
        return False


def _is_healthy(base_url: str, timeout: float = 2.0) -> bool:
    try:
        with urlopen(f"{base_url.rstrip('/')}/health", timeout=timeout) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except Exception:  # noqa: BLE001
        return False


@brick
class VisualMemory:
    """Managed App Lab Brick for face access and shelf/object visual memory."""

    def __init__(
        self,
        faces_url: str | None = None,
        objects_url: str | None = None,
        face_store: str | None = None,
        object_store: str | None = None,
        poll_interval_s: float = 0.2,
    ) -> None:
        self.faces_url = (faces_url or os.environ.get("MOORCHEH_BASE_URL") or BASE_URL).rstrip("/")
        self.objects_url = (objects_url or os.environ.get("MOORCHEH_OBJECTS_URL") or OBJECTS_URL).rstrip("/")
        self.face_store = (face_store or os.environ.get("MOORCHEH_FACE_STORE") or FACE_STORE).strip() or "faces"
        self.object_store = (object_store or os.environ.get("MOORCHEH_OBJECT_STORE") or OBJECT_STORE).strip() or "objects"
        self._poll_interval_s = poll_interval_s

        self._loop = RecognitionLoop()
        self._cb_lock = threading.Lock()
        self._on_access_change: list[Callable[[bool, str, float | None], None]] = []
        self._on_guidance: list[Callable[[str], None]] = []

        self._last_authorized: bool | None = None
        self._last_label: str = ""
        self._last_guide: str = ""
        self._started = False

    @property
    def recognition_loop(self) -> RecognitionLoop:
        """Underlying RecognitionLoop (can be shared with the FastAPI web UI)."""
        return self._loop

    def on_access_change(self, callback: Callable[[bool, str, float | None], None]) -> None:
        """Register callback(authorized, label, score) fired when access state changes."""
        with self._cb_lock:
            self._on_access_change.append(callback)

    def on_guidance(self, callback: Callable[[str], None]) -> None:
        """Register callback(guide_text) fired when a new shelf guidance line is produced."""
        with self._cb_lock:
            self._on_guidance.append(callback)

    def start(self) -> None:
        """Wait briefly for Moorcheh Edge containers, ensure stores exist, and start recognition."""
        if self._started:
            return
        self._started = True

        from moorcheh.visual_memory._runtime.access_app.license import is_installed, sync_existing_license, wait_for_edge
        from moorcheh.visual_memory._runtime.core.face_embedder import ensure_face_models

        sync_existing_license()
        if not is_installed():
            print("[visual_memory] Waiting for a Moorcheh Edge license.")
            self._started = False
            return

        ensure_face_models()

        # First boot can take longer while App Lab pulls the Edge image.
        if not wait_for_edge(timeout_s=60.0):
            print("[visual_memory] Moorcheh Edge is not healthy yet.")

        deadline = time.monotonic() + 60.0
        while True:
            faces_ready = _ensure_edge_store(self.faces_url, self.face_store)
            objects_ready = _ensure_edge_store(self.objects_url, self.object_store)
            if faces_ready and objects_ready:
                break
            if time.monotonic() >= deadline:
                self._started = False
                raise RuntimeError("Moorcheh Edge stores could not be initialized. Check store creation logs and the store limit.")
            time.sleep(2)
        self._loop.start()

    def stop(self) -> None:
        """Stop the background camera and recognition threads."""
        self._started = False
        self._loop.stop()

    @brick.loop
    def _dispatch_events(self) -> None:
        """Poll state transitions and invoke registered callbacks."""
        state = self._loop.snapshot()

        if state.authorized != self._last_authorized or (
            state.authorized and state.label != self._last_label
        ):
            self._last_authorized = state.authorized
            self._last_label = state.label
            with self._cb_lock:
                callbacks = list(self._on_access_change)
            for cb in callbacks:
                try:
                    cb(state.authorized, state.label, state.score)
                except Exception as exc:  # noqa: BLE001
                    print(f"[visual_memory] on_access_change error: {exc}")

        if state.guide and state.guide != self._last_guide:
            self._last_guide = state.guide
            with self._cb_lock:
                guide_callbacks = list(self._on_guidance)
            for cb in guide_callbacks:
                try:
                    cb(state.guide)
                except Exception as exc:  # noqa: BLE001
                    print(f"[visual_memory] on_guidance error: {exc}")
        elif not state.guide and self._last_guide:
            self._last_guide = ""

        time.sleep(self._poll_interval_s)

    def get_state(self) -> AccessState:
        """Return the latest AccessState snapshot."""
        return self._loop.snapshot()

    def latest_jpeg(self) -> bytes | None:
        """Return the latest annotated MJPEG frame bytes."""
        return self._loop.latest_jpeg()

    def list_people(self) -> list[dict[str, Any]]:
        """List enrolled people."""
        return list_known_people()

    def list_items(self) -> list[dict[str, Any]]:
        """List enrolled shelf items."""
        return list_known_items()

    def enroll_person(
        self,
        name: str,
        files: list[tuple[str, bytes]],
        role: str = "",
        department: str = "",
        shift_end: str = "",
        next_person: str = "",
        can_override: bool = False,
    ) -> dict[str, Any]:
        """Enroll face photos and write the person's roster fields."""
        from moorcheh.visual_memory._runtime.access_app.records import upsert_roster_entry

        result = enroll_person_images(name, files)
        if result.get("enrolled"):
            result["roster"] = upsert_roster_entry(
                result["name"],
                role=role,
                department=department,
                shift_end=shift_end,
                next_person=next_person,
                can_override=can_override,
            )
        return result

    def enroll_item(
        self,
        name: str,
        shelf: str,
        files: list[tuple[str, bytes]],
        description: str = "",
        sku: str = "",
        count: str = "",
        restock: str = "",
    ) -> dict[str, Any]:
        """Enroll product photos into Moorcheh Edge and update data/catalog.json."""
        return enroll_item_images(
            name,
            shelf,
            files,
            description=description,
            sku=sku,
            count=count,
            restock=restock,
        )


__all__ = ["VisualMemory", "AccessState"]
