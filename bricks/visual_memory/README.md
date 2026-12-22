# Visual Memory Custom Brick

On-device face recognition and shelf/object recognition for Arduino App Lab on **Ventuno Q**, backed by **Moorcheh Edge**.

## Prerequisites

1. Place your free Moorcheh Edge offline license at `/home/arduino/.moorcheh-edge/license.key` (or set `MOORCHEH_LICENSE_PATH` in the Brick variables in App Lab).
   - Get a free license at [moorcheh.ai/products/edge/license](https://moorcheh.ai/products/edge/license).
2. Download the YuNet / SFace ONNX models once into `models/` using `bash ./scripts/download_models.sh`.
3. Connect a USB webcam (`CAMERA_INDEX=0` by default).

## Usage in `python/main.py`

```python
from arduino.app_utils import App, Bridge
from visual_memory import VisualMemory

vm = VisualMemory()

def handle_access(authorized: bool, label: str, score: float | None) -> None:
    Bridge.call("set_access_state", authorized)

vm.on_access_change(handle_access)
App.run()
```

## Docker Services (`brick_compose.yaml`)

This Brick declares two Moorcheh Edge containers:
- `moorcheh-edge-faces` (`http://moorcheh-edge-faces:8080`, host port `8083`)
- `moorcheh-edge-objects` (`http://moorcheh-edge-objects:8080`, host port `8081`)

If you already run Moorcheh Edge externally on the host via `start_faces_edge.sh` / `start_objects_edge.sh`, set `MOORCHEH_BASE_URL` and `MOORCHEH_OBJECTS_URL` in the Brick variables accordingly.
