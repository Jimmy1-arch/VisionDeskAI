import pytest
from PIL import Image
from capture.selection import process_selection

def test_process_selection_basic():
    # Create a dummy screenshot (1920x1080)
    screenshot = Image.new("RGB", (1920, 1080), "black")
    
    # Overlay is logical size (1280x720) - common for 150% scaling
    overlay_size = (1280, 720)
    
    # User draws a square from (100, 100) to (200, 200) in logical space
    points = [
        (100, 100), (200, 100), (200, 200), (100, 200)
    ]
    
    # In physical space, it should be 1.5x -> (150, 150) to (300, 300)
    # Bounding box is 150x150
    # Padding is max(24, 150 * 0.15) = 24
    # Expected crop bounding box: (150-24, 150-24, 300+24, 300+24)
    # = (126, 126, 324, 324) -> Size: 198x198
    
    crop, annotated, hint = process_selection(points, overlay_size, screenshot)
    
    assert crop is not None
    assert annotated is not None
    assert "top left" in hint
    
    # The crop gets scaled up to 512 on the longer side
    assert max(crop.size) == 512

def test_process_selection_clamping():
    screenshot = Image.new("RGB", (1920, 1080), "black")
    overlay_size = (1920, 1080)
    
    # User draws in the top left corner, pushing padding outside boundaries
    points = [
        (0, 0), (10, 0), (10, 10), (0, 10)
    ]
    
    crop, annotated, hint = process_selection(points, overlay_size, screenshot)
    
    assert crop is not None
    # Original crop box would be (-24, -24, 34, 34)
    # Clamped to (0, 0, 34, 34) -> Size 34x34
    # Scaled to 512
    assert max(crop.size) == 512
    assert "top left" in hint
