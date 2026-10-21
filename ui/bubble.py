"""
ui/bubble.py

A terminal-style output widget that displays the text response from the AI.
"""

from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout, QHBoxLayout, QScrollArea, QPushButton, QLineEdit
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

class SpeechBubble(QWidget):
    followup_submitted = Signal(str, object, object)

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
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(2)
        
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
        
        # Bottom action bar for follow-up questions
        self.bottom_bar = QWidget(self)
        self.bottom_bar.setObjectName("BubbleBottomBar")
        self.bottom_layout = QVBoxLayout(self.bottom_bar)
        self.bottom_layout.setContentsMargins(4, 4, 4, 4)
        self.bottom_layout.setSpacing(4)
        
        self.ask_btn = QPushButton("Ask follow-up...", self.bottom_bar)
        self.ask_btn.setFont(font)
        self.ask_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.ask_btn.clicked.connect(self.on_ask_clicked)
        self.bottom_layout.addWidget(self.ask_btn)
        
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
        
        base_style = """
            QScrollArea {
                background-color: rgba(13, 13, 13, 210);
                border: 1px solid rgba(34, 34, 34, 210);
                border-radius: 4px;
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
                border-radius: 4px;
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
        if self.thinking_question:
            import html
            escaped_q = html.escape(self.thinking_question)
            formatted_text = f'<span style="color: #FF5555; font-weight: bold;">{escaped_q}</span><br><br>{formatted_text}'
        self.current_formatted_text = formatted_text
        self.update_label_text()

    def stop_thinking_animation(self):
        self.is_thinking = False
        if hasattr(self, 'thinking_timer') and self.thinking_timer.isActive():
            self.thinking_timer.stop()

    def hide(self):
        self.stop_thinking_animation()
        super().hide()

    def hideEvent(self, event):
        self.stop_thinking_animation()
        super().hideEvent(event)

    def show_message(self, text: str, pos, question: str = None, allow_followup: bool = False):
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
            calc_text = "Thinking   ..."
            if question:
                escaped_q = html.escape(question)
                formatted_text = f'<span style="color: #FF5555; font-weight: bold;">{escaped_q}</span><br><br>{formatted_text}'
                calc_text = f"{question}\n\nThinking   ..."
            text = calc_text
        else:
            self.stop_thinking_animation()
            yt_tag = "[[YT_SUGGESTIONS_HTML]]"
            yt_html = ""
            if yt_tag in text:
                parts = text.split(yt_tag, 1)
                text = parts[0]
                yt_html = parts[1]

            escaped_text = html.escape(text)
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

            # Highlight page references in yellow (e.g. "Page 3", "[Page 2]", "(Page 5)")
            formatted_text = re.sub(r'(\bPage\s+\d+\b|\[Page\s+\d+\]|\(Page\s+\d+\))', r'<b style="color: #FFFF00;">\1</b>', formatted_text, flags=re.IGNORECASE)

            # Highlight numbered list titles in yellow
            formatted_text = re.sub(r'(^|<br>)\s*(\d+\.\s+[^:]+[:])', r'\1<b style="color: #FFFF00;">\2</b>', formatted_text)
            
            # Highlight quoted words in yellow
            formatted_text = re.sub(r'&quot;(.*?)&quot;', r'&quot;<b style="color: #FFFF00;">\1</b>&quot;', formatted_text)
            
            # Color important words yellow
            formatted_text = re.sub(r'\*\*(.*?)\*\*', r'<b style="color: #FFFF00;">\1</b>', formatted_text)
            
            formatted_text += yt_html
            
            # Prepend question in red if provided
            if question:
                escaped_q = html.escape(question)
                formatted_text = f'<span style="color: #FF5555; font-weight: bold;">{escaped_q}</span><br><br>{formatted_text}'
                text = f"{question}\n\n{text}" # Update text for bounding rect calculation
            
        self.current_formatted_text = formatted_text
        self.update_label_text()
        
        # Configure bottom follow-up bar
        if hasattr(self, 'bottom_bar'):
            if allow_followup:
                self.bottom_bar.show()
                if hasattr(self, 'input_container'):
                    self.input_container.hide()
                    self.ask_btn.show()
                    self.input_field.clear()
            else:
                self.bottom_bar.hide()
        
        fm = self.text_label.fontMetrics()
        from PySide6.QtCore import QRect
        if '\n' not in text and len(text) < 60:
            text_w = fm.horizontalAdvance(text) if hasattr(fm, 'horizontalAdvance') else fm.boundingRect(text).width()
            content_w = text_w + 30
        else:
            br = fm.boundingRect(QRect(0, 0, 420, 0), Qt.TextWordWrap, text)
            content_w = br.width() + 30
        
        if allow_followup:
            optimal_width = min(max(content_w, 320), 480)
        elif is_thinking:
            optimal_width = min(max(content_w, 155), 440)
        else:
            optimal_width = min(max(content_w, 160), 480)
            
        self.scroll_area.setFixedWidth(optimal_width)
        if hasattr(self, 'bottom_bar'):
            self.bottom_bar.setFixedWidth(optimal_width)
        
        doc_height = self.text_label.heightForWidth(optimal_width)
        if doc_height < 10:
            doc_height = self.text_label.sizeHint().height()
            
        new_height = min(max(doc_height + 12, 28), 380)
        self.scroll_area.setFixedHeight(new_height)
        
        self.adjustSize()
        
        screen = QGuiApplication.screenAt(pos)
        if not screen:
            screen = QGuiApplication.primaryScreen()
            
        screen_geom = screen.availableGeometry()
        bubble_w = self.width()
        bubble_h = self.height()
        
        x = pos.x() + 10
        y = pos.y() + 10
        
        if x + bubble_w > screen_geom.right():
            x = pos.x() - bubble_w - 10
            
        if y + bubble_h > screen_geom.bottom():
            y = pos.y() - bubble_h - 10
            
        if x < screen_geom.left(): x = screen_geom.left() + 10
        if y < screen_geom.top(): y = screen_geom.top() + 10

        self.move(x, y)
        self.show()
        self.raise_()
        self.activateWindow()

    def on_ask_clicked(self):
        self.ask_btn.hide()
        self.input_container.show()
        self.adjustSize()
        self.ensure_onscreen()
        self.raise_()
        self.activateWindow()
        self.input_field.setFocus()

    def hide_input(self):
        self.input_container.hide()
        self.ask_btn.show()
        self.input_field.clear()
        if hasattr(self.input_field, 'pasted_image'):
            self.input_field.pasted_image = None
        self.adjustSize()

    def on_submit_followup(self):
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
            self.followup_submitted.emit(clean_text, pasted_img, pasted_doc)
            self.input_field.clear()
            self.input_field.pasted_image = None
            self.input_field.pasted_document = None
            self.hide_input()

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key.Key_Escape:
            if self.input_container.isVisible():
                self.hide_input()
                event.accept()
                return
        super().keyPressEvent(event)

    def ensure_onscreen(self):
        screen = QGuiApplication.screenAt(self.pos())
        if not screen:
            screen = QGuiApplication.primaryScreen()
            
        screen_geom = screen.availableGeometry()
        x = self.x()
        y = self.y()
        if x + self.width() > screen_geom.right():
            x = max(screen_geom.left() + 10, screen_geom.right() - self.width() - 10)
        if y + self.height() > screen_geom.bottom():
            y = max(screen_geom.top() + 10, screen_geom.bottom() - self.height() - 10)
        if x < screen_geom.left():
            x = screen_geom.left() + 10
        if y < screen_geom.top():
            y = screen_geom.top() + 10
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
