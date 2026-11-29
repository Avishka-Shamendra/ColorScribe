import cv2
import numpy as np

from config import RegionConfig
from schemas import Region

# Step 1 - Detecting enclosed regions and generating their pixel masks

def detect(drawing: np.ndarray, config: RegionConfig) -> tuple[list[Region], np.ndarray]:
    # Converting to grayscale and identifying ink pixels
    gray = cv2.cvtColor(drawing, cv2.COLOR_BGR2GRAY)
    ink = (gray < config.ink_threshold).astype(np.uint8)

    # Closing small gaps in sketch outlines
    if config.gap_size_px > 1:
        size = config.gap_size_px
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        padded = cv2.copyMakeBorder(ink, size, size, size, size, cv2.BORDER_CONSTANT, value=1)
        closed = cv2.morphologyEx(padded, cv2.MORPH_CLOSE, kernel)
        ink = np.maximum(ink, closed[size:-size, size:-size])

    # Treating the canvas edges as closed boundaries
    free = cv2.copyMakeBorder(1-ink, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)

    # Identifying regions using connected component analysis
    count, components, stats, _ = cv2.connectedComponentsWithStats(free, connectivity=4)
    components = components[1:-1, 1:-1]
    height, width = gray.shape
    masks = np.zeros(gray.shape, np.int32)
    regions = []

    for component in range(1, count):
        x, y, w, h, area = map(int, stats[component])

        # Ignoring regions that are too small
        if (area < height*width*config.min_area_ratio
                or w < config.min_width_px or h < config.min_height_px):
            continue

        # Assigning a unique id and pixel mask to each region
        index = len(regions)+1
        mask = components == component
        masks[mask] = index

        # Finding the point farthest from the region boundary
        bounded = cv2.copyMakeBorder(mask.astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
        distance = cv2.distanceTransform(bounded, cv2.DIST_L2, 3)[1:-1, 1:-1]
        _, _, _, center = cv2.minMaxLoc(distance)

        # Storing region properties
        regions.append(Region(id=f'R{index}', area=area, bbox=(x-1, y-1, x-1+w, y-1+h), center=center))

    return regions, masks
