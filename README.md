# Text-2-Color

`dev-2` is a minimal starting point: the drawing UI and API placeholders.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
npm --prefix frontend install
npm --prefix frontend run build
uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` or `http://YOUR_LAN_IP:8000` on the same network.

API: `GET /api/health`, `POST /api/colorize`, `POST /api/download`. Docs: `/docs`.
Colorize and download return `501` until implemented.
