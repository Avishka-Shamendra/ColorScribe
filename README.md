# Text-2-Color

React canvas, FastAPI, TrOCR, and OpenCV. No database.

## Run

Use Python 3.11–3.13 and Node 20.19+:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
npm --prefix frontend install
npm --prefix frontend run build
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000`, or `http://YOUR_LAN_IP:8000` from a device on the same network. On macOS, find the Wi-Fi IP with `ipconfig getifaddr en0`.

Recognition uses `microsoft/trocr-base-handwritten`, cached in `.cache/huggingface`. The first run downloads it if missing. CPU recognition can take several seconds. Configuration is in `backend/config.yaml`; restart after changing it.

## Use

Draw the sketch in **Draw**. In **Label**, handwrite a CSS color name and an arrow pointing into its region. **Colorize** groups nearby Label-layer strokes into words or phrases, excludes detected or tagged arrows, and reads each padded crop with TrOCR. Crops keep their aspect ratio and use white padding to fit the model. The finished sketch excludes annotations. Undo, Redo, and Erase affect the selected layer. **Refine** keeps the drawing editable; **Try again** clears it. Reloading loses unsaved strokes.

Color names such as `red`, `light blue`, and `dark green` use standard CSS values. RapidFuzz corrects close, unambiguous spellings; low-confidence recognition stays unfilled. Nonstandard shades such as `light navy` are not generated. The temporary handwriting preview shows each crop and its raw OCR text. Keep separate labels apart; words on the same line with ordinary spacing are grouped together. Missed arrow strokes can still enter a crop. Crowded handwriting, unusual arrows, and large boundary gaps may still fail.

## API and checks

- `GET /api/health`
- `POST /api/colorize`
- `POST /api/download`
- `/docs`

Colorize accepts `width`, `height`, `sketch`, `label_strokes`, optional `annotations`, and `auto_detect: true`. Stroke coordinates are normalized. Diagnostics include recognized text, confidence, a temporary `crop_image` PNG preview, `bbox: [left, top, right, bottom]` in canvas pixels, resolved HEX, arrow tip, region, and status. PNG download accepts `{"image": "data:image/png;base64,..."}`.

```sh
PYTHONPATH=backend pytest backend/tests
RUN_OCR_TEST=1 PYTHONPATH=backend pytest backend/tests/test_handwriting.py
```

Use `--log-level debug` for recognition and targeting logs. Changes are on `dev-1`.
