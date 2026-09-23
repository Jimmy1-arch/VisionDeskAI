"""
ui/assistant.py

The main floating Assistant widget that renders the Clicky character using PySide6 drawing primitives.
"""

import math
from PySide6.QtWidgets import QWidget
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPainter, QColor, QRadialGradient, QPolygonF
from PySide6.QtCore import QPointF
import random
from utils.logger import setup_logger

logger = setup_logger("AssistantWidget")

class AssistantWidget(QWidget):
    def __init__(self):
        super().__init__()
        # Frameless, always on top, no taskbar, tool, transparent to input
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.Tool |
            Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.size_val = 80
        self.setFixedSize(self.size_val, self.size_val)
        
        # Breathing animation variables
        self.breathe_scale = 1.0
        self.breathe_timer = QTimer(self)
        self.breathe_timer.timeout.connect(self.update_breathing)
        self.breathe_timer.start(50)
        self.time_counter = 0.0
        
        # Application state for visual changes
        self.app_state = "IDLE"
        self.is_red_mode = False
        self.is_local_mode = False
        
        # Waveform state
        self.wave_heights = [0.2, 0.4, 0.6, 0.4, 0.2]
        self.wave_targets = [0.2, 0.4, 0.6, 0.4, 0.2]
        
    def set_state(self, state_name: str, is_voice_mode: bool = False):
        self.app_state = state_name
        self.is_voice_mode = is_voice_mode
        self.set_audio_level(0.0)
        self.update()

    def toggle_learning_mode(self, is_enabled: bool):
        self.is_learning_mode = is_enabled
        logger.info(f"UI Learning Mode set to: {is_enabled}")
        self.update()
        
    def set_mode(self, is_local_mode: bool):
        self.is_local_mode = is_local_mode
        self.update()
        
    def set_audio_level(self, level: float):
        # Store the raw audio level for the breathing animation to use
        self.current_audio_level = level
        
    def update_breathing(self):
        self.time_counter += 0.1
        
        if self.app_state == "PROCESSING":
            # No pulse during loading
            self.breathe_scale = 1.0
        elif self.app_state in ("LISTENING", "ANSWERING"):
            # Medium pulse
            self.breathe_scale = 1.0 + 0.15 * math.sin(self.time_counter * 2)
        else:
            # Slow breathing (IDLE)
            self.breathe_scale = 1.0 + 0.1 * math.sin(self.time_counter)
            
        # Update waveform heights dynamically
        if self.app_state in ("LISTENING", "PROCESSING", "ANSWERING"):
            base = 0.2
            level = getattr(self, 'current_audio_level', 0.0)
            
            # Envelope shapes the wave so the center bars are naturally taller (diamond shape)
            envelope = [0.4, 0.7, 1.0, 0.7, 0.4]
            
            for i in range(5):
                if level > 0.02:
                    # Active audio: wavy effect based on real audio level
                    peak = base + (level * 0.8)
                    
                    # Phase shift based on index creates the left-to-right rippling wave
                    phase = i * 1.2
                    # Sine wave from 0.2 to 1.0 to ensure the wave keeps moving but doesn't flatten completely
                    wave_mult = 0.2 + 0.8 * ((math.sin(self.time_counter * 4.0 - phase) + 1.0) / 2.0)
                    
                    target = base + ((peak - base) * envelope[i] * wave_mult)
                else:
                    # No audio (e.g. idle or processing)
                    if self.app_state == "PROCESSING":
                        # Gentle idle wave when processing
                        phase = i * 1.5
                        wave_mult = (math.sin(self.time_counter * 3.0 - phase) + 1.0) / 2.0
                        target = base + (0.3 * envelope[i] * wave_mult)
                    else:
                        # Flat when just listening/answering but silent
                        target = base
                
                # Lerp towards target for smooth animation
                self.wave_heights[i] += (target - self.wave_heights[i]) * 0.3
        
        self.update()
        
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        center = self.rect().center()
        base_radius = 12 * self.breathe_scale
        glow_radius = 28 * self.breathe_scale
        
        # Draw Glow
        if self.app_state != "PROCESSING":
            gradient = QRadialGradient(center, glow_radius)
            if self.is_red_mode:
                gradient.setColorAt(0.0, QColor(255, 60, 60, 200))
                gradient.setColorAt(0.5, QColor(255, 60, 60, 80))
                gradient.setColorAt(1.0, QColor(255, 60, 60, 0))
            else:
                gradient.setColorAt(0.0, QColor(30, 100, 255, 200))
                gradient.setColorAt(0.5, QColor(30, 100, 255, 80))
                gradient.setColorAt(1.0, QColor(30, 100, 255, 0))
            
            painter.setBrush(gradient)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(center, glow_radius, glow_radius)
        
        # Draw inner icon (Arrow)
        if self.app_state == "PROCESSING":
            # Draw continuous circular fading spinner
            from PySide6.QtGui import QConicalGradient, QPen
            from PySide6.QtCore import QRectF
            
            painter.save()
            painter.translate(center)
            
            # Continuous rotation: time_counter increments by 0.1 every 50ms = 2 per sec. 
            # 2 * 180 = 360 degrees per second
            rotation_angle = (self.time_counter * 180) % 360
            painter.rotate(rotation_angle)
            
            spinner_radius = glow_radius * 0.25
            thickness = 2.5
            
            gradient = QConicalGradient(0, 0, 0)
            if self.is_red_mode:
                gradient.setColorAt(0.0, QColor(255, 100, 100, 0))
                gradient.setColorAt(1.0, QColor(255, 100, 100, 255))
            else:
                gradient.setColorAt(0.0, QColor(80, 160, 255, 0))
                gradient.setColorAt(1.0, QColor(80, 160, 255, 255))
                
            pen = QPen(gradient, thickness)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            
            painter.drawArc(QRectF(-spinner_radius, -spinner_radius, spinner_radius*2, spinner_radius*2), 0, 360 * 16)
            
            painter.restore()
        elif self.app_state == "IDLE" or not getattr(self, 'is_voice_mode', False):
            # Draw pointer triangle
            pointer_size = base_radius * 0.8
            poly_triangle = QPolygonF([
                QPointF(center.x() - pointer_size*0.4, center.y() - pointer_size*0.6),
                QPointF(center.x() - pointer_size*0.4, center.y() + pointer_size*0.6),
                QPointF(center.x() + pointer_size*0.7, center.y()),
            ])
            if self.is_red_mode:
                painter.setBrush(QColor(255, 100, 100, 255))
            else:
                painter.setBrush(QColor(80, 160, 255, 255))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPolygon(poly_triangle)
        else:
            # Draw animated waveform (5 bars)
            bar_count = 5
            bar_width = 3
            bar_spacing = 2
            total_width = (bar_count * bar_width) + ((bar_count - 1) * bar_spacing)
            start_x = center.x() - total_width / 2
            
            max_height = base_radius * 1.5
            
            if self.is_red_mode:
                painter.setBrush(QColor(255, 100, 100, 255))
            else:
                painter.setBrush(QColor(80, 160, 255, 255))
                
            for i in range(bar_count):
                h = max_height * self.wave_heights[i]
                if h < 2: h = 2 # min height
                x = start_x + i * (bar_width + bar_spacing)
                y = center.y() - h / 2
                
                # Draw rounded rect for each bar
                painter.drawRoundedRect(x, y, bar_width, h, 1.5, 1.5)

        if getattr(self, 'is_local_mode', False):
            painter.setPen(QColor(255, 255, 255, 200))
            font = painter.font()
            font.setPointSize(6)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(QRectF(0, center.y() + base_radius, self.width(), 15), Qt.AlignmentFlag.AlignCenter, "LOCAL")
