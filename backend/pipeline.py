import numpy as np

from config import Settings
from schemas import ColorizeResponse
from services import arrows, association, ocr, regions, rendering


# Running the 5 main phases of the ColorScribe pipeline
def colorize(drawing: np.ndarray, annotations: np.ndarray, reader, config: Settings, debug: bool = False) -> ColorizeResponse:
    # Step 1 - Detecting enclosed regions
    detected_regions, masks = regions.detect(drawing, config.regions)

    # Step 2 - Recognizing handwritten color names
    labels, text_boxes, warnings = ocr.detect_colors(annotations, reader, config.ocr)

    # Step 3 - Detecting arrows in the annotation layer
    candidates = arrows.detect(annotations, [*text_boxes, *labels], config.arrows, config.regions.ink_threshold)

    # Step 4 - Associating color labels with arrows and target regions
    assignments, match_warnings = association.match(detected_regions, labels, candidates, masks, config.association)

    # Step 5 - Applying colors to the corresponding regions
    colored = rendering.colorize(drawing, masks, assignments)

    # Collecting warnings for detection and association issues
    warnings.extend(match_warnings)
    if not detected_regions:
        warnings.append('No enclosed regions found. Close the drawing outlines and try again.')
    if not labels:
        warnings.append('No color names found. Write color names beside the drawing with arrows pointing inside.')

    # Generating the debug view
    debug_image = rendering.debug(colored, annotations, detected_regions, labels, text_boxes, candidates, assignments) if debug else None

    # Returning the colored sketch and processing results
    return ColorizeResponse(colored_image=rendering.encode_png(colored),
        debug_image=rendering.encode_png(debug_image) if debug else None,
        regions=detected_regions, labels=labels, arrows=[item.arrow for item in candidates],
        associations=assignments, warnings=warnings)