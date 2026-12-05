"""Where lines meet cards, and how they curve. No Qt widgets, only shapes.

An anchor is a side of a card (t, r, b or l) and a place along it from 0 to 1.
Lines leave and enter a card straight out of the side they are anchored to, so
a line never jumps to another side when a card moves: only the user moves it.
"""

from __future__ import annotations

import math

from PyQt6.QtCore import QLineF, QPointF, QRectF
from PyQt6.QtGui import QPainterPath, QPolygonF

from forge.core.mindmap import Anchor

# Where an anchor snaps to, along a side; Alt places it freely.
MAGNETS = (0.25, 0.5, 0.75)
# Anchors stay off the rounded corners.
T_MIN, T_MAX = 0.06, 0.94
_NORMALS = {"t": (0.0, -1.0), "r": (1.0, 0.0), "b": (0.0, 1.0), "l": (-1.0, 0.0)}


def point(rect: QRectF, anchor: Anchor) -> QPointF:
    """The scene point of ``anchor`` on a card's ``rect``."""
    t = anchor.t
    if anchor.side == "t":
        return QPointF(rect.left() + t * rect.width(), rect.top())
    if anchor.side == "b":
        return QPointF(rect.left() + t * rect.width(), rect.bottom())
    if anchor.side == "l":
        return QPointF(rect.left(), rect.top() + t * rect.height())
    return QPointF(rect.right(), rect.top() + t * rect.height())


def normal(side: str) -> QPointF:
    dx, dy = _NORMALS.get(side, (1.0, 0.0))
    return QPointF(dx, dy)


def nearest(rect: QRectF, at: QPointF, snap: float = 0.0) -> Anchor:
    """The anchor on ``rect``'s border closest to ``at``. With ``snap`` (in
    scene units), it jumps to a magnet that is at most that far away."""
    candidates = []
    for side in ("t", "r", "b", "l"):
        horizontal = side in ("t", "b")
        length = rect.width() if horizontal else rect.height()
        if length <= 0:
            continue
        offset = (at.x() - rect.left()) if horizontal else (at.y() - rect.top())
        t = min(T_MAX, max(T_MIN, offset / length))
        anchor = Anchor(side, t)
        candidates.append((QLineF(point(rect, anchor), at).length(), anchor, length))
    if not candidates:
        return Anchor("r", 0.5)
    _distance, anchor, length = min(candidates, key=lambda c: c[0])
    if snap > 0:
        magnet = min(MAGNETS, key=lambda m: abs(m - anchor.t))
        if abs(magnet - anchor.t) * length <= snap:
            anchor = Anchor(anchor.side, magnet)
    return anchor


def facing(rect: QRectF, toward: QPointF) -> Anchor:
    """The middle of the side of ``rect`` that faces ``toward``: where lines go
    that nobody placed yet (Tab, older maps)."""
    center = rect.center()
    dx, dy = toward.x() - center.x(), toward.y() - center.y()
    if abs(dx) >= rect.width() / 2 or abs(dy) < 1:
        return Anchor("r" if dx >= 0 else "l", 0.5)
    return Anchor("b" if dy > 0 else "t", 0.5)


def automatic(source: QRectF, target: QRectF) -> tuple[Anchor, Anchor]:
    """Anchors for a line between two cards that nobody placed."""
    a, b = source.center(), target.center()
    horizontal = abs(b.x() - a.x()) >= max(source.width(), target.width()) / 2
    if horizontal or abs(b.y() - a.y()) < 1:
        right = b.x() >= a.x()
        return Anchor("r" if right else "l", 0.5), Anchor("l" if right else "r", 0.5)
    down = b.y() > a.y()
    return Anchor("b" if down else "t", 0.5), Anchor("t" if down else "b", 0.5)


def curve(start: QPointF, start_side: str, end: QPointF, end_side: str | None) -> QPainterPath:
    """A soft curve leaving ``start`` straight out of its side and arriving at
    ``end`` straight into its side (or just arriving, while being dragged)."""
    distance = QLineF(start, end).length()
    reach = min(160.0, max(40.0, distance * 0.4))
    out = normal(start_side)
    c1 = start + out * reach
    c2 = end + normal(end_side) * reach if end_side else end
    path = QPainterPath(start)
    path.cubicTo(c1, c2, end)
    return path


def arrowhead(path: QPainterPath, size: float) -> QPolygonF:
    """A small triangle at the end of ``path``, pointing along it."""
    end = path.pointAtPercent(1.0)
    before = path.pointAtPercent(max(0.0, 1.0 - min(0.2, 12.0 / max(1.0, path.length()))))
    angle = math.atan2(end.y() - before.y(), end.x() - before.x())
    left = angle + math.radians(150)
    right = angle - math.radians(150)
    return QPolygonF(
        [
            end,
            QPointF(end.x() + size * math.cos(left), end.y() + size * math.sin(left)),
            QPointF(end.x() + size * math.cos(right), end.y() + size * math.sin(right)),
        ]
    )


def border_distance(rect: QRectF, at: QPointF) -> float:
    """How far ``at`` is from the border of ``rect`` (inside or outside)."""
    if rect.contains(at):
        return min(
            at.x() - rect.left(), rect.right() - at.x(), at.y() - rect.top(), rect.bottom() - at.y()
        )
    dx = max(rect.left() - at.x(), 0.0, at.x() - rect.right())
    dy = max(rect.top() - at.y(), 0.0, at.y() - rect.bottom())
    return math.hypot(dx, dy)
