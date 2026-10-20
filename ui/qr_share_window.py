"""
ui/qr_share_window.py

A compact floating QR code share window for bidirectional text transfer between PC and phone.
- Send to Phone: Text box only initially. Click 'Generate QR' once text is entered to show the QR.
- Receive from Phone: QR code shown directly below tabs with zero gap.
Matches the dark terminal aesthetic of the existing Clicky UI.
"""

import io
import threading
import secrets
import time
import json
import urllib.request
import urllib.parse

import qrcode
from PIL import Image as PILImage
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QPlainTextEdit
)
from PySide6.QtCore import Qt, Signal, QTimer, QByteArray
from PySide6.QtGui import QPixmap, QFont, QGuiApplication, QImage, QKeyEvent

from utils.logger import setup_logger

logger = setup_logger("QRShareWindow")

# ─────────────────────────────────────────────────────────────
#  Colour palette — matches bubble.py / input_box.py exactly
# ─────────────────────────────────────────────────────────────
BG         = "rgba(13, 13, 13, 235)"
BORDER     = "rgba(34, 34, 34, 220)"
TEXT       = "#F2F2F2"
DIM        = "#777777"
ACCENT     = "#FFFF00"
FONT       = "Consolas, monospace"
BTN_BG     = "rgba(18, 18, 18, 200)"
BTN_HOVER  = "rgba(30, 30, 30, 220)"
BTN_BORDER = "rgba(45, 45, 45, 210)"

_WINDOW_STYLE = f"""
    QWidget#QRShareRoot {{
        background-color: {BG};
        border: 1px solid {BORDER};
        border-radius: 4px;
    }}
    QLabel {{
        color: {TEXT};
        background: transparent;
        border: none;
        font-family: {FONT};
    }}
    QLabel#Title {{
        color: {ACCENT};
        font-size: 13px;
        font-weight: bold;
        padding: 4px 8px 2px 8px;
    }}
    QLabel#QRHolder {{
        background: #ffffff;
        border: 1px solid {BORDER};
        border-radius: 4px;
        padding: 8px;
    }}
    QPushButton {{
        background-color: {BTN_BG};
        color: #B0B0B0;
        border: 1px solid {BTN_BORDER};
        border-radius: 3px;
        padding: 5px 10px;
        font-family: {FONT};
        font-size: 11px;
    }}
    QPushButton:hover {{
        background-color: {BTN_HOVER};
        border: 1px solid {ACCENT};
        color: {ACCENT};
    }}
    QPushButton:pressed {{
        background-color: rgba(40, 40, 10, 220);
    }}
    QPushButton#TabActive {{
        background-color: {ACCENT};
        color: #000000;
        border: 1px solid {ACCENT};
        font-weight: bold;
    }}
    QPushButton#TabInactive {{
        background-color: rgba(20, 20, 20, 220);
        color: #888888;
        border: 1px solid {BTN_BORDER};
    }}
    QPushButton#TabInactive:hover {{
        color: {ACCENT};
        border: 1px solid {ACCENT};
    }}
    QPushButton#ActionPrimary {{
        background-color: {ACCENT};
        color: #000000;
        border: 1px solid {ACCENT};
        font-weight: bold;
    }}
    QPushButton#ActionPrimary:hover {{
        background-color: #E6E600;
        color: #000000;
    }}
    QPushButton#CloseBtn {{
        background: transparent;
        color: {DIM};
        border: none;
        font-size: 12px;
        padding: 2px 6px;
    }}
    QPushButton#CloseBtn:hover {{
        color: #FF5555;
    }}
    QPlainTextEdit {{
        background-color: rgba(10, 10, 10, 220);
        color: {TEXT};
        border: 1px solid {BTN_BORDER};
        border-radius: 3px;
        padding: 6px 8px;
        font-family: {FONT};
        font-size: 12px;
        selection-background-color: {ACCENT};
        selection-color: #000000;
    }}
    QPlainTextEdit:focus {{
        border: 1px solid {ACCENT};
    }}
"""

