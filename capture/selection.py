from PIL import Image, ImageDraw
import math

def process_selection(points, overlay_size, screenshot):
    """
    Process a freehand selection stroke on a screenshot.
    
    Args:
        points: List of (x, y) tuples in overlay logical coordinates.
        overlay_size: Tuple (width, height) of the overlay logical size.
        screenshot: PIL Image of the full physical monitor capture.
        
    Returns:
        crop_img: The padded, clamped, and scaled crop PIL Image.
        annotated_img: The full screenshot PIL Image with the red stroke drawn.
        location_hint: A string describing the approximate screen region.
    """
    if not points or not screenshot:
        return None, None, ""

    overlay_w, overlay_h = overlay_size
    phys_w, phys_h = screenshot.size

    # Calculate scale factors (physical / logical)
    scale_x = phys_w / overlay_w
    scale_y = phys_h / overlay_h

    # Convert logical points to physical coordinates
    phys_points = [(int(x * scale_x), int(y * scale_y)) for x, y in points]

    # Find bounding box of the stroke in physical pixels
    min_x = min(p[0] for p in phys_points)
    max_x = max(p[0] for p in phys_points)
    min_y = min(p[1] for p in phys_points)
    max_y = max(p[1] for p in phys_points)

    box_w = max_x - min_x
    box_h = max_y - min_y

    # Calculate padding: 15% of the larger side, minimum 24px
    padding = max(24, int(max(box_w, box_h) * 0.15))

    # Clamp with padding to frame boundaries
    crop_min_x = max(0, min_x - padding)
    crop_max_x = min(phys_w, max_x + padding)
    crop_min_y = max(0, min_y - padding)
    crop_max_y = min(phys_h, max_y + padding)

    # Validate crop size
    if crop_max_x <= crop_min_x or crop_max_y <= crop_min_y:
        return None, None, ""

    # Crop the image
    crop_img = screenshot.crop((crop_min_x, crop_min_y, crop_max_x, crop_max_y))

    # Scale the crop if necessary
    crop_w, crop_h = crop_img.size
    longer_side = max(crop_w, crop_h)

    if longer_side < 512:
        scale = 512 / longer_side
        new_w, new_h = int(crop_w * scale), int(crop_h * scale)
        crop_img = crop_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    elif longer_side > 1024:
        scale = 1024 / longer_side
        new_w, new_h = int(crop_w * scale), int(crop_h * scale)
        crop_img = crop_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    # Draw the red outline on the full screenshot (make a copy)
    annotated_img = screenshot.copy()
    draw = ImageDraw.Draw(annotated_img)
    # Connect the points to form a closed loop
    if len(phys_points) > 1:
        # Stroke width scales with DPI, base 4px
        stroke_width = max(2, int(4 * max(scale_x, scale_y)))
        # Draw lines between consecutive points
        for i in range(len(phys_points) - 1):
            draw.line([phys_points[i], phys_points[i+1]], fill="red", width=stroke_width, joint="curve")
        # Close the loop
        draw.line([phys_points[-1], phys_points[0]], fill="red", width=stroke_width, joint="curve")

    # Generate location hint
    center_x = (min_x + max_x) / 2
    center_y = (min_y + max_y) / 2

    horizontal = "left" if center_x < phys_w / 3 else ("right" if center_x > phys_w * 2 / 3 else "center")
    vertical = "top" if center_y < phys_h / 3 else ("bottom" if center_y > phys_h * 2 / 3 else "middle")
    
    if horizontal == "center" and vertical == "middle":
        loc_str = "center of the screen"
    else:
        loc_str = f"{vertical} {horizontal} of the screen"

    location_hint = f"Location: {loc_str}. Selection size: {box_w}x{box_h}px."

    return crop_img, annotated_img, location_hint
