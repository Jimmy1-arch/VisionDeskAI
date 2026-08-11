"""
animation/cursor_follow.py

Tracks the global mouse cursor position at high frame rates to allow the assistant to follow it.
"""

from PySide6.QtCore import QObject, QTimer, Signal, QPoint
from PySide6.QtGui import QCursor

class CursorTracker(QObject):
    position_updated = Signal(QPoint)

    def __init__(self, fps=60):
        super().__init__()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._check_cursor)
        self.timer.setInterval(1000 // fps)
        
    def start(self):
        self.timer.start()
        
    def stop(self):
        self.timer.stop()
        
    def _check_cursor(self):
        pos = QCursor.pos()
        self.position_updated.emit(pos)
