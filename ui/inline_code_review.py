"""
ui/inline_code_review.py

An inline code review widget designed to replicate the editor inline diff experience:
- Displays deleted/incorrect lines in RED
- Displays added/corrected lines in GREEN
- Provides a clean [ Accept ] button to apply the fix into the active editor
"""

import html
import difflib
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QPushButton, QTextBrowser, QFrame, QGraphicsDropShadowEffect
)
from PySide6.QtCore import Qt, Signal, QPoint
from PySide6.QtGui import QColor, QFont, QGuiApplication, QKeyEvent

class InlineCodeReviewWidget(QWidget):
    accepted = Signal(str)  # Emits the clean code to paste
    rejected = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.fixed_code_to_paste = ""
        self.setMinimumWidth(560)
        self.setMaximumWidth(820)
        self.setMaximumHeight(450)

        # Main frame layout
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(10, 10, 10, 10)

        self.container = QFrame(self)
        self.container.setStyleSheet("""
            QFrame {
                background-color: #1e1e1e;
                border: 1px solid #3c3c3c;
                border-radius: 6px;
            }
        """)

        # Drop shadow effect
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setColor(QColor(0, 0, 0, 180))
        shadow.setOffset(0, 6)
        self.container.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # Top Bar: Title & Accept / Reject buttons
        top_bar = QHBoxLayout()
        top_bar.setSpacing(8)

        self.title_label = QLabel("⚡ <b>Review Code Fix</b>", self.container)
        self.title_label.setStyleSheet("color: #e6edf3; font-size: 12px; font-family: 'Segoe UI', sans-serif;")
        top_bar.addWidget(self.title_label)

        top_bar.addStretch()

        self.accept_btn = QPushButton("Accept", self.container)
        self.accept_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.accept_btn.setStyleSheet("""
            QPushButton {
                background-color: #007acc;
                color: #ffffff;
                font-size: 12px;
                font-weight: bold;
                border: none;
                border-radius: 4px;
                padding: 4px 16px;
                min-height: 22px;
            }
            QPushButton:hover {
                background-color: #0098ff;
            }
            QPushButton:pressed {
                background-color: #005999;
            }
        """)
        self.accept_btn.clicked.connect(self._on_accept)
        top_bar.addWidget(self.accept_btn)

        self.reject_btn = QPushButton("Reject", self.container)
        self.reject_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reject_btn.setStyleSheet("""
            QPushButton {
                background-color: #2d333b;
                color: #adbac7;
                font-size: 12px;
                border: 1px solid #444c56;
                border-radius: 4px;
                padding: 4px 12px;
                min-height: 22px;
            }
            QPushButton:hover {
                background-color: #373e47;
                color: #ffffff;
            }
        """)
        self.reject_btn.clicked.connect(self._on_reject)
        top_bar.addWidget(self.reject_btn)

        layout.addLayout(top_bar)

        # Diff View
        self.diff_browser = QTextBrowser(self.container)
        self.diff_browser.setOpenExternalLinks(False)
        self.diff_browser.setStyleSheet("""
            QTextBrowser {
                background-color: #141414;
                border: 1px solid #282828;
                border-radius: 4px;
                color: #d4d4d4;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 12px;
                line-height: 1.45;
                padding: 6px;
            }
            QScrollBar:vertical {
                background: #1e1e1e;
                width: 8px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background: #424242;
                border-radius: 4px;
            }
        """)
        layout.addWidget(self.diff_browser)

        outer_layout.addWidget(self.container)

    def show_review(self, original_code: str, fixed_code: str, pos: QPoint = None):
        self.fixed_code_to_paste = fixed_code

        orig_lines = original_code.splitlines()
        fixed_lines = fixed_code.splitlines()

        diff = list(difflib.unified_diff(orig_lines, fixed_lines, lineterm=""))

        html_lines = []
        for line in diff:
            if line.startswith('---') or line.startswith('+++') or line.startswith('@@'):
                continue
            escaped = html.escape(line)
            if line.startswith('-'):
                # Error/Deleted line in red
                html_lines.append(
                    f"<div style='background-color: rgba(248, 81, 73, 0.22); color: #ff7b72; "
                    f"padding: 2px 6px; border-left: 3px solid #f85149; margin-bottom: 1px; "
                    f"white-space: pre-wrap;'>{escaped}</div>"
                )
            elif line.startswith('+'):
                # Added/Corrected line in green
                html_lines.append(
                    f"<div style='background-color: rgba(46, 160, 67, 0.22); color: #3fb950; "
                    f"padding: 2px 6px; border-left: 3px solid #2ea043; margin-bottom: 1px; "
                    f"white-space: pre-wrap;'>{escaped}</div>"
                )
            else:
                html_lines.append(
                    f"<div style='color: #8b949e; padding: 2px 6px; white-space: pre-wrap;'>{escaped}</div>"
                )

        if not html_lines:
            html_lines.append("<div style='color: #8b949e; font-style: italic;'>No differences detected.</div>")

        self.diff_browser.setHtml("".join(html_lines))

        # Position right near the cursor/editor
        screen = QGuiApplication.primaryScreen().availableGeometry()
        if pos:
            target_x = max(screen.left() + 30, min(pos.x() - 60, screen.right() - 620))
            target_y = max(screen.top() + 30, min(pos.y() + 15, screen.bottom() - 400))
            self.move(target_x, target_y)
        else:
            self.move(screen.left() + 200, screen.top() + 150)

        self.show()
        self.raise_()
        self.activateWindow()
        self.accept_btn.setFocus()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._on_accept()
        elif event.key() == Qt.Key.Key_Escape:
            self._on_reject()
        else:
            super().keyPressEvent(event)

    def _on_accept(self):
        self.hide()
        self.accepted.emit(self.fixed_code_to_paste)

    def _on_reject(self):
        self.hide()
        self.rejected.emit()
