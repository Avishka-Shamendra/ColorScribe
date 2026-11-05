type Point = { x: number; y: number };
type Stroke = { points: Point[]; width: number };

export function eraseSweep<T extends Stroke>(
  strokes: T[],
  from: Point,
  to: Point,
  radius: number,
  width: number,
  height: number,
): T[] {
  const pixel = (p: Point) => ({ x: p.x * (width - 1), y: p.y * (height - 1) });
  const a = pixel(from),
    b = pixel(to);
  const distance = (p: Point, u: Point, v: Point) => {
    const dx = v.x - u.x,
      dy = v.y - u.y;
    const t = Math.max(
      0,
      Math.min(
        1,
        ((p.x - u.x) * dx + (p.y - u.y) * dy) / (dx * dx + dy * dy || 1),
      ),
    );
    return Math.hypot(p.x - u.x - t * dx, p.y - u.y - t * dy);
  };
  const cross = (u: Point, v: Point, w: Point) =>
    (v.x - u.x) * (w.y - u.y) - (v.y - u.y) * (w.x - u.x);
  const remaining = strokes.filter(
    (s) =>
      !s.points.some((p, i) => {
        const c = pixel(s.points[Math.max(0, i - 1)]),
          d = pixel(p);
        const crossing =
          cross(a, b, c) * cross(a, b, d) < 0 &&
          cross(c, d, a) * cross(c, d, b) < 0;
        return (
          crossing ||
          Math.min(
            distance(a, c, d),
            distance(b, c, d),
            distance(c, a, b),
            distance(d, a, b),
          ) <=
            radius + s.width / 2
        );
      }),
  );
  return remaining.length === strokes.length ? strokes : remaining;
}
