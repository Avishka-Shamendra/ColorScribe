import base64

import cv2
import numpy as np

from schemas import ArrowCandidate, Association, Label, Region, Text


# Step 5 - Applying assigned colors
def colorize(drawing: np.ndarray, masks: np.ndarray, assignments: list[Association]) -> np.ndarray:
    result = drawing.copy()
    for item in assignments:
        # Ignoring unsuccessful associations
        if item.status != 'matched':
            continue

        # Converting the hex color to bgr and coloring the target region
        color = tuple(int(item.hex[i:i+2], 16) for i in (5, 3, 1))
        mask = masks == int(item.region_id[1:])
        result[mask] = np.minimum(drawing[mask], color)
    return result


# Updating the color of a selected region while preserving other regions
def refine(drawing: np.ndarray, colored: np.ndarray, masks: np.ndarray,
           region_id: int, color: str) -> np.ndarray:
    output = colored.copy()
    mask = masks == region_id
    bgr = tuple(int(color[i:i+2], 16) for i in (5, 3, 1))
    output[mask] = np.minimum(drawing[mask], bgr)
    return output


# Drawing text captions within the image boundaries
def caption(image, text, point, color=(20, 20, 20)):
    x = max(0, min(image.shape[1]-10, int(point[0])))
    y = max(15, min(image.shape[0]-5, int(point[1])))
    cv2.putText(image, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, .5, color, 1, cv2.LINE_AA)


# Generating a debug view of detected regions, text, arrows and associations
def debug(drawing: np.ndarray, annotations: np.ndarray, regions: list[Region], labels: list[Label],
          raw_text: list[Text], arrows: list[ArrowCandidate], assignments: list[Association]) -> np.ndarray:
    # Combining the sketch and annotation layers
    output = np.minimum(drawing, annotations)

    # Displaying region ids at their center points
    for region in regions:
        caption(output, region.id, region.center)

    # Displaying recognized text and bounding boxes
    for text in raw_text:
        x1, y1, x2, y2 = text.bbox
        cv2.rectangle(output, (x1, y1), (x2, y2), (150, 150, 150), 1)
        caption(output, text.text, (x1, y1-7))

    # Displaying matched color labels in green
    for label in labels:
        x1, y1, x2, y2 = label.bbox
        cv2.rectangle(output, (x1, y1), (x2, y2), (0, 145, 0), 2)
        caption(output, f'{label.id}: {label.color}', (x1, y2+16), (0, 130, 0))

    # Displaying detected arrows and their estimated directions
    for candidate in arrows:
        arrow = candidate.arrow
        x1, y1, x2, y2 = arrow.bbox
        cv2.rectangle(output, (x1, y1), (x2, y2), (235, 140, 15), 1)
        cv2.arrowedLine(output, arrow.tail, arrow.tip, (235, 140, 15), 1, tipLength=.12)
        caption(output, arrow.id, (x1, y2+16), (235, 140, 15))

    # Highlighting estimated arrow tips and region associations
    for item in assignments:
        if item.estimated_tip:
            cv2.circle(output, item.estimated_tip, 6, (0, 0, 230), 1)
            caption(output, f'{item.label_id} -> {item.region_id or "?"}',
                    (item.estimated_tip[0]+9, item.estimated_tip[1]-9), (0, 0, 220))
    return output


# Encoding the png image as a base64 string for the api response
def encode_png(image: np.ndarray) -> str:
    ok, data = cv2.imencode('.png', image)
    if not ok:
        raise RuntimeError('Could not encode the image.')
    return base64.b64encode(data).decode('ascii')