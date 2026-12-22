"""Render clean annotated classroom images with collision-aware labels."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from app.engine.matcher import FaceMatch


COLOR_VERIFIED = (14, 159, 142)      # Verified Teal #0E9F8E
COLOR_MISSED_SCAN = (79, 70, 229)    # Scan Indigo #4F46E5
COLOR_UNKNOWN = (232, 163, 23)       # Flag Amber #E8A317
COLOR_TEXT_LIGHT = (246, 247, 249)   # Paper #F6F7F9
COLOR_TEXT_DARK = (31, 42, 55)       # Chalk Slate #1F2A37


def _load_font(size: int) -> ImageFont.ImageFont:
    for font_name in (
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNS.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ):
        if Path(font_name).exists():
            try:
                return ImageFont.truetype(font_name, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _intersects(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def annotate_image(
    image_path: str | Path,
    output_path: str | Path,
    face_matches: Iterable[FaceMatch],
    status_by_roll: Optional[Dict[str, str]] = None,
) -> Path:
    """Draw named bounding boxes on a class photo and save the annotated copy."""
    src = Path(image_path)
    dst = Path(output_path)
    dst.parent.mkdir(parents=True, exist_ok=True)

    matches = list(face_matches)
    status_map = status_by_roll or {}

    with Image.open(src) as img:
        canvas = img.convert("RGB")
        draw = ImageDraw.Draw(canvas)
        width, height = canvas.size
        stroke = max(2, min(4, width // 420))
        font_size = max(12, min(16, width // 105))
        font = _load_font(font_size)

        face_boxes = [fm.bbox for fm in matches]
        placed_pills: List[Tuple[int, int, int, int]] = []

        for idx, fm in enumerate(matches):
            x1, y1, x2, y2 = fm.bbox
            if not fm.matched:
                box_color = COLOR_UNKNOWN
                text_color = COLOR_TEXT_DARK
                label = "unknown"
            else:
                status = status_map.get(fm.roll_no or "", "verified")
                if status == "missed_scan":
                    box_color = COLOR_MISSED_SCAN
                    text_color = COLOR_TEXT_LIGHT
                    label = f"{fm.name} ({fm.roll_no}) · {fm.similarity:.2f} [not on Kent]"
                else:
                    box_color = COLOR_VERIFIED
                    text_color = COLOR_TEXT_LIGHT
                    label = f"{fm.name} ({fm.roll_no}) · {fm.similarity:.2f}"

            draw.rectangle([x1, y1, x2, y2], outline=box_color, width=stroke)

            text_bbox = draw.textbbox((0, 0), label, font=font)
            tw = text_bbox[2] - text_bbox[0]
            th = text_bbox[3] - text_bbox[1]
            pad_x, pad_y = 6, 3
            pill_w = tw + pad_x * 2
            pill_h = th + pad_y * 2

            pill_x1 = max(0, min(x1, width - pill_w))
            top_candidate = (pill_x1, y1 - pill_h - 3, pill_x1 + pill_w, y1 - 3)
            bottom_candidate = (pill_x1, min(height - pill_h, y2 + 3), pill_x1 + pill_w, min(height, y2 + 3 + pill_h))

            def has_collision(rect: Tuple[int, int, int, int]) -> bool:
                if rect[1] < 0 or rect[3] > height:
                    return True
                for f_idx, fbox in enumerate(face_boxes):
                    if f_idx != idx and _intersects(rect, fbox):
                        return True
                return any(_intersects(rect, p) for p in placed_pills)

            chosen = top_candidate if not has_collision(top_candidate) else bottom_candidate
            if chosen[1] < 0:
                chosen = bottom_candidate
            placed_pills.append(chosen)

            draw.rectangle(chosen, fill=box_color)
            draw.text((chosen[0] + pad_x, chosen[1] + pad_y), label, fill=text_color, font=font)

        canvas.save(dst, quality=92)
    return dst
