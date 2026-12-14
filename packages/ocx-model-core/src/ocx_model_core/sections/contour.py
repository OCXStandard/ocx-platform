"""2-D section contour primitives in the OCX bar-section u-v frame (pure Python)."""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Point = tuple[float, float]
Ring = tuple[Point, ...]

MAX_SEG_DEG = 5.0
CIRCLE_SEGS = 64
_EPS = 1e-12


@dataclass(frozen=True)
class SectionContour:
    """Outer ring (CCW) and hole rings (CW); no repeated last point."""
    outer: Ring
    holes: tuple[Ring, ...] = ()


def rect(u0: float, u1: float, v0: float, v1: float) -> list[Point]:
    return [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]


def arc(cu: float, cv: float, r: float, a0: float, a1: float,
        max_seg_deg: float = MAX_SEG_DEG) -> list[Point]:
    """Points from angle ``a0`` to ``a1`` [rad], both included, in the sweep direction.

    Multiples of 90° inside the sweep are always sampled so the arc reaches
    its axis-aligned extremes exactly.
    """
    lo, hi = min(a0, a1), max(a0, a1)
    quarter = math.pi / 2
    inner = [k * quarter for k in range(math.floor(lo / quarter) + 1,
                                        math.ceil(hi / quarter))]
    if a1 < a0:
        inner.reverse()
    knots = [a0, *inner, a1]
    step = math.radians(max_seg_deg)
    pts = [(cu + r * math.cos(a0), cv + r * math.sin(a0))]
    for s, e in zip(knots, knots[1:]):
        n = max(1, math.ceil(abs(e - s) / step - 1e-9))
        for i in range(1, n + 1):
            a = s + (e - s) * i / n
            pts.append((cu + r * math.cos(a), cv + r * math.sin(a)))
    return pts


def circle(cu: float, cv: float, r: float, n: int = CIRCLE_SEGS) -> list[Point]:
    return [(cu + r * math.cos(2 * math.pi * k / n), cv + r * math.sin(2 * math.pi * k / n))
            for k in range(n)]


def regular_polygon(n: int, across_flats: float) -> list[Point]:
    """Regular n-gon centred on the origin with one flat at the bottom."""
    radius = across_flats / 2.0 / math.cos(math.pi / n)
    start = -math.pi / 2 + math.pi / n
    return [(radius * math.cos(start + 2 * math.pi * k / n),
             radius * math.sin(start + 2 * math.pi * k / n)) for k in range(n)]


def fillet(prev: Point, corner: Point, nxt: Point, r: float) -> list[Point]:
    """Replace ``corner`` of the path prev → corner → nxt by a tangent arc of radius r.

    Raises ValueError when the fillet does not fit on the adjacent segments.
    """
    if r <= 0:
        return [corner]
    l1 = math.dist(prev, corner)
    l2 = math.dist(corner, nxt)
    if l1 < _EPS or l2 < _EPS:
        raise ValueError("fillet on a zero-length segment")
    d1 = ((corner[0] - prev[0]) / l1, (corner[1] - prev[1]) / l1)
    d2 = ((nxt[0] - corner[0]) / l2, (nxt[1] - corner[1]) / l2)
    cross = d1[0] * d2[1] - d1[1] * d2[0]
    phi = math.atan2(abs(cross), d1[0] * d2[0] + d1[1] * d2[1])
    if phi < 1e-9:
        return [corner]
    tangent = r * math.tan(phi / 2)
    if tangent > l1 + _EPS or tangent > l2 + _EPS:
        raise ValueError(f"fillet r={r:g} does not fit (tangent length {tangent:g})")
    side = 1.0 if cross > 0 else -1.0
    p1 = (corner[0] - d1[0] * tangent, corner[1] - d1[1] * tangent)
    cu, cv = p1[0] - side * r * d1[1], p1[1] + side * r * d1[0]
    a0 = math.atan2(p1[1] - cv, p1[0] - cu)
    return arc(cu, cv, r, a0, a0 + side * phi)


