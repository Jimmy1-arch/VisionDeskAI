from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QProgressBar
from PySide6.QtCore import Qt
import os

class AnalyticsView(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.db = controller.db
        
        self.setObjectName("AnalyticsView")
        asset_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "doodle_bg.png")).replace("\\", "/")
        self.setStyleSheet(f"""
            QWidget#AnalyticsView {{
                background-image: url('{asset_path}');
                background-repeat: repeat;
                background-position: center;
            }}
        """)
        
        self.setup_ui()
        
    def setup_ui(self):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(40, 40, 40, 40)
        self.layout.setSpacing(30)
        self.layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        
        header = QLabel("Analytics")
        header.setStyleSheet("color: #1E293B; font-size: 28px; font-weight: bold;")
        self.layout.addWidget(header)
        
        # Summary Row
        summary_layout = QHBoxLayout()
        summary_layout.setSpacing(20)
        
        self.total_lbl = self.create_summary_box(summary_layout, "Total Queries", "0")
        self.avg_time_lbl = self.create_summary_box(summary_layout, "Avg Response Time", "0ms")
        
        self.layout.addLayout(summary_layout)
        
        # Distribution Bar
        dist_label = QLabel("Interaction Distribution")
        dist_label.setStyleSheet("color: #1E293B; font-size: 20px; font-weight: bold; margin-top: 20px;")
        self.layout.addWidget(dist_label)
        
        dist_frame = QFrame()
        dist_frame.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 10px;
                padding: 20px;
            }
        """)
        dist_layout = QVBoxLayout(dist_frame)
        
        self.text_bar_lbl = QLabel("Text (0%)")
        self.text_bar_lbl.setStyleSheet("color: #64748B; font-size: 14px;")
        self.text_bar = QProgressBar()
        self.text_bar.setStyleSheet("""
            QProgressBar {
                border: none;
                border-radius: 5px;
                background-color: #E2E8F0;
                height: 10px;
                text-align: right;
                color: transparent;
            }
            QProgressBar::chunk {
                background-color: #50A0FF;
                border-radius: 5px;
            }
        """)
        
        self.camera_bar_lbl = QLabel("Camera (0%)")
        self.camera_bar_lbl.setStyleSheet("color: #64748B; font-size: 14px; margin-top: 10px;")
        self.camera_bar = QProgressBar()
        self.camera_bar.setStyleSheet("""
            QProgressBar {
                border: none;
                border-radius: 5px;
                background-color: #E2E8F0;
                height: 10px;
                text-align: right;
                color: transparent;
            }
            QProgressBar::chunk {
                background-color: #FF4A4A;
                border-radius: 5px;
            }
        """)
        
        dist_layout.addWidget(self.text_bar_lbl)
        dist_layout.addWidget(self.text_bar)
        dist_layout.addWidget(self.camera_bar_lbl)
        dist_layout.addWidget(self.camera_bar)
        
        self.layout.addWidget(dist_frame)
        self.layout.addStretch()
        
    def create_summary_box(self, parent_layout, title, default_val):
        frame = QFrame()
        frame.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 10px;
                padding: 20px;
            }
        """)
        layout = QVBoxLayout(frame)
        
        title_lbl = QLabel(title)
        title_lbl.setStyleSheet("color: #64748B; font-size: 14px;")
        
        val_lbl = QLabel(default_val)
        val_lbl.setStyleSheet("color: #0F172A; font-size: 32px; font-weight: bold;")
        
        layout.addWidget(title_lbl)
        layout.addWidget(val_lbl)
        parent_layout.addWidget(frame)
        
        return val_lbl
        
    def refresh(self):
        stats = self.db.get_statistics()
        avg_time = self.db.get_average_response_time()
        
        total = stats.get("total", 0)
        text_count = stats.get("text", 0)
        camera_count = stats.get("camera", 0)
        
        self.total_lbl.setText(str(total))
        self.avg_time_lbl.setText(f"{avg_time}ms")
        
        if total > 0:
            text_pct = (text_count / total) * 100
            camera_pct = (camera_count / total) * 100
        else:
            text_pct = 0
            camera_pct = 0
            
        self.text_bar_lbl.setText(f"Text Queries ({int(text_pct)}%) - {text_count} total")
        self.text_bar.setValue(int(text_pct))
        
        self.camera_bar_lbl.setText(f"Camera Queries ({int(camera_pct)}%) - {camera_count} total")
        self.camera_bar.setValue(int(camera_pct))
