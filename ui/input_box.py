"""
ui/input_box.py

A floating text input widget allowing users to type queries instead of speaking them.
Supports pasting images via Ctrl+V or context menu.
"""

from PySide6.QtWidgets import QWidget, QLineEdit, QVBoxLayout
from PySide6.QtCore import Qt, Signal, QBuffer, QIODevice
from PySide6.QtGui import QFont, QKeySequence, QKeyEvent, QGuiApplication
from PIL import Image, ImageGrab
import io


class ImagePasteLineEdit(QLineEdit):
    """
    A QLineEdit that allows pasting images directly from the clipboard via Ctrl+V or context menu.
    Maintains exactly the same appearance, without any extra attachment buttons or UI elements.
    """
    image_pasted = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pasted_image = None
        self.textChanged.connect(self._on_text_changed)

    def _on_text_changed(self, text: str):
        if "[Image]" not in text:
            self.pasted_image = None

    def keyPressEvent(self, event: QKeyEvent):
        if event.matches(QKeySequence.StandardKey.Paste) or (event.key() == Qt.Key.Key_V and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            if self._try_paste_image():
                event.accept()
                return
        super().keyPressEvent(event)

    def paste(self):
        if self._try_paste_image():
            return
        super().paste()

    def _try_paste_image(self) -> bool:
        img = self._get_clipboard_image()
        if img:
            self.pasted_image = img
            if "[Image]" not in self.text() or self.hasSelectedText():
                self.insert("[Image] ")
            self.image_pasted.emit(img)
            return True
        return False

    def _get_clipboard_image(self):
        # 1. Try ImageGrab
        try:
            grabbed = ImageGrab.grabclipboard()
            if isinstance(grabbed, Image.Image):
                return grabbed.convert("RGB")
            elif isinstance(grabbed, list) and grabbed:
                for item in grabbed:
                    if isinstance(item, str) and item.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp')):
                        try:
                            return Image.open(item).convert("RGB")
                        except Exception:
                            pass
        except Exception:
            pass

        # 2. Try QClipboard
        try:
            clip = QGuiApplication.clipboard()
            if clip:
                qimg = clip.image()
                if not qimg.isNull():
                    buf = QBuffer()
                    buf.open(QIODevice.OpenModeFlag.ReadWrite)
                    qimg.save(buf, 'PNG')
                    return Image.open(io.BytesIO(buf.data().data())).convert("RGB")
                
                md = clip.mimeData()
                if md and md.hasUrls():
                    for url in md.urls():
                        if url.isLocalFile():
                            path = url.toLocalFile()
                            if path.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp')):
                                try:
                                    return Image.open(path).convert("RGB")
                                except Exception:
                                    pass
        except Exception:
            pass
        return None


class InputBox(QWidget):
    submitted = Signal(str, object)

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
        
        self.input_field = ImagePasteLineEdit()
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
        raw_text = self.input_field.text().strip()
        pasted_img = getattr(self.input_field, 'pasted_image', None)
        if raw_text or pasted_img:
            clean_text = raw_text.replace("[Image]", "").strip()
            if not clean_text and pasted_img:
                clean_text = "What is this? Explain briefly."
            self.submitted.emit(clean_text, pasted_img)
            self.input_field.clear()
            self.input_field.pasted_image = None
            self.hide()
            
    def show_at(self, pos):
        self.input_field.clear()
        self.input_field.pasted_image = None
        # Offset so it doesn't overlap perfectly with cursor/assistant
        self.move(pos.x() + 40, pos.y() - 20)
        self.show()
        self.raise_()
        self.activateWindow()
        self.input_field.setFocus()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.input_field.clear()
            self.input_field.pasted_image = None
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)