def signed_area(ring: Sequence[Point]) -> float:
    n = len(ring)
    return 0.5 * sum(ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1]
                     for i in range(n))


def _orient(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_cross(p1: Point, p2: Point, q1: Point, q2: Point) -> bool:
    """True if closed segments p1p2 and q1q2 touch or intersect."""
    d1, d2 = _orient(q1, q2, p1), _orient(q1, q2, p2)
    d3, d4 = _orient(p1, p2, q1), _orient(p1, p2, q2)
    if ((d1 > _EPS and d2 < -_EPS) or (d1 < -_EPS and d2 > _EPS)) and \
            ((d3 > _EPS and d4 < -_EPS) or (d3 < -_EPS and d4 > _EPS)):
        return True

    def on(a: Point, b: Point, c: Point, d: float) -> bool:
        return abs(d) <= _EPS and (min(a[0], b[0]) - _EPS <= c[0] <= max(a[0], b[0]) + _EPS
                                   and min(a[1], b[1]) - _EPS <= c[1] <= max(a[1], b[1]) + _EPS)

    return on(q1, q2, p1, d1) or on(q1, q2, p2, d2) or on(p1, p2, q1, d3) or on(p1, p2, q2, d4)


def is_simple(ring: Sequence[Point]) -> bool:
    """At least 3 points, non-zero area, and no two non-adjacent edges touch."""
    n = len(ring)
    if n < 3 or abs(signed_area(ring)) <= _EPS:
        return False
    edges = [(ring[i], ring[(i + 1) % n]) for i in range(n)]
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _segments_cross(*edges[i], *edges[j]):
                return False
    return True


def _point_in_ring(p: Point, ring: Sequence[Point]) -> bool:
    """Even-odd ray casting along +u."""
    inside = False
    n = len(ring)
    for i in range(n):
        (u0, v0), (u1, v1) = ring[i], ring[(i + 1) % n]
        if (v0 > p[1]) != (v1 > p[1]) and p[0] < u0 + (p[1] - v0) * (u1 - u0) / (v1 - v0):
            inside = not inside
    return inside


def _rings_touch(a: Sequence[Point], b: Sequence[Point]) -> bool:
    """True if any edge of ring ``a`` touches or crosses any edge of ring ``b``."""
    ea = [(a[i], a[(i + 1) % len(a)]) for i in range(len(a))]
    eb = [(b[i], b[(i + 1) % len(b)]) for i in range(len(b))]
    return any(_segments_cross(*p, *q) for p in ea for q in eb)


def holes_valid(outer: Sequence[Point], holes: Sequence[Sequence[Point]]) -> bool:
    """Holes lie strictly inside ``outer`` and are disjoint from each other."""
    for i, hole in enumerate(holes):
        if _rings_touch(hole, outer) or not _point_in_ring(hole[0], outer):
            return False
        for other in holes[i + 1:]:
            if (_rings_touch(hole, other) or _point_in_ring(hole[0], other)
                    or _point_in_ring(other[0], hole)):
                return False
    return True


def _clean(ring: Sequence[Point], du: float, dv: float, ccw: bool) -> Ring:
    out: list[Point] = []
    for u, v in ring:
        p = (u - du, v - dv)
        if not out or math.dist(out[-1], p) > _EPS:
            out.append(p)
    while len(out) > 1 and math.dist(out[0], out[-1]) <= _EPS:
        out.pop()
    if (signed_area(out) > 0) != ccw:
        out.reverse()
    return tuple(out)


def normalise(outer: Sequence[Point], holes: Sequence[Sequence[Point]] = ()) -> SectionContour:
    """Translate so the outer bounding-box lower-left is (0, 0); orient and de-duplicate rings."""
    du = min(u for u, _ in outer)
    dv = min(v for _, v in outer)
    return SectionContour(
        outer=_clean(outer, du, dv, ccw=True),
        holes=tuple(_clean(h, du, dv, ccw=False) for h in holes),
    )
