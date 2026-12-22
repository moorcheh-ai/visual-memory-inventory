# Visual Memory

For the standalone Arduino Community Brick, see
[Community Brick publishing and development](docs/COMMUNITY_BRICK.md).
The original App Lab application remains available from this repository root.

Arduino App Lab app for **Ventuno Q**. It recognizes enrolled people and items from a USB camera.

## Start

1. Import this app in Arduino App Lab and open **Visual Memory**.
2. Plug a USB camera into the board.
3. Click **Run**.
4. App Lab opens the Visual Memory license page. If it does not, open the URL in the Python console. On a computer on the same network that is `http://moorcheh-edge.local:8501/`. On the board that is `http://localhost:8501/`.
5. If this board has no license yet, paste the token from [https://moorcheh.ai/products/edge/license](https://moorcheh.ai/products/edge/license) and save.
6. If Edge is still starting, click **Run** again.

The first start can take several minutes while App Lab installs packages, pulls Moorcheh Edge, and downloads face models.

## Use

1. Open **Enroll**.
2. Upload a roster JSON or CSV. Each row needs a name.
3. Enroll a person with photos.
4. Check in or check out.
5. Enroll an item, then open **Shelf Monitor** and select that item to count.

Roster, catalog, photos, and logs stay on the board in `data/`, `known_faces/`, and `known_objects/`.

## If something fails

- License window: paste the full token, then Run again if asked.
- Camera: confirm the USB webcam is connected to the board.
- Edge: wait for the first image pull to finish, then Run again.
