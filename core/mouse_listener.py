"""
core/mouse_listener.py

Listens for global mouse clicks to determine when a user has completed a step in a multi-step task.
"""

import pynput
from PySide6.QtCore import Signal, QThread

class MouseClickListener(QThread):
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.listener = None
        self._running = False

    def run(self):
        self._running = True
        with pynput.mouse.Listener(on_click=self.on_click) as listener:
            self.listener = listener
            listener.join()

    def on_click(self, x, y, button, pressed):
        if not self._running:
            return False
            
        # We only care about left click release
        if button == pynput.mouse.Button.left and not pressed:
            self.clicked.emit()
            return False # Stop listening after detecting the click

    def stop(self):
        self._running = False
        if self.listener:
            self.listener.stop()
