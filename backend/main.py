from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from api.routes import MAX_IMAGE_BYTES, router
from config import settings
from services.ocr import HandwritingReader


# Serving frontend files
class FrontendFiles(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.headers.get('content-type', '').startswith('text/html'):
            response.headers['Cache-Control'] = 'no-store'
        return response


# Limiting the total size of uploaded images
class UploadLimit:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        # Applying the upload limit only to HTTP POST requests
        if scope['type'] != 'http' or scope['method'] != 'POST':
            return await self.app(scope, receive, send)
        size = 0

        # Tracking the request size and rejecting oversized uploads
        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get('body', b''))
            if size > 2 * MAX_IMAGE_BYTES:
                raise HTTPException(413, 'The uploaded layers are too large.')
            return message

        await self.app(scope, bounded_receive, send)


# Managing application startup and shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Loading configuration and initializing handwriting recognition
    app.state.config = settings
    app.state.processing_lock = Lock()
    app.state.reader = await run_in_threadpool(HandwritingReader, settings.ocr)
    yield

    # Releasing the handwriting reader on shutdown
    app.state.reader = None


# Initializing the FastAPI app
app = FastAPI(title='ColorScribe', lifespan=lifespan, redoc_url=None)

# Configuring CORS for local frontend dev.
app.add_middleware(CORSMiddleware, allow_origins=['http://localhost:5173'],
                   allow_methods=['GET', 'POST'], allow_headers=['Content-Type'])

# Registering upload limits and api routes
app.add_middleware(UploadLimit)
app.include_router(router)

# Serving the built frontend when available
frontend = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
if frontend.is_dir():
    app.mount('/', FrontendFiles(directory=frontend, html=True), name='frontend')