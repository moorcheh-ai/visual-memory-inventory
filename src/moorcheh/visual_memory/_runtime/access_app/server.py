"""Visual Memory web app - live access + shelf guidance + onboarding."""

from __future__ import annotations

import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

from moorcheh.visual_memory.paths import runtime_root
ROOT = runtime_root()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import json

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from moorcheh.visual_memory._runtime.access_app.config import BASE_URL, HOST, MATCH_THRESHOLD, PORT
from moorcheh.visual_memory._runtime.access_app.enroll_service import enroll_person_images, list_known_people
from moorcheh.visual_memory._runtime.access_app.object_enroll import enroll_item_images, list_known_items
from moorcheh.visual_memory._runtime.access_app.assistant import Assistant
from moorcheh.visual_memory._runtime.access_app.attendance import Attendance
from moorcheh.visual_memory._runtime.access_app.recognition_loop import RecognitionLoop
from moorcheh.visual_memory._runtime.access_app.stock import count_phrase
from moorcheh.visual_memory._runtime.access_app.stock_ask import StockAsk

STATIC_DIR = Path(__file__).resolve().parent / "static"
loop = RecognitionLoop()
assistant = Assistant(loop.voice)
attendance = Attendance(loop.voice)
stock_ask_flow = StockAsk(loop.voice, loop.stock)
_external_loop = False


def attach_loop(external_loop: RecognitionLoop) -> None:
    """Share an externally managed RecognitionLoop (e.g. from the App Lab Brick)."""
    global loop, assistant, attendance, stock_ask_flow, _external_loop
    loop = external_loop
    assistant = Assistant(loop.voice)
    attendance = Attendance(loop.voice)
    stock_ask_flow = StockAsk(loop.voice, loop.stock)
    _external_loop = True


def _current_identity() -> str | None:
    """The enrolled name in view, only when the face is authorized."""
    state = loop.snapshot()
    if state.authorized and state.label and state.label.lower() != "unknown":
        return state.label
    return None


def _edge_reachable() -> bool:
    """Live check of Moorcheh Edge — independent of camera loop state."""
    try:
        from urllib.request import urlopen

        with urlopen(f"{BASE_URL}/health", timeout=2.0) as resp:
            return 200 <= getattr(resp, "status", 200) < 300
    except Exception:  # noqa: BLE001
        return False


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not _external_loop:
        loop.start()
    yield
    if not _external_loop:
        loop.stop()


app = FastAPI(title="Visual Memory", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _license_page() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "license.html").read_text(encoding="utf-8"))


def _licensed_page(filename: str) -> HTMLResponse:
    from moorcheh.visual_memory._runtime.access_app.license import is_installed

    if not is_installed():
        return _license_page()
    return HTMLResponse((STATIC_DIR / filename).read_text(encoding="utf-8"))


@app.get("/license", response_class=HTMLResponse)
def license_page() -> HTMLResponse:
    return _license_page()


@app.get("/api/license")
def license_status() -> dict:
    from moorcheh.visual_memory._runtime.access_app.license import status as license_status_payload

    return license_status_payload()


