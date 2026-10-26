"""
core/controller.py

This module contains the central AppController class which manages the state, 
handles UI interactions, captures the screen, and communicates with the AI backend.
"""
import os
import sys
from PySide6.QtCore import QObject, QTimer, QPoint, QRect, QThread, Signal
from PySide6.QtGui import QGuiApplication, QCursor
from PySide6.QtWidgets import QApplication
from ui.assistant import AssistantWidget
from ui.overlay import OverlayWidget
from ui.bubble import SpeechBubble
from ui.input_box import InputBox
from ui.history_window import HistoryWindow
from ui.help_window import HelpWindow
from ui.qr_share_window import QRShareWindow
from ui.diff_hud import DiffHudWidget
from ui.inline_code_review import InlineCodeReviewWidget
from core.voice_listener import VoiceListener
from core.tts_service import TTSService
from animation.cursor_follow import CursorTracker
from animation.transitions import lerp_point
from ui.camera_preview import CameraPreviewWidget
from ui.selection_overlay import SelectionOverlay
from capture.selection import process_selection
from capture.screenshot import capture_all_screens, capture_screen
from ai.gemini_client import GeminiClient
from ai.local_worker import LocalAIWorker, LocalAIClient
from core.state import AppState
from core.mode import AppMode
from core.mouse_listener import MouseClickListener
from utils.logger import setup_logger
from utils.window_manager import get_active_window_title
from database.service import DatabaseService
from database.models import InteractionType
import pyperclip
import pyautogui
from ai.code_fix_worker import CodeFixWorker
import time
import uuid

logger = setup_logger("Controller")

class AIWorker(QThread):
    """
    A background thread to offload API calls to Gemini. 
    This prevents the main UI thread from freezing while waiting for the AI response.
    """
    finished = Signal(dict)
    text_stream = Signal(str)
    
    def __init__(self, client, image, question, image_path=None, audio_bytes=None, current_task=None, previous_instruction=None, is_detailed_mode=False, active_app=None, conversation_history=None, is_selection_query=False, parent=None):
        super().__init__(parent)
        self.client = client
        self.image = image
        self.question = question
        self.image_path = image_path
        self.audio_bytes = audio_bytes
        self.current_task = current_task
        self.previous_instruction = previous_instruction
        self.is_red_mode = is_detailed_mode
        self.active_app = active_app
        self.conversation_history = conversation_history or []
        self.is_selection_query = is_selection_query
        
    def run(self):
        if self.image and self.image_path:
            import threading
            img_copy = self.image.copy()
            def save_img():
                try:
                    os.makedirs(os.path.dirname(self.image_path), exist_ok=True)
                    img_copy.save(self.image_path)
                except Exception as e:
                    logger.error(f"Failed to save image in background: {e}")
            threading.Thread(target=save_img, daemon=True).start()
                
        result = self.client.ask_screen_question(
            self.image, 
            self.question, 
            self.current_task, 
            self.previous_instruction,
            self.is_red_mode,
            self.active_app,
            audio_bytes=self.audio_bytes,
            stream_callback=self.text_stream.emit,
            conversation_history=self.conversation_history,
            is_selection_query=self.is_selection_query
        )
        
        # Fetch youtube suggestions (aligned with question and follow-up context)
        try:
            from ai.youtube_suggestions import get_youtube_suggestions_html
            q_text = self.question or result.get("user_query") or (self.current_task if self.current_task and not self.current_task.startswith("[") else "")
            yt_html = get_youtube_suggestions_html(q_text, self.conversation_history, answer=result.get("answer", ""))
            if yt_html:
                result["answer"] = result.get("answer", "") + "[[YT_SUGGESTIONS_HTML]]" + yt_html
        except Exception as e:
            logger.error(f"Failed to attach YouTube suggestions in Cloud mode: {e}")
            
        self.finished.emit(result)

