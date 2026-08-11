"""
core/controller.py

This module contains the central AppController class which manages the state, 
handles UI interactions, captures the screen, and communicates with the AI backend.
"""
import os
from PySide6.QtCore import QObject, QTimer, QPoint, QRect, QThread, Signal
from PySide6.QtGui import QGuiApplication, QCursor
from ui.assistant import AssistantWidget
from ui.overlay import OverlayWidget
from ui.bubble import SpeechBubble
from ui.input_box import InputBox
from ui.history_window import HistoryWindow
from core.voice_listener import VoiceListener
from core.tts_service import TTSService
from animation.cursor_follow import CursorTracker
from animation.transitions import lerp_point
from capture.screenshot import capture_screen
from ui.camera_preview import CameraPreviewWidget
from ai.gemini_client import GeminiClient
from core.state import AppState
from core.mouse_listener import MouseClickListener
from utils.logger import setup_logger
from utils.window_manager import get_active_window_title
from database.service import DatabaseService
from database.models import InteractionType
import pyperclip
import time
import uuid

logger = setup_logger("Controller")

class AIWorker(QThread):
    """
    A background thread to offload API calls to Gemini. 
    This prevents the main UI thread from freezing while waiting for the AI response.
    """
    finished = Signal(dict)
    
    def __init__(self, client, image, question, current_task=None, previous_instruction=None, is_detailed_mode=False, active_app=None, parent=None):
        super().__init__(parent)
        self.client = client
        self.image = image
        self.question = question
        self.current_task = current_task
        self.previous_instruction = previous_instruction
        self.is_red_mode = is_detailed_mode
        self.active_app = active_app
        
    def run(self):
        result = self.client.ask_screen_question(
            self.image, 
            self.question, 
            self.current_task, 
            self.previous_instruction,
            self.is_red_mode,
            self.active_app
        )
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
        
        # Initialize Database
        self.db = DatabaseService()
        self.db.initialize_db()
        self.current_session_id = str(uuid.uuid4())
        
        # Multi-step task state
        self.current_task = None
        self.previous_instruction = None
        self.task_history = []
        self.click_listener = None
        
        # Initialize UI components
        screen = QGuiApplication.primaryScreen().geometry()
        
        self.assistant = AssistantWidget()
        self.assistant.show()
        
        self.overlay = OverlayWidget(screen)
        self.bubble = SpeechBubble()
        self.input_box = InputBox()
        self.camera_preview = CameraPreviewWidget()
        
        self.input_box.submitted.connect(self.on_question_submitted)
        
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
        
        # TTS Service
        self.tts = TTSService()
        self.tts.volume_changed.connect(self.assistant.set_audio_level)
        self.tts.finished.connect(self.on_tts_finished)
        self.tts.started.connect(self.on_tts_started)
        
        # Onboarding Tutorial
        if not os.path.exists('.first_run_done'):
            logger.info("First run detected. Starting Onboarding Tutorial.")
            with open('.first_run_done', 'w') as f:
                f.write('done')
            # Trigger tutorial in 1 second
            QTimer.singleShot(1000, self.start_tutorial)
            
    def start_tutorial(self):
        self.is_voice_mode = False
        self.on_question_submitted("I am a beginner. Teach me how to use Clicky by opening Notepad as a dummy task.")
        
    def change_state(self, state: AppState):
        """
        Updates the global application state (e.g. IDLE, LISTENING, PROCESSING)
        and synchronizes the visual representation of the assistant.
        """
        self.state = state
        if hasattr(self.assistant, 'set_state'):
            self.assistant.set_state(state.name, getattr(self, 'is_voice_mode', False))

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
        self.change_state(AppState.LISTENING)
        
        # Show input box near the assistant
        self.input_box.show_at(self.assistant.pos())
        
    def on_voice_blue_down(self):
        # Barge-in logic: Interrupt current speech if active
        if self.state in (AppState.ANSWERING, AppState.WAITING_USER_ACTION, AppState.PROCESSING):
            if hasattr(self, 'ai_worker') and self.ai_worker.isRunning():
                self.ai_worker.terminate()
                self.ai_worker.wait()
            self.tts.stop()
            self.reset_to_idle()
            
        if self.state == AppState.LISTENING:
            return
            
        if self.state != AppState.IDLE:
            return
            
        logger.info(f"Voice hotkey DOWN. Starting VoiceListener (PTT).")
        
        if hasattr(self.assistant, 'is_red_mode'):
            self.assistant.is_red_mode = self.is_red_mode
            self.assistant.update()
        if hasattr(self.bubble, 'set_mode'):
            self.bubble.set_mode(self.is_red_mode)

        self.is_voice_mode = True
        self.change_state(AppState.LISTENING)
        
        # Start voice recording
        self.voice_listener = VoiceListener(parent=self)
        self.voice_listener.finished.connect(self.on_question_submitted)
        self.voice_listener.error.connect(self.on_voice_error)
        self.voice_listener.volume_changed.connect(self.assistant.set_audio_level)
        self.voice_listener.start()

    def on_voice_blue_up(self):
        logger.info(f"Voice hotkey UP. Stopping VoiceListener (PTT).")
        if self.state == AppState.LISTENING and hasattr(self, 'voice_listener'):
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
            
    def on_abort_hotkey(self):
        logger.info("Abort hotkey pressed! Resetting to idle.")
        if hasattr(self, 'ai_worker') and self.ai_worker.isRunning():
            # PyQt QThread termination is abrupt but acceptable here for a quick abort
            self.ai_worker.terminate()
            self.ai_worker.wait()
        self.reset_to_idle()
        
    def on_history_hotkey(self):
        logger.info("History hotkey pressed! Opening History Window.")
        self.history_window = HistoryWindow(self.db)
        self.history_window.show()
        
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
        
    def on_question_submitted(self, question: str):
        """
        Triggered when a user submits a query (either via text input or voice recording).
        Captures the screen, saves the image, and spawns the AIWorker thread to fetch a response.
        """
        logger.info(f"Question submitted: {question}")
        self.change_state(AppState.PROCESSING)
        
        # Start a new task
        self.current_task = question
        self.previous_instruction = None
        
        self.current_query_start = time.time()
        self.current_interaction_type = InteractionType.CAMERA if getattr(self, 'is_red_mode', False) else (InteractionType.VOICE if getattr(self, 'is_voice_mode', False) else InteractionType.TEXT)
        self.current_image_path = None
        
        # Capture screen or webcam
        if getattr(self, 'is_red_mode', False):
            image = self.camera_preview.get_current_frame()
            active_app = None
        else:
            image = capture_screen()
            active_app = get_active_window_title()
            
        if image:
            try:
                # save to data/images/
                filename = f"img_{int(time.time())}.png"
                filepath = os.path.join("data", "images", filename)
                image.save(filepath)
                self.current_image_path = filepath
            except Exception as e:
                logger.error(f"Failed to save image: {e}")
        
        # Run AI in background thread
        self.ai_worker = AIWorker(
            self.ai_client, 
            image, 
            question, 
            current_task=self.current_task,
            previous_instruction=self.task_history if self.task_history else self.previous_instruction,
            is_detailed_mode=self.is_red_mode,
            active_app=active_app,
            parent=self
        )
        self.ai_worker.finished.connect(self.on_ai_finished)
        self.ai_worker.start()
        
    def on_ai_finished(self, result: dict):
        """
        Callback for when the AIWorker thread finishes.
        Updates the UI (SpeechBubble) with the answer, triggers TTS, and 
        records the interaction in the local database.
        """
        logger.info(f"AI response received: {result}")
        self.change_state(AppState.ANSWERING)
        
        response_time_ms = int((time.time() - getattr(self, 'current_query_start', time.time())) * 1000)
        answer_text = result.get("answer", "I couldn't find an answer.").strip()
        
        # Save to database
        if hasattr(self, 'current_task') and self.current_task:
            self.db.save_interaction(
                session_id=self.current_session_id,
                interaction_type=getattr(self, 'current_interaction_type', InteractionType.TEXT),
                query_text=self.current_task,
                answer_text=answer_text,
                image_path=getattr(self, 'current_image_path', None),
                response_time_ms=response_time_ms
            )
        
        screen_geom = QGuiApplication.primaryScreen().virtualGeometry()
        w = screen_geom.width()
        h = screen_geom.height()
        offset_x = screen_geom.x()
        offset_y = screen_geom.y()
        
        target_coords = result.get("target_coordinates", [0, 0, 0, 0])
        
        if target_coords and target_coords != [0, 0, 0, 0]:
            ymin, xmin, ymax, xmax = target_coords
            # Target the bottom center of the element so the bubble doesn't cover it
            x = int(((xmin + xmax) / 2 / 1000) * w) + offset_x
            y = int((ymax / 1000) * h) + offset_y
        else:
            # Fallback to screen_region
            region = result.get("screen_region", "center").lower()
            x, y = w // 2 + offset_x, h // 2 + offset_y
            if "top" in region: y = h // 6 + offset_y
            elif "bottom" in region: y = int(h * 5/6) + offset_y
            if "left" in region: x = w // 6 + offset_x
            elif "right" in region: x = int(w * 5/6) + offset_x
            
        if not self.is_red_mode:
            # Move assistant exactly to the target to point at it
            self.target_pos = QPoint(x, y)
        elif self.is_red_mode and target_coords and target_coords != [0, 0, 0, 0]:
            # Point Clicky arrow inside the camera window
            ymin, xmin, ymax, xmax = target_coords
            local_x = int(((xmin + xmax) / 2 / 1000.0) * self.camera_preview.width())
            local_y = int((ymax / 1000.0) * self.camera_preview.height())
            global_pos = self.camera_preview.mapToGlobal(QPoint(local_x, local_y))
            self.target_pos = global_pos
            
        is_task_complete = result.get("is_task_complete", True)
        
        answer_text = result.get("answer", "I couldn't find an answer.").strip()
            
        self._pending_bubble_text = answer_text
        self._pending_target_pos = self.target_pos
        
        # Use spoken_explanation if available, otherwise fallback to the short answer
        spoken_text = result.get("spoken_explanation", answer_text)
        
        # Stop any currently playing audio before starting a new one
        self.tts.stop()
            
        if not spoken_text.strip():
            self.on_tts_started()
        else:
            self.tts.speak(spoken_text)
        
        if answer_text:
            self.task_history.append(answer_text)
            
        copied_text = result.get("copied_text")
        if copied_text:
            try:
                pyperclip.copy(copied_text)
                logger.info("Copied text to clipboard.")
            except Exception as e:
                logger.error(f"Failed to copy to clipboard: {e}")
            
        if self.is_red_mode:
            logger.info("Red mode active. Bypassing multi-step flow.")
            self.current_task = None
            self.previous_instruction = None
            self.task_history = []
        elif not is_task_complete:
            logger.info("Task is not complete, waiting for user action.")
            self.change_state(AppState.WAITING_USER_ACTION)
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
        if self.state != AppState.WAITING_USER_ACTION:
            return
            
        logger.info("Continuing multi-step task...")
        self.change_state(AppState.PROCESSING)
        
        # Capture new screen or webcam
        self.current_query_start = time.time()
        self.current_interaction_type = InteractionType.CAMERA if getattr(self, 'is_red_mode', False) else InteractionType.TEXT
        self.current_image_path = None
        
        if getattr(self, 'is_red_mode', False):
            image = self.camera_preview.get_current_frame()
            active_app = None
        else:
            image = capture_screen()
            active_app = get_active_window_title()
            
        if image:
            try:
                # save to data/images/
                filename = f"img_{int(time.time())}.png"
                filepath = os.path.join("data", "images", filename)
                image.save(filepath)
                self.current_image_path = filepath
            except Exception as e:
                logger.error(f"Failed to save image: {e}")
        
        # We pass a placeholder question since the task context is passed separately
        self.ai_worker = AIWorker(
            self.ai_client, 
            image, 
            "I have completed the previous instruction. What is the next step?",
            self.current_task,
            self.previous_instruction,
            self.is_red_mode,
            active_app,
            parent=self
        )
        self.ai_worker.finished.connect(self.on_ai_finished)
        self.ai_worker.start()
        
    def on_tts_started(self):
        if hasattr(self, '_pending_bubble_text') and self._pending_bubble_text:
            self.bubble.show_message(self._pending_bubble_text, self._pending_target_pos)
            self.assistant.hide()
            self._pending_bubble_text = None

    def on_tts_finished(self):
        if self.state == AppState.ANSWERING:
            QTimer.singleShot(3000, self.auto_reset_if_answering)
            
    def auto_reset_if_answering(self):
        if self.state == AppState.ANSWERING:
            self.reset_to_idle()
            
    def reset_to_idle(self):
        logger.info("Resetting to IDLE state.")
        if self.click_listener and self.click_listener.isRunning():
            self.click_listener.stop()
            self.click_listener.wait()
            self.click_listener = None
            
        self.tts.stop()
            
        if hasattr(self, 'stop_word_listener') and self.stop_word_listener.isRunning():
            self.stop_word_listener.stop()
            
        self.current_task = None
        self.previous_instruction = None
        
        self.overlay.hide_highlight()
        self.bubble.hide()
        self.input_box.hide()
        self.change_state(AppState.IDLE)
        self.assistant.show()