@app.post("/api/license")
def license_save(token: str = Form(...)) -> dict:
    from moorcheh.visual_memory._runtime.access_app.license import save_license

    try:
        return save_license(token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/", response_class=HTMLResponse)
@app.get("/checkin", response_class=HTMLResponse)
def checkin_page() -> HTMLResponse:
    return _licensed_page("checkin.html")


@app.get("/shelf", response_class=HTMLResponse)
def shelf_page() -> HTMLResponse:
    return _licensed_page("shelf.html")


@app.get("/legacy", response_class=HTMLResponse)
def legacy_page() -> HTMLResponse:
    """The original single-screen demo. Not linked from the two main pages."""
    return _licensed_page("index.html")


@app.get("/enroll", response_class=HTMLResponse)
def enroll_page() -> HTMLResponse:
    return _licensed_page("enroll.html")


@app.get("/api/health")
def health() -> dict:
    state = loop.snapshot()
    edge_ok = _edge_reachable()
    return {
        "ok": True,
        "edge_url": BASE_URL,
        "match_threshold": MATCH_THRESHOLD,
        "camera_ok": state.camera_ok,
        "camera_backend": state.camera_backend,
        "camera_index": state.camera_index,
        "edge_ok": edge_ok,
        "error": state.error,
    }


@app.get("/api/status")
def status() -> dict:
    state = loop.snapshot()
    edge_ok = _edge_reachable()
    return {
        "authorized": state.authorized,
        "label": state.label,
        "score": state.score,
        "faces": state.faces,
        "message": state.message,
        "guide": state.guide,
        "inventory_alert": state.inventory_alert,
        "inventory": state.inventory,
        "product": state.product,
        "product_seen_ago_s": (
            round(time.time() - float(state.product["last_seen"]), 1)
            if state.product
            else None
        ),
        "threshold": MATCH_THRESHOLD,
        "camera_ok": state.camera_ok,
        "edge_ok": edge_ok,
        "error": None if edge_ok and state.camera_ok else state.error,
        "updated_at": state.updated_at,
    }


@app.get("/api/stream")
def stream(view: str = "faces") -> StreamingResponse:
    boundary = "frame"

    def gen():
        import time

        while True:
            jpeg = loop.latest_jpeg("stock" if view == "stock" else "faces")
            if jpeg:
                yield (
                    b"--" + boundary.encode() + b"\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
                )
            time.sleep(0.05)

    return StreamingResponse(
        gen(),
        media_type=f"multipart/x-mixed-replace; boundary={boundary}",
    )


@app.get("/api/faces")
def faces() -> dict:
    return {"people": list_known_people(), "threshold": MATCH_THRESHOLD}


@app.post("/api/faces/enroll")
async def faces_enroll(
    name: str = Form(...),
    photos: list[UploadFile] = File(...),
    role: str = Form(""),
    department: str = Form(""),
    shift_end: str = Form(""),
    next_person: str = Form(""),
) -> JSONResponse:
    if not photos:
        raise HTTPException(status_code=400, detail="Upload at least one photo")

    files: list[tuple[str, bytes]] = []
    for photo in photos:
        raw = await photo.read()
        if not raw:
            continue
        files.append((photo.filename or "photo.jpg", raw))

    try:
        result = enroll_person_images(name, files)
        if result["enrolled"]:
            from moorcheh.visual_memory._runtime.access_app.records import upsert_roster_entry

            result["roster"] = upsert_roster_entry(
                result["name"],
                role=role.strip(),
                department=department.strip(),
                shift_end=shift_end.strip(),
                next_person=next_person.strip(),
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if result["enrolled"] == 0:
        skipped = "; ".join(result["skipped"][:5]) or "no faces detected"
        raise HTTPException(
            status_code=400,
            detail=f"No faces could be enrolled ({skipped})",
        )

    return JSONResponse(result)


@app.get("/api/attendance")
def attendance_status() -> dict:
    state = loop.snapshot()
    return {
        **attendance.snapshot(_current_identity()),
        "faces": state.faces,
        "authorized": state.authorized,
        "camera_ok": state.camera_ok,
        "edge_ok": _edge_reachable(),
    }


@app.post("/api/attendance/clear")
def attendance_clear() -> dict:
    """Wipe the check in / out history so everyone starts fresh."""
    attendance.clear()
    return {
        **attendance_status(),
        "ok": True,
        "message": "Check in / out history cleared.",
    }


@app.post("/api/attendance/{action}")
def attendance_act(action: str) -> dict:
    ok, message = attendance.act(action, _current_identity())
    return {"ok": ok, "message": message, **attendance.snapshot(_current_identity())}


@app.get("/api/stock")
def stock_status() -> dict:
    state = loop.snapshot()
    return {
        **loop.stock.snapshot(),
        "ask": stock_ask_flow.snapshot(),
        "camera_ok": state.camera_ok,
        "edge_ok": _edge_reachable(),
    }


@app.get("/api/stock/items")
def stock_items() -> dict:
    """Enrolled items that can be counted, and the one being counted now."""
    from moorcheh.visual_memory._runtime.access_app.stock_item import get_stock_item

    names = [item["name"] for item in list_known_items()]
    current = get_stock_item()
    if current and current not in names:
        names.insert(0, current)
    return {"current": current, "items": names}


@app.post("/api/stock/item")
def stock_set_item(name: str = Form(...)) -> dict:
    """Choose which enrolled item the shelf monitor counts."""
    from moorcheh.visual_memory._runtime.access_app.stock_item import set_stock_item

    try:
        set_stock_item(name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, **stock_status()}


@app.post("/api/stock/clear")
def stock_clear() -> dict:
    loop.stock.clear_history()
    return {"ok": True, **loop.stock.snapshot()}


@app.post("/api/stock/ask")
def stock_ask() -> dict:
    """Spoken question: record, transcribe, answer only if it is about the counted item."""
    ok, message = stock_ask_flow.ask()
    return {"ok": ok, "message": message, **stock_ask_flow.snapshot()}


@app.post("/api/stock/say")
def stock_say() -> dict:
    """No-microphone fallback: speak the count right away. No LLM, no records search."""
    loop.stock.wait_settled(loop.stock.settle_timeout())
    count = loop.stock.count()
    msg = (
        "I have not counted the shelf yet. Hold on a moment."
        if count is None
        else count_phrase(count)
    )
    stock_ask_flow.note_answer(msg)
    loop.voice.say(msg, force=True)
    return {"ok": count is not None, "message": msg, **loop.stock.snapshot()}

@app.get("/api/assistant")
def assistant_status() -> dict:
    return assistant.snapshot()


@app.post("/api/assistant/ask")
def assistant_ask() -> dict:
    ok, message = assistant.ask(_current_identity())
    return {"ok": ok, "message": message, **assistant.snapshot()}


@app.post("/api/assistant/confirm")
def assistant_confirm() -> dict:
    ok, message = assistant.confirm(_current_identity())
    return {"ok": ok, "message": message, **assistant.snapshot()}


@app.get("/api/inventory")
def inventory() -> dict:
    state = loop.snapshot()
    return state.inventory or {"present": [], "alert": None}


@app.get("/api/inventory/keyframe/{name}")
def inventory_keyframe(name: str) -> FileResponse:
    from moorcheh.visual_memory._runtime.access_app.inventory_memory import KEYFRAME_DIR

    safe = Path(name).name
    if not safe.lower().endswith(".jpg") or safe != name:
        raise HTTPException(status_code=404, detail="No keyframe yet")
    path = (KEYFRAME_DIR / safe).resolve()
    if KEYFRAME_DIR.resolve() not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="No keyframe yet")
    return FileResponse(path, media_type="image/jpeg")


@app.get("/api/records/roster")
def records_roster() -> dict:
    from moorcheh.visual_memory._runtime.access_app.records import load_roster

    return {"roster": load_roster()}


@app.post("/api/records/roster")
async def records_roster_upload(file: UploadFile = File(...)) -> dict:
    from moorcheh.visual_memory._runtime.access_app.records import import_roster_bytes

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Upload a roster JSON or CSV file")
    try:
        roster = import_roster_bytes(raw, file.filename or "roster.json")
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "count": len(roster), "roster": roster}


