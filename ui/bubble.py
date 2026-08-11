"""
ui/bubble.py

A floating, styled speech bubble widget that displays the text response from the AI.
"""

from PySide6.QtWidgets import QWidget, QLabel, QHBoxLayout, QVBoxLayout
from PySide6.QtCore import Qt, QObject, Signal, QPointF
from PySide6.QtGui import QFont, QPainter, QColor, QRadialGradient, QPolygonF
import pynput

class ArrowWidget(QWidget):
    def __init__(self, parent=None, is_red_mode=False):
        super().__init__(parent)
        self.setFixedSize(40, 40)
        self.is_red_mode = is_red_mode
        
    def set_mode(self, is_red_mode):
        self.is_red_mode = is_red_mode
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        center = QPointF(20, 20)
        glow_radius = 18
        
        # Draw Glow
        gradient = QRadialGradient(center, glow_radius)
        if self.is_red_mode:
            gradient.setColorAt(0.0, QColor(255, 100, 100, 150))
            gradient.setColorAt(0.5, QColor(255, 100, 100, 60))
            gradient.setColorAt(1.0, QColor(255, 100, 100, 0))
        else:
            gradient.setColorAt(0.0, QColor(75, 140, 246, 150))
            gradient.setColorAt(0.5, QColor(75, 140, 246, 60))
            gradient.setColorAt(1.0, QColor(75, 140, 246, 0))
            
        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(center, glow_radius, glow_radius)
        
        # Draw pointer triangle pointing RIGHT
        poly_triangle = QPolygonF([
            QPointF(14, 13),
            QPointF(14, 27),
            QPointF(26, 20),
        ])
        
        if self.is_red_mode:
            color = QColor("#FF6464")
        else:
            color = QColor("#4B8CF6")
            
        painter.setBrush(color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPolygon(poly_triangle)

class BubbleScrollSignals(QObject):
    scroll_requested = Signal(int, int, int)

class SpeechBubble(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.scroll_signals = BubbleScrollSignals()
        self.scroll_signals.scroll_requested.connect(self.handle_global_scroll)
        self.mouse_listener = pynput.mouse.Listener(on_scroll=self.on_global_scroll)
        self.mouse_listener.start()
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(-11)
        
        self.arrow = ArrowWidget(self)
        self.layout.addWidget(self.arrow, alignment=Qt.AlignmentFlag.AlignLeft)
        
        self.bottom_layout = QHBoxLayout()
        self.bottom_layout.setContentsMargins(0, 0, 0, 0)
        self.bottom_layout.addSpacing(29) # shift bubble to bottom right
        
        self.text_label = QLabel(self)
        self.text_label.setWordWrap(True)
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.text_label.setMinimumWidth(85)
        self.text_label.setMaximumWidth(250)
        self.text_label.setMinimumHeight(22)
        
        font = QFont("Segoe UI", 10)
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.Medium)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0)
        self.text_label.setFont(font)
        
        self.bottom_layout.addWidget(self.text_label)
        self.bottom_layout.addStretch()
        
        self.layout.addLayout(self.bottom_layout)
        
        self.set_mode(False) # set default mode
        
        self.hide()

    def set_mode(self, is_detailed: bool):
        self.arrow.set_mode(is_detailed)
        
        base_style = """
            QLabel {
                color: #FFFFFF;
                background-color: %s;
                border-radius: 5px;
                padding: 3px 7px;
                border: none;
            }
        """
        if is_detailed:
            self.text_label.setStyleSheet(base_style % "#FF6464")
        else:
            self.text_label.setStyleSheet(base_style % "#4B8CF6")

    def show_message(self, text: str, pos):
        self.text_label.setText(text)
        self.adjustSize()
        
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import QBoxLayout
        screen = QGuiApplication.screenAt(pos)
        if not screen:
            screen = QGuiApplication.primaryScreen()
            
        screen_geom = screen.availableGeometry()
        bubble_w = self.width()
        bubble_h = self.height()
        
        # Default: Bubble to the right of the target
        x = pos.x() - 26
        y = pos.y() - 20
        is_flipped = False
        
        if x + bubble_w > screen_geom.right():
            is_flipped = True
            
        if is_flipped:
            self.layout.setAlignment(self.arrow, Qt.AlignmentFlag.AlignRight)
            self.bottom_layout.setDirection(QBoxLayout.Direction.RightToLeft)
            # ArrowWidget is 40x40. Tip is at x=26 relative to ArrowWidget.
            # When RightAligned, ArrowWidget left edge is at bubble_w - 40.
            # Tip is at (bubble_w - 40) + 26 = bubble_w - 14 relative to SpeechBubble.
            x = pos.x() - bubble_w + 14
        else:
            self.layout.setAlignment(self.arrow, Qt.AlignmentFlag.AlignLeft)
            self.bottom_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            x = pos.x() - 26
            
        if y + bubble_h > screen_geom.bottom():
            y = pos.y() - bubble_h - 20
            
        if x < screen_geom.left():
            x = screen_geom.left() + 10
            
        if y < screen_geom.top():
            y = screen_geom.top() + 10

        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()

    def on_global_scroll(self, x, y, dx, dy):
        if self.isVisible():
            # dx and dy might be floats in some environments, cast to int safely
            self.scroll_signals.scroll_requested.emit(int(x), int(y), int(dy))

    def handle_global_scroll(self, x, y, dy):
        pass
