import math
from PySide6.QtWidgets import QWidget, QApplication
from PySide6.QtCore import Qt, Signal, QPoint, QRect, QTimer
from PySide6.QtGui import QPainter, QPen, QColor, QBrush, QPainterPath

class SelectionOverlay(QWidget):
    # Signals: monitor_index, list of points, (width, height)
    selected = Signal(int, list, tuple)
    cancelled = Signal()

    def __init__(self, monitor_index, geometry):
        super().__init__()
        self.monitor_index = monitor_index
        self.original_geometry = geometry
        
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(geometry)
        
        self.points = []
        self.is_drawing = False
        self.fade_alpha = 255
        self.fade_timer = QTimer()
        self.fade_timer.timeout.connect(self._animate_fade)
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        # Draw a nearly invisible fill to receive mouse events
        painter.fillRect(self.rect(), QColor(0, 0, 0, 1))
        
        # Optional: Light dim
        painter.fillRect(self.rect(), QColor(0, 0, 0, 30))
        
        if not self.points:
            return
            
        path = QPainterPath()
        path.moveTo(self.points[0])
        for p in self.points[1:]:
            path.lineTo(p)
            
        if not self.is_drawing and len(self.points) > 1:
            path.closeSubpath()
            
        color = QColor(255, 0, 0, self.fade_alpha)
        pen = QPen(color, 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.drawPath(path)
        
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.points = [event.pos()]
            self.is_drawing = True
            self.fade_alpha = 255
            self.update()
            
    def mouseMoveEvent(self, event):
        if self.is_drawing:
            new_pos = event.pos()
            if self.points:
                last_pos = self.points[-1]
                # Throttle points: skip if closer than 2px
                dist = math.hypot(new_pos.x() - last_pos.x(), new_pos.y() - last_pos.y())
                if dist < 2.0:
                    return
                    
            self.points.append(new_pos)
            
            # Dirty rect update for performance
            if len(self.points) >= 2:
                p1 = self.points[-2]
                p2 = self.points[-1]
                # 10px padding for stroke width
                rect = QRect(p1, p2).normalized().adjusted(-10, -10, 10, 10)
                self.update(rect)
                
    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.is_drawing:
            self.is_drawing = False
            
            if len(self.points) < 8:
                self.points = []
                self.update()
                return
                
            # Check bounding box
            min_x = min(p.x() for p in self.points)
            max_x = max(p.x() for p in self.points)
            min_y = min(p.y() for p in self.points)
            max_y = max(p.y() for p in self.points)
            
            if (max_x - min_x) < 12 or (max_y - min_y) < 12:
                self.points = []
                self.update()
                return
                
            self.update()
            
            # Start fade out
            self.fade_timer.start(16)
            
            # Emit selected
            pts_tuples = [(p.x(), p.y()) for p in self.points]
            self.selected.emit(self.monitor_index, pts_tuples, (self.width(), self.height()))
            
    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()
            
    def _animate_fade(self):
        self.fade_alpha -= 10
        if self.fade_alpha <= 0:
            self.fade_alpha = 0
            self.fade_timer.stop()
        self.update()
