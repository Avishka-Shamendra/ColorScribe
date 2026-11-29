import numpy as np

from config import AssociationConfig
from schemas import ArrowCandidate, Association, Label, Region


# Calculating the shortest distance between an arrow and a text box
def distance_to_box(arrow: ArrowCandidate, box) -> float:
    x1, y1, x2, y2 = box
    dx = np.maximum(np.maximum(x1-arrow.xs, 0), arrow.xs-x2)
    dy = np.maximum(np.maximum(y1-arrow.ys, 0), arrow.ys-y2)
    return float(np.min(np.hypot(dx, dy)))


# Identifying the region pointed to by an arrow
def target_region(arrow: ArrowCandidate, label: Label, masks: np.ndarray, radius: int):
    # Estimating the arrow tip and tail based on distance from the color label
    x1, y1, x2, y2 = label.bbox
    distances = np.hypot(arrow.xs-(x1+x2)/2, arrow.ys-(y1+y2)/2)
    farthest, nearest = int(np.argmax(distances)), int(np.argmin(distances))
    tip = (int(arrow.xs[farthest]), int(arrow.ys[farthest]))
    arrow.arrow.tail = (int(arrow.xs[nearest]), int(arrow.ys[nearest]))
    arrow.arrow.tip = tip

    # Checking whether the arrow tip area overlaps multiple regions if throw error
    far = distances >= np.quantile(distances, .78)
    ids = set(np.unique(masks[arrow.ys[far], arrow.xs[far]])) - {0}
    if len(ids) > 1:
        return None, tip, 'ambiguous_region'

    # Identifying the region containing the arrow tip
    x, y = tip
    target = int(masks[y, x])

    # Searching nearby pixels if the tip lies outside a valid region
    if not target:
        height, width = masks.shape
        neighborhood = masks[max(0, y-radius):min(height, y+radius+1), max(0, x-radius):min(width, x+radius+1)]
        nearby = set(np.unique(neighborhood)) - {0}
        if len(nearby | ids) > 1:
            return None, tip, 'ambiguous_region'
        if nearby:
            target = int(next(iter(nearby)))

    # Using the region overlapping the arrow tip area as a fallback
    if not target and ids:
        target = int(next(iter(ids)))
    return (f'R{target}' if target else None), tip, ('matched' if target else 'no_region')


# Step 4 - Associating color labels with arrows and target regions
def match(regions: list[Region], labels: list[Label], arrows: list[ArrowCandidate], masks: np.ndarray,
          config: AssociationConfig) -> tuple[list[Association], list[str]]:
    # Sorting possible label and arrow pairs by distance
    max_distance = .07*np.hypot(*masks.shape)
    options = sorted((distance_to_box(arrow, label.bbox), i, j)
                     for i, label in enumerate(labels) for j, arrow in enumerate(arrows))
    used_labels, used_arrows = set(), set()
    matches, warnings = [], []

    # Matching nearby labels and arrows without reusing them
    for distance, i, j in options:
        if distance > max_distance:
            break
        if i in used_labels or j in used_arrows:
            continue
        label, arrow = labels[i], arrows[j]

        # Checking for ambiguous label and arrow matches
        ambiguous = any((a == i and b != j or b == j and a != i) and abs(other-distance) <= 3
                        for other, a, b in options)
        used_labels.add(i)
        if ambiguous:
            matches.append(Association(label_id=label.id, color=label.color, hex=label.hex, status='ambiguous_arrow'))
            continue

        # Identifying the target region and storing the association
        used_arrows.add(j)
        region, tip, status = target_region(arrow, label, masks, config.tip_search_radius_px)
        matches.append(Association(label_id=label.id, color=label.color, hex=label.hex,
            arrow_id=arrow.arrow.id, region_id=region, estimated_tip=tip, status=status))

    # Identifying labels without matching arrows
    for i, label in enumerate(labels):
        if i not in used_labels:
            matches.append(Association(label_id=label.id, color=label.color, hex=label.hex, status='no_arrow'))

    # Checking for conflicting colors assigned to the same region
    for region in regions:
        assigned = [item for item in matches if item.region_id == region.id and item.status == 'matched']
        if len({item.hex for item in assigned}) > 1:
            for item in assigned:
                item.status = 'conflicting_colors'

    # Generating warnings for unsuccessful associations , error messages to trhow
    messages = {
        'no_arrow': 'No nearby arrow found',
        'ambiguous_arrow': 'More than one label or arrow could match',
        'no_region': 'The arrow does not reach an enclosed region',
        'ambiguous_region': 'The arrow could point to more than one region',
        'conflicting_colors': 'Different colors point to the same region',
    }
    for item in matches:
        if item.status != 'matched':
            warnings.append(f'{item.label_id} ({item.color}): {messages[item.status]}.')

    # Generating warnings for unmatched arrows
    warnings.extend(f'{arrow.arrow.id}: No matching color label.' for j, arrow in enumerate(arrows) if j not in used_arrows)
    return sorted(matches, key=lambda item: int(item.label_id[1:])), warnings