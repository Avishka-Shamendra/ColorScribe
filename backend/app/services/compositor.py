import base64
import logging
from io import BytesIO
import numpy as np
from PIL import Image
import webcolors
from .arrows import arrow_target
from .detection import detect_annotations
from .color_resolver import resolve_color
from .handwriting import recognize
from .regions import rasterize, extract_regions, target_region
from ..config import settings


logger = logging.getLogger('uvicorn.error')

def colorize(request):
    strokes, annotations, texts = request.sketch, request.annotations, {}
    if request.auto_detect:
        if request.label_strokes is not None:
            _, annotations, texts = detect_annotations(request.label_strokes, request.width, request.height, annotations)
        else:
            strokes, annotations, texts = detect_annotations(strokes, request.width, request.height, annotations)
    sketch = rasterize(strokes, request.width, request.height)
    labels, valid = extract_regions(sketch)
    fills = np.full((request.height, request.width, 3), 255, dtype=np.uint8)
    diagnostics = []
    assigned = set()
    for annotation in annotations:
        row = {'id': annotation.id, 'text': '', 'status': 'error', 'message': '', 'suggestion': None, 'color': None, 'region': None, 'recognized_text': '', 'arrow_tip': None, 'bbox': None, 'confidence': None, 'crop_image': None}
        arrow_error = None
        try:
            point, direction = arrow_target(annotation, request.width, request.height)
            region = target_region(labels, valid, point, direction)
            row['arrow_tip'] = {'x': round(point[0]*(request.width-1), 1), 'y': round(point[1]*(request.height-1), 1)}
            row['region'] = region
        except ValueError as exc:
            arrow_error = str(exc)
        try:
            if not annotation.labels and not annotation.recognition:
                raise ValueError('Write a color label first.')
            if annotation.id in texts:
                text = texts[annotation.id]
            elif annotation.correction:
                text = annotation.correction
            else:
                try:
                    results = recognize(annotation.labels, request.width, request.height)
                    annotation.recognition = results[0] if results else None
                    text = ' '.join(label.text for label in results)
                except Exception as exc:
                    raise ValueError('Handwriting recognition is currently unavailable. Please try again.') from exc
            row['text'] = text
            recognition = annotation.recognition
            confidence = recognition.confidence if recognition and not annotation.correction else 1.0
            hex_color, suggestion = resolve_color(text, confidence)
            rgb = tuple(webcolors.hex_to_rgb(hex_color)) if hex_color else None
            row['crop_image'] = recognition.crop_image if recognition else None
            row['bbox'] = recognition.bbox if recognition else None
            row['confidence'] = recognition.confidence if recognition else None
            logger.debug('label=%s recognized=%r resolved=%s rgb=%s', annotation.id, text, suggestion or ('#%02x%02x%02x' % rgb if rgb else None), rgb)
            row['color'] = hex_color
            row['suggestion'] = suggestion
            row['recognized_text'] = recognition.text if recognition else text
            if rgb is not None and suggestion:
                row['text'] = suggestion
            if confidence < settings['ocr']['min_confidence']:
                raise ValueError('Handwriting confidence is low. Rewrite the label and retry.')
            if rgb is None:
                raise ValueError(f'Could not read a color from “{text}”. Correct the label and retry.')
            if arrow_error:
                raise ValueError(arrow_error)
            logger.debug('label=%s arrow_tail=%s tip=(%.1f, %.1f) direction=%s region=%s',
                         annotation.id,
                         (round(annotation.arrow_tail.x*(request.width-1), 1), round(annotation.arrow_tail.y*(request.height-1), 1)) if annotation.arrow_tail else None,
                         point[0]*(request.width-1), point[1]*(request.height-1),
                         tuple(round(float(v), 3) for v in direction) if direction is not None else None, region)
            if region is None:
                raise ValueError('No safe region at the arrow tip. Close the outline or extend its divider to the canvas edge.')
            if region in assigned:
                raise ValueError('Two labels target the same region. Choose a different target.')
            assigned.add(region)
            fills[labels == region] = rgb
            row.update(status='ok', color=hex_color, region=region, message=f'Applied {suggestion}. Recognized as “{text}”.' if suggestion else 'Color applied')
        except ValueError as exc:
            row['message'] = str(exc)
        diagnostics.append(row)
    output = np.minimum(fills, np.array(sketch))
    stream = BytesIO()
    Image.fromarray(output).save(stream, format='PNG')
    fill_stream = BytesIO()
    Image.fromarray(fills).save(fill_stream, format='PNG')
    return {'fill_image': 'data:image/png;base64,' + base64.b64encode(fill_stream.getvalue()).decode(), 'pipeline_version': '5', 'image': 'data:image/png;base64,' + base64.b64encode(stream.getvalue()).decode(), 'diagnostics': diagnostics,
            'annotations': [a.model_dump() for a in annotations],
            'clean_sketch': [s.model_dump() for s in strokes],
            'message': 'No color annotations detected. Write a color name beside the sketch and draw an arrow into a closed shape.' if not annotations else ''}
