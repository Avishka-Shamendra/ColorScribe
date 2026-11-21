# ColorScribe

Turn handwritten color names and arrows into a colored drawing.

1. Draw a sketch or import a PNG, JPG, or WebP image.
2. Switch to **Color**, write color names, and draw arrows pointing inside the regions to fill. Imported images switch to Color automatically.
3. Select **Colorize** to fill the regions. Color notes are removed from the result.
4. Tap a region to adjust Hue, Saturation, or Brightness, then select **Done**.

**Download** saves the result. **Try again** starts a new drawing.

![Color labels and arrows beside the colored result](frontend/public/color-guide.svg)

## Running ColorScribe

A tablet is recommended for drawing and handwriting. Run the app on your computer and open it on your tablet over the same Wi-Fi network.

### Run locally

Install Python and Node.js, then run these commands from the project folder:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
npm --prefix frontend install
npm --prefix frontend run build
uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000
```

The first startup downloads the OCR model weights. Wait for application startup to complete before opening the app.

### Open on your computer or tablet

- **Computer:** open `http://localhost:8000`.
- **Tablet:** open `http://YOUR_LAN_IP:8000`, replacing `YOUR_LAN_IP` with your computer's local IP address. Both devices must be on the same network.

## Folder structure

```text
backend/
  main.py            App startup and frontend serving
  api/routes.py      API endpoints and upload validation
  pipeline.py        Recognition and coloring workflow
  services/          OCR, arrows, regions, matching, and rendering
  schemas.py         Response models
  config.yaml        Model and detection settings
  config.py          Configuration validation
  requirements.txt   Python dependencies
  tests/             Backend checks
frontend/
  src/
    App.tsx          Drawing canvas and application controls
    ColorSliders.tsx Manual color refinement
    HelpGuide.tsx    Help popup
    lib/             API requests and eraser logic
    styles.css       Application styles
  public/            Help illustration and static assets
  dist/              Generated frontend build
test/
  blank-sketches/    Original drawings
  colored-skecthes/  Colored results
  debug-sketches/    Detection results
  paper-sketches/    Paper drawings and their results
```

## Tuning parameters

Edit `backend/config.yaml` and restart the backend to apply changes.

| Setting | Purpose |
|---|---|
| `regions.ink_threshold` | Brightness cutoff for sketch outlines. |
| `regions.min_area_ratio` | Minimum region area as a fraction of the image. |
| `regions.min_width_px`, `regions.min_height_px` | Minimum region dimensions. |
| `regions.gap_size_px` | Kernel size for closing small outline gaps; `0` disables it. |
| `ocr.model` | TrOCR handwriting model. |
| `ocr.gpu` | Enable GPU inference when available. |
| `ocr.width_ths` | EasyOCR text grouping distance, relative to text height. |
| `ocr.add_margin` | Crop padding, relative to text height. |
| `ocr.fuzzy_cutoff` | Minimum CSS4 color-name similarity score, from 0 to 100. |
| `arrows.join_gap_px` | Kernel size for joining arrow strokes; `0` disables it. |
| `association.tip_search_radius_px` | Search distance around arrow tips near boundaries. |

Larger gap settings can merge nearby strokes. A lower fuzzy cutoff accepts more spelling variations but can produce incorrect color matches.

## API endpoints

| Method | Endpoint | Input | Output |
|---|---|---|---|
| POST | `/api/colorize` | `drawing`, `annotations`; optional `debug` boolean | `colored_image`, optional `debug_image`, regions, labels, arrows, associations, warnings |
| POST | `/api/refine` | Original `drawing`, latest `colored`, integer `x` and `y`, HEX `color` (`#RRGGBB`) | `colored_image`, `region_id` |
| GET | `/health` | None | `status`, `ocr_ready` |
| GET | `/docs` | None | Interactive API documentation |
