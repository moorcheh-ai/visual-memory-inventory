# Visual Memory Python API

Import `VisualMemory` from `moorcheh.visual_memory` in an App Lab application with the Brick installed. The included `visual_memory_demo` provides the complete web interface and activation flow.

## Lifecycle

Create `VisualMemory()`, register callbacks, then call `start()` after the Moorcheh Edge license is installed. `stop()` stops the recognition threads. Startup initializes the face and object stores on the shared Edge service.

## Callbacks

- `on_access_change(callback)` calls `callback(authorized, label, score)` when access state changes. The score can be `None`.
- `on_guidance(callback)` calls `callback(guide_text)` when shelf guidance changes.

## Reading state

- `get_state()` returns the latest `AccessState` snapshot.
- `latest_jpeg()` returns the latest annotated JPEG bytes, or `None`.
- `list_people()` and `list_items()` return enrolled entries.

## Enrollment

- `enroll_person(name, files, role="", department="", shift_end="", next_person="", can_override=False)` accepts a list of filename and image-byte pairs.
- `enroll_item(name, shelf, files, description="", sku="", count="", restock="")` accepts the same file format.

Both methods return a result dictionary. Enrollment requires an active Edge license and available stores.

## Configuration

The Brick exposes the Edge service URL, store names, camera index, match thresholds and guidance mode in App Lab. The default face and object stores share one Edge service. The service's `default` store remains available for events.
