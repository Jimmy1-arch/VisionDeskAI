"""
ui/input_box.py

A floating text input widget allowing users to type queries instead of speaking them.
Supports pasting images via Ctrl+V or context menu.
"""

from PySide6.QtWidgets import QWidget, QLineEdit, QVBoxLayout, QMenu
from PySide6.QtCore import Qt, Signal, QBuffer, QIODevice
from PySide6.QtGui import QFont, QKeySequence, QKeyEvent, QGuiApplication, QAction, QImage
from PIL import Image, ImageGrab
import io

IMAGE_TAG = "[Image Attached]"

class ImagePasteLineEdit(QLineEdit):
    """
    A QLineEdit that seamlessly allows pasting screenshots and images directly:
    - Via Ctrl+V or Shift+Insert
    - Via Right-Click Context Menu ("Paste Screenshot / Image")
    - Via Drag & Drop of image files
    Supports all Windows screenshot formats (Snipping Tool CF_DIB, PrintScreen, browser copy, files).
    """
    image_pasted = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pasted_image = None
        self.setAcceptDrops(True)
        self.textChanged.connect(self._on_text_changed)

    def _on_text_changed(self, text: str):
        if IMAGE_TAG not in text and "[Image]" not in text:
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

    def insertFromMimeData(self, source):
        img = self._extract_image_from_mime(source)
        if img:
            self._apply_pasted_image(img)
            return
        super().insertFromMimeData(source)

    def dragEnterEvent(self, event):
        md = event.mimeData()
        if md.hasImage() or (md.hasUrls() and any(url.isLocalFile() and url.toLocalFile().lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp', '.gif')) for url in md.urls())):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):
        img = self._extract_image_from_mime(event.mimeData())
        if img:
            self._apply_pasted_image(img)
            event.acceptProposedAction()
            return
        super().dropEvent(event)

    def contextMenuEvent(self, event):
        menu = self.createStandardContextMenu()
        has_img = self._has_clipboard_image()
        if has_img:
            paste_action = None
            for act in menu.actions():
                if act.shortcut() == QKeySequence.StandardKey.Paste or "paste" in act.text().lower():
                    paste_action = act
                    break
            if paste_action:
                paste_action.setEnabled(True)
                paste_action.setText("Paste Screenshot / Image")
            else:
                paste_action = QAction("Paste Screenshot / Image", self)
                paste_action.triggered.connect(self.paste)
                menu.addAction(paste_action)
        menu.exec(event.globalPos())

    def _apply_pasted_image(self, img: Image.Image):
        self.pasted_image = img
        current_text = self.text()
        if IMAGE_TAG not in current_text and "[Image]" not in current_text:
            self.insert(f"{IMAGE_TAG} ")
        self.image_pasted.emit(img)

    def _try_paste_image(self) -> bool:
        img = self._get_clipboard_image()
        if img:
            self._apply_pasted_image(img)
            return True
        return False

    def _has_clipboard_image(self) -> bool:
        try:
            clip = QGuiApplication.clipboard()
            if clip and clip.mimeData():
                md = clip.mimeData()
                if md.hasImage():
                    return True
                if md.hasUrls():
                    for url in md.urls():
                        if url.isLocalFile() and url.toLocalFile().lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp', '.gif')):
                            return True
            import win32clipboard
            win32clipboard.OpenClipboard()
            has_dib = win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_DIB)
            win32clipboard.CloseClipboard()
            if has_dib:
                return True
        except Exception:
            pass
        return False

    def _extract_image_from_mime(self, md):
        if not md:
            return None
        try:
            if md.hasImage():
                qimg = md.imageData()
                if isinstance(qimg, QImage) and not qimg.isNull():
                    buf = QBuffer()
                    buf.open(QIODevice.OpenModeFlag.ReadWrite)
                    qimg.save(buf, 'PNG')
                    return Image.open(io.BytesIO(bytes(buf.data()))).convert("RGB")
            if md.hasUrls():
                for url in md.urls():
                    if url.isLocalFile():
                        path = url.toLocalFile()
                        if path.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp', '.gif')):
                            try:
                                return Image.open(path).convert("RGB")
                            except Exception:
                                pass
        except Exception:
            pass
        return None

    def _get_clipboard_image(self):
        # 1. QClipboard direct extraction
        try:
            clip = QGuiApplication.clipboard()
            if clip:
                qimg = clip.image()
                if not qimg.isNull():
                    buf = QBuffer()
                    buf.open(QIODevice.OpenModeFlag.ReadWrite)
                    qimg.save(buf, 'PNG')
                    return Image.open(io.BytesIO(bytes(buf.data()))).convert("RGB")
                img_from_mime = self._extract_image_from_mime(clip.mimeData())
                if img_from_mime:
                    return img_from_mime
        except Exception:
            pass

        # 2. PIL ImageGrab (standard Windows grabber)
        try:
            grabbed = ImageGrab.grabclipboard()
            if isinstance(grabbed, Image.Image):
                return grabbed.convert("RGB")
            elif isinstance(grabbed, list) and grabbed:
                for item in grabbed:
                    if isinstance(item, str) and item.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp', '.gif')):
                        try:
                            return Image.open(item).convert("RGB")
                        except Exception:
                            pass
        except Exception:
            pass

        # 3. Direct win32clipboard CF_DIB (Windows Snipping Tool & PrintScreen fallback)
        try:
            import win32clipboard
            win32clipboard.OpenClipboard()
            if win32clipboard.IsClipboardFormatAvailable(win32clipboard.CF_DIB):
                data = win32clipboard.GetClipboardData(win32clipboard.CF_DIB)
                win32clipboard.CloseClipboard()
                if data and len(data) > 40:
                    header_size = int.from_bytes(data[:4], 'little')
                    offset = 14 + header_size
                    bmp_header = b'BM' + (len(data) + 14).to_bytes(4, 'little') + b'\x00\x00\x00\x00' + offset.to_bytes(4, 'little')
                    return Image.open(io.BytesIO(bmp_header + data)).convert("RGB")
            else:
                win32clipboard.CloseClipboard()
        except Exception:
            try:
                import win32clipboard
                win32clipboard.CloseClipboard()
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
        self.input_field.setPlaceholderText("Ask VisionDesk AI")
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
        self.input_field.setFixedWidth(220)
        
        self.input_field.returnPressed.connect(self.on_submit)
        
        self.layout.addWidget(self.input_field)
        self.hide()

    def on_submit(self):
        raw_text = self.input_field.text().strip()
        pasted_img = getattr(self.input_field, 'pasted_image', None)
        if raw_text or pasted_img:
            clean_text = raw_text.replace(IMAGE_TAG, "").replace("[Image]", "").strip()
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

