"""
main.py

Entry point for the VisionDesk AI application (Clicky).
This module initializes the PySide6 application, checks for necessary API keys,
starts the main controller, and sets up global hotkeys for user interaction.
"""

import sys
import os
from dotenv import load_dotenv
from PySide6.QtWidgets import QApplication, QDialog
from core.controller import AppController
from utils.hotkeys import HotkeyManager
from utils.logger import setup_logger
from utils.config import ConfigManager
from ui.settings import SettingsDialog

def main():
    """
    Main execution function.
    Initializes environment variables, logging, the Qt application loop, 
    and binds global hotkeys to the controller's actions.
    """
    # When running as a PyInstaller executable, ensure CWD is the executable's directory
    if getattr(sys, 'frozen', False):
        os.chdir(os.path.dirname(sys.executable))

    # Load environment variables from a .env file if present
    load_dotenv()
    
    # Suppress benign Qt DPI awareness warnings on Windows
    os.environ["QT_LOGGING_RULES"] = "qt.qpa.window=false"
    
    # Set up the application logger
    logger = setup_logger("Main")
    logger.info("Starting VisionDesk AI...")
    
    # Initialize the PySide6 Qt Application
    app = QApplication(sys.argv)
    
    # Prevent the application from closing when the last window is hidden.
    # This is crucial because Clicky operates largely as a background overlay.
    app.setQuitOnLastWindowClosed(False)
    
    # Verify that the required API keys (Gemini, AssemblyAI) are configured.
    # If not, prompt the user with the SettingsDialog.
    if not ConfigManager.are_keys_set():
        dialog = SettingsDialog()
        if dialog.exec() != QDialog.DialogCode.Accepted:
            logger.info("User cancelled API key setup. Exiting.")
            sys.exit(0)
            
    # Instantiate the main application controller which manages state and UI components
    controller = AppController()
    
    # Initialize the global hotkey manager and connect specific key combinations
    # to their respective handler methods in the AppController.
    hotkey_mgr = HotkeyManager()
    hotkey_mgr.text_hotkey_pressed.connect(controller.on_text_hotkey)
    hotkey_mgr.voice_blue_hotkey_down.connect(controller.on_voice_blue_down)
    hotkey_mgr.voice_blue_hotkey_up.connect(controller.on_voice_blue_up)

    hotkey_mgr.focus_hotkey_pressed.connect(controller.on_focus_hotkey)
    hotkey_mgr.mode_hotkey_pressed.connect(controller.on_mode_hotkey)
    hotkey_mgr.abort_hotkey_pressed.connect(controller.on_abort_hotkey)
    hotkey_mgr.history_hotkey_pressed.connect(controller.on_history_hotkey)
    hotkey_mgr.local_mode_hotkey_pressed.connect(controller.on_local_mode_hotkey)
    hotkey_mgr.selection_hotkey_pressed.connect(controller.on_selection_hotkey)
    hotkey_mgr.help_hotkey_pressed.connect(controller.on_help_hotkey)
    hotkey_mgr.dismiss_hotkey_pressed.connect(controller.on_dismiss_hotkey)
    hotkey_mgr.qr_share_hotkey_pressed.connect(controller.on_qr_share_hotkey)
    hotkey_mgr.code_fix_hotkey_pressed.connect(controller.on_code_fix_hotkey)
    
    # Start listening for global hotkeys in a separate thread
    try:
        hotkey_mgr.start()
    except Exception as e:
        logger.error(f"Failed to start hotkey manager: {e}")
        sys.exit(1)
        
    # Start the Qt event loop
    try:
        sys.exit(app.exec())
    finally:
        # Ensure the hotkey manager stops cleanly when the app exits
        hotkey_mgr.stop()

if __name__ == "__main__":
    main()