@app.get("/api/records/inspections")
def records_inspections() -> dict:
    from moorcheh.visual_memory._runtime.access_app.records import load_inspections

    return {"inspections": load_inspections()}


@app.post("/api/records/inspections")
async def records_inspections_upload(file: UploadFile = File(...)) -> dict:
    from moorcheh.visual_memory._runtime.access_app.records import import_inspections_bytes

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Upload an inspections JSON or CSV file")
    try:
        inspections = import_inspections_bytes(raw, file.filename or "inspections.json")
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "count": len(inspections), "inspections": inspections}


@app.post("/api/records/catalog")
async def records_catalog_upload(file: UploadFile = File(...)) -> dict:
    from moorcheh.visual_memory._runtime.core.retail_guide import import_catalog_bytes

    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Upload a catalog JSON or CSV file")
    try:
        catalog = import_catalog_bytes(raw, file.filename or "catalog.json")
    except (ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "count": len(catalog), "catalog": catalog}


@app.get("/api/objects")
def objects() -> dict:
    return {"items": list_known_items()}


@app.post("/api/objects/enroll")
async def objects_enroll(
    name: str = Form(...),
    shelf: str = Form(...),
    photos: list[UploadFile] = File(...),
    description: str = Form(""),
    sku: str = Form(""),
    count: str = Form(""),
    restock: str = Form(""),
) -> JSONResponse:
    if not photos:
        raise HTTPException(status_code=400, detail="Upload at least one photo")

    files: list[tuple[str, bytes]] = []
    for photo in photos:
        raw = await photo.read()
        if not raw:
            continue
        files.append((photo.filename or "photo.jpg", raw))

    try:
        result = enroll_item_images(
            name,
            shelf,
            files,
            description=description,
            sku=sku,
            count=count,
            restock=restock,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if result["enrolled"] == 0:
        skipped = "; ".join(result["skipped"][:5]) or "no photo could be embedded"
        raise HTTPException(
            status_code=400,
            detail=f"No item photos could be enrolled ({skipped})",
        )

    return JSONResponse(result)


def main() -> None:
    import uvicorn

    uvicorn.run(
        "moorcheh.visual_memory._runtime.access_app.server:app",
        host=HOST,
        port=PORT,
        reload=False,
    )


if __name__ == "__main__":
    main()
