"""
capture/screenshot.py

Uses mss or PIL to capture high-quality screenshots of the user's current desktop.
"""

import mss
from PIL import Image
from utils.logger import setup_logger

logger = setup_logger("Capture")

def capture_screen() -> Image.Image:
    """Captures the primary screen and returns a PIL Image."""
    logger.info("Capturing screen...")
    with mss.mss() as sct:
        # monitor 0 is all monitors combined (virtual desktop)
        monitor = sct.monitors[0]
        sct_img = sct.grab(monitor)
        
        # Convert to PIL Image
        img = Image.frombytes("RGB", sct_img.size, sct_img.bgra, "raw", "BGRX")
        logger.info(f"Captured screen of size {img.size}")
        return img
