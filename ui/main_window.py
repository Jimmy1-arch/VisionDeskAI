import os
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QStackedWidget, QPushButton, QLabel, QFrame
)
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QIcon, QFont, QColor, QPalette

from ui.views.dashboard_view import DashboardView
from ui.views.history_view import HistoryView
from ui.views.analytics_view import AnalyticsView
from ui.settings import SettingsDialog

class MainWindow(QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        
        self.setWindowTitle("VisionDesk AI Dashboard")
        self.setMinimumSize(1000, 700)
        self.resize(1100, 750)
        
        self.setup_ui()
        self.apply_theme()
        
    def setup_ui(self):
        # Main Layout
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        
        # Sidebar
        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(240)
        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(0, 20, 0, 20)
        sidebar_layout.setSpacing(5)
        
        # Logo/Title
        title_label = QLabel("VisionDesk AI")
        title_label.setObjectName("appTitle")
        title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sidebar_layout.addWidget(title_label)
        sidebar_layout.addSpacing(30)
        
        # Navigation Buttons
        self.nav_buttons = {}
        nav_items = [
            ("Home", DashboardView),
            ("History", HistoryView),
            ("Analytics", AnalyticsView)
        ]
        
        self.stacked_widget = QStackedWidget()
        
        for name, view_class in nav_items:
            btn = QPushButton(name)
            btn.setObjectName("navButton")
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, n=name: self.switch_view(n))
            sidebar_layout.addWidget(btn)
            self.nav_buttons[name] = btn
            
            # Create View
            if view_class:
                view_instance = view_class(self.controller)
                self.stacked_widget.addWidget(view_instance)
                
        sidebar_layout.addStretch()
        
        # Settings Button
        settings_btn = QPushButton("Settings")
        settings_btn.setObjectName("navButton")
        settings_btn.clicked.connect(self.open_settings)
        sidebar_layout.addWidget(settings_btn)
        
        # Add to main layout
        main_layout.addWidget(self.sidebar)
        main_layout.addWidget(self.stacked_widget)
        
        # Select default view
        self.switch_view("Home")
        
    def switch_view(self, name):
        for btn_name, btn in self.nav_buttons.items():
            btn.setChecked(btn_name == name)
            
        index = list(self.nav_buttons.keys()).index(name)
        self.stacked_widget.setCurrentIndex(index)
        
        # Refresh view if needed
        current_view = self.stacked_widget.currentWidget()
        if hasattr(current_view, 'refresh'):
            current_view.refresh()
            
    def open_settings(self):
        dialog = SettingsDialog(self)
        dialog.exec()

    def apply_theme(self):
        # A sleek, modern dark theme
        style = """
        QMainWindow {
            background-color: #F8FAFC;
        }
        QFrame#sidebar {
            background-color: #FFFFFF;
            border-right: 1px solid #E2E8F0;
        }
        QLabel#appTitle {
            color: #1E293B;
            font-size: 22px;
            font-weight: bold;
            padding: 10px;
        }
        QPushButton#navButton {
            background-color: transparent;
            color: #64748B;
            font-size: 15px;
            font-weight: 500;
            text-align: left;
            padding: 12px 20px;
            border: none;
            border-radius: 6px;
            margin: 0 10px;
        }
        QPushButton#navButton:hover {
            background-color: #F1F5F9;
            color: #334155;
        }
        QPushButton#navButton:checked {
            background-color: #E2E8F0;
            color: #0F172A;
            font-weight: bold;
        }
        """
        self.setStyleSheet(style)
