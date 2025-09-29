import cv2
from typing import Dict, List, Tuple

# Simple BGR colour palette
DEFAULT_COLORS = {
    "fire": (36, 255, 12),   # bright green
    "smoke": (0, 215, 255),  # amber-ish blue
    "__default__": (255, 120, 0),
}


def _thickness_for(frame_shape: Tuple[int, int, int]) -> Tuple[int, float]:
    height, width = frame_shape[:2]
    thickness = max(1, int(round(0.0015 * (height + width))))
    font_scale = max(0.4, min(1.2, 0.0009 * (height + width)))
    return thickness, font_scale


def _clip_box(x1, y1, x2, y2, width, height):
    return max(0, x1), max(0, y1), min(width - 1, x2), min(height - 1, y2)


def draw_fps(frame, fps: float):
    thickness, font_scale = _thickness_for(frame.shape)
    label = f"{fps:.1f} FPS"
    (text_w, text_h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
    pad = 6
    cv2.rectangle(frame, (8, 8), (8 + text_w + 2 * pad, 8 + text_h + 2 * pad), (0, 0, 0), -1)
    cv2.putText(
        frame,
        label,
        (8 + pad, 8 + text_h + pad),
        cv2.FONT_HERSHEY_SIMPLEX,
        font_scale,
        (255, 255, 255),
        thickness,
        cv2.LINE_AA,
    )


def draw_boxes(
    frame,
    dets: List[Dict],
    class_colors: Dict[str, Tuple[int, int, int]] = None,
    show_conf_bar: bool = True,
    show_center: bool = False,
):
    """Annotate detections on top of the BGR frame."""

    if not dets:
        return frame

    height, width = frame.shape[:2]
    thickness, font_scale = _thickness_for(frame.shape)
    colors = class_colors or DEFAULT_COLORS

    for det in dets:
        x1, y1, x2, y2 = map(int, det["bbox"])
        x1, y1, x2, y2 = _clip_box(x1, y1, x2, y2, width, height)
        box_w, box_h = max(1, x2 - x1), max(1, y2 - y1)
        label = str(det.get("label", "obj"))
        conf = float(det.get("confidence", 0.0))
        color = colors.get(label, colors["__default__"])

        # Bounding box
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)

        # Label background (top-left corner of the box)
        text = f"{label}:{conf:.2f}"
        (text_w, text_h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, font_scale, thickness)
        pad = 4
        x2_bg = x1 + text_w + 2 * pad
        y2_bg = y1 - 2 + text_h + 2 * pad
        y1_text = max(text_h + 6, y1)
        cv2.rectangle(frame, (x1, y1_text - text_h - 2 * pad), (x2_bg, y1_text), color, -1)
        cv2.putText(
            frame,
            text,
            (x1 + pad, y1_text - pad),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (0, 0, 0),
            thickness,
            cv2.LINE_AA,
        )

        if show_conf_bar:
            bar_h = max(4, thickness + 1)
            bar_w = int(box_w * max(0.0, min(1.0, conf)))
            y_bar = min(height - 2, y2 + bar_h + 2)
            y_bar0 = y_bar - bar_h
            cv2.rectangle(frame, (x1, y_bar0), (x1 + box_w, y_bar), (40, 40, 40), -1)
            cv2.rectangle(frame, (x1, y_bar0), (x1 + bar_w, y_bar), color, -1)

        if show_center:
            cx, cy = x1 + box_w // 2, y1 + box_h // 2
            cv2.circle(frame, (cx, cy), max(2, thickness + 1), color, -1)

    return frame
