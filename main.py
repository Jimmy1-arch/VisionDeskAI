import sys
import os
from dotenv import load_dotenv
from PySide6.QtWidgets import QApplication
from core.controller import AppController
from utils.hotkeys import HotkeyManager
from utils.logger import setup_logger
from utils.config import ConfigManager
from ui.settings import SettingsDialog
from ui.main_window import MainWindow
from PySide6.QtWidgets import QDialog

def main():
    load_dotenv()
    logger = setup_logger("Main")
    logger.info("Starting VisionDesk AI...")
    
    app = QApplication(sys.argv)
    
    # Do not exit if we hide the last active window
    app.setQuitOnLastWindowClosed(False)
    
    # Check for API keys
    if not ConfigManager.are_keys_set():
        dialog = SettingsDialog()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            logger.info("User cancelled API key setup. Exiting.")
            sys.exit(0)
            
    controller = AppController()
    
    main_window = MainWindow(controller)
    main_window.show()
    
    hotkey_mgr = HotkeyManager()
    hotkey_mgr.text_hotkey_pressed.connect(controller.on_text_hotkey)
    hotkey_mgr.voice_blue_hotkey_down.connect(controller.on_voice_blue_down)
    hotkey_mgr.voice_blue_hotkey_up.connect(controller.on_voice_blue_up)

    hotkey_mgr.focus_hotkey_pressed.connect(controller.on_focus_hotkey)
    hotkey_mgr.mode_hotkey_pressed.connect(controller.on_mode_hotkey)
    hotkey_mgr.abort_hotkey_pressed.connect(controller.on_abort_hotkey)
    hotkey_mgr.history_hotkey_pressed.connect(controller.on_history_hotkey)
    
    try:
        hotkey_mgr.start()
    except Exception as e:
        logger.error(f"Failed to start hotkey manager: {e}")
        sys.exit(1)
        
    try:
        sys.exit(app.exec())
    finally:
        hotkey_mgr.stop()

if __name__ == "__main__":
    main()
