# ColorScribe

1. Draw a sketch or import a PNG, JPG, or WebP image.
2. Switch to **Color**, write color names, and draw arrows pointing inside the regions to fill.
3. Select **Colorize**. Color notes are removed from the result.
4. Tap a region to adjust Hue, Saturation, or Brightness, then select **Done**. **Download** saves the image; **Try again** starts fresh.

![Color labels and arrows beside the colored result](frontend/public/color-guide.svg)

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
npm --prefix frontend install
npm --prefix frontend run build
uvicorn main:app --app-dir backend --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` or `http://YOUR_LAN_IP:8000` on the same network. EasyOCR initializes at startup and downloads its English weights if missing.

`POST /api/colorize` accepts multipart `drawing` and `annotations` PNG files with matching dimensions, plus optional `debug=true`. It returns base64 `colored_image`, optional `debug_image`, regions, labels, arrows, associations, and warnings. `GET /health` reports OCR readiness. API docs: `/docs`.

`POST /api/refine` accepts multipart `drawing` (original PNG), `colored` (latest PNG), integer `x`, `y`, and a `#RRGGBB` color. It returns base64 `colored_image` and `region_id`. Each request independently detects regions from the original drawing.

Images are processed in memory. Downloads use browser blobs. Tap a region in the colored result to adjust its color. Try again resets the drawing; refreshing clears it.

Adjust `backend/config.yaml` and restart to change detection settings. Gap kernels of 10 and 15 reconnect small outline and arrow gaps; reduce them if nearby strokes merge. Canvas edges act as a virtual black frame for region detection. An edge-to-edge line splits it into two regions; an unsplit background is one region. The frame is not drawn into the output. Ambiguous matches and conflicting colors produce warnings. Arrow direction is estimated geometrically and can still be wrong on unusual or crowded annotations.
