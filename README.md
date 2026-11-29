# ColorScribe

Turn handwritten color names and arrows into a colored drawing.

1. Step 1: **Draw** a sketch or import a sketch.
2. Step 2: Switch to **Color**, write color annotations.
3. Step 3: Select **Colorize** to fill the regions.

![Color labels and arrows beside the colored result](frontend/public/color-guide.svg)


## Folder structure

```text
backend/
  main.py            Starting the app and serving the frontend
  api/routes.py      Lists all api endpoints
  pipeline.py        Arranages the main phases in coloring process in order
  services/          Each phase has it owen service (OCR, arrows, regions, matching, and rendering)
  schemas.py         Class definitions
  config.yaml        Tunable configurations related to models used
  config.py          Configuration classes
  requirements.txt   Python dependencies list
  tests/             Backend unit tests
frontend/
  src/
    App.tsx          Drawing canvas and frontend React app controls
    ColorSliders.tsx Manual color refinement slider
    HelpGuide.tsx    Help popup
    lib/             API requests format and eraser logic
    styles.css       App styles
  public/            Static assets
  dist/              Generated frontend build
test/
  blank-sketches/    Accuracy testing dataset
  colored-skecthes/  Accuracy testing colored results
  debug-sketches/    Accuracy testing detection results
```

## Running ColorScribe

- A tablet is recommended for drawing and handwriting. 
- Run the app on your computer and open it on your tablet over the same wifi network.

### Run locally

Install python and nodejs;

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
npm --prefix frontend install
npm --prefix frontend run build
uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000
```
Wait for the app startup to complete before opening the app.

### Opening ColorScribe

- **Computer:** open `http://localhost:8000`.
- **Tablet:** open `http://YOUR_LAN_IP:8000`, replacing `YOUR_LAN_IP` with your computer's local IP address. Both devices must be on the same wifi network.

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
| `ocr.fuzzy_cutoff` | Minimum CSS4 color name similarity score from 0 to 100. |
| `arrows.join_gap_px` | Kernel size for joining arrow strokes, `0` disables it. |
| `association.tip_search_radius_px` | Search distance around arrow tips near boundaries. |

- Larger gap settings can merge more nearby strokes. 
- Lower fuzzy cutoff accepts more spelling variations.

## API endpoints

| Method | Endpoint | Input | Output |
|---|---|---|---|
| POST | `/api/colorize` | `drawing`, `annotations`; optional `debug` boolean | `colored_image`, optional `debug_image`, regions, labels, arrows, associations, warnings |
| POST | `/api/refine` | Original `drawing`, latest `colored`, integer `x` and `y`, HEX `color` (`#RRGGBB`) | `colored_image`, `region_id` |
| GET | `/health` | None | `status`, `ocr_ready` |
| GET | `/docs` | None | Interactive API documentation |
