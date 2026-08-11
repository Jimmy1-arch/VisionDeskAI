"""
ui/overlay.py

An invisible, full-screen widget used to draw highlights and bounding boxes over other applications.
"""

from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QRect
from PySide6.QtGui import QPainter, QColor, QPen

class OverlayWidget(QWidget):
    def __init__(self, screen_geometry):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setGeometry(screen_geometry)
        
        self.highlight_rect = None

    def show_highlight(self, rect: QRect):
        self.highlight_rect = rect
        self.show()
        self.update()
        
    def hide_highlight(self):
        self.highlight_rect = None
        self.hide()
        
    def paintEvent(self, event):
        if not self.highlight_rect:
            return
            
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Dim the rest of the screen slightly
        painter.fillRect(self.rect(), QColor(0, 0, 0, 30))
        
        # Draw a sharp rectangle around it
        pen = QPen(QColor(0, 150, 255, 255))
        pen.setWidth(2)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(self.highlight_rect, 4, 4)
