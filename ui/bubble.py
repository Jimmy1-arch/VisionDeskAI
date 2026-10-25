"""
ui/bubble.py

A terminal-style output widget that displays the text response from the AI.
"""

from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout, QHBoxLayout, QScrollArea, QPushButton, QLineEdit, QToolButton
from PySide6.QtCore import Qt, QObject, Signal, QTimer, QRect
from PySide6.QtGui import QFont, QGuiApplication, QKeyEvent
import pynput
from ui.input_box import ImagePasteLineEdit

class BubbleScrollSignals(QObject):
    scroll_requested = Signal(int, int, int)

# Animated wave dots for the "Thinking" state (ChatGPT / Claude wave effect)
THINKING_DOT_FRAMES = [
    # Frame 0: Dot 1 peaked (#FFFF00, raised), Dot 2 dim, Dot 3 dim
    (
        '<sup style="color: #FFFF00; font-size: 13px; font-weight: bold;">&bull;</sup>',
        '<span style="color: #666666; font-size: 13px;">&bull;</span>',
        '<span style="color: #383838; font-size: 13px;">&bull;</span>'
    ),
    # Frame 1: Dot 1 falling, Dot 2 peaked, Dot 3 dim
    (
        '<span style="color: #AAAAAA; font-size: 13px;">&bull;</span>',
        '<sup style="color: #FFFF00; font-size: 13px; font-weight: bold;">&bull;</sup>',
        '<span style="color: #666666; font-size: 13px;">&bull;</span>'
    ),
    # Frame 2: Dot 1 dim, Dot 2 falling, Dot 3 peaked
    (
        '<span style="color: #666666; font-size: 13px;">&bull;</span>',
        '<span style="color: #AAAAAA; font-size: 13px;">&bull;</span>',
        '<sup style="color: #FFFF00; font-size: 13px; font-weight: bold;">&bull;</sup>'
    ),
    # Frame 3: Dot 1 dim, Dot 2 dim, Dot 3 falling
    (
        '<span style="color: #383838; font-size: 13px;">&bull;</span>',
        '<span style="color: #666666; font-size: 13px;">&bull;</span>',
        '<span style="color: #AAAAAA; font-size: 13px;">&bull;</span>'
    ),
    # Frame 4: All settled momentarily
    (
        '<span style="color: #444444; font-size: 13px;">&bull;</span>',
        '<span style="color: #444444; font-size: 13px;">&bull;</span>',
        '<span style="color: #444444; font-size: 13px;">&bull;</span>'
    ),
    # Frame 5: Dot 1 rising
    (
        '<span style="color: #AAAAAA; font-size: 13px;">&bull;</span>',
        '<span style="color: #383838; font-size: 13px;">&bull;</span>',
        '<span style="color: #383838; font-size: 13px;">&bull;</span>'
    ),
]

class BubbleDragBar(QWidget):
    """
    Top drag header bar that allows moving the response bubble anywhere on screen.
    """
    def __init__(self, bubble):
        super().__init__(bubble)
        self.bubble = bubble
        self.setObjectName("BubbleDragBar")
        self.setFixedHeight(18)
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setToolTip("Click and drag to move window (Double-click to re-center)")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 0, 4, 0)
        layout.setSpacing(0)

        # Left placeholder to balance close button
        self.left_spacer = QWidget(self)
        self.left_spacer.setFixedWidth(16)
        layout.addWidget(self.left_spacer)

        self.grip_label = QLabel("⠿  ⠿  ⠿", self)
        self.grip_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.grip_label.setObjectName("BubbleDragGrip")
        layout.addWidget(self.grip_label, 1)

        self.close_btn = QToolButton(self)
        self.close_btn.setText("✕")
        self.close_btn.setObjectName("BubbleCloseBtn")
        self.close_btn.setFixedSize(16, 14)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setToolTip("Close response (Esc)")
        self.close_btn.clicked.connect(self.bubble.dismiss)
        layout.addWidget(self.close_btn)

        self._drag_start_pos = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._drag_start_pos = event.globalPosition().toPoint() - self.bubble.pos()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_start_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            new_pos = event.globalPosition().toPoint() - self._drag_start_pos
            self.bubble.move(new_pos)
            self.bubble._user_dragged = True
            self.bubble._last_user_pos = new_pos
            event.accept()
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._drag_start_pos = None
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.bubble._user_dragged = False
        self.bubble._last_user_pos = None
        self.bubble.ensure_onscreen()
        event.accept()

