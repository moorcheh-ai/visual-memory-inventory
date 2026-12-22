"""Slow object pass aligned with Moorcheh-Face live_face_and_objects rules.

YOLO proposes boxes (LiteRT .tflite preferred, Torch .pt fallback).
Naming comes only from Moorcheh objects Edge search.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from moorcheh.visual_memory._runtime.core.retail_guide import load_catalog

# Same skip set spirit as Moorcheh-Face (person / vehicles / furniture).
_SKIP_CLASSES = {
    "person",
    "bicycle",
    "car",
    "motorcycle",
    "airplane",
    "bus",
    "train",
    "truck",
    "boat",
    "traffic light",
    "fire hydrant",
    "stop sign",
    "parking meter",
    "bench",
    "chair",
    "couch",
    "bed",
    "dining table",
    "toilet",
    "tv",
}

MAX_CROP_AREA_FRAC = 0.45
from moorcheh.visual_memory.paths import runtime_root
ROOT = runtime_root()


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter == 0:
        return 0.0
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return inter / float(area_a + area_b - inter)


class ObjectWatch:
    def __init__(
        self,
        match_threshold: float = 0.35,
        fallback_threshold: float = 0.45,
    ) -> None:
        self._match_threshold = match_threshold
        self._fallback_threshold = fallback_threshold
        self._lock = threading.Lock()
        self._frame: np.ndarray | None = None
        self._hits: list[dict[str, Any]] = []
        self._generation = 0
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._yolo: Any = None
        self._yolo_backend: str | None = None
        self._embedder: Any = None
        self._client: Any = None
        self._catalog: dict = {}
        self._catalog_at = 0.0
        self._last_error: str | None = None
        self._scanned_ok = False
        # (box, ghost age) of counted items from the previous scan.
        self._prev_stock: list[tuple[tuple[int, int, int, int], int]] = []

    def ready(self) -> bool:
        """True once a full scan (YOLO + Edge search) has worked and nothing is failing now."""
        with self._lock:
            return self._scanned_ok and self._last_error is None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="object-watch", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def push(self, frame: np.ndarray) -> None:
        with self._lock:
            self._frame = frame

    def hits(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._hits)

    def snapshot(self) -> tuple[list[dict[str, Any]], int]:
        with self._lock:
            return list(self._hits), self._generation

    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    def _run(self) -> None:
        time.sleep(1.5)
        while not self._stop.is_set():
            with self._lock:
                frame = None if self._frame is None else self._frame.copy()
            if frame is None:
                time.sleep(0.2)
                continue
            try:
                found = self._scan(frame)
                with self._lock:
                    self._hits = found
                    self._generation += 1
                    self._last_error = None
            except Exception as exc:  # noqa: BLE001
                msg = str(exc).split("\n")[0]
                print(f"[object-watch] {msg}")
                with self._lock:
                    self._hits = []
                    self._generation += 1
                    self._last_error = msg
            from moorcheh.visual_memory._runtime.access_app.config import OBJECT_SCAN_SLEEP_S

            time.sleep(max(0.05, OBJECT_SCAN_SLEEP_S))

    def _catalog_now(self) -> dict:
        now = time.time()
        if now - self._catalog_at > 2.0:
            self._catalog = load_catalog()
            self._catalog_at = now
        return self._catalog

    def _litert_candidates(self) -> list[Path]:
        from moorcheh.visual_memory._runtime.access_app.config import LITERT_YOLO_MODEL

        paths: list[Path] = []
        if LITERT_YOLO_MODEL:
            paths.append(Path(LITERT_YOLO_MODEL).expanduser())
        paths.extend(
            [
                ROOT / "yolov8n.tflite",
                ROOT / "yolo11n.tflite",
                ROOT / "yolo26n.tflite",
            ]
        )
        return paths

    def _torch_candidates(self) -> list[Path | str]:
        from moorcheh.visual_memory._runtime.access_app.config import TORCH_YOLO_MODEL

        raw = TORCH_YOLO_MODEL
        path = Path(raw).expanduser()
        if path.is_file():
            return [path]
        local = ROOT / raw
        if local.is_file():
            return [local]
        # Ultralytics will download yolov8n.pt when given the bare name.
        return [raw]

    def _load_yolo(self, model_ref: Path | str, backend: str) -> Any:
        from ultralytics import YOLO

        label = str(model_ref)
        print(f"[object-watch] loading YOLO ({backend}): {label}")
        model = YOLO(label)
        self._yolo = model
        self._yolo_backend = backend
        print(f"[object-watch] YOLO ready ({backend})")
        return model

    def _ensure_yolo(self) -> None:
        if self._yolo is not None:
            return

        from moorcheh.visual_memory._runtime.access_app.config import OBJECT_DETECTOR

        mode = OBJECT_DETECTOR
        litert_paths = [p for p in self._litert_candidates() if Path(p).is_file()]
        errors: list[str] = []

        if mode in {"auto", "litert"}:
            if not litert_paths and mode == "litert":
                raise FileNotFoundError(
                    "OBJECT_DETECTOR=litert but no .tflite found. "
                    "Run: python export_yolo_litert.py on x86/Mac, copy yolov8n.tflite here, "
                    "or set LITERT_YOLO_MODEL=/path/to/model.tflite"
                )
            for path in litert_paths:
                try:
                    self._load_yolo(path, "litert")
                    return
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"litert {path}: {exc}")
                    print(f"[object-watch] LiteRT load failed ({path}): {exc}")
            if mode == "litert":
                raise RuntimeError(
                    "LiteRT YOLO failed to load. "
                    + ("; ".join(errors) if errors else "no candidates")
                )

        if mode in {"auto", "torch"}:
            for ref in self._torch_candidates():
                try:
                    self._load_yolo(ref, "torch")
                    if mode == "auto" and litert_paths:
                        print(
                            "[object-watch] note: LiteRT was preferred but failed; "
                            "using Torch .pt fallback"
                        )
                    elif mode == "auto" and not litert_paths:
                        print(
                            "[object-watch] no yolov8n.tflite found — using Torch .pt "
                            "(run python export_yolo_litert.py on x86/Mac to enable LiteRT)"
                        )
                    return
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"torch {ref}: {exc}")
                    print(f"[object-watch] Torch load failed ({ref}): {exc}")

        raise RuntimeError(
            "Could not load any YOLO detector. "
            + ("; ".join(errors) if errors else "no candidates")
        )

    def _ensure_embed(self) -> bool:
        try:
            if self._embedder is None:
                from moorcheh.visual_memory._runtime.core.object_embedder import ObjectEmbedder

                print("[object-watch] loading object embedder …")
                self._embedder = ObjectEmbedder()
            if self._client is None:
                from moorcheh_edge import MoorchehEdgeApiClient

                from moorcheh.visual_memory._runtime.access_app.config import OBJECT_STORE, OBJECTS_URL

                client = MoorchehEdgeApiClient(OBJECTS_URL, store=OBJECT_STORE)
                client.health()
                self._client = client
                print(f"[object-watch] objects Edge OK ({OBJECTS_URL})")
        except Exception as exc:  # noqa: BLE001
            print(f"[object-watch] embed/edge not ready: {exc}")
            return False
        return self._embedder is not None and self._client is not None

    def _search_crop(
        self,
        crop: np.ndarray,
        threshold: float,
        keep: bool = False,
        fallback: bool = False,
    ) -> tuple[str, float]:
        """keep=True: this crop sits where a counted item was last scan. A slightly weaker
        match is still accepted for that item, so a bottle does not flicker in and out
        when its score hovers around the threshold."""
        assert self._embedder is not None
        assert self._client is not None
        emb = self._embedder.embed_image(crop)
        if emb is None:
            return "Unknown", 0.0
        try:
            from moorcheh.visual_memory._runtime.access_app.config import OBJECT_MARGIN as MARGIN
            from moorcheh.visual_memory._runtime.access_app.config import OBJECT_SEARCH_TOP_K

            result = self._client.search(
                {"query": emb, "top_k": OBJECT_SEARCH_TOP_K}
            )
        except Exception as exc:  # noqa: BLE001
            self._client = None
            raise RuntimeError(f"objects search failed: {exc}") from exc
        matches = result.get("results", [])
        if not matches:
            return "Unknown", 0.0
        best = matches[0]
        score = float(best.get("score", 0.0) or 0.0)
        name = best.get("text") or best.get("label") or "Unknown"
        from moorcheh.visual_memory._runtime.access_app.config import (
            STOCK_KEEP_THRESHOLD,
            STOCK_MATCH_THRESHOLD,
        )
        from moorcheh.visual_memory._runtime.access_app.stock_item import get_stock_item

        stock_item = get_stock_item().lower()
        is_stock = bool(stock_item) and str(name).lower() == stock_item
        # The counted item has its own (lower) threshold. Other items use `threshold`.
        # `threshold` is the strict fallback value for the center-crop case, so leave that alone.
        limit = threshold
        if is_stock and not fallback:
            limit = STOCK_MATCH_THRESHOLD
        if keep and is_stock and score >= min(STOCK_KEEP_THRESHOLD, limit):
            return str(name), score
        if score < limit:
            return "Unknown", score
        # Near-ties between DIFFERENT items stay Unknown. Extra photos of the same item
        # (several photos of the same item) are not a tie, so skip matches with the same name.
        best_name = str(name)
        for other in matches[1:]:
            other_name = str(other.get("text") or other.get("label") or "")
            if other_name == best_name:
                continue
            other_score = float(other.get("score", 0.0) or 0.0)
            if score - other_score < MARGIN:
                return "Unknown", score
            break
        return best_name, score

    def _scan(self, frame: np.ndarray) -> list[dict[str, Any]]:
        if not self._ensure_embed():
            self._scanned_ok = False
            return []
        self._ensure_yolo()
        assert self._yolo is not None

        catalog = self._catalog_now()
        h, w = frame.shape[:2]
        frame_area = float(h * w)
        # (x1, y1, x2, y2, proposal_name)
        crops: list[tuple[int, int, int, int, str]] = []

        from moorcheh.visual_memory._runtime.access_app.config import OBJECT_CONF, OBJECT_IMGSZ

        results = self._yolo.predict(
            frame,
            conf=OBJECT_CONF,
            imgsz=OBJECT_IMGSZ,
            verbose=False,
        )
        if results:
            r0 = results[0]
            names = r0.names
            if r0.boxes is not None:
                for box in r0.boxes:
                    cls_id = int(box.cls[0])
                    cname = str(names.get(cls_id, cls_id)).lower()
                    if cname in _SKIP_CLASSES:
                        continue
                    x1, y1, x2, y2 = [int(v) for v in box.xyxy[0].tolist()]
                    x1, y1 = max(0, x1), max(0, y1)
                    x2, y2 = min(w - 1, x2), min(h - 1, y2)
                    bw, bh = x2 - x1, y2 - y1
                    if bw < 20 or bh < 20:
                        continue
                    if (bw * bh) / frame_area > MAX_CROP_AREA_FRAC:
                        continue
                    crops.append((x1, y1, x2, y2, cname))

        used_fallback = False
        if not crops:
            side = min(h, w) // 3
            cx, cy = w // 2, h // 2
            crops.append(
                (
                    max(0, cx - side // 2),
                    max(0, cy - side // 2),
                    min(w - 1, cx + side // 2),
                    min(h - 1, cy + side // 2),
                    "center",
                )
            )
            used_fallback = True

        thr = self._fallback_threshold if used_fallback else self._match_threshold
        from moorcheh.visual_memory._runtime.access_app.config import STOCK_MAX
        from moorcheh.visual_memory._runtime.access_app.stock_item import get_stock_item

        stock_name = get_stock_item()
        stock_key = stock_name.lower() if stock_name else ""
        found: list[dict[str, Any]] = []
        seen: set[str] = set()
        stock_boxes: list[tuple[int, int, int, int]] = []
        for x1, y1, x2, y2, proposal in crops:
            crop = frame[y1:y2, x1:x2]
            if crop.size == 0:
                continue
            was_counted = any(
                _iou((x1, y1, x2, y2), prev) > 0.4 for prev, _age in self._prev_stock
            )
            label, score = self._search_crop(
                crop, threshold=thr, keep=was_counted, fallback=used_fallback
            )
            matched = label != "Unknown"
            # Fallback center crop: only keep a real enrolled match (same as Moorcheh-Face).
            if used_fallback and not matched:
                continue
            if matched:
                key = label.lower()
                if stock_key and key == stock_key:
                    # Counted item: every separate box counts, overlaps do not.
                    if len(stock_boxes) >= STOCK_MAX:
                        continue
                    if any(_iou((x1, y1, x2, y2), b) > 0.5 for b in stock_boxes):
                        continue
                    stock_boxes.append((x1, y1, x2, y2))
                else:
                    if key in seen:
                        continue
                    seen.add(key)
                spec = catalog.get(key, {})
                hit = {
                    "name": str(spec.get("say") or label),
                    "shelf": str(spec.get("shelf") or ""),
                    "description": str(spec.get("description") or ""),
                    "score": score,
                    "matched": True,
                    "box": (x1, y1, x2, y2),
                }
                print(f"[object-watch] match {hit['name']} score={score:.3f}")
            else:
                hit = {
                    "name": "Unknown",
                    "shelf": "",
                    "description": "",
                    "score": score,
                    "matched": False,
                    "proposal": proposal,
                    "box": (x1, y1, x2, y2),
                }
            found.append(hit)
            other = sum(
                1
                for h in found
                if h.get("matched") and str(h["name"]).lower() != stock_key
            )
            if other >= 2:
                break
        # A counted bottle the box detector skipped for ONE scan stays counted (a ghost).
        # If it is missing again the next scan it is really gone.
        from moorcheh.visual_memory._runtime.access_app.config import STOCK_GHOST_SCANS

        next_prev: list[tuple[tuple[int, int, int, int], int]] = [
            (box, 0) for box in stock_boxes
        ]
        for prev_box, age in self._prev_stock:
            if any(_iou(prev_box, b) > 0.4 for b in stock_boxes):
                continue
            if age >= STOCK_GHOST_SCANS or len(next_prev) >= STOCK_MAX:
                continue
            next_prev.append((prev_box, age + 1))
            found.append(
                {
                    "name": stock_name,
                    "shelf": "",
                    "description": "",
                    "score": None,
                    "matched": True,
                    "ghost": True,
                    "box": prev_box,
                }
            )
        self._prev_stock = next_prev
        self._scanned_ok = True
        return found
