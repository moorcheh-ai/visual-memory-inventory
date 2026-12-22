# Visual Memory

Visual Memory provides on-device face and product recognition, enrollment,
and shelf monitoring using Moorcheh Edge on Arduino VENTUNO Q.

## Requirements

- Arduino App Lab with Community Brick support and a VENTUNO Q
- USB camera, network access for initial dependency and model downloads
- A Moorcheh Edge license from [the activation page](https://moorcheh.ai/products/edge/license)
- Permission to use and store the personal data collected by your application

## Use

Install Visual Memory from the App Lab Bricks panel and add it to an app.
Import `VisualMemory` from `moorcheh.visual_memory`. The included
`visual_memory_demo` example starts the web interface on port 8501 and
handles first-run activation. Install the Brick before running the example.

Open the URL printed in the Python console, paste your license, and save.
The demo starts recognition after activation. Use Enroll to add people and
products, and Shelf Monitor to select and count an enrolled item.

## Python API

Create `VisualMemory()`, register callbacks with `on_access_change` and
`on_guidance`, and call `start()` after license activation. The demo waits
for activation before starting recognition. Call `stop()` to stop recognition.
Use `get_state()`, `latest_jpeg()`, `list_people()`, `list_items()`,
`enroll_person()`, and `enroll_item()` to integrate with your app.

The current Compose configuration uses the working app's file-based license
sync and expects its data directory at
`/home/arduino/ArduinoApps/visual-memory-inventory/data`. Verify this path
on the board before use. Runtime data is stored under `/app` by default.
See the repository's publishing guide for storage and deployment details.
