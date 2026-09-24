"""
capture/screenshot.py

Uses mss or PIL to capture high-quality screenshots of the user's current desktop.
"""

import mss
from PIL import Image
import pyautogui
from utils.logger import setup_logger

logger = setup_logger("Capture")

# Cache mss instance globally so it doesn't incur initialization lag on every capture
_sct = None
def get_sct():
    global _sct
    if _sct is None:
        _sct = mss.mss()
    return _sct

def capture_screen():
    """Captures the active screen (where the mouse is) and returns (Image, monitor_dict)."""
    logger.info("Capturing screen...")
    
    mouse_x, mouse_y = pyautogui.position()
    
    sct = get_sct()
    active_monitor = sct.monitors[0]
    for monitor in sct.monitors[1:]:
        left, top, width, height = monitor["left"], monitor["top"], monitor["width"], monitor["height"]
        if left <= mouse_x < left + width and top <= mouse_y < top + height:
            active_monitor = monitor
            break
            
    sct_img = sct.grab(active_monitor)
    img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
    logger.info(f"Captured screen of size {img.size} with offset ({active_monitor['left']}, {active_monitor['top']})")
    return img, active_monitor

def capture_all_screens():
    """Captures all connected monitors and returns a list of PIL Images."""
    sct = get_sct()
    images = []
    # sct.monitors[0] is the bounding box of all monitors combined, skip it
    for monitor in sct.monitors[1:]:
        sct_img = sct.grab(monitor)
        img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
        images.append(img)
    return images
