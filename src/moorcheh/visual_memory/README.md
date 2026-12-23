# Visual Memory

On-device face recognition, attendance and shelf monitoring for Arduino VENTUNO Q, using Moorcheh Edge.

## Run the application

1. Connect a USB camera to the VENTUNO Q. An audio output device is optional for spoken guidance.
2. Install Visual Memory from the Arduino App Lab Bricks panel.
3. Open the included `visual_memory_demo` example in App Lab and click **Run**.
4. Open the URL printed in the Python console. The application shows the existing Moorcheh Edge activation page when a license is needed.

Use **Enroll** to add people and items, the attendance controls for check-in and check-out, and **Shelf Monitor** to select an enrolled item for counting.

Initial startup needs network access to download dependencies, models and the Edge container. Existing board licenses are reused by the application. Keep personal data and license tokens out of shared exports.

## Use in another app

Import `VisualMemory` from `moorcheh.visual_memory`. Register callbacks and call `start()` after activation. The example supplies the web interface and handles first-run activation. See the repository's `docs/API.md` for the Python interface.
