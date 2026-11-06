import cv2
import numpy as np

from config import RegionConfig
from schemas import Region


def detect(drawing: np.ndarray, config: RegionConfig) -> tuple[list[Region], np.ndarray]:
    gray = cv2.cvtColor(drawing, cv2.COLOR_BGR2GRAY)
    ink = (gray < config.ink_threshold).astype(np.uint8)
    if config.gap_size_px > 1:
        size = config.gap_size_px
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, kernel)
    free = cv2.copyMakeBorder(1-ink, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    count, components, stats, _ = cv2.connectedComponentsWithStats(free, connectivity=4)
    outside = int(components[0, 0])
    components = components[1:-1, 1:-1]
    height, width = gray.shape
    masks = np.zeros(gray.shape, np.int32)
    regions = []
    for component in range(1, count):
        x, y, w, h, area = map(int, stats[component])
        if (component == outside or area < height*width*config.min_area_ratio
                or w < config.min_width_px or h < config.min_height_px):
            continue
        index = len(regions)+1
        mask = components == component
        masks[mask] = index
        distance = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 3)
        _, _, _, center = cv2.minMaxLoc(distance)
        regions.append(Region(id=f'R{index}', area=area, bbox=(x-1, y-1, x-1+w, y-1+h), center=center))
    return regions, masks
