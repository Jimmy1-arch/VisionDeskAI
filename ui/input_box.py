"""
ui/input_box.py

A floating text input widget allowing users to type queries instead of speaking them.
Supports pasting images via Ctrl+V or context menu.
Supports pasting and drag-and-drop of documents (PDF, DOCX, TXT, CSV, Code).
"""

import os
import re
import io
from PIL import Image, ImageGrab
from PySide6.QtWidgets import QWidget, QLineEdit, QVBoxLayout
from PySide6.QtCore import Qt, Signal, QBuffer, QIODevice
from PySide6.QtGui import QFont, QKeySequence, QKeyEvent, QGuiApplication, QDragEnterEvent, QDropEvent

DOCUMENT_EXTENSIONS = (
    '.pdf', '.docx', '.txt', '.md', '.csv', '.json',
    '.py', '.log', '.html', '.xml', '.c', '.cpp', '.java', '.js'
)


class ImagePasteLineEdit(QLineEdit):
    """
    A QLineEdit that allows pasting and dragging images or documents directly.
    Maintains clean terminal look without clumsy attachment buttons.
    """
    image_pasted = Signal(object)
    document_pasted = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pasted_image = None
        self.pasted_document = None
        self.setAcceptDrops(True)
        self.textChanged.connect(self._on_text_changed)

    def _on_text_changed(self, text: str):
        if "[Image]" not in text:
            self.pasted_image = None
        if "[Doc:" not in text:
            self.pasted_document = None

    def keyPressEvent(self, event: QKeyEvent):
        if event.matches(QKeySequence.StandardKey.Paste) or (event.key() == Qt.Key.Key_V and event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            if self._try_paste_image():
                event.accept()
                return
            if self._try_paste_document():
                event.accept()
                return
        super().keyPressEvent(event)

    def paste(self):
        if self._try_paste_image():
            return
        if self._try_paste_document():
            return
        super().paste()

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls() or event.mimeData().hasImage():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent):
        md = event.mimeData()
        if md.hasUrls():
            for url in md.urls():
                if url.isLocalFile():
                    path = url.toLocalFile()
                    if path.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp')):
                        try:
                            self.pasted_image = Image.open(path).convert("RGB")
                            if "[Image]" not in self.text() or self.hasSelectedText():
                                self.insert("[Image] ")
                            self.image_pasted.emit(self.pasted_image)
                            event.acceptProposedAction()
                            return
                        except Exception:
                            pass
                    elif path.lower().endswith(DOCUMENT_EXTENSIONS):
                        self.pasted_document = path
                        doc_tag = f"[Doc: {os.path.basename(path)}] "
                        if doc_tag not in self.text() or self.hasSelectedText():
                            self.insert(doc_tag)
                        self.document_pasted.emit(path)
                        event.acceptProposedAction()
                        return
        super().dropEvent(event)

    def _try_paste_image(self) -> bool:
        img = self._get_clipboard_image()
        if img:
            self.pasted_image = img
            if "[Image]" not in self.text() or self.hasSelectedText():
                self.insert("[Image] ")
            self.image_pasted.emit(img)
            return True
        return False

    def _try_paste_document(self) -> bool:
        doc_path = self._get_clipboard_document()
        if doc_path:
            self.pasted_document = doc_path
            doc_tag = f"[Doc: {os.path.basename(doc_path)}] "
            if doc_tag not in self.text() or self.hasSelectedText():
                self.insert(doc_tag)
            self.document_pasted.emit(doc_path)
            return True
        return False

    def _get_clipboard_document(self) -> str:
        try:
            clip = QGuiApplication.clipboard()
            if not clip:
                return None
            md = clip.mimeData()
            if md and md.hasUrls():
                for url in md.urls():
                    if url.isLocalFile():
                        path = url.toLocalFile()
                        if path.lower().endswith(DOCUMENT_EXTENSIONS) and os.path.isfile(path):
                            return path
            if md and md.hasText():
                raw = md.text().strip().strip('"').strip("'")
                if os.path.isfile(raw) and raw.lower().endswith(DOCUMENT_EXTENSIONS):
                    return raw
        except Exception:
            pass
        return None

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
    submitted = Signal(str, object, object)  # (clean_text, pasted_image, pasted_document)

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
        self.input_field.setPlaceholderText("Ask VisionDesk AI (paste/drop image or document)...")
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
        self.input_field.setMinimumWidth(320)
        
        self.input_field.returnPressed.connect(self.on_submit)
        
        self.layout.addWidget(self.input_field)
        self.hide()

    def on_submit(self):
        raw_text = self.input_field.text().strip()
        pasted_img = getattr(self.input_field, 'pasted_image', None)
        pasted_doc = getattr(self.input_field, 'pasted_document', None)

        if raw_text or pasted_img or pasted_doc:
            clean_text = raw_text.replace("[Image]", "")
            clean_text = re.sub(r'\[Doc:[^\]]+\]', '', clean_text).strip()
            
            if not clean_text:
                if pasted_doc:
                    clean_text = "Please summarize this document and highlight its key points."
                elif pasted_img:
                    clean_text = "What is this? Explain briefly."
                    
            self.submitted.emit(clean_text, pasted_img, pasted_doc)
            self.input_field.clear()
            self.input_field.pasted_image = None
            self.input_field.pasted_document = None
            self.hide()
            
    def show_at(self, pos):
        self.input_field.clear()
        self.input_field.pasted_image = None
        self.input_field.pasted_document = None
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
            self.input_field.pasted_document = None
            self.hide()
            event.accept()
            return
        super().keyPressEvent(event)
