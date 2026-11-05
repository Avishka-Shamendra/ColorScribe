from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .controllers.colorize import router

app = FastAPI(title='Text-2-Color', redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=['http://localhost:5173'],
    allow_methods=['GET', 'POST'],
    allow_headers=['Content-Type'],
)
app.include_router(router)

frontend = Path(__file__).resolve().parents[2] / 'frontend' / 'dist'
if frontend.is_dir():
    app.mount('/', StaticFiles(directory=frontend, html=True), name='frontend')
