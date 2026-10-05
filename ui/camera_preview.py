"""
ui/camera_preview.py

A frameless window widget that displays a live webcam feed for the Red Mode feature.
"""

import cv2
from PIL import Image
from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout, QGraphicsDropShadowEffect
from PySide6.QtCore import Qt, QTimer, QPoint, QRectF
from PySide6.QtGui import QImage, QPixmap, QPainter, QPainterPath, QPen, QColor, QFont, QBrush, QLinearGradient
from utils.logger import setup_logger

logger = setup_logger("CameraPreview")

class CameraPreviewWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Camera Preview (Clicky)")
        # Frameless window and transparent background
        self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.setFixedSize(640, 480) # Increased to account for drop shadow and border margins
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10) # Margin for shadow
        
        self.image_label = QLabel(self)
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.image_label)
        
        # Add drop shadow
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setXOffset(0)
        shadow.setYOffset(4)
        shadow.setColor(QColor(0, 0, 0, 160))
        self.image_label.setGraphicsEffect(shadow)
        
        self.drag_pos = None
        self.blink_state = True
        self.frame_count = 0
        
        self.cap = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_frame)
        self.latest_rgb_frame = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if self.drag_pos is not None:
            delta = event.globalPosition().toPoint() - self.drag_pos
            self.move(self.pos() + delta)
            self.drag_pos = event.globalPosition().toPoint()
            
    def mouseReleaseEvent(self, event):
        self.drag_pos = None

    def start_camera(self):
        if self.cap is None:
            logger.info("Starting live camera feed...")
            self.cap = cv2.VideoCapture(0)
            if not self.cap.isOpened():
                logger.error("Failed to open camera.")
                self.cap = None
                return
            
            # Start timer for ~30 FPS
            self.timer.start(33)
            self.show()

    def stop_camera(self):
        if self.cap is not None:
            logger.info("Stopping live camera feed...")
            self.timer.stop()
            self.cap.release()
            self.cap = None
            self.latest_rgb_frame = None
            self.hide()

    def update_frame(self):
        if self.cap is None:
            return
            
        ret, frame = self.cap.read()
        if ret:
            # Convert BGR to RGB
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            self.latest_rgb_frame = frame_rgb
            
            # Convert to QImage for display
            h, w, ch = frame_rgb.shape
            bytes_per_line = ch * w
            qt_image = QImage(frame_rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
            
            # Scale down to fit the label (480x360)
            target_width = self.width() - 20
            target_height = self.height() - 20
            raw_pixmap = QPixmap.fromImage(qt_image).scaled(target_width, target_height, Qt.AspectRatioMode.KeepAspectRatioByExpanding)
            
            # Create a blank pixmap for drawing
            canvas = QPixmap(target_width, target_height)
            canvas.fill(Qt.GlobalColor.transparent)
            
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            
            # Create clipping path (sharp corners)
            rect = QRectF(0, 0, target_width, target_height)
            path = QPainterPath()
            path.addRect(rect)
            
            # Draw the video frame inside the path
            painter.setClipPath(path)
            
            # Center the image if it doesn't match perfectly
            x_offset = (target_width - raw_pixmap.width()) // 2
            y_offset = (target_height - raw_pixmap.height()) // 2
            painter.drawPixmap(x_offset, y_offset, raw_pixmap)
            
            # Draw Title Bar Overlay (Gradient)
            gradient = QLinearGradient(0, 0, target_width / 2, 0)
            gradient.setColorAt(0, QColor(255, 60, 60, 230))
            gradient.setColorAt(1, QColor(255, 60, 60, 0))
            
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QBrush(gradient))
            painter.drawRect(0, 0, target_width, 36)
            
            # Draw Title Text
            painter.setPen(QColor(255, 255, 255))
            font = QFont("Arial", 9, QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(12, 17, "ASSISTANT: ")
            
            # Calculate offset for the rest of the text
            hello_x = 12 + painter.fontMetrics().horizontalAdvance("ASSISTANT: ")
            
            # Draw Hello Guys and instruction text in italics
            inst_font = QFont("Arial", 8, QFont.Weight.Normal, True)
            painter.setFont(inst_font)
            painter.drawText(hello_x, 17, "Hello Guys,")
            painter.drawText(hello_x, 30, "wait for sometime for the assistant to capture image")
            
            painter.setClipping(False) # Remove clipping for borders
            
            # Draw a glowing red border (sharp corners)
            painter.setBrush(Qt.BrushStyle.NoBrush) # FIX: Don't fill the whole window with gradient!
            pen = QPen(QColor(255, 60, 60, 200))
            pen.setWidth(4)
            painter.setPen(pen)
            painter.drawRect(rect)
            
            # HUD Overlay: Blinking "REC" dot and text
            if self.blink_state:
                painter.setBrush(QBrush(QColor(255, 60, 60)))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(target_width - 70, 7, 10, 10)
            
            # Toggle blink state every ~15 frames (approx 500ms)
            self.frame_count += 1
            if self.frame_count % 15 == 0:
                self.blink_state = not self.blink_state
                
            # Text "REC"
            painter.setPen(QColor(255, 255, 255))
            font = QFont("Baskerville", 10, QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(target_width - 55, 17, "REC")
            
            painter.end()
            self.image_label.setPixmap(canvas)

    def get_current_frame(self) -> Image.Image:
        """Returns the latest captured frame as a PIL Image."""
        if self.latest_rgb_frame is not None:
            return Image.fromarray(self.latest_rgb_frame)
        else:
            return Image.new('RGB', (1280, 720), color='black')
