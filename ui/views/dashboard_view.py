from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QPushButton, QGridLayout
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
import os

class DashboardView(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.db = controller.db
        
        self.setObjectName("DashboardView")
        asset_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets", "doodle_bg.png")).replace("\\", "/")
        self.setStyleSheet(f"""
            QWidget#DashboardView {{
                background-image: url('{asset_path}');
                background-repeat: repeat;
                background-position: center;
            }}
        """)
        
        self.setup_ui()
        
        # Connect quick action buttons to parent's switch_view method if possible
        # We will do this carefully via signal or direct call
        
    def setup_ui(self):
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(40, 40, 40, 40)
        self.layout.setSpacing(20)
        
        # Header
        header = QLabel("Dashboard")
        header.setStyleSheet("color: #1E293B; font-size: 28px; font-weight: bold;")
        self.layout.addWidget(header)
        
        # Stats Grid
        self.stats_layout = QGridLayout()
        self.stats_layout.setSpacing(20)
        self.layout.addLayout(self.stats_layout)
        
        # Add placeholders for stats
        self.total_card = self.create_stat_card("Total Interactions", "0")
        self.stats_layout.addWidget(self.total_card, 0, 0)
        
        self.text_card = self.create_stat_card("Text Queries", "0")
        self.stats_layout.addWidget(self.text_card, 0, 1)
        
        self.camera_card = self.create_stat_card("Camera Queries", "0")
        self.stats_layout.addWidget(self.camera_card, 0, 2)
        
        # Quick Actions
        actions_label = QLabel("Quick Actions")
        actions_label.setStyleSheet("color: #1E293B; font-size: 20px; font-weight: bold; margin-top: 20px;")
        self.layout.addWidget(actions_label)
        
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(15)
        
        self.btn_text = QPushButton("Open Text Assistant")
        self.btn_text.setStyleSheet(self.action_btn_style())
        self.btn_text.clicked.connect(self.open_text_assistant)
        
        self.btn_camera = QPushButton("Open Camera Assistant")
        self.btn_camera.setStyleSheet(self.action_btn_style())
        self.btn_camera.clicked.connect(self.open_camera_assistant)
        
        actions_layout.addWidget(self.btn_text)
        actions_layout.addWidget(self.btn_camera)
        actions_layout.addStretch()
        
        self.layout.addLayout(actions_layout)
        self.layout.addStretch()
        
        self.refresh()
        
    def create_stat_card(self, title, value):
        card = QFrame()
        card.setStyleSheet("""
            QFrame {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 10px;
                padding: 20px;
            }
        """)
        layout = QVBoxLayout(card)
        
        title_label = QLabel(title)
        title_label.setStyleSheet("color: #64748B; font-size: 14px;")
        
        value_label = QLabel(value)
        value_label.setObjectName("valueLabel")
        value_label.setStyleSheet("color: #0F172A; font-size: 32px; font-weight: bold;")
        
        layout.addWidget(title_label)
        layout.addWidget(value_label)
        
        # Save reference to update later
        card.value_label = value_label
        return card
        
    def action_btn_style(self):
        return """
            QPushButton {
                background-color: #F1F5F9;
                color: #0F172A;
                padding: 12px 24px;
                border: 1px solid #E2E8F0;
                border-radius: 6px;
                font-size: 14px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #E2E8F0;
            }
        """
        
    def refresh(self):
        stats = self.db.get_statistics()
        self.total_card.value_label.setText(str(stats.get("total", 0)))
        self.text_card.value_label.setText(str(stats.get("text", 0)))
        self.camera_card.value_label.setText(str(stats.get("camera", 0)))

    def open_text_assistant(self):
        # Trigger the floating text assistant directly
        self.controller.on_text_hotkey()

    def open_camera_assistant(self):
        # Trigger the floating camera mode directly
        self.controller.on_mode_hotkey()
