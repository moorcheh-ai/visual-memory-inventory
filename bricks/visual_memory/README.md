# Visual Memory Custom Brick

On-device face recognition, shelf recognition, and shift check-in for Arduino App Lab on **Ventuno Q**, backed by **Moorcheh Edge**.

## Prerequisites

1. Place your Moorcheh Edge offline license at `/home/arduino/.moorcheh-edge/license.key`, or set `MOORCHEH_LICENSE_PATH`.
2. Download YuNet / SFace models with `bash ./scripts/download_models.sh`.
3. Connect a USB webcam (`CAMERA_INDEX=0` by default).

Roster, catalog, and inspection files are local runtime data in `data/`. They are not part of the git repo.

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

- `moorcheh-edge-faces` (`http://moorcheh-edge-faces:8080`, host port `8083`)
- `moorcheh-edge-objects` (`http://moorcheh-edge-objects:8080`, host port `8081`)
