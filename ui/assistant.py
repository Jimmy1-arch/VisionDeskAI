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
        
    def set_audio_level(self, level: float):
        # level is 0.0 to 1.0
        # Add a tiny bit of random jitter so it feels alive
        jitter = random.uniform(0.0, 0.1) if level > 0.05 else 0.0
        actual_level = min(1.0, level + jitter)
        
        base = 0.2
        peak = base + (actual_level * 0.8)
        self.wave_targets = [
            base + (peak - base) * 0.3,
            base + (peak - base) * 0.7,
            peak,
            base + (peak - base) * 0.7,
            base + (peak - base) * 0.3
        ]
        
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
            
        # Update waveform targets if active
        if self.app_state in ("LISTENING", "PROCESSING", "ANSWERING"):
            for i in range(5):
                # Lerp towards target
                self.wave_heights[i] += (self.wave_targets[i] - self.wave_heights[i]) * 0.2
                
                # Assign new target randomly if close enough
                if abs(self.wave_heights[i] - self.wave_targets[i]) < 0.05:
                    if self.app_state == "PROCESSING":
                        self.wave_targets[i] = random.uniform(0.1, 0.5) # small jitter
                    elif self.app_state == "LISTENING":
                        self.wave_targets[i] = random.uniform(0.2, 1.0)
                    elif self.app_state == "ANSWERING":
                        self.wave_targets[i] = random.uniform(0.3, 1.0)
        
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
            # Draw circular dashed loading spinner (throbber) in discrete steps
            painter.save()
            painter.translate(center)
            
            num_lines = 12
            active_line = int(self.time_counter * 10) % num_lines
            
            spinner_radius = glow_radius * 0.25
            dot_radius = 1.5
            
            for i in range(num_lines):
                # Calculate distance from the active line for the fading tail effect
                dist = (i - active_line) % num_lines
                alpha = int(255 * (1.0 - (dist / num_lines)))
                
                if self.is_red_mode:
                    color = QColor(255, 100, 100, alpha)
                else:
                    color = QColor(80, 160, 255, alpha)
                
                painter.setBrush(color)
                painter.setPen(Qt.PenStyle.NoPen)
                
                painter.save()
                painter.rotate(i * (360 / num_lines))
                painter.drawEllipse(QPointF(0, spinner_radius), dot_radius, dot_radius)
                painter.restore()
                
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
