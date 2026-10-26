"""
ui/diff_hud.py

A sleek floating HUD that displays Git-style red/green diffs when code is automatically corrected.
Does not steal focus (WA_ShowWithoutActivating), displays additions in green and deletions in red,
and smoothly auto-fades after a few seconds.
"""

import difflib
import html
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QTextBrowser, QGraphicsOpacityEffect
from PySide6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, QPoint
from PySide6.QtGui import QGuiApplication

class DiffHudWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        self.setFixedWidth(520)
        self.setMaximumHeight(360)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        # Container styling (Dark glassmorphism)
        self.setStyleSheet("""
            QWidget#MainContainer {
                background-color: rgba(18, 22, 28, 0.95);
                border: 1px solid rgba(80, 95, 120, 0.45);
                border-radius: 10px;
            }
        """)
        self.setObjectName("MainContainer")

        # Header title
        self.header_label = QLabel(self)
        self.header_label.setStyleSheet("font-size: 12px; font-weight: bold; color: #e6edf3; font-family: 'Segoe UI', sans-serif;")
        layout.addWidget(self.header_label)

        # Diff Browser
        self.browser = QTextBrowser(self)
        self.browser.setOpenExternalLinks(False)
        self.browser.setStyleSheet("""
            QTextBrowser {
                background: transparent;
                border: none;
                color: #c9d1d9;
                font-family: 'Consolas', 'Courier New', monospace;
                font-size: 11px;
                line-height: 1.4;
            }
            QScrollBar:vertical {
                background: rgba(255, 255, 255, 0.05);
                width: 6px;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical {
                background: rgba(255, 255, 255, 0.2);
                border-radius: 3px;
            }
        """)
        layout.addWidget(self.browser)

        # Fade animation
        self.fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self.fade_anim.setDuration(400)
        self.fade_anim.setEasingCurve(QEasingCurve.Type.InOutQuad)

        self.dismiss_timer = QTimer(self)
        self.dismiss_timer.setSingleShot(True)
        self.dismiss_timer.timeout.connect(self.fade_out)

    def show_diff(self, original_code: str, fixed_code: str, pos: QPoint = None):
        orig_lines = original_code.splitlines()
        fixed_lines = fixed_code.splitlines()

        diff = list(difflib.unified_diff(orig_lines, fixed_lines, lineterm=""))

        # Calculate counts
        added_count = sum(1 for line in diff if line.startswith('+') and not line.startswith('+++'))
        deleted_count = sum(1 for line in diff if line.startswith('-') and not line.startswith('---'))

        self.header_label.setText(
            f"⚡ <b>Code Fixed Automatically</b> &nbsp; "
            f"<span style='color: #f85149; font-weight: bold;'>-{deleted_count}</span> &nbsp; "
            f"<span style='color: #3fb950; font-weight: bold;'>+{added_count}</span>"
        )

        html_lines = []
        for line in diff:
            if line.startswith('---') or line.startswith('+++') or line.startswith('@@'):
                continue
            escaped = html.escape(line)
            if line.startswith('-'):
                html_lines.append(
                    f"<div style='background-color: rgba(248, 81, 73, 0.20); color: #ff7b72; "
                    f"padding: 1px 6px; border-left: 3px solid #f85149; margin-bottom: 1px; "
                    f"white-space: pre-wrap;'>{escaped}</div>"
                )
            elif line.startswith('+'):
                html_lines.append(
                    f"<div style='background-color: rgba(46, 160, 67, 0.20); color: #3fb950; "
                    f"padding: 1px 6px; border-left: 3px solid #2ea043; margin-bottom: 1px; "
                    f"white-space: pre-wrap;'>{escaped}</div>"
                )
            else:
                html_lines.append(
                    f"<div style='color: #8b949e; padding: 1px 6px; white-space: pre-wrap;'>{escaped}</div>"
                )

        if not html_lines:
            html_lines.append("<div style='color: #8b949e; font-style: italic;'>No line-by-line differences detected.</div>")

        self.browser.setHtml("".join(html_lines))

        # Position HUD: place directly near the editor code
        screen = QGuiApplication.primaryScreen().availableGeometry()
        if pos:
            target_x = max(screen.left() + 20, min(pos.x() - 80, screen.right() - 540))
            target_y = max(screen.top() + 20, min(pos.y() + 20, screen.bottom() - 380))
            self.move(target_x, target_y)
        else:
            self.move(screen.left() + 150, screen.top() + 120)

        self.setWindowOpacity(0.0)
        self.show()

        # Fade in
        self.fade_anim.stop()
        self.fade_anim.setStartValue(0.0)
        self.fade_anim.setEndValue(1.0)
        self.fade_anim.start()

        # Hold for 8 seconds so user can comfortably inspect diff, then fade out
        self.dismiss_timer.start(8000)

    def fade_out(self):
        self.fade_anim.stop()
        self.fade_anim.setStartValue(self.windowOpacity())
        self.fade_anim.setEndValue(0.0)
        self.fade_anim.finished.connect(self._on_fade_finished)
        self.fade_anim.start()

    def _on_fade_finished(self):
        try:
            self.fade_anim.finished.disconnect(self._on_fade_finished)
        except Exception:
            pass
        self.hide()
