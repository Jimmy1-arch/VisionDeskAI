"""
utils/hotkeys.py

Registers system-wide global hotkeys (like Ctrl+Shift+Space) using the pynput library.
"""

import time
import keyboard
from PySide6.QtCore import QObject, Signal, QThread
from utils.logger import setup_logger

logger = setup_logger("HotkeyManager")

class HotkeyManager(QObject):
    text_hotkey_pressed = Signal()
    voice_blue_hotkey_down = Signal()
    voice_blue_hotkey_up = Signal()

    focus_hotkey_pressed = Signal()
    mode_hotkey_pressed = Signal()
    abort_hotkey_pressed = Signal()
    history_hotkey_pressed = Signal()
    local_mode_hotkey_pressed = Signal()
    selection_hotkey_pressed = Signal()
    help_hotkey_pressed = Signal()
    dismiss_hotkey_pressed = Signal()
    qr_share_hotkey_pressed = Signal()
    code_fix_hotkey_pressed = Signal()

    def __init__(self, text_hotkey='ctrl+space', voice_blue_hotkey='ctrl+q', focus_hotkey='ctrl+shift+space', mode_hotkey='ctrl+shift+c', abort_hotkey='ctrl+escape', history_hotkey='ctrl+h', local_mode_hotkey='ctrl+shift+l', selection_hotkey='ctrl+shift+d', help_hotkey='ctrl+/', dismiss_hotkey='ctrl+shift+x', qr_share_hotkey='ctrl+shift+q', code_fix_hotkey=None):
        super().__init__()
        self.text_hotkey = text_hotkey
        self.voice_blue_hotkey = voice_blue_hotkey
        self.focus_hotkey = focus_hotkey
        self.mode_hotkey = mode_hotkey
        self.abort_hotkey = abort_hotkey
        self.history_hotkey = history_hotkey
        self.local_mode_hotkey = local_mode_hotkey
        self.selection_hotkey = selection_hotkey
        self.help_hotkey = help_hotkey
        self.dismiss_hotkey = dismiss_hotkey
        self.qr_share_hotkey = qr_share_hotkey
        self.code_fix_hotkey = code_fix_hotkey

    def start(self):
        try:
            keyboard.add_hotkey(self.text_hotkey, self._on_text_hotkey)

            keyboard.add_hotkey(self.focus_hotkey, self._on_focus_hotkey)
            keyboard.add_hotkey(self.mode_hotkey, self._on_mode_hotkey)
            keyboard.add_hotkey(self.abort_hotkey, self._on_abort_hotkey)
            keyboard.add_hotkey(self.history_hotkey, self._on_history_hotkey)
            keyboard.add_hotkey(self.local_mode_hotkey, self._on_local_mode_hotkey)
            keyboard.add_hotkey(self.selection_hotkey, self._on_selection_hotkey)
            keyboard.add_hotkey(self.help_hotkey, self._on_help_hotkey)
            keyboard.add_hotkey(self.dismiss_hotkey, self._on_dismiss_hotkey)
            keyboard.add_hotkey(self.qr_share_hotkey, self._on_qr_share_hotkey)
            if self.code_fix_hotkey:
                keyboard.add_hotkey(self.code_fix_hotkey, self._on_code_fix_hotkey)
            
            # PTT Support
            self._voice_key_held = False
            keyboard.add_hotkey(self.voice_blue_hotkey, self._on_voice_blue_down)
            base_key = self.voice_blue_hotkey.split('+')[-1]
            keyboard.on_release_key(base_key, lambda e: self._on_voice_blue_up())
            
            logger.info(f"Registered text hotkey: {self.text_hotkey}")
            logger.info(f"Registered voice blue hotkey (PTT): {self.voice_blue_hotkey}")

            logger.info(f"Registered focus hotkey: {self.focus_hotkey}")
            logger.info(f"Registered mode toggle hotkey: {self.mode_hotkey}")
            logger.info(f"Registered abort hotkey: {self.abort_hotkey}")
            logger.info(f"Registered history hotkey: {self.history_hotkey}")
            logger.info(f"Registered local mode toggle hotkey: {self.local_mode_hotkey}")
            logger.info(f"Registered selection hotkey: {self.selection_hotkey}")
            logger.info(f"Registered help hotkey: {self.help_hotkey}")
            logger.info(f"Registered dismiss hotkey: {self.dismiss_hotkey}")
            logger.info(f"Registered QR share hotkey: {self.qr_share_hotkey}")
            if self.code_fix_hotkey:
                logger.info(f"Registered Code Fix hotkey: {self.code_fix_hotkey}")
        except ImportError as e:
            logger.error("Failed to register hotkey. Are you running as Administrator?")
            raise e

    def _on_text_hotkey(self):
        logger.info(f"Text hotkey {self.text_hotkey} pressed!")
        self.text_hotkey_pressed.emit()
        
    def _on_voice_blue_down(self):
        if not getattr(self, '_voice_key_held', False):
            self._voice_key_held = True
            logger.info(f"Voice blue hotkey {self.voice_blue_hotkey} DOWN!")
            self.voice_blue_hotkey_down.emit()
        
    def _on_voice_blue_up(self):
        if getattr(self, '_voice_key_held', False):
            self._voice_key_held = False
            logger.info(f"Voice blue hotkey {self.voice_blue_hotkey} UP!")
            self.voice_blue_hotkey_up.emit()
        

    def _on_focus_hotkey(self):
        logger.info(f"Focus hotkey {self.focus_hotkey} pressed!")
        self.focus_hotkey_pressed.emit()

    def _on_mode_hotkey(self):
        logger.info(f"Mode toggle hotkey {self.mode_hotkey} pressed!")
        self.mode_hotkey_pressed.emit()
        
    def _on_abort_hotkey(self):
        logger.info(f"Abort hotkey {self.abort_hotkey} pressed!")
        self.abort_hotkey_pressed.emit()
        
    def _on_history_hotkey(self):
        logger.info(f"History hotkey {self.history_hotkey} pressed!")
        self.history_hotkey_pressed.emit()

    def _on_local_mode_hotkey(self):
        logger.info(f"Local Mode toggle hotkey {self.local_mode_hotkey} pressed!")
        self.local_mode_hotkey_pressed.emit()
        
    def _on_selection_hotkey(self):
        logger.info(f"Selection hotkey {self.selection_hotkey} pressed!")
        self.selection_hotkey_pressed.emit()

    def _on_help_hotkey(self):
        logger.info(f"Help hotkey {self.help_hotkey} pressed!")
        self.help_hotkey_pressed.emit()
        
    def _on_dismiss_hotkey(self):
        logger.info(f"Dismiss hotkey {self.dismiss_hotkey} pressed!")
        self.dismiss_hotkey_pressed.emit()

    def _on_qr_share_hotkey(self):
        logger.info(f"QR Share hotkey {self.qr_share_hotkey} pressed!")
        self.qr_share_hotkey_pressed.emit()

    def _on_code_fix_hotkey(self):
        logger.info(f"Code Fix hotkey {self.code_fix_hotkey} pressed!")
        self.code_fix_hotkey_pressed.emit()

    def stop(self):
        try:
            keyboard.remove_all_hotkeys()
            logger.info("Removed all hotkeys.")
        except Exception as e:
            logger.error(f"Error removing hotkeys: {e}")
