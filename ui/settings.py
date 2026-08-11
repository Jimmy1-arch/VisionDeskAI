"""
ui/settings.py

A configuration dialog for entering API keys (Gemini, AssemblyAI) and saving them securely.
"""

from PySide6.QtWidgets import (QDialog, QVBoxLayout, QLabel, QLineEdit, 
                               QPushButton, QHBoxLayout, QMessageBox, QApplication)
from PySide6.QtCore import Qt
from utils.config import ConfigManager

class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("VisionDeskAI - Setup API Keys")
        self.setFixedSize(400, 250)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        
        layout = QVBoxLayout(self)
        
        info_label = QLabel("Welcome to VisionDeskAI! Please enter your API keys to continue. "
                            "These will be stored securely on your computer.")
        info_label.setWordWrap(True)
        layout.addWidget(info_label)
        
        # Gemini Key
        layout.addWidget(QLabel("Google Gemini API Key:"))
        self.gemini_input = QLineEdit()
        self.gemini_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.gemini_input.setPlaceholderText("AI Studio API Key...")
        self.gemini_input.setText(ConfigManager.get_api_key("GEMINI_API_KEY"))
        layout.addWidget(self.gemini_input)
        
        # AssemblyAI Key
        layout.addWidget(QLabel("AssemblyAI API Key (for Voice):"))
        self.aai_input = QLineEdit()
        self.aai_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.aai_input.setPlaceholderText("AssemblyAI API Key...")
        self.aai_input.setText(ConfigManager.get_api_key("ASSEMBLYAI_API_KEY"))
        layout.addWidget(self.aai_input)
        
        # Buttons
        btn_layout = QHBoxLayout()
        self.history_btn = QPushButton("View History")
        self.history_btn.clicked.connect(self.show_history)
        
        self.save_btn = QPushButton("Save & Continue")
        self.save_btn.clicked.connect(self.save_keys)
        self.cancel_btn = QPushButton("Quit")
        self.cancel_btn.clicked.connect(self.reject)
        
        btn_layout.addWidget(self.history_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(self.cancel_btn)
        btn_layout.addWidget(self.save_btn)
        layout.addLayout(btn_layout)
        
    def show_history(self):
        from ui.history_window import HistoryWindow
        from database.service import DatabaseService
        self.db = DatabaseService()
        self.db.initialize_db()
        self.hw = HistoryWindow(self.db)
        self.hw.show()
        
    def save_keys(self):
        gemini_key = self.gemini_input.text().strip()
        aai_key = self.aai_input.text().strip()
        
        if not gemini_key or not aai_key:
            QMessageBox.warning(self, "Missing Keys", "Please provide both API keys to use the application.")
            return
            
        ConfigManager.set_api_key("GEMINI_API_KEY", gemini_key)
        ConfigManager.set_api_key("ASSEMBLYAI_API_KEY", aai_key)
        
        self.accept()
