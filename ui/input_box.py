"""
ui/input_box.py

A floating text input widget allowing users to type queries instead of speaking them.
"""

from PySide6.QtWidgets import QWidget, QLineEdit, QVBoxLayout
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont

class InputBox(QWidget):
    submitted = Signal(str)

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(10, 10, 10, 10)
        
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Ask VisionDesk AI...")
        self.input_field.setStyleSheet("""
            QLineEdit {
                background-color: rgba(20, 20, 30, 240);
                color: white;
                border: 1px solid rgba(0, 150, 255, 200);
                border-radius: 12px;
                padding: 10px 15px;
            }
        """)
        font = QFont("Segoe UI", 11)
        self.input_field.setFont(font)
        self.input_field.setMinimumWidth(300)
        
        self.input_field.returnPressed.connect(self.on_submit)
        
        self.layout.addWidget(self.input_field)
        self.hide()

    def on_submit(self):
        text = self.input_field.text().strip()
        if text:
            self.submitted.emit(text)
            self.input_field.clear()
            self.hide()
            
    def show_at(self, pos):
        self.input_field.clear()
        # Offset so it doesn't overlap perfectly with cursor/assistant
        self.move(pos.x() + 40, pos.y() - 20)
        self.show()
        self.raise_()
        self.activateWindow()
        self.input_field.setFocus()