class SpeechBubble(QWidget):
    followup_submitted = Signal(str, object)
    response_navigated = Signal(int, dict)
    dismissed = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        
        self.scroll_signals = BubbleScrollSignals()
        self.scroll_signals.scroll_requested.connect(self.handle_global_scroll)
        self.mouse_listener = pynput.mouse.Listener(on_scroll=self.on_global_scroll)
        self.mouse_listener.start()
        
        # Navigation / Response history
        self.history = []
        self.current_history_idx = -1
        self._user_dragged = False
        self._last_user_pos = None
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(0)
        
        # Drag bar on top
        self.drag_bar = BubbleDragBar(self)
        self.layout.addWidget(self.drag_bar)
        
        self.text_label = QLabel(self)
        self.text_label.setWordWrap(True)
        self.text_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.text_label.setOpenExternalLinks(True)
        
        # Monospace font for terminal look
        font = QFont("Consolas", 10)
        font.setStyleHint(QFont.StyleHint.Monospace)
        font.setPixelSize(14)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0)
        self.text_label.setFont(font)
        
        self.scroll_area = QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setWidget(self.text_label)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        
        self.scroll_area.setMaximumHeight(400)
        
        self.layout.addWidget(self.scroll_area)
        
        # Bottom action bar for navigation & follow-up questions
        self.bottom_bar = QWidget(self)
        self.bottom_bar.setObjectName("BubbleBottomBar")
        self.bottom_layout = QVBoxLayout(self.bottom_bar)
        self.bottom_layout.setContentsMargins(4, 4, 4, 4)
        self.bottom_layout.setSpacing(4)
        
        # Action row holding [<] [1/1] [>] and [Ask follow-up...]
        self.action_row = QWidget(self.bottom_bar)
        self.action_row_layout = QHBoxLayout(self.action_row)
        self.action_row_layout.setContentsMargins(0, 0, 0, 0)
        self.action_row_layout.setSpacing(4)
        
        # Navigation container: [<] [1/1] [>]
        self.nav_container = QWidget(self.action_row)
        self.nav_layout = QHBoxLayout(self.nav_container)
        self.nav_layout.setContentsMargins(0, 0, 0, 0)
        self.nav_layout.setSpacing(2)
        
        self.prev_btn = QPushButton("<", self.nav_container)
        self.prev_btn.setObjectName("NavBtn")
        self.prev_btn.setFixedSize(26, 26)
        self.prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_btn.setToolTip("Back to previous response (Left Arrow or [)")
        self.prev_btn.clicked.connect(self.navigate_prev)
        
        self.page_label = QLabel("1/1", self.nav_container)
        self.page_label.setObjectName("NavPageLabel")
        self.page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        self.next_btn = QPushButton(">", self.nav_container)
        self.next_btn.setObjectName("NavBtn")
        self.next_btn.setFixedSize(26, 26)
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.setToolTip("Forward to next response (Right Arrow or ])")
        self.next_btn.clicked.connect(self.navigate_next)
        
        self.nav_layout.addWidget(self.prev_btn)
        self.nav_layout.addWidget(self.page_label)
        self.nav_layout.addWidget(self.next_btn)
        
        self.ask_btn = QPushButton("Ask follow-up...", self.action_row)
        self.ask_btn.setFont(font)
        self.ask_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ask_btn.clicked.connect(self.on_ask_clicked)
        
        self.copy_btn = QPushButton("Copy", self.action_row)
        self.copy_btn.setFont(font)
        self.copy_btn.setObjectName("CopyBtn")
        self.copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.copy_btn.setToolTip("Copy response to clipboard (Ctrl+C)")
        self.copy_btn.clicked.connect(self.copy_response)
        
        self.action_row_layout.addWidget(self.nav_container)
        self.action_row_layout.addWidget(self.ask_btn, 1)
        self.action_row_layout.addWidget(self.copy_btn)
        
        self.nav_container.hide()
        self.bottom_layout.addWidget(self.action_row)
        
        self.input_container = QWidget(self.bottom_bar)
        input_h_layout = QHBoxLayout(self.input_container)
        input_h_layout.setContentsMargins(0, 0, 0, 0)
        input_h_layout.setSpacing(4)
        
        self.input_field = ImagePasteLineEdit(self.input_container)
        self.input_field.setFont(font)
        self.input_field.setPlaceholderText("Ask about this... (Enter to send)")
        self.input_field.returnPressed.connect(self.on_submit_followup)
        
        self.send_btn = QPushButton("➤", self.input_container)
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setFixedSize(28, 28)
        self.send_btn.clicked.connect(self.on_submit_followup)
        
        self.close_btn = QPushButton("✕", self.input_container)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setFixedSize(22, 28)
        self.close_btn.clicked.connect(self.hide_input)
        
        input_h_layout.addWidget(self.input_field)
        input_h_layout.addWidget(self.send_btn)
        input_h_layout.addWidget(self.close_btn)
        
        self.bottom_layout.addWidget(self.input_container)
        self.input_container.hide()
        
        self.layout.addWidget(self.bottom_bar)
        self.bottom_bar.hide()
        
        # Blinking cursor state
        self.cursor_visible = True
        self.cursor_timer = QTimer(self)
        self.cursor_timer.timeout.connect(self.toggle_cursor)
        self.cursor_timer.start(500)
        self.current_formatted_text = ""
        
        # Thinking wave animation state
        self.is_thinking = False
        self.thinking_question = None
        self.thinking_step = 0
        self.thinking_timer = QTimer(self)
        self.thinking_timer.timeout.connect(self.on_thinking_tick)
        
        self.set_mode(False) # set default mode
        self.hide()

    def set_mode(self, is_detailed: bool):
        yellow_accent = "#FFFF00"
        
        drag_style = """
            QWidget#BubbleDragBar {
                background-color: rgba(18, 18, 18, 230);
                border: 1px solid rgba(40, 40, 40, 220);
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                border-bottom: none;
            }
            QWidget#BubbleDragBar:hover {
                background-color: rgba(28, 28, 28, 245);
                border-color: rgba(65, 65, 65, 240);
            }
            QLabel#BubbleDragGrip {
                color: #777777;
                font-size: 11px;
                letter-spacing: 3px;
                background: transparent;
                border: none;
                padding: 0px;
            }
            QWidget#BubbleDragBar:hover QLabel#BubbleDragGrip {
                color: #FFFF00;
            }
            QToolButton#BubbleCloseBtn {
                color: #888888;
                background: transparent;
                border: none;
                font-size: 10px;
                font-weight: bold;
                border-radius: 2px;
                padding: 0px;
                margin: 0px;
            }
            QToolButton#BubbleCloseBtn:hover {
                color: #FFFFFF;
                background-color: rgba(220, 50, 50, 200);
            }
        """
        self.drag_bar.setStyleSheet(drag_style)

        base_style = """
            QScrollArea {
                background-color: rgba(13, 13, 13, 210);
                border: 1px solid rgba(34, 34, 34, 210);
                border-radius: 0px;
            }
            QScrollArea > QWidget > QWidget {
                background: transparent;
            }
            QLabel {
                color: #F2F2F2;
                background-color: transparent;
                padding: 8px 12px;
                border: none;
            }
            QScrollBar:vertical {
                border: none;
                background: #111111;
                width: 8px;
                border-radius: 4px;
                margin: 0px;
            }
            QScrollBar::handle:vertical {
                background: #3A3A3A;
                min-height: 20px;
                border-radius: 4px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
                background: none;
            }
        """
        self.scroll_area.setStyleSheet(base_style)
        
        bottom_style = f"""
            QWidget#BubbleBottomBar {{
                background-color: rgba(13, 13, 13, 210);
                border: 1px solid rgba(34, 34, 34, 210);
                border-top: none;
                border-bottom-left-radius: 6px;
                border-bottom-right-radius: 6px;
            }}
            QPushButton#AskBtn {{
                background-color: rgba(18, 18, 18, 200);
                color: #B0B0B0;
                border: 1px solid rgba(45, 45, 45, 210);
                border-radius: 4px;
                padding: 4px 8px;
                font-family: Consolas, monospace;
                font-size: 13px;
                font-weight: normal;
                text-align: left;
            }}
            QPushButton#AskBtn:hover {{
                background-color: rgba(30, 30, 30, 220);
                border: 1px solid {yellow_accent};
                color: {yellow_accent};
            }}
            QPushButton#NavBtn {{
                background-color: rgba(18, 18, 18, 200);
                color: #D0D0D0;
                border: 1px solid rgba(45, 45, 45, 210);
                border-radius: 4px;
                font-family: Consolas, monospace;
                font-size: 13px;
                font-weight: bold;
                padding: 0px;
            }}
            QPushButton#NavBtn:hover {{
                background-color: rgba(30, 30, 30, 220);
                border: 1px solid {yellow_accent};
                color: {yellow_accent};
            }}
            QPushButton#NavBtn:disabled {{
                background-color: rgba(14, 14, 14, 120);
                color: #3E3E3E;
                border: 1px solid rgba(28, 28, 28, 150);
            }}
            QLabel#NavPageLabel {{
                color: #888888;
                background: transparent;
                border: none;
                font-family: Consolas, monospace;
                font-size: 11px;
                padding: 0 4px;
                min-width: 28px;
            }}
            QLineEdit {{
                background-color: rgba(13, 13, 13, 220);
                color: #F2F2F2;
                border: 1px solid rgba(45, 45, 45, 210);
                border-radius: 4px;
                padding: 4px 8px;
                font-family: Consolas, monospace;
                font-size: 14px;
                selection-background-color: {yellow_accent};
                selection-color: #000000;
            }}
            QLineEdit:focus {{
                border: 1px solid {yellow_accent};
            }}
            QPushButton#SendBtn {{
                background-color: {yellow_accent};
                color: #000000;
                border: none;
                border-radius: 4px;
                font-family: Consolas, monospace;
                font-size: 14px;
                font-weight: bold;
            }}
            QPushButton#SendBtn:hover {{
                background-color: #FFEE33;
            }}
            QPushButton#SendBtn:pressed {{
                background-color: #CCCC00;
            }}
            QPushButton#CopyBtn {{
                background-color: rgba(18, 18, 18, 200);
                color: #B0B0B0;
                border: 1px solid rgba(45, 45, 45, 210);
                border-radius: 4px;
                padding: 4px 10px;
                font-family: Consolas, monospace;
                font-size: 12px;
                font-weight: normal;
            }}
            QPushButton#CopyBtn:hover {{
                background-color: rgba(30, 30, 30, 220);
                border: 1px solid {yellow_accent};
                color: {yellow_accent};
            }}
            QPushButton#CopyBtn:pressed {{
                background-color: rgba(45, 45, 45, 240);
            }}
            QPushButton#CloseBtn {{
                background-color: transparent;
                color: #777777;
                border: none;
                border-radius: 4px;
                font-family: Consolas, monospace;
                font-size: 13px;
            }}
            QPushButton#CloseBtn:hover {{
                background-color: rgba(255, 255, 255, 0.1);
                color: #FF5555;
            }}
        """
        self.ask_btn.setObjectName("AskBtn")
        self.copy_btn.setObjectName("CopyBtn")
        self.send_btn.setObjectName("SendBtn")
        self.close_btn.setObjectName("CloseBtn")
        self.bottom_bar.setStyleSheet(bottom_style)

    def toggle_cursor(self):
        if self.is_thinking:
            return
        self.cursor_visible = not self.cursor_visible
        self.update_label_text()

    def update_label_text(self):
        if not self.current_formatted_text:
            return
            
        term_html = f'<span style="color: #F2F2F2;">{self.current_formatted_text}</span>'
        self.text_label.setTextFormat(Qt.TextFormat.RichText)
        self.text_label.setText(term_html)

    def on_thinking_tick(self):
        if not self.is_thinking or not self.isVisible():
            return
        self.thinking_step = (self.thinking_step + 1) % len(THINKING_DOT_FRAMES)
        d1, d2, d3 = THINKING_DOT_FRAMES[self.thinking_step]
        formatted_text = f'<span style="color: #E0E0E0;">Thinking</span>&nbsp;&nbsp;{d1}&nbsp;{d2}&nbsp;{d3}'
        self.current_formatted_text = formatted_text
        self.update_label_text()

    def stop_thinking_animation(self):
        self.is_thinking = False
        if hasattr(self, 'thinking_timer') and self.thinking_timer.isActive():
            self.thinking_timer.stop()

    def dismiss(self):
        self.stop_thinking_animation()
        self.hide()
        self.dismissed.emit()

    def reset_bubble(self, clear_history: bool = True):
        self.stop_thinking_animation()
        self.current_formatted_text = ""
        self.text_label.clear()
        if hasattr(self, 'input_container'):
            self.input_container.hide()
        if hasattr(self, 'action_row'):
            self.action_row.show()
        if hasattr(self, 'input_field'):
            self.input_field.clear()
            if hasattr(self.input_field, 'pasted_image'):
                self.input_field.pasted_image = None
        if hasattr(self, 'bottom_bar'):
            self.bottom_bar.hide()
        self._current_copy_text = None
        self._reset_copy_btn()
        if clear_history:
            self.clear_history()

    def clear_history(self):
        self.history = []
        self.current_history_idx = -1
        self._user_dragged = False
        self._last_user_pos = None
        self.update_nav_controls()

    def hide(self):
        self.stop_thinking_animation()
        super().hide()

    def hideEvent(self, event):
        self.stop_thinking_animation()
        super().hideEvent(event)

    def show_message(self, text: str, pos=None, question: str = None, allow_followup: bool = False, conversation_history: list = None, raw_answer: str = None, has_target: bool = False, is_followup: bool = False):
        import re
        import html
        
        is_thinking = text.strip().lower().startswith("thinking")
        if is_thinking:
            self.is_thinking = True
            self.thinking_question = question
            self.thinking_step = 0
            if not self.thinking_timer.isActive():
                self.thinking_timer.start(160)
            
            d1, d2, d3 = THINKING_DOT_FRAMES[0]
            formatted_text = f'<span style="color: #E0E0E0;">Thinking</span>&nbsp;&nbsp;{d1}&nbsp;{d2}&nbsp;{d3}'
            text = "Thinking   ..."
        else:
            self.stop_thinking_animation()
            from ai.response_cleaner import clean_response
            yt_tag = "[[YT_SUGGESTIONS_HTML]]"
            yt_html = ""
            if yt_tag in text:
                parts = text.split(yt_tag, 1)
                text = clean_response(parts[0])
                yt_html = parts[1]
                self._has_yt = True
            else:
                text = clean_response(text)
                self._has_yt = False

            has_code = "```" in text or "`" in text
            self._has_code = "```" in text
            
            # 1. Protect and format fenced code blocks (```lang ... ```)
            code_blocks = []
            def code_block_cb(m):
                idx = len(code_blocks)
                lang = (m.group(1) or "").strip()
                code_content = m.group(2)
                code_blocks.append((lang, code_content))
                return f"___CODE_BLOCK_HTML_TOKEN_{idx}___"

            text_for_formatting = re.sub(r'```([a-zA-Z0-9_-]*)\n?(.*?)(?:```|$)', code_block_cb, text, flags=re.DOTALL)

            # 2. Protect inline code (`...`)
            inline_codes = []
            def inline_code_cb(m):
                idx = len(inline_codes)
                inline_codes.append(m.group(1))
                return f"___INLINE_CODE_HTML_TOKEN_{idx}___"

            text_for_formatting = re.sub(r'`([^`\n]+)`', inline_code_cb, text_for_formatting)

            escaped_text = html.escape(text_for_formatting)
            # Dynamically highlight important keywords from the user's question
            if question:
                import string
                stop_words = {"what", "is", "an", "a", "the", "how", "to", "do", "explain", "me", "tell", "about", "why", "who", "when", "where", "can", "you", "i", "my", "in", "on", "at", "for", "with", "by", "of", "and", "or", "but", "it", "its", "are", "was", "were", "be", "been", "being", "have", "has", "had", "this", "that", "these", "those", "does", "did", "will", "would", "should", "could", "please", "give", "show", "some", "any", "all", "which", "there", "their", "from", "as", "if", "then", "than", "so", "because", "while", "not", "no", "yes", "quot", "amp", "lt", "gt"}
                words = question.split()
                key_words = set()
                for w in words:
                    clean_w = w.strip(string.punctuation).lower()
                    if clean_w and clean_w not in stop_words and len(clean_w) > 1 and not clean_w.isdigit():
                        key_words.add(clean_w)
                
                if key_words:
                    escaped_kws = [re.escape(kw) for kw in key_words]
                    escaped_kws.sort(key=len, reverse=True) 
                    pattern = r'\b(' + '|'.join(escaped_kws) + r')\b'
                    escaped_text = re.sub(pattern, r'<b style="color: #FFFF00;">\1</b>', escaped_text, flags=re.IGNORECASE)

            formatted_text = escaped_text.replace('\n', '<br>')
            
            # Format bullet points with stylish yellow bullets
            formatted_text = re.sub(r'(^|<br>)\s*[•\-\*]\s+', r'\1<span style="color: #FFFF00; font-weight: bold;">&bull;</span>&nbsp;', formatted_text)

            # Highlight numbered list items (e.g. "1. ", "2. ") with yellow numbers
            formatted_text = re.sub(r'(^|<br>)\s*(\d+[\.\)])\s+', r'\1<b style="color: #FFFF00;">\2</b>&nbsp;', formatted_text)

            # Highlight numbered list titles in yellow
            formatted_text = re.sub(r'(^|<br>)\s*(\d+\.\s+[^:]+[:])', r'\1<b style="color: #FFFF00;">\2</b>', formatted_text)
            
            # Highlight quoted words in yellow
            formatted_text = re.sub(r'&quot;(.*?)&quot;', r'&quot;<b style="color: #FFFF00;">\1</b>&quot;', formatted_text)
            
            # Color important words yellow
            formatted_text = re.sub(r'\*\*(.*?)\*\*', r'<b style="color: #FFFF00;">\1</b>', formatted_text)
            
            # Restore inline code with terminal styled code pill
            for idx, incode in enumerate(inline_codes):
                esc_in = html.escape(incode)
                code_tag = f'<code style="background-color: #202020; color: #00FFCC; padding: 1px 5px; border: 1px solid #333333; border-radius: 3px; font-family: Consolas, monospace; font-size: 13px;">{esc_in}</code>'
                formatted_text = formatted_text.replace(f"___INLINE_CODE_HTML_TOKEN_{idx}___", code_tag)

            # Restore fenced code blocks with rich error and diff highlighting
            for idx, (lang, content) in enumerate(code_blocks):
                lines = content.rstrip().split('\n')
                rendered_lines = []
                for line in lines:
                    stripped = line.lstrip()
                    leading_count = len(line) - len(stripped)
                    indent = "&nbsp;" * leading_count

                    is_err = (
                        stripped.startswith('- ') or 
                        (stripped.startswith('-') and len(stripped) > 1 and not stripped.startswith('-->')) or 
                        '# error' in line.lower() or 
                        '# mistake' in line.lower() or 
                        '// error' in line.lower() or
                        '❌' in line
                    )
                    is_fix = (
                        stripped.startswith('+ ') or 
                        (stripped.startswith('+') and len(stripped) > 1) or 
                        '# fix' in line.lower() or 
                        '# correction' in line.lower() or 
                        '// fix' in line.lower() or 
                        '// correction' in line.lower() or
                        '✓' in line
                    )

                    if is_err:
                        if stripped.startswith('- '):
                            code_part = html.escape(stripped[2:])
                            esc_line = f'<b style="color: #FF5555;">-</b>&nbsp;{code_part}'
                        elif stripped.startswith('-'):
                            code_part = html.escape(stripped[1:])
                            esc_line = f'<b style="color: #FF5555;">-</b>{code_part}'
                        else:
                            esc_line = html.escape(stripped)
                        line_html = f'<div style="color: #FF6666; background-color: #381515; border-left: 3px solid #FF4444; padding: 2px 6px; margin: 1px 0; font-family: Consolas, monospace; font-size: 13px; font-weight: bold;">{indent}{esc_line}</div>'
                    elif is_fix:
                        if stripped.startswith('+ '):
                            code_part = html.escape(stripped[2:])
                            esc_line = f'<b style="color: #55FF55;">+</b>&nbsp;{code_part}'
                        elif stripped.startswith('+'):
                            code_part = html.escape(stripped[1:])
                            esc_line = f'<b style="color: #55FF55;">+</b>{code_part}'
                        else:
                            esc_line = html.escape(stripped)
                        line_html = f'<div style="color: #66FF66; background-color: #153815; border-left: 3px solid #33EE33; padding: 2px 6px; margin: 1px 0; font-family: Consolas, monospace; font-size: 13px; font-weight: bold;">{indent}{esc_line}</div>'
                    else:
                        esc_line = html.escape(stripped)
                        line_html = f'<div style="color: #D4D4D4; padding: 1px 6px; margin: 1px 0; font-family: Consolas, monospace; font-size: 13px;">{indent}{esc_line}</div>'
                    
                    rendered_lines.append(line_html)

                header = f'<div style="color: #888888; font-size: 11px; padding: 0 6px 4px 6px; border-bottom: 1px solid #282828; margin-bottom: 4px;">{html.escape(lang)}</div>' if lang else ''
                block_html = f'<div style="background-color: #121212; border: 1px solid #333333; border-radius: 5px; padding: 6px 4px; margin: 6px 0;">{header}{"".join(rendered_lines)}</div>'
                formatted_text = formatted_text.replace(f"___CODE_BLOCK_HTML_TOKEN_{idx}___", block_html)

            formatted_text += yt_html
            
            # Prepend question in red if provided
            if question:
                escaped_q = html.escape(question)
                formatted_text = f'<span style="color: #FF5555; font-weight: bold;">{escaped_q}</span><br><br>{formatted_text}'
                text = f"{question}\n\n{text}" # Update text for bounding rect calculation
            
        self.current_formatted_text = formatted_text
        self.update_label_text()
        
        # Save completed response to navigation history
        if allow_followup and not is_thinking:
            if not is_followup:
                # Top-level / fresh question -> start with a clean navigation history
                self.history = []
                self.current_history_idx = -1
                self._user_dragged = False
                self._last_user_pos = None
            elif self.current_history_idx < len(self.history) - 1:
                # Branching from earlier history entry
                self.history = self.history[:self.current_history_idx + 1]

            entry = {
                "raw_text": text,
                "raw_answer": raw_answer if raw_answer is not None else text,
                "calc_text": text,
                "formatted_text": formatted_text,
                "question": question,
                "pos": pos,
                "allow_followup": allow_followup,
                "conversation_history": list(conversation_history) if conversation_history else []
            }
            self.history.append(entry)
            if len(self.history) > 30:
                self.history.pop(0)
            self.current_history_idx = len(self.history) - 1
            self.update_nav_controls()
        
        if raw_answer:
            self._current_copy_text = raw_answer.split("[[YT_SUGGESTIONS_HTML]]")[0].strip()
        elif not is_thinking:
            self._current_copy_text = text.split("[[YT_SUGGESTIONS_HTML]]")[0].strip()
        else:
            self._current_copy_text = None
        self._reset_copy_btn()

        # Configure bottom follow-up / action bar
        if hasattr(self, 'bottom_bar'):
            if not is_thinking:
                self.bottom_bar.show()
                if hasattr(self, 'input_container'):
                    self.input_container.hide()
                    self.action_row.show()
                    self.input_field.clear()
                if hasattr(self, 'ask_btn'):
                    self.ask_btn.setVisible(allow_followup)
                if hasattr(self, 'copy_btn'):
                    self.copy_btn.show()
                self.update_nav_controls()
            else:
                self.bottom_bar.hide()
        
        self._recalculate_size(text, allow_followup=allow_followup, is_thinking=is_thinking, pos=pos, has_target=has_target)
        self.show()
        self.raise_()
        self.activateWindow()

    def _recalculate_size(self, text: str, allow_followup: bool = False, is_thinking: bool = False, pos=None, has_target: bool = False):
        fm = self.text_label.fontMetrics()
        from PySide6.QtCore import QRect
        if '\n' not in text and len(text) < 60:
            text_w = fm.horizontalAdvance(text) if hasattr(fm, 'horizontalAdvance') else fm.boundingRect(text).width()
            content_w = text_w + 30
        else:
            br = fm.boundingRect(QRect(0, 0, 420, 0), Qt.TextWordWrap, text)
            content_w = br.width() + 30
        
        has_yt = getattr(self, '_has_yt', False)
        has_code = getattr(self, '_has_code', False) or "```" in text
        if is_thinking:
            optimal_width = min(max(content_w, 155), 320)
            max_height = 80
        elif has_yt:
            optimal_width = min(max(content_w, 420), 480)
            max_height = 420
        elif has_code:
            optimal_width = min(max(content_w, 380), 520)
            max_height = 360
        elif allow_followup:
            optimal_width = min(max(content_w, 320), 460)
            max_height = 290
        else:
            optimal_width = min(max(content_w, 200), 460)
            max_height = 290
            
        self.drag_bar.setFixedWidth(optimal_width)
        self.scroll_area.setFixedWidth(optimal_width)
        self.scroll_area.setMaximumHeight(max_height)
        if hasattr(self, 'bottom_bar'):
            self.bottom_bar.setFixedWidth(optimal_width)
        
        doc_height = self.text_label.heightForWidth(optimal_width)
        if doc_height < 10:
            doc_height = self.text_label.sizeHint().height()
            
        new_height = min(max(doc_height + 8, 28), max_height)
        self.scroll_area.setFixedHeight(new_height)
        
        self.adjustSize()
        
        bubble_w = self.width()
        bubble_h = self.height()
        
        screen = QGuiApplication.primaryScreen()
        if pos is not None:
            s = QGuiApplication.screenAt(pos)
            if s: screen = s
        elif self._last_user_pos is not None:
            s = QGuiApplication.screenAt(self._last_user_pos)
            if s: screen = s
            
        screen_geom = screen.availableGeometry()

        # 1. Custom drag position: user manually dragged the window
        if getattr(self, '_user_dragged', False) and self._last_user_pos is not None:
            x = self._last_user_pos.x()
            y = self._last_user_pos.y()
        # 2. Specific UI element target on screen (arrow pointing directly to it)
        elif has_target and pos is not None:
            x = pos.x() + 10
            y = pos.y() + 10
            if x + bubble_w > screen_geom.right() - 8:
                x = pos.x() - bubble_w - 10
            if y + bubble_h > screen_geom.bottom() - 8:
                y = pos.y() - bubble_h - 10
        # 3. Default: Centered horizontally, shifted just a little towards the right
        else:
            center_x = screen_geom.left() + (screen_geom.width() - bubble_w) // 2
            x = center_x + 55  # in between, slightly to the right
            center_y = screen_geom.top() + (screen_geom.height() - bubble_h) // 2
            y = max(screen_geom.top() + 20, center_y - 25)

        # Screen boundary clamping
        if x + bubble_w > screen_geom.right() - 8:
            x = screen_geom.right() - bubble_w - 8
        if y + bubble_h > screen_geom.bottom() - 8:
            y = screen_geom.bottom() - bubble_h - 8
        if x < screen_geom.left() + 8:
            x = screen_geom.left() + 8
        if y < screen_geom.top() + 8:
            y = screen_geom.top() + 8

        self.move(x, y)

    def update_nav_controls(self):
        total = len(self.history)
        if total > 1:
            self.nav_container.show()
            self.page_label.setText(f"{self.current_history_idx + 1}/{total}")
            self.prev_btn.setEnabled(self.current_history_idx > 0)
            self.next_btn.setEnabled(self.current_history_idx < total - 1)
        else:
            self.nav_container.hide()
            self.page_label.setText("1/1")
            self.prev_btn.setEnabled(False)
            self.next_btn.setEnabled(False)

    def navigate_prev(self):
        if self.current_history_idx > 0:
            self.show_history_entry(self.current_history_idx - 1)

    def navigate_next(self):
        if self.current_history_idx < len(self.history) - 1:
            self.show_history_entry(self.current_history_idx + 1)

    def show_history_entry(self, idx: int):
        if 0 <= idx < len(self.history):
            self.current_history_idx = idx
            entry = self.history[idx]
            self.stop_thinking_animation()
            self._current_copy_text = entry.get("raw_answer") or entry.get("raw_text")
            self._reset_copy_btn()
            self.current_formatted_text = entry["formatted_text"]
            self.update_label_text()
            self.update_nav_controls()
            self.scroll_area.verticalScrollBar().setValue(0)
            self._recalculate_size(entry["calc_text"], allow_followup=entry.get("allow_followup", True))
            self.response_navigated.emit(idx, entry)

    def on_ask_clicked(self):
        self.action_row.hide()
        self.input_container.show()
        self.adjustSize()
        self.ensure_onscreen()
        self.raise_()
        self.activateWindow()
        self.input_field.setFocus()

    def hide_input(self):
        self.input_container.hide()
        self.action_row.show()
        self.input_field.clear()
        if hasattr(self.input_field, 'pasted_image'):
            self.input_field.pasted_image = None
        self.adjustSize()

    def on_submit_followup(self):
        raw_text = self.input_field.text().strip()
        pasted_img = getattr(self.input_field, 'pasted_image', None)
        if raw_text or pasted_img:
            clean_text = raw_text.replace("[Image Attached]", "").replace("📎 [Image Attached]", "").replace("[Image]", "").strip()
            if not clean_text and pasted_img:
                clean_text = "What is this? Explain briefly."
            self.followup_submitted.emit(clean_text, pasted_img)
            self.input_field.clear()
            self.input_field.pasted_image = None
            self.hide_input()

    def copy_response(self):
        text_to_copy = getattr(self, '_current_copy_text', None)
        if not text_to_copy and hasattr(self, 'history') and 0 <= self.current_history_idx < len(self.history):
            text_to_copy = self.history[self.current_history_idx].get("raw_answer") or self.history[self.current_history_idx].get("raw_text")
        
        if not text_to_copy:
            text_to_copy = self.text_label.text()

        if text_to_copy:
            import re
            import pyperclip
            clean = text_to_copy.split("[[YT_SUGGESTIONS_HTML]]")[0].strip()
            if '<' in clean and '>' in clean:
                clean = re.sub(r'<br\s*/?>', '\n', clean)
                clean = re.sub(r'<[^>]+>', '', clean)
                clean = clean.replace('&bull;', '•').replace('&nbsp;', ' ').replace('&quot;', '"').replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
            clean = clean.strip()
            
            try:
                pyperclip.copy(clean)
            except Exception:
                pass
            try:
                clipboard = QGuiApplication.clipboard()
                if clipboard:
                    clipboard.setText(clean)
            except Exception:
                pass

            # Visual feedback on copy button
            if hasattr(self, 'copy_btn'):
                self.copy_btn.setText("Copied")

            # Revert button state after 1.8 seconds
            QTimer.singleShot(1800, self._reset_copy_btn)

    def _reset_copy_btn(self):
        if hasattr(self, 'copy_btn'):
            self.copy_btn.setText("Copy")

    def keyPressEvent(self, event: QKeyEvent):
        if event.modifiers() == Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_C:
            self.copy_response()
            event.accept()
            return
        if event.key() == Qt.Key.Key_Escape:
            if self.input_container.isVisible():
                self.hide_input()
                event.accept()
                return
            else:
                self.dismiss()
                event.accept()
                return
        elif not self.input_container.isVisible():
            if event.key() in (Qt.Key.Key_Left, Qt.Key.Key_BracketLeft):
                if self.current_history_idx > 0:
                    self.navigate_prev()
                    event.accept()
                    return
            elif event.key() in (Qt.Key.Key_Right, Qt.Key.Key_BracketRight):
                if self.current_history_idx < len(self.history) - 1:
                    self.navigate_next()
                    event.accept()
                    return
        super().keyPressEvent(event)

    def ensure_onscreen(self):
        screen = QGuiApplication.screenAt(self.pos())
        if not screen:
            screen = QGuiApplication.primaryScreen()
            
        screen_geom = screen.availableGeometry()
        bubble_w = self.width()
        bubble_h = self.height()

        if getattr(self, '_user_dragged', False) and self._last_user_pos is not None:
            x = self._last_user_pos.x()
            y = self._last_user_pos.y()
        else:
            center_x = screen_geom.left() + (screen_geom.width() - bubble_w) // 2
            x = center_x + 55
            center_y = screen_geom.top() + (screen_geom.height() - bubble_h) // 2
            y = max(screen_geom.top() + 20, center_y - 25)

        if x + bubble_w > screen_geom.right() - 8:
            x = max(screen_geom.left() + 8, screen_geom.right() - bubble_w - 8)
        if y + bubble_h > screen_geom.bottom() - 8:
            y = max(screen_geom.top() + 8, screen_geom.bottom() - bubble_h - 8)
        if x < screen_geom.left() + 8:
            x = screen_geom.left() + 8
        if y < screen_geom.top() + 8:
            y = screen_geom.top() + 8
        self.move(x, y)

    def on_global_scroll(self, x, y, dx, dy):
        if self.isVisible():
            self.scroll_signals.scroll_requested.emit(int(x), int(y), int(dy))

    def handle_global_scroll(self, x, y, dy):
        if hasattr(self, 'scroll_area'):
            bar = self.scroll_area.verticalScrollBar()
            step = bar.singleStep() * 3
            if dy > 0:
                bar.setValue(bar.value() - step)
            elif dy < 0:
                bar.setValue(bar.value() + step)
