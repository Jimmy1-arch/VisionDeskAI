"""
ui/bubble.py

A terminal-style output widget that displays the text response from the AI.
"""

from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout, QScrollArea
from PySide6.QtCore import Qt, QObject, Signal, QTimer
from PySide6.QtGui import QFont, QGuiApplication
import pynput

class BubbleScrollSignals(QObject):
    scroll_requested = Signal(int, int, int)

class SpeechBubble(QWidget):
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
        self.layout.setSpacing(0)
        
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
        self.scroll_area.setMinimumHeight(60)
        
        self.layout.addWidget(self.scroll_area)
        
        # Blinking cursor state
        self.cursor_visible = True
        self.cursor_timer = QTimer(self)
        self.cursor_timer.timeout.connect(self.toggle_cursor)
        self.cursor_timer.start(500)
        self.current_formatted_text = ""
        
        self.set_mode(False) # set default mode
        self.hide()

    def set_mode(self, is_detailed: bool):
        # Apply the dark semi-transparent terminal style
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
                padding: 12px 16px;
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

    def toggle_cursor(self):
        self.cursor_visible = not self.cursor_visible
        self.update_label_text()

    def update_label_text(self):
        if not self.current_formatted_text:
            return
            
        term_html = f'<span style="color: #F2F2F2;">{self.current_formatted_text}</span>'
        self.text_label.setTextFormat(Qt.TextFormat.RichText)
        self.text_label.setText(term_html)

    def show_message(self, text: str, pos, question: str = None):
        import re
        import html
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
                # Sort by length descending to match longer phrases first if they existed, though here they are words
                escaped_kws.sort(key=len, reverse=True) 
                pattern = r'\b(' + '|'.join(escaped_kws) + r')\b'
                escaped_text = re.sub(pattern, r'<b style="color: #FFFF00;">\1</b>', escaped_text, flags=re.IGNORECASE)

        formatted_text = escaped_text.replace('\n', '<br>')
        
        # Highlight numbered list titles (e.g. "1. Make and Model:") in yellow
        formatted_text = re.sub(r'(^|<br>)\s*(\d+\.\s+[^:]+[:])', r'\1<b style="color: #FFFF00;">\2</b>', formatted_text)
        
        # Highlight quoted words (e.g. "teacher", "student") in yellow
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
        
        fm = self.text_label.fontMetrics()
        from PySide6.QtCore import QRect
        br = fm.boundingRect(QRect(0, 0, 380, 0), Qt.TextWordWrap, text)
        
        optimal_width = min(max(br.width() + 40, 100), 400)
        self.scroll_area.setFixedWidth(optimal_width)
        
        doc_height = self.text_label.heightForWidth(optimal_width)
        if doc_height < 10:
            doc_height = self.text_label.sizeHint().height()
            
        new_height = min(max(doc_height + 26, 40), 200)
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
