import logging
from fastapi import APIRouter, HTTPException, Response
from urllib.parse import quote
from ..models.schemas import ColorizeRequest, DownloadRequest
from ..services.download import png_bytes
from ..config import settings
from ..services.compositor import colorize

router = APIRouter(prefix='/api')


@router.get('/health')
def health():
    return {'status': 'ok', 'pipeline_version': '5', 'recognizer': 'TrOCR', 'model': settings['ocr']['recognition_model'], 'model_loading': 'on first recognition'}


@router.post('/colorize')
def create_result(payload: ColorizeRequest):
    try:
        return colorize(payload)
    except RuntimeError as exc:
        logging.exception('Handwriting recognition failed')
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post('/download', response_class=Response, responses={200: {'content': {'image/png': {}}}})
def download_result(payload: DownloadRequest):
    try:
        content = png_bytes(payload.image)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    filename = quote(settings['app']['download_filename'], safe='')
    return Response(content, media_type='image/png', headers={
        'Content-Disposition': f"attachment; filename*=UTF-8''{filename}",
        'Cache-Control': 'no-store',
    })
