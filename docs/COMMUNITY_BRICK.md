# Visual Memory Community Brick

The original App Lab application remains in the repository root. The standalone
Brick lives in `src/moorcheh/visual_memory/`. The demo in
`examples/visual_memory_demo/` uses the namespaced Brick.

## Development

Edit the original `access_app/`, `core/`, and `bricks/visual_memory/` sources
for shared behavior, then run `python scripts/generate_community_brick.py`.
The generator copies tracked application files, rewrites package imports, and
pins the Compose images. The original application sources matched
`visual-memory-inventory.zip` when this package was prepared. Commit the
generated files alongside their sources.

The packaged runtime stores writable state under `/app` when available.
Set `VISUAL_MEMORY_DATA_ROOT` to override this location. The license init
service reuses `/home/arduino/.moorcheh-edge/license.key` when present and
copies it to the app's `data/.moorcheh-edge-license` on startup. A new
activation is synchronized back to the shared file. The web UI uses port 8501.

The Compose bind uses `COMPOSE_PROJECT_NAME` to select
`/home/arduino/ArduinoApps/<project-name>/data`. Docker Compose exposes the
project name for interpolation. Verify on the board that App Lab's project
name matches the imported app directory. Stop older copies of the app
before testing to avoid competing license synchronizers.

The shared license takes precedence at startup if the app copy differs.
Back up any intentionally different app license before starting the updated
app. Tokens must remain on the board and outside exported ZIPs.

## Before release

1. Confirm Moorcheh owns the code and approves the proposed MIT license in
   `LICENSE` and `brick_config.yaml`. Confirm distribution rights and the
   separate terms for Moorcheh Edge, models, and dependencies. Registry Bricks
   must be fully open source under an OSI-approved license. Ask Arduino about
   eligibility if the Edge service is proprietary.
2. Verify `brick_repo` points to the public repository that will host the
   release. The configured URL is the existing visual-memory-inventory repo.
3. Verify the app-data bind on VENTUNO Q, then test a fresh
   app with the Brick, a USB camera, and no license.
   Open port 8501, obtain and save a license, then verify recognition, enrollment,
   shelf monitoring, restart persistence, and use from an app with a different
   name. Test existing-license reuse and failed network activation as well.
4. Review the generated package for secrets and personal data. Runtime records,
   photos, and license tokens must stay out of Git.
5. Confirm the target board can resolve the Python requirements and pull the
   pinned ARM64 images. The image digests are resolved from the current
   `latest` manifests; update them deliberately when releasing a new version.

## Release and submit

The workflow in `.github/workflows/release.yml` is Arduino's release template.
It runs when a GitHub release is published, validates the package, attaches a
Brick ZIP, and adds a prefilled submission link to the release notes.
After the checks above, set `BRICK_VERSION` in
`scripts/generate_community_brick.py`, regenerate, and merge the changes.
Publish a GitHub release with the exact version tag, such as `1.0.0`.

Open the link in the release notes, review the checklist, and create the
submission issue in the [Arduino Brick Registry](https://github.com/arduino/arduino-brick-registry).
Accept the contributor agreement when prompted. Arduino performs automated
checks and a limited review. Keep the release ZIP unchanged and available.
Once listed, users can install Visual Memory from App Lab's Bricks panel.

## Build a local App Lab test ZIP

To preserve the known-working export exactly, run

```powershell
python scripts/package_app_lab_test.py --baseline "$HOME/Downloads/Edge AI/visual-memory-inventory.zip"
```

This creates `dist/visual-memory-inventory-baseline.zip` with identical
contents. The export includes example face and product images. Review them
before sharing the archive publicly.

The source-built test ZIP uses the app-local ID `visual_memory`. The
namespaced ID `moorcheh:visual_memory` is for the published registry Brick
and requires a registry installation.

From the repository root, run

```powershell
python scripts/package_app_lab_test.py
```

Import `dist/visual-memory-community-local-test.zip` through **Apps → Create New App →
Import App → Import from Computer**. Keep the ZIP intact. This test package
embeds the Brick in the app, so registry approval is unnecessary.
Connect the VENTUNO Q and USB camera, then click **Run**. Open the URL printed
in the Python console and complete Moorcheh Edge activation.

The generated ZIP excludes runtime records and license tokens. It requires
network access for dependencies and model downloads. The test package has
not been verified on a physical board.

## Complete application distribution

For users who want the full UI, export the original working application from
App Lab as a ZIP and attach it to a separate release. The registry ZIP is a
reusable Brick package. The demo app references the published Brick and requires
its installation through App Lab. The demo starts the license UI and shares
the recognition loop with it.

See [Arduino's publishing guide](https://github.com/arduino/arduino-brick-registry#share-your-brick)
and [Custom Brick documentation](https://docs.arduino.cc/software/app-lab/bricks/custom-bricks/).

## Shared Edge service

The app uses one `moorcheh-edge` service. The `faces` and `objects` named
stores hold separate vector galleries. The automatically created `default`
store is reserved for events and counts toward the three-store limit.
Event ingestion is not enabled by this change.

The service retains the faces data volume. The former objects volume is not
deleted or migrated. Export or re-enroll existing objects before retiring
that volume. Back up existing Edge data before changing deployments.
