from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
import math

def process_selection(points, overlay_size, screenshot):
    """
    Process a freehand selection stroke on a screenshot.
    
    Args:
        points: List of (x, y) tuples in overlay logical coordinates.
        overlay_size: Tuple (width, height) of the overlay logical size.
        screenshot: PIL Image of the full physical monitor capture.
        
    Returns:
        crop_img: The cropped PIL Image isolating the freehand loop area (dimming the outside and outlining the loop in red).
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

    # Moderate padding (5% or min 16px) so we don't capture large irrelevant screen sections
    padding = max(16, int(max(box_w, box_h) * 0.05))

    # Clamp with padding to frame boundaries
    crop_min_x = max(0, min_x - padding)
    crop_max_x = min(phys_w, max_x + padding)
    crop_min_y = max(0, min_y - padding)
    crop_max_y = min(phys_h, max_y + padding)

    # Validate crop size
    if crop_max_x <= crop_min_x or crop_max_y <= crop_min_y:
        return None, None, ""

    # Crop the raw region
    raw_crop = screenshot.crop((crop_min_x, crop_min_y, crop_max_x, crop_max_y))
    if raw_crop.mode != "RGB":
        raw_crop = raw_crop.convert("RGB")
    crop_w, crop_h = raw_crop.size

    # Map physical points into crop coordinates
    crop_points = [(x - crop_min_x, y - crop_min_y) for x, y in phys_points]

    # Create polygon mask for the enclosed freehand loop
    mask = Image.new('L', (crop_w, crop_h), 0)
    mask_draw = ImageDraw.Draw(mask)
    if len(crop_points) >= 3:
        mask_draw.polygon(crop_points, fill=255)
    else:
        mask_draw.rectangle([0, 0, crop_w, crop_h], fill=255)

    # Heavily blur the surrounding area outside the enclosed loop
    # GaussianBlur radius (25-40px) completely defocusses and obliterates background distractions
    blur_radius = max(25, int(max(crop_w, crop_h) * 0.04))
    blurred_background = raw_crop.filter(ImageFilter.GaussianBlur(radius=blur_radius))

    # Also dim the blurred background (0.40 brightness) so the enclosed region pops with high contrast
    enhancer = ImageEnhance.Brightness(blurred_background)
    surrounding_crop = enhancer.enhance(0.40)

    # Composite:
    # Inside enclosed loop: 100% sharp, pristine, unblurred original image
    # Outside enclosed loop: heavily blurred and dimmed surrounding background
    crop_img = Image.composite(raw_crop, surrounding_crop, mask)

    # Draw the distinct red outline stroke directly along the freehand loop on the crop
    draw_crop = ImageDraw.Draw(crop_img)
    stroke_width = max(3, int(4 * max(scale_x, scale_y)))
    if len(crop_points) > 1:
        for i in range(len(crop_points) - 1):
            draw_crop.line([crop_points[i], crop_points[i+1]], fill="red", width=stroke_width, joint="curve")
        draw_crop.line([crop_points[-1], crop_points[0]], fill="red", width=stroke_width, joint="curve")

    # Scale the crop if necessary (maintain sharp readability between 512 and 1024)
    longer_side = max(crop_img.size)
    if longer_side < 512:
        scale = 512 / longer_side
        new_w, new_h = int(crop_img.size[0] * scale), int(crop_img.size[1] * scale)
        crop_img = crop_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    elif longer_side > 1024:
        scale = 1024 / longer_side
        new_w, new_h = int(crop_img.size[0] * scale), int(crop_img.size[1] * scale)
        crop_img = crop_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    # Draw the red outline on the full screenshot (make a copy)
    annotated_img = screenshot.copy()
    if annotated_img.mode != "RGB":
        annotated_img = annotated_img.convert("RGB")
    draw = ImageDraw.Draw(annotated_img)
    if len(phys_points) > 1:
        stroke_width_full = max(2, int(4 * max(scale_x, scale_y)))
        for i in range(len(phys_points) - 1):
            draw.line([phys_points[i], phys_points[i+1]], fill="red", width=stroke_width_full, joint="curve")
        draw.line([phys_points[-1], phys_points[0]], fill="red", width=stroke_width_full, joint="curve")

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