# ─────────────────────────────────────────────────────────────
#  Helpers
# ─────────────────────────────────────────────────────────────

def _make_qr_pixmap(data: str, size: int = 210) -> QPixmap:
    """Generate scannable QR code — crisp black on white."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=7,
        border=3,
    )
    qr.add_data(data)
    qr.make(fit=True)

    pil_img = qr.make_image(fill_color="#000000", back_color="#ffffff").convert("RGB")
    pil_img = pil_img.resize((size, size), PILImage.LANCZOS)

    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)

    qt_img = QImage.fromData(QByteArray(buf.read()))
    return QPixmap.fromImage(qt_img)


# ─────────────────────────────────────────────────────────────
#  Main Widget
# ─────────────────────────────────────────────────────────────

class QRShareWindow(QWidget):
    """
    Floating QR share window for bidirectional text transfer.

    Modes:
    1. 'Send to Phone':
       - Opens with ONLY the text box (no QR code displayed).
       - User types/pastes text and clicks 'Generate QR'.
       - QR code is displayed directly below tabs once generated.

    2. 'Receive from Phone':
       - QR code displayed immediately below tabs with zero gap.
       - Scan from phone on ANY network (4G/5G/any Wi-Fi).
       - When phone sends text, it is instantly received, displayed,
         and copied to the PC clipboard.
    """

    text_received = Signal(str)
    _stream_msg_signal = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("QRShareRoot")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet(_WINDOW_STYLE)

        self._token: str = ""
        self._mode: str = "send"          # "send" or "receive"
        self._last_pos = None
        self._stream_running = False
        self._stream_thread = None

        # Thread-safe Qt signal for background listener
        self._stream_msg_signal.connect(self._on_text_received)

        self._build_ui()

    # ─────────────────── UI Build ───────────────────

    def _build_ui(self):
        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(0, 0, 0, 6)
        self.root_layout.setSpacing(0)

        # 1. Header bar
        header = QWidget()
        header.setObjectName("QRShareRoot")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(10, 6, 6, 2)
        hl.setSpacing(4)

        self.title_label = QLabel("QR Text Share")
        self.title_label.setObjectName("Title")
        hl.addWidget(self.title_label)
        hl.addStretch()

        close_btn = QPushButton("✕")
        close_btn.setObjectName("CloseBtn")
        close_btn.setFixedSize(22, 22)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.close_and_stop)
        hl.addWidget(close_btn)
        self.root_layout.addWidget(header)

        # 2. Mode tabs: Send to Phone | Receive from Phone
        mode_container = QWidget()
        mode_container.setObjectName("QRShareRoot")
        ml = QHBoxLayout(mode_container)
        ml.setContentsMargins(10, 2, 10, 2)
        ml.setSpacing(6)

        self.btn_mode_send = QPushButton("Send to Phone")
        self.btn_mode_send.setFixedHeight(26)
        self.btn_mode_send.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mode_send.clicked.connect(lambda: self.set_mode("send"))
        ml.addWidget(self.btn_mode_send)

        self.btn_mode_receive = QPushButton("Receive from Phone")
        self.btn_mode_receive.setFixedHeight(26)
        self.btn_mode_receive.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mode_receive.clicked.connect(lambda: self.set_mode("receive"))
        ml.addWidget(self.btn_mode_receive)

        self.root_layout.addWidget(mode_container)

        # 3. QR code container (Hidden in Send mode until user clicks 'Generate QR')
        self.qr_wrapper = QWidget()
        self.qr_wrapper.setObjectName("QRShareRoot")
        qr_layout = QVBoxLayout(self.qr_wrapper)
        qr_layout.setContentsMargins(10, 4, 10, 4)
        qr_layout.setSpacing(0)

        self.qr_label = QLabel()
        self.qr_label.setObjectName("QRHolder")
        self.qr_label.setFixedSize(226, 226)
        self.qr_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_layout.addWidget(self.qr_label, 0, Qt.AlignmentFlag.AlignCenter)
        self.root_layout.addWidget(self.qr_wrapper)

        # 4. Text editor area
        text_wrapper = QWidget()
        text_wrapper.setObjectName("QRShareRoot")
        tl = QVBoxLayout(text_wrapper)
        tl.setContentsMargins(10, 2, 10, 2)
        tl.setSpacing(4)

        self.text_editor = QPlainTextEdit()
        self.text_editor.setFixedHeight(72)
        self.text_editor.setFont(QFont("Consolas", 10))
        tl.addWidget(self.text_editor)

        # 5. Action buttons row
        btn_row = QWidget()
        btn_row.setObjectName("QRShareRoot")
        brl = QHBoxLayout(btn_row)
        brl.setContentsMargins(0, 0, 0, 0)
        brl.setSpacing(6)

        self.generate_btn = QPushButton("Generate QR")
        self.generate_btn.setObjectName("ActionPrimary")
        self.generate_btn.setFixedHeight(26)
        self.generate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.generate_btn.clicked.connect(self._on_generate_clicked)
        brl.addWidget(self.generate_btn)

        self.copy_btn = QPushButton("Copy Text")
        self.copy_btn.setFixedHeight(26)
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_editor_text)
        self.copy_btn.hide()
        brl.addWidget(self.copy_btn)

        tl.addWidget(btn_row)
        self.root_layout.addWidget(text_wrapper)

        self.setFixedWidth(256)

    # ─────────────────── Public API ───────────────────

    def show_share(self, text: str = "", pos=None):
        """Open window in Send mode with text box only. QR is generated on click."""
        self._last_pos = pos or self._last_pos
        self.set_mode("send", new_text=text)
        self._show_at(pos)

    def show_receive(self, pos=None):
        """Open window in Receive mode with QR code displayed immediately."""
        self._last_pos = pos or self._last_pos
        self.set_mode("receive")
        self._show_at(pos)

    def set_mode(self, mode: str, new_text: str | None = None):
        """Switch between 'send' and 'receive' modes."""
        self._mode = mode
        self._stop_stream()
        self._token = secrets.token_hex(4)

        if mode == "send":
            self.btn_mode_send.setObjectName("TabActive")
            self.btn_mode_receive.setObjectName("TabInactive")

            # In Send mode: hide QR code until generated
            self.qr_wrapper.hide()
            self.generate_btn.setText("Generate QR")
            self.generate_btn.show()
            self.copy_btn.hide()

            self.text_editor.setReadOnly(False)
            if new_text is not None:
                self.text_editor.setPlainText(new_text)

            self.text_editor.setPlaceholderText("Paste or type text here...")

        else:
            self.btn_mode_send.setObjectName("TabInactive")
            self.btn_mode_receive.setObjectName("TabActive")

            # In Receive mode: show QR code immediately below tabs
            self.qr_wrapper.show()
            self.generate_btn.hide()
            self.copy_btn.hide()

            self.text_editor.setReadOnly(True)
            self.text_editor.setPlainText("")
            self.text_editor.setPlaceholderText("Waiting for text from phone...")

            # Generate Universal Cloud QR for receiving text
            topic = f"clicky_{self._token}"
            url = f"https://ntfy.sh/{topic}"
            pixmap = _make_qr_pixmap(url, size=210)
            self.qr_label.setPixmap(pixmap)

            # Start real-time stream listener for phone input
            self._start_stream(topic)

        # Reapply styles
        self.setStyleSheet(_WINDOW_STYLE)
        self.adjustSize()

    def close_and_stop(self):
        """Close window and terminate active stream listeners."""
        self._stop_stream()
        self.hide()

    # ─────────────────── Send Mode: Generate QR ───────────────────

    def _on_generate_clicked(self):
        """Called when user clicks 'Generate QR' in Send to Phone mode."""
        txt = self.text_editor.toPlainText().strip()
        if not txt:
            self.generate_btn.setText("Enter text first")
            QTimer.singleShot(1500, lambda: self.generate_btn.setText("Generate QR"))
            return

        # Direct text QR: Scans natively into phone camera/Google Lens with zero internet
        if len(txt) <= 1200:
            qr_content = txt
        else:
            # For very long text: publish to universal cloud link
            topic = f"clicky_{self._token}"
            qr_content = f"https://ntfy.sh/{topic}"
            threading.Thread(
                target=self._publish_long_text,
                args=(topic, txt),
                daemon=True
            ).start()

        pixmap = _make_qr_pixmap(qr_content, size=210)
        self.qr_label.setPixmap(pixmap)

        # Display QR code directly below tabs and adjust window size
        self.qr_wrapper.show()
        self.generate_btn.setText("Update QR")
        self.adjustSize()

    def _publish_long_text(self, topic: str, text: str):
        try:
            req = urllib.request.Request(
                f"https://ntfy.sh/{topic}",
                data=text.encode("utf-8"),
                headers={"Title": "VisionDesk AI - Shared Text"},
                method="POST"
            )
            urllib.request.urlopen(req, timeout=5)
        except Exception as e:
            logger.warning(f"Error publishing long text: {e}")

    # ─────────────────── Receive Mode: Real-time Stream ───────────────────

    def _start_stream(self, topic: str):
        self._stop_stream()
        self._stream_running = True
        self._stream_thread = threading.Thread(
            target=self._stream_listener,
            args=(topic,),
            daemon=True,
            name=f"QRStream-{topic}"
        )
        self._stream_thread.start()
        logger.info(f"Started real-time receiver stream on topic {topic}")

    def _stop_stream(self):
        self._stream_running = False
        self._stream_thread = None

    def _stream_listener(self, topic: str):
        url = f"https://ntfy.sh/{topic}/json?since=all"
        while self._stream_running:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "VisionDeskAI/1.0"})
                with urllib.request.urlopen(req, timeout=40) as resp:
                    for line in resp:
                        if not self._stream_running:
                            return
                        txt = line.decode("utf-8", errors="replace").strip()
                        if txt:
                            try:
                                obj = json.loads(txt)
                                if obj.get("event") == "message":
                                    msg = obj.get("message", "").strip()
                                    if msg:
                                        # Safely emit via Qt signal to GUI thread
                                        self._stream_msg_signal.emit(msg)
                                        return
                            except Exception:
                                pass
            except Exception:
                if self._stream_running:
                    time.sleep(1)

    def _on_text_received(self, text: str):
        """Called safely on Qt GUI thread when text arrives from phone."""
        self.text_editor.setPlainText(text)
        self.copy_btn.setText("✓ Copied!")
        self.copy_btn.show()
        QTimer.singleShot(2500, lambda: self.copy_btn.setText("Copy Text"))

        # Copy to Windows clipboard
        self._copy_to_clipboard(text)
        self.text_received.emit(text)
        logger.info(f"QR text received from phone: {text[:60]}")

    # ─────────────────── Actions & Helpers ───────────────────

    def _copy_editor_text(self):
        txt = self.text_editor.toPlainText()
        if txt:
            self._copy_to_clipboard(txt)
            self.copy_btn.setText("✓ Copied!")
            QTimer.singleShot(1500, lambda: self.copy_btn.setText("Copy Text"))

    def _copy_to_clipboard(self, text: str):
        try:
            import pyperclip
            pyperclip.copy(text)
        except Exception:
            QGuiApplication.clipboard().setText(text)

    def _show_at(self, pos):
        if pos is None:
            pos = self._last_pos or self.pos()
        screen = QGuiApplication.screenAt(pos)
        if not screen:
            screen = QGuiApplication.primaryScreen()
        sg = screen.availableGeometry()

        self.adjustSize()
        x = pos.x() + 30
        y = pos.y() - self.height() // 2
        if x + self.width() > sg.right() - 10:
            x = pos.x() - self.width() - 10
        if y < sg.top() + 10:
            y = sg.top() + 10
        if y + self.height() > sg.bottom() - 10:
            y = sg.bottom() - self.height() - 10

        self.move(x, y)
        self.show()
        self.raise_()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            self.close_and_stop()
            event.accept()
            return
        super().keyPressEvent(event)
