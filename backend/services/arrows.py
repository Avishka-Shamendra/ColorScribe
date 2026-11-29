import cv2
import numpy as np

from config import ArrowConfig
from schemas import Arrow, ArrowCandidate, Text

# Step 3 - Detecting arrows after masking text and estimating their tips and tails

def detect(annotations: np.ndarray, text_boxes: list[Text], config: ArrowConfig, ink_threshold: int) -> list[ArrowCandidate]:
    # Converting to grayscale and identifying ink pixels
    gray = cv2.cvtColor(annotations, cv2.COLOR_BGR2GRAY)
    ink = (gray < ink_threshold).astype(np.uint8)
    height, width = ink.shape

    # Masking detected text regions with a small margin to stop confusion
    margin = max(3, round(min(height, width)*.004))
    for text in text_boxes:
        x1, y1, x2, y2 = text.bbox
        ink[max(0, y1-margin):min(height, y2+margin), max(0, x1-margin):min(width, x2+margin)] = 0

    # Connecting nearby arrow strokes
    connected = ink
    if config.join_gap_px > 1:
        size = config.join_gap_px
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        connected = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, kernel)
        connected = cv2.dilate(connected, np.ones((3, 3), np.uint8))

    # Identifying arrow candidates using connected component analysis
    count, components, stats, _ = cv2.connectedComponentsWithStats(connected, connectivity=8)
    candidates = []

    for component in range(1, count):
        x, y, w, h, _ = map(int, stats[component])
        ys, xs = np.nonzero((components == component) & (ink > 0))

        # Ignoring small strokes and noise
        if len(xs) < max(35, round(height*width*.00004)) or np.hypot(w, h) < .025*np.hypot(height, width):
            continue
        points = np.column_stack((xs, ys))

        # Finding the nearest text box and calculating distances from its center
        if text_boxes:
            box = min(text_boxes, key=lambda text: np.min(np.hypot(
                np.maximum(np.maximum(text.bbox[0]-xs, 0), xs-text.bbox[2]),
                np.maximum(np.maximum(text.bbox[1]-ys, 0), ys-text.bbox[3])))).bbox
            distances = np.linalg.norm(points-np.array([(box[0]+box[2])/2, (box[1]+box[3])/2]), axis=1)
        else:
            # Estimating the main stroke direction when no text is detected (fallback)
            _, _, axes = np.linalg.svd(points-points.mean(axis=0), full_matrices=False)
            distances = points @ axes[0]

        # Estimating the arrow tail and head
        tail, tip = points[np.argmin(distances)], points[np.argmax(distances)]

        # Storing detected arrows
        arrow = Arrow(id=f'A{len(candidates)+1}', bbox=(x, y, x+w, y+h), pixel_count=len(xs), tail=tuple(tail), tip=tuple(tip))
        candidates.append(ArrowCandidate(arrow, xs, ys))

    return candidates
