from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.responses import JSONResponse
from .controllers.colorize import router
from .config import settings, config_path

app = FastAPI(title=settings['app']['title'], redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=settings['app']['cors_origins'], allow_methods=['GET', 'POST'], allow_headers=['Content-Type'])


@app.middleware('http')
async def limit_body(request, call_next):
    if request.method == 'POST':
        size = 0
        parts = []
        async for chunk in request.stream():
            size += len(chunk)
            if size > settings['app']['max_request_bytes']:
                return JSONResponse({'detail': 'Drawing is too large.'}, status_code=413)
            parts.append(chunk)
        request._body = b''.join(parts)
    return await call_next(request)


app.include_router(router)
dist = config_path(settings['app']['frontend_directory'])
if dist.is_dir():
    app.mount('/', StaticFiles(directory=dist, html=True), name='frontend')
