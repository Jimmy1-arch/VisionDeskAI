"""
utils/window_manager.py

Uses Windows APIs (ctypes/win32gui) to detect the title of the currently active application.
"""

import ctypes

def get_active_window_title() -> str:
    """
    Returns the title of the currently active (foreground) window on Windows.
    Returns None if it cannot be determined.
    """
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return None
            
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return None
            
        buf = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value if buf.value else None
    except Exception:
        return None
