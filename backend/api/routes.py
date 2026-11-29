import struct
from typing import Annotated

import cv2
import numpy as np
from fastapi import APIRouter, File, Form, HTTPException, Request
from starlette.formparsers import MultiPartParser

from pipeline import colorize
from schemas import ColorizeResponse, RefineResponse
from services import regions, rendering

router = APIRouter()
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MultiPartParser.spool_max_size = 2 * MAX_IMAGE_BYTES

# Validate and decode a png image into bgr format.
def decode_png(data: bytes, name: str) -> np.ndarray:
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, f'{name} must be smaller than 8 MB.')
    if len(data) < 24 or data[:8] != b'\x89PNG\r\n\x1a\n' or data[12:16] != b'IHDR':
        raise HTTPException(400, f'{name} must be a valid PNG image.')
    width, height = struct.unpack('>II', data[16:24])
    if not 1 <= width <= 4096 or not 1 <= height <= 4096:
        raise HTTPException(400, f'{name} dimensions must be between 1 and 4096 pixels.')
    try:
        image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_UNCHANGED)
    except cv2.error:
        image = None
    if image is None or image.dtype != np.uint8:
        raise HTTPException(400, f'{name} must be a valid 8-bit PNG image.')
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
    if image.shape[2] == 4:
        alpha = image[:, :, 3:4].astype(np.float32)/255
        return np.rint(image[:, :, :3]*alpha + 255*(1-alpha)).astype(np.uint8)
    if image.shape[2] != 3:
        raise HTTPException(400, f'{name} has an unsupported pixel format.')
    return image

# Check if the handwriting recognition model is up and ready
@router.get('/health')
def health(request: Request):
    ready = getattr(request.app.state, 'reader', None) is not None
    if not ready:
        raise HTTPException(503, 'Handwriting recognition is not ready.')
    return {'status': 'ok', 'ocr_ready': True}

# Main api endpoint route for colorizing
@router.post('/api/colorize', response_model=ColorizeResponse)
def create_result(request: Request, drawing: Annotated[bytes, File()], annotations: Annotated[bytes, File()],
                  debug: Annotated[bool, Form()] = False):
    drawing_image = decode_png(drawing, 'Drawing')
    annotation_image = decode_png(annotations, 'Annotations')
    if drawing_image.shape != annotation_image.shape:
        raise HTTPException(400, 'Drawing and annotations must have the same dimensions.')
    reader = getattr(request.app.state, 'reader', None)
    if reader is None:
        raise HTTPException(503, 'Handwriting recognition is not ready.')
    with request.app.state.processing_lock:
        return colorize(drawing_image, annotation_image, reader, request.app.state.config, debug)

# The endpoint to refine and the color of a selected enclosed region
@router.post('/api/refine', response_model=RefineResponse)
def refine_result(request: Request, drawing: Annotated[bytes, File()], colored: Annotated[bytes, File()],
                  x: Annotated[int, Form(ge=0)], y: Annotated[int, Form(ge=0)],
                  color: Annotated[str, Form(pattern=r'^#[0-9a-fA-F]{6}$')]):
    original = decode_png(drawing, 'Drawing')
    latest = decode_png(colored, 'Colored image')
    if original.shape != latest.shape:
        raise HTTPException(400, 'Drawing and colored image must have the same dimensions.')
    height, width = original.shape[:2]
    if x >= width or y >= height:
        raise HTTPException(400, 'The selected point is outside the drawing.')
    _, masks = regions.detect(original, request.app.state.config.regions)
    region_id = int(masks[y, x])
    if not region_id:
        raise HTTPException(400, 'Tap inside an enclosed region, away from its outline.')
    output = rendering.refine(original, latest, masks, region_id, color)
    return RefineResponse(colored_image=rendering.encode_png(output), region_id=f'R{region_id}')
