import math

import numpy as np
from PIL import Image, ImageDraw


def stroke_bounds(stroke, width, height):
    points = np.array([(p.x*(width-1), p.y*(height-1)) for p in stroke.points])
    radius = stroke.width/2
    return np.concatenate((points.min(axis=0)-radius, points.max(axis=0)+radius))


def group_strokes(strokes, width, height, excluded=()):
    excluded = set(excluded)
    bounds = {i: stroke_bounds(stroke, width, height) for i, stroke in enumerate(strokes)
              if i not in excluded and stroke.tool != 'arrow'}
    groups = []
    # Start with letter bodies, then attach smaller marks such as dots and bars.
    for i in sorted(bounds, key=lambda i: -(bounds[i][3]-bounds[i][1])):
        box = bounds[i]
        choices = []
        for j, group in enumerate(groups):
            for k in group:
                other = bounds[k]
                height = max(box[3]-box[1], other[3]-other[1])
                gap_x = max(0, box[0]-other[2], other[0]-box[2])
                gap_y = max(0, box[1]-other[3], other[1]-box[3])
                same_line = abs((box[1]+box[3]-other[1]-other[3])/2) <= .55*height
                accent = gap_x == 0 and gap_y <= .5*height
                if gap_x <= 1.5*height and (same_line or accent):
                    choices.append((gap_x+gap_y, j))
        if choices:
            groups[min(choices)[1]].append(i)
        else:
            groups.append([i])
    # Join neighboring letter groups across ordinary spaces within a phrase.
    changed = True
    while changed:
        changed = False
        for i in range(len(groups)):
            a = group_bounds(groups[i], bounds)
            for j in range(i+1, len(groups)):
                b = group_bounds(groups[j], bounds)
                height = min(a[3]-a[1], b[3]-b[1])
                gap = max(0, a[0]-b[2], b[0]-a[2])
                if gap <= 1.5*height and abs((a[1]+a[3]-b[1]-b[3])/2) <= .5*height:
                    groups[i].extend(groups.pop(j))
                    changed = True
                    break
            if changed:
                break
    return sorted((sorted(group) for group in groups), key=lambda group: (group_bounds(group, bounds)[1], group_bounds(group, bounds)[0]))


def group_bounds(group, bounds):
    boxes = np.array([bounds[i] for i in group])
    return np.concatenate((boxes[:, :2].min(axis=0), boxes[:, 2:].max(axis=0)))


def crop_strokes(strokes, width, height):
    boxes = {i: stroke_bounds(stroke, width, height) for i, stroke in enumerate(strokes)}
    left, top, right, bottom = group_bounds(list(boxes), boxes)
    padding = max(8, round((bottom-top)*.15))
    box = (math.floor(left)-padding, math.floor(top)-padding,
           math.ceil(right)+padding+1, math.ceil(bottom)+padding+1)
    image = Image.new('RGB', (box[2]-box[0], box[3]-box[1]), 'white')
    draw = ImageDraw.Draw(image)
    # Render only this group's strokes, even when an arrow crosses its box.
    for stroke in strokes:
        points = [(p.x*(width-1)-box[0], p.y*(height-1)-box[1]) for p in stroke.points]
        draw.line(points, fill='black', width=round(stroke.width), joint='curve')
        radius = stroke.width/2
        for x, y in points:
            draw.ellipse((x-radius,y-radius,x+radius,y+radius), fill='black')
    return image, box
