# Visual Memory

Arduino App Lab brick for **Ventuno Q**. Visual Memory recognizes enrolled people and items from a USB camera, using two local **Moorcheh Edge** stores.

- Faces → Edge `faces` → check in / check out
- Objects → Edge `objects` → shelf guidance and live count
- Web UI on port `8501`

## App Lab layout

```text
visual-memory-inventory/
  app.yaml
  python/main.py
  python/requirements.txt
  sketch/sketch.ino
  sketch/sketch.yaml
  bricks/visual_memory/
  access_app/
  core/
  known_faces/          # local photos, not committed
  known_objects/        # local photos, not committed
  data/                 # local roster, catalog, logs, not committed
  models/               # YuNet / SFace ONNX, not committed
```

## Run in Arduino App Lab

1. Place the Moorcheh Edge license at `/home/arduino/.moorcheh-edge/license.key`.
2. Download models: `bash ./scripts/download_models.sh` and put `yolov8n.pt` in the app root.
3. Open this folder as an App Lab app and start it. App Lab installs brick requirements and starts the Edge containers from `brick_compose.yaml`.
4. Open the UI on port `8501`.

The brick starts the camera loop and the web UI together. The sketch sets the built-in LED from access grant / deny.

## Local data

GitHub does not store roster, inspections, catalog, photos, or logs. Those stay on the board:

| Path | What it holds |
|------|----------------|
| `data/roster.json` | Uploaded shift roster |
| `data/inspections.json` | Uploaded inspection records |
| `data/catalog.json` | Uploaded item catalog |
| `known_faces/` | Enrolled face photos |
| `known_objects/` | Enrolled item photos |

Upload roster, inspections, or catalog from the Enroll page, or:

```bash
python scripts/load_records.py roster shifts.csv
python scripts/load_records.py inspections inspections.json
python scripts/load_records.py catalog catalog.json
```

Then enroll faces and items. Check-in uses only the uploaded roster.

## Local debug without App Lab

```bash
bash ./start_faces_edge.sh
bash ./start_objects_edge.sh
bash ./start.sh
```

Do not run those Edge scripts and App Lab together. Both use ports `8083` and `8081`.

## Ports

| Port | Service |
|------|---------|
| 8083 | Faces Edge |
| 8081 | Objects Edge |
| 8501 | Visual Memory UI |