class AppController(QObject):
    """
    The main controller orchestrating the VisionDesk AI state machine.
    It links the floating UI widgets (Assistant, Bubble, InputBox) with the
    background logic (TTS, Voice Listening, AI API calls, Screen Capture).
    """
    show_history_requested = Signal()

    def __init__(self):
        super().__init__()
        
        self.target_pos = QPoint(0, 0)
        self.is_voice_mode = False
        self.is_red_mode = False
        self.app_mode = AppMode.CLOUD
        
        # Initialize Database
        self.db = DatabaseService()
        self.db.initialize_db()
        self.current_session_id = str(uuid.uuid4())
        
        # Multi-step task state
        self.current_task = None
        self.previous_instruction = None
        self.task_history = []
        self.click_listener = None
        
        # Selection state
        self.active_selection_crop = None
        self.active_selection_hint = ""
        self.selection_overlays = []
        self.last_selection_crop = None
        self.is_selection_session = False
        self.selection_timer = QTimer()
        self.selection_timer.setSingleShot(True)
        self.selection_timer.timeout.connect(self.clear_selection)
        
        # Multi-turn conversation state
        self.conversation_history = []
        self.is_followup_query = False
        self._pending_bubble_args = None
        
        # Initialize UI components
        screen = QGuiApplication.primaryScreen().geometry()
        
        self.assistant = AssistantWidget()
        cursor_pos = QCursor.pos()
        self.target_pos = QPoint(cursor_pos.x() + 30, cursor_pos.y() + 30)
        self.assistant.move(self.target_pos)
        self.assistant.show()
        
        self.overlay = OverlayWidget(screen)
        self.bubble = SpeechBubble()
        self.input_box = InputBox()
        self.camera_preview = CameraPreviewWidget()
        self.qr_share_window = QRShareWindow()
        self.qr_share_window.text_received.connect(self._on_qr_text_received)
        self.diff_hud = DiffHudWidget()
        self.inline_review = InlineCodeReviewWidget()
        self.inline_review.accepted.connect(self._apply_accepted_code_fix)
        
        self.input_box.submitted.connect(self.on_input_box_submitted)
        self.bubble.followup_submitted.connect(self.on_followup_submitted)
        self.bubble.response_navigated.connect(self.on_bubble_response_navigated)
        self.bubble.dismissed.connect(self.reset_to_idle)
        
        self.change_state(AppState.IDLE)
        
        # Initialize animation timer for smooth following
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self.update_assistant_pos)
        self.anim_timer.start(16) # ~60fps
        
        # Cursor tracker
        self.cursor_tracker = CursorTracker(fps=60)
        self.cursor_tracker.position_updated.connect(self.on_cursor_moved)
        self.cursor_tracker.start()
        
        # AI Client
        self.ai_client = GeminiClient()
        self.local_ai_client = LocalAIClient()
        self.code_fix_worker = None
        
        # TTS Service
        self.tts = TTSService()
        self.tts.volume_changed.connect(self.assistant.set_audio_level)
        self.tts.finished.connect(self.on_tts_finished)
        self.tts.started.connect(self.on_tts_started)
        
        # Instant startup voice introduction: plays immediately along with appearance
        logger.info("Triggering instant startup voice greeting...")
        QTimer.singleShot(0, self.start_tutorial)
            
    def start_tutorial(self):
        """
        Instant startup greeting that plays the cached intro voice immediately
        as Clicky appears right at the cursor, with zero perceptible delay.
        """
        logger.info("Starting instant startup voice greeting...")
        self.is_voice_mode = False
        cursor_pos = QCursor.pos()
        self.target_pos = QPoint(cursor_pos.x() + 30, cursor_pos.y() + 30)
        self.assistant.move(self.target_pos)
        self.assistant.show()
        self.bubble.hide()
        self.change_state(AppState.IDLE)

        intro_file = os.path.join("data", "intro_greeting.wav")
        if not os.path.exists(intro_file) and hasattr(sys, "_MEIPASS"):
            intro_file = os.path.join(sys._MEIPASS, "data", "intro_greeting.wav")

        if os.path.exists(intro_file):
            logger.info("Playing zero-latency cached intro greeting...")
            if self.tts.play_file(intro_file):
                return

        # Fallback if cached file is not present
        spoken_greeting = (
            "Hi! I am VisionDesk AI, your personal desktop companion. "
            "I am always on and ready whenever you need me. "
            "How can I help you today?"
        )

        logger.info(f"Speaking startup greeting: '{spoken_greeting[:50]}...'")
        self.tts.speak(spoken_greeting)
        
    def change_state(self, state: AppState):
        """
        Updates the global application state (e.g. IDLE, LISTENING, PROCESSING)
        and synchronizes the visual representation of the assistant.
        """
        self.state = state
        if hasattr(self.assistant, 'set_state'):
            self.assistant.set_state(state.name, getattr(self, 'is_voice_mode', False))
        if hasattr(self.assistant, 'set_mode'):
            self.assistant.set_mode(self.app_mode == AppMode.LOCAL)

    def on_text_hotkey(self):
        if self.state in (AppState.ANSWERING, AppState.WAITING_USER_ACTION, AppState.PROCESSING):
            if hasattr(self, 'ai_worker') and self.ai_worker.isRunning():
                self.ai_worker.terminate()
                self.ai_worker.wait()
            self.tts.stop()
            self.reset_to_idle()
        elif self.state == AppState.LISTENING:
            self.reset_to_idle()
            return
            
        if self.state != AppState.IDLE:
            return
            
        logger.info("Text hotkey pressed. Switching to LISTENING state.")
        self.is_voice_mode = False
        self.is_followup_query = False
        self.conversation_history = []
        if hasattr(self, 'bubble'):
            self.bubble.reset_bubble(clear_history=True)
        self.change_state(AppState.LISTENING)
        
        # Show input box near the assistant
        self.input_box.show_at(self.assistant.pos())
        
    def on_voice_blue_down(self):
        # Barge-in logic: Interrupt current speech if active
        is_followup = False
        if self.state in (AppState.ANSWERING, AppState.WAITING_USER_ACTION, AppState.PROCESSING):
            if hasattr(self, 'ai_worker') and self.ai_worker.isRunning():
                self.ai_worker.terminate()
                self.ai_worker.wait()
            self.tts.stop()
            # If the user was viewing or listening to an answer, treat voice hotkey as follow-up
            if self.state == AppState.ANSWERING and bool(self.conversation_history):
                is_followup = True
                self.overlay.hide_highlight()
                self.clear_selection()
                self.change_state(AppState.IDLE)
            else:
                self.reset_to_idle()
            
        if self.state == AppState.LISTENING:
            return
            
        if self.state != AppState.IDLE:
            return
            
        self.is_followup_query = is_followup
        logger.info(f"Voice hotkey DOWN (is_followup={is_followup}). Starting VoiceListener (PTT).")
        
        if hasattr(self.assistant, 'is_red_mode'):
            self.assistant.is_red_mode = self.is_red_mode
            self.assistant.update()
        if hasattr(self.bubble, 'set_mode'):
            self.bubble.set_mode(self.is_red_mode)

        self.is_voice_mode = True
        self.change_state(AppState.LISTENING)
        
        # Start voice recording
        self.voice_listener = VoiceListener(parent=self, is_local_mode=(self.app_mode == AppMode.LOCAL))
        self.voice_listener.finished.connect(self.on_question_submitted)
        self.voice_listener.audio_finished.connect(self.on_audio_submitted)
        self.voice_listener.error.connect(self.on_voice_error)
        self.voice_listener.volume_changed.connect(self.assistant.set_audio_level)
        self.voice_listener.start()

    def on_voice_blue_up(self):
        logger.info(f"Voice hotkey UP. Stopping VoiceListener (PTT).")
        if self.state == AppState.LISTENING and hasattr(self, 'voice_listener'):
            # Pre-fetch screenshot here for lower latency
            if not getattr(self, 'is_red_mode', False):
                self.prefetched_image, self.prefetched_monitor = capture_screen()
                from utils.window_manager import get_active_window_title
                self.prefetched_app = get_active_window_title()
            else:
                self.prefetched_image = None
                self.prefetched_monitor = None
                self.prefetched_app = None
                
            self.voice_listener.stop_recording()
            self.change_state(AppState.PROCESSING)


    def on_focus_hotkey(self):
        if self.state == AppState.ANSWERING and self.bubble.isVisible():
            logger.info("Focus hotkey pressed. Focusing the speech bubble.")
            from PySide6.QtCore import Qt
            self.bubble.hide()
            self.bubble.show()
            self.bubble.setWindowState(self.bubble.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive)
            self.bubble.raise_()
            self.bubble.activateWindow()
            self.bubble.text_browser.setFocus()
            
    def on_mode_hotkey(self):
        self.is_red_mode = not self.is_red_mode
        logger.info(f"Red Mode is now: {self.is_red_mode}")
        
        if self.is_red_mode:
            self.camera_preview.start_camera()
        else:
            self.camera_preview.stop_camera()
            
        if hasattr(self.assistant, 'is_red_mode'):
            self.assistant.is_red_mode = self.is_red_mode
            self.assistant.update()
        if hasattr(self.bubble, 'set_mode'):
            self.bubble.set_mode(self.is_red_mode)
            
    def on_local_mode_hotkey(self):
        self.app_mode = AppMode.LOCAL if self.app_mode == AppMode.CLOUD else AppMode.CLOUD
        logger.info(f"App Mode is now: {self.app_mode.name}")
        
        # Abort any in-flight request
        self.on_abort_hotkey()
        
        if hasattr(self.assistant, 'set_mode'):
            self.assistant.set_mode(self.app_mode == AppMode.LOCAL)
            
        # Voice announcement in background only (no on-screen speech bubble)
        mode_str = "Switched to Local mode" if self.app_mode == AppMode.LOCAL else "Switched to Cloud mode"
        self.bubble.hide()
        self.assistant.show()
        self.tts.speak(mode_str)
            
    def on_abort_hotkey(self):
        logger.info("Abort hotkey pressed! Resetting to idle.")
        logger.info("Abort hotkey pressed! Resetting to idle.")
        if hasattr(self, 'ai_worker') and self.ai_worker.isRunning():
            self.ai_worker.terminate()
            self.ai_worker.wait()
        self.clear_selection()
        self.reset_to_idle()
        
    def clear_selection(self):
        self.active_selection_crop = None
        self.active_selection_hint = ""
        self.selection_timer.stop()
        for overlay in self.selection_overlays:
            overlay.hide()
            overlay.deleteLater()
        self.selection_overlays.clear()
        
        if hasattr(self, 'assistant') and hasattr(self, 'is_red_mode'):
            self.assistant.is_red_mode = self.is_red_mode
            self.assistant.update()
            if hasattr(self, 'bubble'):
                self.bubble.set_mode(self.is_red_mode)
        
    def on_selection_hotkey(self):
        if self.is_red_mode:
            self.bubble.show_message("Draw to Ask works on screen only.", self.target_pos)
            self.assistant.hide()
            QTimer.singleShot(3000, lambda: [self.bubble.hide(), self.assistant.show()])
            return

        if self.selection_overlays:
            # Toggle off
            self.clear_selection()
            return

        # Hide any active speech bubble or input box BEFORE capturing screens
        # so Clicky's own UI buttons do not appear in the screenshot
        if hasattr(self, 'bubble') and self.bubble.isVisible():
            self.bubble.hide()
        if hasattr(self, 'input_box') and self.input_box.isVisible():
            self.input_box.hide()
        QApplication.processEvents()

        self.assistant.is_red_mode = True
        self.assistant.update()
        if hasattr(self, 'bubble'):
            self.bubble.set_mode(True)

        # Pre-capture all screens
        from capture.screenshot import capture_all_screens
        self._selection_screens = capture_all_screens()

        # Show overlays
        screens = QGuiApplication.screens()
        for i, screen in enumerate(screens):
            overlay = SelectionOverlay(i, screen.geometry())
            overlay.selected.connect(self.on_selection_completed)
            overlay.cancelled.connect(self.on_selection_cancelled)
            self.selection_overlays.append(overlay)
            overlay.show()
            
    def on_selection_completed(self, screen_index, points, overlay_size):
        try:
            if not self._selection_screens or screen_index >= len(self._selection_screens):
                return
                
            screenshot = self._selection_screens[screen_index]
            from capture.selection import process_selection
            crop, annotated, hint = process_selection(points, overlay_size, screenshot)
            
            if crop:
                self.active_selection_crop = crop
                self.active_selection_hint = hint
                self.selection_timer.start(60000) # Expire in 60s
                
                # Position target_pos near the selection center
                try:
                    screens = QGuiApplication.screens()
                    if screen_index < len(screens) and points:
                        geom = screens[screen_index].geometry()
                        center_x = (min(p[0] for p in points) + max(p[0] for p in points)) / 2
                        center_y = max(p[1] for p in points) + 15
                        self.target_pos = QPoint(geom.x() + int(center_x), geom.y() + int(center_y))
                except Exception:
                    pass

                self.bubble.show_message("Got it, ask me about it", self.target_pos)
                self.assistant.hide()
                QTimer.singleShot(2500, lambda: [self.bubble.hide(), self.assistant.show()])
        except Exception as e:
            logger.error(f"Selection processing error: {e}")
            self.bubble.show_message("Failed to process selection.", self.target_pos)
        finally:
            # Hide all other overlays immediately
            self._selection_screens = []
            for overlay in self.selection_overlays:
                # keep the active one so it can animate fade-out
                if overlay.monitor_index != screen_index:
                    overlay.hide()
                    overlay.deleteLater()
            self.selection_overlays = [o for o in self.selection_overlays if o.monitor_index == screen_index]
            # Will be fully cleared in 500ms or on next action
            QTimer.singleShot(500, self.clear_overlays_only)

    def clear_overlays_only(self):
        for overlay in self.selection_overlays:
            overlay.hide()
            overlay.deleteLater()
        self.selection_overlays.clear()
        
    def on_selection_cancelled(self):
        self.clear_selection()
        
    def on_history_hotkey(self):
        logger.info("History hotkey pressed! Opening History Window.")
        self.history_window = HistoryWindow(self.db)
        self.history_window.show()
        
    def on_help_hotkey(self):
        logger.info("Help hotkey pressed! Opening Help Window.")
        self.help_window = HelpWindow()
        self.help_window.replay_tour_requested.connect(self.start_tutorial)
        self.help_window.show()
        
    def on_dismiss_hotkey(self):
        logger.info("Dismiss hotkey pressed! Hiding bubble.")
        if self.state == AppState.ANSWERING:
            self.reset_to_idle()
        else:
            self.bubble.hide()
            self.assistant.show()

    def on_qr_share_hotkey(self):
        """
        Ctrl+Shift+Q: Open the QR share window.
        - If the last AI answer is available, pre-loads it for sharing (Mode A).
        - Otherwise opens in receive mode so the phone can send text to PC (Mode B).
        """
        logger.info("QR Share hotkey pressed.")
        pos = self.target_pos if hasattr(self, 'target_pos') else self.assistant.pos()

        # Try to share the last AI answer if there is one
        last_answer = getattr(self, '_last_answer_text', None)
        if last_answer:
            self.qr_share_window.show_share(last_answer, pos)
        else:
            self.qr_share_window.show_receive(pos)

    def _on_qr_text_received(self, text: str):
        """
        Called when the phone sends text back via the QR form.
        Copies to clipboard and optionally pastes into the input box.
        """
        try:
            pyperclip.copy(text)
        except Exception:
            QGuiApplication.clipboard().setText(text)
        logger.info(f"QR text received and copied to clipboard: {text[:60]}")
        
    def on_code_fix_hotkey(self):
        """
        Ctrl+Alt+F: Automatic Code Error Correction via qwen2.5-coder:3b.
        Copies the highlighted code, runs local AI code correction,
        and automatically replaces it in the active editor.
        """
        logger.info("Code Fix hotkey pressed!")
        if hasattr(self, 'code_fix_worker') and self.code_fix_worker and self.code_fix_worker.isRunning():
            logger.warning("Code fix already in progress...")
            return

        # Short pause so physical modifier keys (Ctrl, Alt) are released before simulating Ctrl+C
        QTimer.singleShot(150, self._trigger_copy_and_fix)

    def _trigger_copy_and_fix(self):
        prev_clip = ""
        try:
            prev_clip = pyperclip.paste()
        except Exception:
            pass

        # Clear clipboard to cleanly detect newly copied text
        try:
            pyperclip.copy("")
        except Exception:
            pass

        # Send Ctrl+C to copy selected code from active editor
        try:
            pyautogui.hotkey('ctrl', 'c')
        except Exception as e:
            logger.error(f"Failed to send Ctrl+C: {e}")

        # Wait 100ms for OS clipboard to settle
        QTimer.singleShot(100, lambda: self._process_code_fix_selection(prev_clip))

    def _process_code_fix_selection(self, prev_clip: str):
        code_text = ""
        try:
            code_text = pyperclip.paste()
        except Exception:
            pass

        # Check if the user had an active text selection, or if we fallback to full-file Ctrl+A
        is_full_file = False
        if not code_text or not code_text.strip():
            logger.info("No active text selection detected. Attempting full-file capture via Ctrl+A...")
            try:
                pyautogui.hotkey('ctrl', 'a')
                time.sleep(0.06)
                pyautogui.hotkey('ctrl', 'c')
                time.sleep(0.08)
                code_text = pyperclip.paste()
                if code_text and code_text.strip():
                    is_full_file = True
            except Exception as e:
                logger.error(f"Failed fallback Ctrl+A capture: {e}")

        if not code_text or not code_text.strip():
            logger.warning("No code detected to fix.")
            self.tts.speak("Please select the code first.")
            return

        self._code_fix_orig = code_text
        self._code_fix_is_full_file = is_full_file
        logger.info(f"Initiating auto code fix on snippet ({len(code_text)} chars, FullFile: {is_full_file})...")
        cursor_pos = QCursor.pos()
        self.target_pos = QPoint(cursor_pos.x() + 30, cursor_pos.y() + 30)
        
        # Audio feedback only — no intrusive speech bubble over user's editor
        self.change_state(AppState.PROCESSING)
        if hasattr(self, "bubble"):
            self.bubble.hide()
        self.tts.speak("Applying the fix")

        self.code_fix_worker = CodeFixWorker(code_text)
        self.code_fix_worker.finished.connect(self._on_code_fix_finished)
        self.code_fix_worker.error.connect(self._on_code_fix_error)
        self.code_fix_worker.start()

    def _on_code_fix_finished(self, result: dict):
        fixed_code = result.get("fixed", "")
        if not fixed_code:
            self._on_code_fix_error("No corrected code returned.")
            return

        self.change_state(AppState.IDLE)
        orig_text = getattr(self, "_code_fix_orig", "")
        cursor_pos = QCursor.pos()
        logger.info("Code fix ready. Displaying inline review with [ Accept ] button...")
        self.inline_review.show_review(orig_text, fixed_code, cursor_pos)

    def _apply_accepted_code_fix(self, fixed_code: str):
        logger.info("Accept button clicked! Pasting fix into active editor...")
        try:
            pyperclip.copy(fixed_code)
        except Exception:
            QGuiApplication.clipboard().setText(fixed_code)

        def do_paste():
            try:
                if getattr(self, "_code_fix_is_full_file", False):
                    # Re-select all text immediately before paste to guarantee clean full-file replacement
                    pyautogui.hotkey('ctrl', 'a')
                    time.sleep(0.04)
                pyautogui.hotkey('ctrl', 'v')
            except Exception as e:
                logger.error(f"Failed to paste fixed code: {e}")
            
            self.change_state(AppState.IDLE)
            # Announce completion via voice
            self.tts.speak("Errors are fixed")

        QTimer.singleShot(80, do_paste)

    def _on_code_fix_error(self, err_msg: str):
        logger.error(f"Code fix error: {err_msg}")
        self.change_state(AppState.IDLE)
        self.tts.speak("Could not fix the code")
        
    def on_voice_error(self, err: str):
        logger.error(f"Voice input error: {err}")
        self.reset_to_idle()
        
    def on_cursor_moved(self, pos: QPoint):
        if self.state in (AppState.IDLE, AppState.PROCESSING, AppState.ANSWERING):
            # Add a slight offset so it doesn't cover the exact cursor tip
            self.target_pos = QPoint(pos.x() + 25, pos.y() + 25)
            
    def update_assistant_pos(self):
        current_pos = self.assistant.pos()
        new_pos = lerp_point(current_pos, self.target_pos, 0.15)
        self.assistant.move(new_pos)
        

    def on_input_box_submitted(self, question: str, pasted_image = None):
        self.on_question_submitted(question, is_followup=False, pasted_image=pasted_image)

    def on_followup_submitted(self, question: str, pasted_image = None):
        logger.info(f"Follow-up question submitted from bubble: {question}")
        self.on_question_submitted(question, is_followup=True, pasted_image=pasted_image)

    def on_bubble_response_navigated(self, idx: int, entry: dict):
        logger.info(f"Navigated to response #{idx + 1}")
        if "raw_answer" in entry and entry["raw_answer"]:
            self._last_answer_text = entry["raw_answer"]
        if "question" in entry and entry["question"]:
            self.current_task = entry["question"]
        if "conversation_history" in entry and entry["conversation_history"] is not None:
            self.conversation_history = list(entry["conversation_history"])

    def on_question_submitted(self, question: str, is_followup: bool = False, pasted_image = None):
        """
        Triggered when a user submits a query (either via text input or voice recording).
        Captures the screen, saves the image, and spawns the AIWorker thread to fetch a response.
        """
        logger.info(f"Question submitted (is_followup={is_followup}, has_pasted_image={bool(pasted_image)}): {question}")
        
        # Stop any existing worker or TTS to avoid audio overlap
        if hasattr(self, 'ai_worker') and self.ai_worker.isRunning():
            self.ai_worker.terminate()
            self.ai_worker.wait()
        self.tts.stop()

        self.is_followup_query = is_followup
        
        if not is_followup:
            self.conversation_history = []
            if hasattr(self, 'bubble'):
                self.bubble.clear_history()
        else:
            if hasattr(self, 'bubble') and self.bubble.isVisible():
                self.target_pos = self.bubble.pos()
                self.bubble.show_message("Thinking...", self.target_pos, question, is_followup=True)

        self.change_state(AppState.PROCESSING)
        
        # Start a new task
        self.current_task = question
        self.previous_instruction = None
        
        self.current_query_start = time.time()
        self.current_interaction_type = InteractionType.CAMERA if getattr(self, 'is_red_mode', False) else (InteractionType.VOICE if getattr(self, 'is_voice_mode', False) else InteractionType.TEXT)
        self.current_image_path = None
        
        # Use pasted image, capture screen, or webcam
        if pasted_image:
            image = pasted_image
            active_app = None
            self.current_monitor = None
        elif getattr(self, 'is_red_mode', False):
            image = self.camera_preview.get_current_frame()
            active_app = None
            self.current_monitor = None
        else:
            image = getattr(self, 'prefetched_image', None)
            active_app = getattr(self, 'prefetched_app', None)
            self.current_monitor = getattr(self, 'prefetched_monitor', None)
            if not image:
                image, self.current_monitor = capture_screen()
                from utils.window_manager import get_active_window_title
                active_app = get_active_window_title()
            self.prefetched_image = None
            self.prefetched_app = None
            self.prefetched_monitor = None
            
        is_selection = False
        if self.active_selection_crop and not pasted_image:
            image = self.active_selection_crop
            is_selection = True
            self.last_selection_crop = self.active_selection_crop
            self.is_selection_session = True
            if not question.strip():
                question = "What is this? Explain briefly."
            self.clear_selection()
        elif is_followup and getattr(self, 'is_selection_session', False) and getattr(self, 'last_selection_crop', None) and not pasted_image:
            image = self.last_selection_crop
            is_selection = True
        elif not is_followup:
            self.is_selection_session = False
            self.last_selection_crop = None

        if image:
            # Generate filepath but don't save synchronously to prevent lag
            filename = f"img_{int(time.time())}.png"
            filepath = os.path.join("data", "images", filename)
            self.current_image_path = filepath
        
        # Run AI in background thread
        WorkerClass = LocalAIWorker if self.app_mode == AppMode.LOCAL else AIWorker
        client = self.local_ai_client if self.app_mode == AppMode.LOCAL else self.ai_client
        
        kwargs = {
            "client": client,
            "image": image,
            "question": question,
            "image_path": self.current_image_path,
            "current_task": self.current_task,
            "previous_instruction": self.task_history if self.task_history else self.previous_instruction,
            "is_detailed_mode": self.is_red_mode,
            "active_app": active_app,
            "conversation_history": list(self.conversation_history),
            "is_selection_query": is_selection,
            "parent": self
        }
        if self.app_mode == AppMode.LOCAL:
            kwargs["is_pasted_image"] = bool(pasted_image)
            
        self.ai_worker = WorkerClass(**kwargs)
        
        self.ai_worker.finished.connect(self.on_ai_finished)
        self.ai_worker.text_stream.connect(self.tts.speak_stream_append)
        self.tts.speak_stream_start(is_local=(self.app_mode == AppMode.LOCAL))
        if hasattr(self.ai_worker, 'ui_stream'):
            self.ai_worker.ui_stream.connect(self.on_ui_stream)
        self.ai_worker.start()

    def on_audio_submitted(self, audio_bytes: bytes, is_followup: bool = None):
        """
        Triggered when a user submits a voice query and we receive the raw audio bytes.
        """
        logger.info("Audio submitted, sending raw bytes to AIWorker...")
        # Stop any existing worker or TTS to avoid audio overlap
        if hasattr(self, 'ai_worker') and self.ai_worker.isRunning():
            self.ai_worker.terminate()
            self.ai_worker.wait()
        self.tts.stop()

        if is_followup is not None:
            self.is_followup_query = is_followup
        else:
            is_followup = getattr(self, 'is_followup_query', False)

        if not is_followup:
            self.conversation_history = []
            if hasattr(self, 'bubble'):
                self.bubble.clear_history()
        else:
            if hasattr(self, 'bubble') and self.bubble.isVisible():
                self.target_pos = self.bubble.pos()
                self.bubble.show_message("Thinking...", self.target_pos, "Voice Follow-up", is_followup=True)

        self.change_state(AppState.PROCESSING)
        
        # We don't know the exact text yet because Gemini will transcribe it
        self.current_task = "[Voice Query]"
        self.previous_instruction = None
        
        self.current_query_start = time.time()
        self.current_interaction_type = InteractionType.CAMERA if getattr(self, 'is_red_mode', False) else InteractionType.VOICE
        self.current_image_path = None
        
        if getattr(self, 'is_red_mode', False):
            image = self.camera_preview.get_current_frame()
            active_app = None
            self.current_monitor = None
        else:
            image = getattr(self, 'prefetched_image', None)
            active_app = getattr(self, 'prefetched_app', None)
            self.current_monitor = getattr(self, 'prefetched_monitor', None)
            if not image:
                image, self.current_monitor = capture_screen()
                from utils.window_manager import get_active_window_title
                active_app = get_active_window_title()
            self.prefetched_image = None
            self.prefetched_app = None
            self.prefetched_monitor = None
            
        is_selection = False
        if self.active_selection_crop:
            image = self.active_selection_crop
            is_selection = True
            self.last_selection_crop = self.active_selection_crop
            self.is_selection_session = True
            self.clear_selection()
        elif is_followup and getattr(self, 'is_selection_session', False) and getattr(self, 'last_selection_crop', None):
            image = self.last_selection_crop
            is_selection = True
        elif not is_followup:
            self.is_selection_session = False
            self.last_selection_crop = None

        if image:
            filename = f"img_{int(time.time())}.png"
            filepath = os.path.join("data", "images", filename)
            self.current_image_path = filepath
        
        WorkerClass = LocalAIWorker if self.app_mode == AppMode.LOCAL else AIWorker
        client = self.local_ai_client if self.app_mode == AppMode.LOCAL else self.ai_client
        
        kwargs = {
            "client": client,
            "image": image,
            "question": "",
            "image_path": self.current_image_path,
            "audio_bytes": audio_bytes,
            "current_task": self.current_task,
            "previous_instruction": self.task_history if self.task_history else self.previous_instruction,
            "is_detailed_mode": self.is_red_mode,
            "active_app": active_app,
            "conversation_history": list(self.conversation_history),
            "is_selection_query": is_selection,
            "parent": self
        }
            
        self.ai_worker = WorkerClass(**kwargs)
        self.ai_worker.finished.connect(self.on_ai_finished)
        self.ai_worker.text_stream.connect(self.tts.speak_stream_append)
        self.tts.speak_stream_start(is_local=(self.app_mode == AppMode.LOCAL))
        if hasattr(self.ai_worker, 'ui_stream'):
            self.ai_worker.ui_stream.connect(self.on_ui_stream)
        self.ai_worker.start()
        
    def on_ui_stream(self, text: str):
        if text and self.state == AppState.PROCESSING:
            self.change_state(AppState.ANSWERING)
            
        if text:
            # Strip coordinates if they start appearing so UI doesn't show raw brackets at end
            import re
            from ai.response_cleaner import clean_response
            raw_text = re.sub(r'\[\d*(?:,\s*\d*)*\]?', '', text).strip()
            clean_text = clean_response(raw_text)
            self._pending_bubble_text = clean_text
            self.bubble.show_message(clean_text, getattr(self, 'target_pos', self.assistant.pos()), getattr(self, 'current_task', None))
        
    def on_ai_finished(self, result: dict):
        """
        Callback for when the AIWorker thread finishes.
        Updates the UI (SpeechBubble) with the answer, triggers TTS, and 
        records the interaction in the local database.
        """
        logger.info(f"AI response received: {result}")
        self.change_state(AppState.ANSWERING)
        
        from ai.response_cleaner import clean_response
        response_time_ms = int((time.time() - getattr(self, 'current_query_start', time.time())) * 1000)
        raw_answer = result.get("answer", "I couldn't find an answer.").strip()
        answer_text = clean_response(raw_answer)
        self._last_answer_text = answer_text  # store for QR share
        
        user_query = result.get("user_query")
        if user_query and self.current_task == "[Voice Query]":
            self.current_task = user_query
            
        # Save to database
        if hasattr(self, 'current_task') and self.current_task:
            self.db.save_interaction(
                session_id=self.current_session_id,
                interaction_type=getattr(self, 'current_interaction_type', InteractionType.TEXT),
                query_text=self.current_task,
                answer_text=answer_text,
                image_path=getattr(self, 'current_image_path', None),
                response_time_ms=response_time_ms,
                mode="local" if getattr(self, 'app_mode', AppMode.CLOUD) == AppMode.LOCAL else "cloud",
                model_name="qwen2.5vl:3b" if getattr(self, 'app_mode', AppMode.CLOUD) == AppMode.LOCAL else "gemini"
            )
        
        if hasattr(self, 'current_monitor') and self.current_monitor:
            w = self.current_monitor["width"]
            h = self.current_monitor["height"]
            offset_x = self.current_monitor["left"]
            offset_y = self.current_monitor["top"]
        else:
            screen_geom = QGuiApplication.primaryScreen().virtualGeometry()
            w = screen_geom.width()
            h = screen_geom.height()
            offset_x = screen_geom.x()
            offset_y = screen_geom.y()
        
        target_coords = result.get("target_coordinates", [0, 0, 0, 0])
        
        ratio = QGuiApplication.primaryScreen().devicePixelRatio()
        
        if target_coords and target_coords != [0, 0, 0, 0]:
            ymin, xmin, ymax, xmax = target_coords
            # Target the bottom center of the element so the bubble doesn't cover it
            x = int((((xmin + xmax) / 2 / 1000) * w + offset_x) / ratio)
            y = int(((ymax / 1000) * h + offset_y) / ratio)
        else:
            # Fallback to screen_region
            region = result.get("screen_region", "center").lower()
            raw_x, raw_y = w // 2 + offset_x, h // 2 + offset_y
            if "top" in region: raw_y = h // 6 + offset_y
            elif "bottom" in region: raw_y = int(h * 5/6) + offset_y
            if "left" in region: raw_x = w // 6 + offset_x
            elif "right" in region: raw_x = int(w * 5/6) + offset_x
            
            x = int(raw_x / ratio)
            y = int(raw_y / ratio)
            
        if not self.is_red_mode:
            # Move assistant exactly to the target to point at it
            if target_coords and target_coords != [0, 0, 0, 0]:
                self.target_pos = QPoint(x, y)
            elif not getattr(self, 'is_followup_query', False):
                self.target_pos = QPoint(x, y)
        elif self.is_red_mode and target_coords and target_coords != [0, 0, 0, 0]:
            # Point Clicky arrow inside the camera window
            ymin, xmin, ymax, xmax = target_coords
            local_x = int(((xmin + xmax) / 2 / 1000.0) * self.camera_preview.width())
            local_y = int((ymax / 1000.0) * self.camera_preview.height())
            global_pos = self.camera_preview.mapToGlobal(QPoint(local_x, local_y))
            self.target_pos = global_pos
            
        is_loading = result.get("is_loading", False)
        is_task_complete = result.get("is_task_complete", True)
        is_error = result.get("is_error", False)
        
        if is_loading:
            logger.info("AI detected the page is still loading. Retrying automatically in 1 second...")
            self.change_state(AppState.PROCESSING)
            QTimer.singleShot(1000, self.continue_task)
            return
        
        spoken_text = clean_response(result.get("spoken_explanation", "").strip())
        
        target_coords = result.get("target_coordinates")
        has_target = target_coords and target_coords != [0, 0, 0, 0]
        
        # Extract YouTube suggestions suffix so it is strictly preserved on display
        yt_tag = "[[YT_SUGGESTIONS_HTML]]"
        yt_suffix = ""
        if yt_tag in answer_text:
            answer_text, yt_suffix = answer_text.split(yt_tag, 1)
            yt_suffix = yt_tag + yt_suffix
        elif yt_tag in raw_answer:
            _, yt_suffix = raw_answer.split(yt_tag, 1)
            yt_suffix = yt_tag + yt_suffix

        # If there is no specific UI element targeted on screen (e.g. general question, explanation, recap),
        # use the full detailed and structured spoken_explanation if it's richer than answer_text,
        # UNLESS answer_text contains formatted code blocks or diffs
        if "```" in answer_text:
            display_text = answer_text
        elif not has_target and spoken_text and len(spoken_text) > len(answer_text):
            display_text = spoken_text
        else:
            display_text = answer_text
        display_text = clean_response(display_text)
        if yt_suffix:
            display_text = display_text + yt_suffix
        copied_text = result.get("copied_text")
        show_clipboard_toast = result.get("show_clipboard_toast", False)
        
        if copied_text:
            try:
                pyperclip.copy(copied_text)
                logger.info("Copied text to clipboard.")
                if show_clipboard_toast:
                    display_text += "\n\n✓ Copied to clipboard"
            except Exception as e:
                logger.error(f"Failed to copy to clipboard: {e}")
                if show_clipboard_toast:
                    display_text += "\n\n❌ Couldn't copy to clipboard"
            
        self.tts.speak_stream_end()
        
        if is_error:
            spoken_err = result.get("spoken_explanation")
            if spoken_err:
                self.tts.speak(spoken_err)
                
        if answer_text and not is_error:
            self.task_history.append(answer_text)
            if hasattr(self, 'current_task') and self.current_task:
                from ai.response_cleaner import clean_response
                clean_history_answer = clean_response(answer_text.split("[[YT_SUGGESTIONS_HTML]]")[0].strip())
                if clean_history_answer:
                    self.conversation_history.append({"role": "user", "content": self.current_task})
                    self.conversation_history.append({"role": "assistant", "content": clean_history_answer})
                    if len(self.conversation_history) > 12:
                        self.conversation_history = self.conversation_history[-12:]
            
        self._pending_bubble_args = {
            "display_text": display_text, 
            "target_pos": self.target_pos, 
            "current_task": getattr(self, 'current_task', None), 
            "allow_followup": not is_error,
            "conversation_history": list(self.conversation_history),
            "raw_answer": answer_text,
            "has_target": has_target,
            "is_followup": getattr(self, 'is_followup_query', False)
        }
        
        # Synchronize response display with voice start:
        # If voice is already speaking right now, or if it's an error/no-spoken response, display immediately.
        spoken_explanation = result.get("spoken_explanation")
        if self.tts.is_speaking() or is_error or not spoken_explanation:
            self._display_pending_bubble()
        else:
            # Voice is preparing/synthesizing the first complete sentence chunk in the background.
            # Hold in thinking state until TTS emits `started` so text bubble and voice begin synchronously with 0 delay.
            # 1500ms safety timeout ensures display if audio network fails.
            QTimer.singleShot(1500, self._display_pending_bubble)
            
        if self.is_red_mode:
            logger.info("Red mode active. Bypassing multi-step flow.")
            self.current_task = None
            self.previous_instruction = None
            self.task_history = []
        elif not is_task_complete:
            logger.info("Task is not complete, waiting for user action.")
            self.change_state(AppState.WAITING_USER_ACTION)
            if not is_error:
                self.previous_instruction = answer_text
            
            # Start listening for a click
            self.click_listener = MouseClickListener(parent=self)
            self.click_listener.clicked.connect(self.on_user_action_completed)
            self.click_listener.start()
        else:
            logger.info("Task completed.")
            self.current_task = None
            self.previous_instruction = None
            self.task_history = []
            
    def on_user_action_completed(self):
        logger.info("User action detected.")
        if self.state != AppState.WAITING_USER_ACTION:
            return
            
        # Give the UI a brief moment to update (e.g. menu opening)
        QTimer.singleShot(500, self.continue_task)
        
    def continue_task(self):
        if self.state not in (AppState.WAITING_USER_ACTION, AppState.PROCESSING):
            return
            
        logger.info("Continuing multi-step task...")
        self.bubble.hide()
        self.assistant.show()
        self.change_state(AppState.PROCESSING)
        
        # Capture new screen or webcam
        self.current_query_start = time.time()
        self.current_interaction_type = InteractionType.CAMERA if getattr(self, 'is_red_mode', False) else InteractionType.TEXT
        self.current_image_path = None
        
        if getattr(self, 'is_red_mode', False):
            image = self.camera_preview.get_current_frame()
            active_app = None
            self.current_monitor = None
        else:
            image, self.current_monitor = capture_screen()
            from utils.window_manager import get_active_window_title
            active_app = get_active_window_title()
            
        if image:
            # Generate filepath but don't save synchronously to prevent lag
            filename = f"img_{int(time.time())}.png"
            filepath = os.path.join("data", "images", filename)
            self.current_image_path = filepath
        
        # We pass a placeholder question since the task context is passed separately
        WorkerClass = LocalAIWorker if self.app_mode == AppMode.LOCAL else AIWorker
        client = self.local_ai_client if self.app_mode == AppMode.LOCAL else self.ai_client
        
        self.ai_worker = WorkerClass(
            client, 
            image, 
            "I have completed the previous instruction. What is the next step?",
            image_path=self.current_image_path,
            current_task=self.current_task,
            previous_instruction=self.task_history if self.task_history else self.previous_instruction,
            is_detailed_mode=self.is_red_mode,
            active_app=active_app,
            conversation_history=list(self.conversation_history),
            parent=self
        )
        self.ai_worker.finished.connect(self.on_ai_finished)
        self.ai_worker.text_stream.connect(self.tts.speak_stream_append)
        self.tts.speak_stream_start(is_local=(self.app_mode == AppMode.LOCAL))
        if hasattr(self.ai_worker, 'ui_stream'):
            self.ai_worker.ui_stream.connect(self.on_ui_stream)
        self.ai_worker.start()
        
    def _display_pending_bubble(self):
        if not hasattr(self, '_pending_bubble_args') or not self._pending_bubble_args:
            return
        args = self._pending_bubble_args
        self._pending_bubble_args = None
        self.bubble.show_message(
            args["display_text"], 
            args["target_pos"], 
            args["current_task"], 
            allow_followup=args["allow_followup"],
            conversation_history=args["conversation_history"],
            raw_answer=args["raw_answer"],
            has_target=args["has_target"],
            is_followup=args["is_followup"]
        )
        self.assistant.hide()

    def on_tts_started(self):
        self._display_pending_bubble()

    def on_tts_finished(self):
        if self.state == AppState.ANSWERING:
            is_persistent = os.getenv("RESPONSE_BUBBLE_PERSISTENT", "true").lower() == "true"
            if not is_persistent:
                # Old behavior: auto-hide after 3 seconds
                QTimer.singleShot(3000, self.auto_reset_if_answering)
            else:
                logger.info("Response bubble persistent mode active. Waiting for explicit dismiss.")
            
    def auto_reset_if_answering(self):
        if self.state == AppState.ANSWERING:
            self.reset_to_idle()
            
    def reset_to_idle(self):
        logger.info("Resetting to IDLE state.")
        self._pending_bubble_args = None
        if self.click_listener and self.click_listener.isRunning():
            self.click_listener.stop()
            self.click_listener.wait()
            self.click_listener = None
            
        self.tts.stop()
            
        if hasattr(self, 'stop_word_listener') and self.stop_word_listener.isRunning():
            self.stop_word_listener.stop()
            
        self.current_task = None
        self.previous_instruction = None
        self.conversation_history = []
        self.is_followup_query = False
        
        self.overlay.hide_highlight()
        if hasattr(self, 'bubble'):
            self.bubble.reset_bubble(clear_history=True)
            self.bubble.hide()
        self.input_box.hide()
        self.clear_selection()
        self.change_state(AppState.IDLE)
        self.assistant.show()
