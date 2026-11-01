import cv2
import numpy as np
from PIL import Image, ImageDraw
from ..config import settings

config = settings['regions']


def rasterize(strokes, width, height):
    image = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(image)
    for stroke in strokes:
        points = [(round(p.x * (width - 1)), round(p.y * (height - 1))) for p in stroke.points]
        radius = stroke.width / 2
        draw.line(points, fill='black', width=round(stroke.width), joint='curve')
        for x, y in points:
            draw.ellipse((x-radius, y-radius, x+radius, y+radius), fill='black')
    return image


def extract_regions(image):
    gray = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2GRAY)
    ink = (gray <= 160).astype('uint8')
    ink[[0, -1], :] = 1
    ink[:, [0, -1]] = 1
    # Repair only small gaps in the segmentation mask; preserve the original artwork.
    radius = max(1, min(config['max_gap_radius'], round(image.width / 200)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*radius+1, 2*radius+1))
    ink = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, kernel)
    _, labels, stats, _ = cv2.connectedComponentsWithStats(1-ink, connectivity=4)
    edge_regions = set(np.concatenate((labels[1], labels[-2], labels[:, 1], labels[:, -2])).tolist()) - {0}
    # A divider creates multiple edge regions; a lone outside region remains unsafe.
    outside = edge_regions if len(edge_regions) < 2 else set()
    valid = {i for i in range(1, len(stats)) if i not in outside
             and 20 <= stats[i, cv2.CC_STAT_AREA] <= labels.size * config['max_area_fraction']}
    return labels, valid


def target_region(labels, valid, point, direction=None):
    height, width = labels.shape
    x, y = round(point[0] * (width - 1)), round(point[1] * (height - 1))
    region = int(labels[y, x])
    if region in valid:
        return region
    if region != 0:
        return None
    if direction is not None:
        dx, dy = direction
        for distance in [3, 6, 10, 15]:
            px, py = round(x + dx * distance), round(y + dy * distance)
            if 0 <= px < width and 0 <= py < height:
                candidate = int(labels[py, px])
                if candidate in valid:
                    return candidate
                if candidate != 0:
                    break
    return None
