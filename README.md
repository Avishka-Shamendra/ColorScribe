# ColorScribe

Draw a doodle, write color names with arrows in **Color** mode, then select **Colorize**.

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

Images are processed in memory. Downloads use browser blobs. Refine reopens the original editable strokes for recoloring; refreshing clears the drawing.

Adjust `backend/config.yaml` and restart to change detection settings. Gap kernels of 10 and 15 reconnect small outline and arrow gaps; reduce them if nearby strokes merge. Open or edge-connected areas remain unfilled. Ambiguous matches and conflicting colors produce warnings. Arrow direction is estimated geometrically and can still be wrong on unusual or crowded annotations.
