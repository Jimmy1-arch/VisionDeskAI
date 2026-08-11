"""
animation/transitions.py

Provides math utilities (like linear interpolation) for smooth animations and widget movement.
"""

from PySide6.QtCore import QPoint

def lerp_point(p1: QPoint, p2: QPoint, t: float) -> QPoint:
    """Linear interpolation between two QPoints."""
    x = p1.x() + (p2.x() - p1.x()) * t
    y = p1.y() + (p2.y() - p1.y()) * t
    return QPoint(int(x), int(y))
