import os
import sys

# Add project root to python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from PySide6.QtWidgets import QApplication
from ui.selection_overlay import SelectionOverlay
from capture.screenshot import capture_all_screens
from PySide6.QtGui import QGuiApplication
import time

def on_selected(monitor_index, points, overlay_size):
    print(f"Selected on monitor {monitor_index}")
    print(f"Points: {len(points)} points captured")
    print(f"Overlay Size: {overlay_size}")
    
    from capture.selection import process_selection
    crop, annotated, hint = process_selection(points, overlay_size, screens[monitor_index])
    
    print(f"Hint: {hint}")
    
    # Save the output images for visual inspection
    out_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'data', 'debug'))
    os.makedirs(out_dir, exist_ok=True)
    
    if crop:
        crop_path = os.path.join(out_dir, f"crop_{monitor_index}.png")
        crop.save(crop_path)
        print(f"Saved crop to {crop_path}")
        
    if annotated:
        annotated_path = os.path.join(out_dir, f"annotated_{monitor_index}.png")
        annotated.save(annotated_path)
        print(f"Saved annotated to {annotated_path}")
        
    QApplication.quit()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    print("Capturing screens...")
    screens = capture_all_screens()
    
    print("Spawning overlays...")
    overlays = []
    for i, qscreen in enumerate(QGuiApplication.screens()):
        overlay = SelectionOverlay(i, qscreen.geometry())
        overlay.selected.connect(on_selected)
        overlay.cancelled.connect(QApplication.quit)
        overlay.show()
        overlays.append(overlay)
        
    print("Draw a shape on any screen. Press Esc to exit.")
    sys.exit(app.exec())
