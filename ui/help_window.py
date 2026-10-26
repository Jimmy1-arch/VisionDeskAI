from PySide6.QtWidgets import QDialog, QVBoxLayout, QTextBrowser, QPushButton
from PySide6.QtCore import Qt, Signal

class HelpWindow(QDialog):
    replay_tour_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("VisionDeskAI - Help & Hotkeys Guide")
        self.resize(650, 640)
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.WindowMinimizeButtonHint | Qt.WindowType.WindowMaximizeButtonHint | Qt.WindowType.WindowCloseButtonHint)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        
        layout = QVBoxLayout(self)
        
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        layout.addWidget(self.browser)
        
        html = """
        <style>
            body { font-family: Arial, sans-serif; line-height: 1.6; color: #000000; background-color: #ffffff; }
            h2, h3 { color: #000000; }
            table { width: 100%; border-collapse: collapse; margin-bottom: 20px; }
            th, td { border: 1px solid #cccccc; padding: 10px; text-align: left; }
            th { background-color: #f0f0f0; color: #000000; font-weight: bold; }
            td { background-color: #ffffff; color: #000000; }
            ul { margin-top: 0; padding-left: 20px; }
            li { margin-bottom: 10px; color: #000000;}
            b { color: #000000; font-weight: bold; }
        </style>
        
        <h2>VisionDeskAI - Hotkey & Mode Guide</h2>
        <p style="color: #000000;">Welcome to VisionDeskAI! Here is a list of all available global hotkeys and what they do.</p>
        
        <h3>Global Hotkeys</h3>
        <table>
            <tr>
                <th>Hotkey</th>
                <th>Action</th>
                <th>Description</th>
            </tr>
            <tr>
                <td><b>Ctrl + Space</b></td>
                <td>Text Query</td>
                <td>Takes a screenshot and opens the input box for a text prompt.</td>
            </tr>
            <tr>
                <td><b>Ctrl + Q</b></td>
                <td>Voice Query (PTT)</td>
                <td>Hold to record voice and take a screenshot, release to send.</td>
            </tr>
            <tr>
                <td><b>Ctrl + Shift + Space</b></td>
                <td>Focus Assistant</td>
                <td>Brings the assistant speech bubble to the front if it's hidden.</td>
            </tr>
            <tr>
                <td><b>Ctrl + Shift + C</b></td>
                <td>Toggle Capture Mode</td>
                <td>Switches between Screen Capture and Camera Mode.</td>
            </tr>
            <tr>
                <td><b>Ctrl + Escape</b></td>
                <td>Abort / Cancel</td>
                <td>Interrupts the current AI response or cancels recording.</td>
            </tr>
            <tr>
                <td><b>Ctrl + H</b></td>
                <td>History</td>
                <td>Opens the History Window to view past interactions.</td>
            </tr>
            <tr>
                <td><b>Ctrl + Shift + L</b></td>
                <td>Toggle Cloud/Local</td>
                <td>Switches the AI model between Cloud (e.g., Gemini) and Local (e.g., Ollama).</td>
            </tr>
            <tr>
                <td><b>Ctrl + Shift + D</b></td>
                <td>Selection Mode</td>
                <td>Allows selecting a specific region of the screen instead of the full screen (Local Mode only).</td>
            </tr>
            <tr>
                <td><b>Ctrl + /</b></td>
                <td>Help Guide</td>
                <td>Opens this help guide.</td>
            </tr>
            <tr>
                <td><b>Ctrl + Shift + Q</b></td>
                <td>QR Share</td>
                <td>Opens QR Share window. Scan with phone to receive the last AI answer, or send text from your phone to the PC clipboard.</td>
            </tr>
            <tr>
                <td><b>Ctrl + Alt + F</b></td>
                <td>Auto Code Fix</td>
                <td>Automatically fixes syntax errors and bugs in your highlighted code using local Qwen Coder and replaces it in your active editor.</td>
            </tr>
        </table>
        
        <h3>Modes Overview</h3>
        <ul>
            <li><b>Capture Modes (Ctrl + Shift + C):</b> Switch between taking screenshots of your desktop or capturing images from your webcam.</li>
            <li><b>Cloud/Local Mode (Ctrl + Shift + L):</b> Use Cloud for higher quality and faster responses, or Local for privacy and offline usage.</li>
            <li><b>Selection Mode (Ctrl + Shift + D):</b> Focus the AI's attention by dragging to select a specific rectangular area on your screen.</li>
        </ul>
        """
        
        self.browser.setHtml(html)
        
        self.replay_btn = QPushButton("🎙️ Replay Voice Introduction Tour")
        self.replay_btn.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1a73e8, stop:1 #4285f4);
                color: white;
                font-weight: bold;
                font-size: 13px;
                padding: 10px 18px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover {
                background: #1765cc;
            }
        """)
        self.replay_btn.clicked.connect(self._on_replay_clicked)
        layout.addWidget(self.replay_btn)

    def _on_replay_clicked(self):
        self.replay_tour_requested.emit()
        self.close()
