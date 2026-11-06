import numpy as np

from config import Settings
from schemas import ColorizeResponse
from services import arrows, association, ocr, regions, rendering


def colorize(drawing: np.ndarray, annotations: np.ndarray, reader, config: Settings, debug: bool = False) -> ColorizeResponse:
    detected_regions, masks = regions.detect(drawing, config.regions)
    labels, text_boxes, warnings = ocr.detect_colors(annotations, reader, config.ocr)
    candidates = arrows.detect(annotations, [*text_boxes, *labels], config.arrows, config.regions.ink_threshold)
    assignments, match_warnings = association.match(detected_regions, labels, candidates, masks, config.association)
    colored = rendering.colorize(drawing, masks, assignments)
    warnings.extend(match_warnings)
    if not detected_regions:
        warnings.append('No enclosed regions found. Close the drawing outlines and try again.')
    if not labels:
        warnings.append('No color names found. Write color names beside the drawing with arrows pointing inside.')
    debug_image = rendering.debug(colored, annotations, detected_regions, labels, text_boxes, candidates, assignments) if debug else None
    return ColorizeResponse(colored_image=rendering.encode_png(colored),
        debug_image=rendering.encode_png(debug_image) if debug else None,
        regions=detected_regions, labels=labels, arrows=[item.arrow for item in candidates],
        associations=assignments, warnings=warnings)
