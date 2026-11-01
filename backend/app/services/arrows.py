import numpy as np


def arrow_target(annotation, width, height):
    if annotation.target:
        target = (annotation.target.x, annotation.target.y)
        approach = annotation.arrow_approach or annotation.arrow_tail
        if approach:
            vector = np.array([(target[0]-approach.x)*(width-1),
                               (target[1]-approach.y)*(height-1)])
            length = np.linalg.norm(vector)
            if length > 0:
                return target, tuple(vector / length)
        return target, None
    if not annotation.arrows:
        raise ValueError('Add an arrow or choose a target inside the shape.')
    # The longest stroke is the shaft; its final point is the intended tip.
    shaft = max(annotation.arrows, key=lambda s: sum(np.hypot((b.x-a.x)*width, (b.y-a.y)*height) for a, b in zip(s.points, s.points[1:])))
    points = shaft.points
    if len(points) < 2:
        raise ValueError('Draw the arrow shaft from the label toward the shape.')
    end = points[-1]
    # A continuous arrowhead doubles back from its tip.
    start = points[0]
    distances = [np.hypot((p.x-start.x)*width, (p.y-start.y)*height) for p in points]
    farthest = int(np.argmax(distances))
    if farthest > len(points) * 0.45 and distances[farthest] > distances[-1] * 1.12:
        end = points[farthest]
        points = points[:farthest+1]
    before = points[max(0, len(points)-max(2, len(points)//5))]
    vector = np.array([(end.x-before.x)*width, (end.y-before.y)*height])
    norm = np.linalg.norm(vector)
    if norm < 2:
        raise ValueError('Arrow direction is unclear. Choose its target manually.')
    return (end.x, end.y), tuple(vector / norm)
