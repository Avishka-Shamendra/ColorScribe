import cv2
import numpy as np
from ..models.schemas import Annotation, Point
from .color_resolver import resolve_color
from .handwriting import recognize
from ..config import settings

arrow_config = settings['arrows']
limits = settings['limits']


def coordinates(stroke, width, height):
    return np.array([(p.x * (width-1), p.y * (height-1)) for p in stroke.points])


def detect_arrows(strokes, width, height):
    paths = [coordinates(s, width, height) for s in strokes]
    protected = set()
    for i, path in enumerate(paths):
        length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
        if length > 180 and np.ptp(path, axis=0).max() > 130 and np.linalg.norm(path[-1]-path[0]) < 15:
            protected.add(i)
    arrows, used = [], set()
    order = sorted(range(len(paths)), key=lambda i: -np.linalg.norm(np.ptp(paths[i], axis=0)))
    for i in order:
        path = paths[i]
        if i in protected or i in used or len(path) < 2:
            continue
        length = np.linalg.norm(np.diff(path, axis=0), axis=1).sum()
        extent = np.linalg.norm(np.ptp(path, axis=0))
        short = extent < arrow_config['min_shaft_length']
        if short and (extent < 30 or np.linalg.norm(path[-1]-path[0])/max(length, 1) < 0.85):
            continue
        minimum = 30 if short else arrow_config['min_shaft_length']
        simplified = cv2.approxPolyDP(path.astype('float32'), 3, False).reshape(-1, 2)
        # Try both directions and interior corners: the arrowhead may be drawn first.
        candidates = []
        cumulative = np.concatenate(([0.0], np.cumsum(np.linalg.norm(np.diff(simplified, axis=0), axis=1))))
        for k, tip in enumerate(simplified):
            tail_index = 0 if cumulative[k] >= cumulative[-1]-cumulative[k] else len(simplified)-1
            if k == tail_index:
                continue
            tail = simplified[tail_index]
            approach = simplified[k-1 if tail_index < k else k+1]
            departure = simplified[1 if tail_index == 0 else -2]
            reach = abs(cumulative[k]-cumulative[tail_index])
            if reach >= minimum:
                candidates.append((reach, tail, tip, approach, departure-tail))
        candidates.sort(key=lambda candidate: -candidate[0])
        for norm, tail, tip, approach, tail_axis in candidates:
            axis = tip-approach
            local_length = np.linalg.norm(axis)
            if local_length < 2:
                continue
            axis /= local_length
            wings = []
            segments = [] if short else [(i, simplified[k:k+2]) for k in range(len(simplified)-1)]
            for j, p in enumerate(paths):
                if j == i or j in protected or j in used or len(p) < 2:
                    continue
                head_path = cv2.approxPolyDP(p.astype('float32'), 3, False).reshape(-1, 2)
                segments.extend((j, head_path[k:k+2]) for k in range(len(head_path)-1))
            for j, segment in segments:
                for endpoint, other in [(segment[0], segment[-1]), (segment[-1], segment[0])]:
                    vector = other-tip
                    size = np.linalg.norm(vector)
                    if np.linalg.norm(endpoint-tip) > arrow_config['tip_tolerance'] or not 5 <= size <= min(100, norm*0.8):
                        continue
                    alignment = np.dot(vector/size, axis)
                    cross = axis[0]*vector[1] - axis[1]*vector[0]
                    if -0.998 < alignment < -0.15 and abs(cross) > 2:
                        wings.append((j, np.sign(cross), float(np.linalg.norm(endpoint-tip))))
            left = sorted((w for w in wings if w[1] < 0), key=lambda w: w[2])
            right = sorted((w for w in wings if w[1] > 0), key=lambda w: w[2])
            if left and right:
                indices = {i, left[0][0], right[0][0]}
                arrows.append((tail, tip, indices, approach, tail_axis))
                used.update(indices)
                break
    return arrows, used


def detect_annotations(strokes, width, height, overrides=()):
    arrows, arrow_indices = detect_arrows(strokes, width, height)
    labels = recognize(strokes, width, height, excluded=arrow_indices)
    paths = [coordinates(stroke, width, height) for stroke in strokes]
    saved = {annotation.id: annotation for annotation in overrides}
    annotations, texts, removed = [], {}, set()

    # Match each text box to one arrow using its tail, not its tip.
    candidates = []
    for i, (tail, tip, indices, approach, axis) in enumerate(arrows):
        direction = axis / max(np.linalg.norm(axis), 1e-8)
        for j, label in enumerate(labels):
            lo, hi = np.array(label.bbox[:2]), np.array(label.bbox[2:])
            distance = np.linalg.norm(np.maximum(np.maximum(lo-tail, tail-hi), 0))
            if np.dot((lo+hi)/2-tail, direction) <= 20 and distance < arrow_config['max_tail_distance']:
                candidates.append((distance, i, j))
    matches, claimed = {}, set()
    for _, i, j in sorted(candidates):
        if i not in matches and j not in claimed:
            matches[i] = j
            claimed.add(j)

    groups = [(i, matches.get(i)) for i in range(len(arrows))]
    groups += [(None, j) for j in range(len(labels)) if j not in claimed]
    for arrow_index, label_index in groups[:limits['max_annotations']]:
        label = labels[label_index] if label_index is not None else None
        indices = set()
        if label and label.stroke_indices:
            indices = set(label.stroke_indices)
        elif label:
            lo, hi = np.array(label.bbox[:2])-3, np.array(label.bbox[2:])+3
            indices = {i for i, path in enumerate(paths) if i not in arrow_indices
                       and np.all((path.min(axis=0)+path.max(axis=0))/2 >= lo)
                       and np.all((path.min(axis=0)+path.max(axis=0))/2 <= hi)}
        arrow = arrows[arrow_index] if arrow_index is not None else None
        identifier = ('auto-' + '-'.join(map(str, sorted(indices)))) if indices else f'ocr-{label_index}'
        if label is None:
            identifier = 'arrow-' + '-'.join(map(str, sorted(arrow[2])))
        previous = saved.get(identifier)
        annotation = Annotation(id=identifier, labels=[strokes[i] for i in sorted(indices)], recognition=label,
                                correction=previous.correction if previous else None,
                                target=previous.target if previous else None)
        if arrow:
            tail, tip, used, approach, _ = arrow
            annotation.arrows = [strokes[i] for i in sorted(used)]
            annotation.arrow_tail = Point(x=float(tail[0]/(width-1)), y=float(tail[1]/(height-1)))
            annotation.arrow_approach = Point(x=float(approach[0]/(width-1)), y=float(approach[1]/(height-1)))
            if annotation.target is None:
                annotation.target = Point(x=float(tip[0]/(width-1)), y=float(tip[1]/(height-1)))
        text = annotation.correction or (label.text if label else '')
        annotations.append(annotation)
        texts[identifier] = text
        confidence = label.confidence if label and not annotation.correction else 1.0
        if annotation.target and resolve_color(text, confidence)[0]:
            removed.update(indices | (arrow[2] if arrow else set()))
    return [stroke for i, stroke in enumerate(strokes) if i not in removed], annotations, texts
