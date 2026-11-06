from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

import easyocr
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from api.routes import MAX_IMAGE_BYTES, router
from config import settings


class UploadLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http' or scope['method'] != 'POST':
            return await self.app(scope, receive, send)
        size = 0

        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get('body', b''))
            if size > 2 * MAX_IMAGE_BYTES:
                raise HTTPException(413, 'The uploaded layers are too large.')
            return message

        await self.app(scope, bounded_receive, send)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.config = settings
    app.state.processing_lock = Lock()
    app.state.reader = await run_in_threadpool(easyocr.Reader, ['en'], gpu=settings.ocr.gpu, verbose=False)
    yield
    app.state.reader = None


app = FastAPI(title='ColorScribe', lifespan=lifespan, redoc_url=None)
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173'],
                   allow_methods=['GET', 'POST'], allow_headers=['Content-Type'])
app.add_middleware(UploadLimit)
app.include_router(router)
frontend = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
if frontend.is_dir():
    app.mount('/', StaticFiles(directory=frontend, html=True), name='frontend')
