import cv2
import time
from typing import Dict, List, Tuple

from .config import cfg

# Simple BGR colour palette
DEFAULT_COLORS = {
    "fire": (0, 0, 255),     # RED for fire (BGR)
    "smoke": (128, 128, 128),  # Gray for smoke
    "__default__": (255, 120, 0),
}

# Alert animation state
_alert_state = {
    "active": False,
    "label": "",
    "start_time": 0.0,
    "last_fire_time": 0.0,  # Last time fire was detected
    "blink_state": False,
    "last_blink": 0.0
}

# Fire detection persistence (keep boxes visible for N seconds after detection)
_fire_detections = {}  # {detection_id: {"bbox": [...], "conf": 0.xx, "last_seen": timestamp}}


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

    # Don't return early - we need to draw persistent fire detections even if dets is empty
    height, width = frame.shape[:2]
    thickness, font_scale = _thickness_for(frame.shape)
    colors = class_colors or DEFAULT_COLORS
    
    # Ensure dets is a list (not None)
    if dets is None:
        dets = []
    
    current_time = time.time()
    
    # Check if fire is detected for alert
    has_fire = any(det.get("label") == "fire" for det in dets)
    if has_fire:
        _alert_state["active"] = True
        _alert_state["label"] = "FIRE"
        _alert_state["start_time"] = current_time
        _alert_state["last_fire_time"] = current_time  # Update last fire time
    
    # Update fire detections with persistence
    # Use bbox center as ID to track same fire across frames
    active_fire_ids = set()
    for det in dets:
        if det.get("label") == "fire":
            bbox = det["bbox"]
            # Create ID from bbox center (rounded to nearest 100 pixels for stability)
            # Larger grid = more tolerance for position changes
            cx = int((bbox[0] + bbox[2]) / 2 / 100) * 100
            cy = int((bbox[1] + bbox[3]) / 2 / 100) * 100
            det_id = f"fire_{cx}_{cy}"
            active_fire_ids.add(det_id)
            
            # Update or create detection
            if det_id in _fire_detections:
                # Keep original bbox, only update time and conf
                # This ensures persistent fire stays at the original detection location
                _fire_detections[det_id]["conf"] = max(_fire_detections[det_id]["conf"], det.get("confidence", 0.0))
                _fire_detections[det_id]["last_seen"] = current_time
            else:
                # Create new detection - save the FIRST bbox
                _fire_detections[det_id] = {
                    "bbox": det["bbox"],  # First detection bbox - will be kept
                    "conf": det.get("confidence", 0.0),
                    "last_seen": current_time,
                    "first_seen": current_time
                }
    
    # Remove old detections (older than persistence duration)
    expired_ids = []
    for det_id, det_data in _fire_detections.items():
        if current_time - det_data["last_seen"] > cfg.hud.fire_persistence_seconds:
            expired_ids.append(det_id)
    for det_id in expired_ids:
        del _fire_detections[det_id]
    
    # Debug: Log persistence status (less verbose - only when state changes)
    global _last_persistence_count
    if not hasattr(draw_boxes, '_last_persistence_count'):
        draw_boxes._last_persistence_count = 0
    
    if len(_fire_detections) != draw_boxes._last_persistence_count:
        from loguru import logger
        logger.info(f"Fire persistence: {len(_fire_detections)} detections tracked, {len(active_fire_ids)} active")
        for det_id, det_data in _fire_detections.items():
            bbox = det_data['bbox']
            logger.debug(f"  {det_id}: bbox={[int(x) for x in bbox]}, conf={det_data['conf']:.3f}, age={current_time - det_data['last_seen']:.1f}s")
        draw_boxes._last_persistence_count = len(_fire_detections)

    # Draw all detections (current + persistent)
    for det in dets:
        x1, y1, x2, y2 = map(int, det["bbox"])
        x1, y1, x2, y2 = _clip_box(x1, y1, x2, y2, width, height)
        box_w, box_h = max(1, x2 - x1), max(1, y2 - y1)
        label = str(det.get("label", "obj"))
        conf = float(det.get("confidence", 0.0))
        color = colors.get(label, colors["__default__"])
        
        # Special styling for fire detection
        is_fire = label == "fire"
        box_thickness = thickness * 3 if is_fire else thickness

        # Bounding box with thicker line for fire
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, box_thickness)
        
        # Draw corner markers for fire (more prominent)
        if is_fire:
            corner_len = min(30, box_w // 4, box_h // 4)
            # Top-left
            cv2.line(frame, (x1, y1), (x1 + corner_len, y1), color, box_thickness)
            cv2.line(frame, (x1, y1), (x1, y1 + corner_len), color, box_thickness)
            # Top-right
            cv2.line(frame, (x2, y1), (x2 - corner_len, y1), color, box_thickness)
            cv2.line(frame, (x2, y1), (x2, y1 + corner_len), color, box_thickness)
            # Bottom-left
            cv2.line(frame, (x1, y2), (x1 + corner_len, y2), color, box_thickness)
            cv2.line(frame, (x1, y2), (x1, y2 - corner_len), color, box_thickness)
            # Bottom-right
            cv2.line(frame, (x2, y2), (x2 - corner_len, y2), color, box_thickness)
            cv2.line(frame, (x2, y2), (x2, y2 - corner_len), color, box_thickness)

        # Label background (top-left corner of the box)
        text = f"{label.upper()}:{conf:.2f}" if is_fire else f"{label}:{conf:.2f}"
        label_font_scale = font_scale * 1.3 if is_fire else font_scale
        (text_w, text_h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, label_font_scale, thickness)
        pad = 6 if is_fire else 4
        x2_bg = x1 + text_w + 2 * pad
        y1_text = max(text_h + 6, y1)
        cv2.rectangle(frame, (x1, y1_text - text_h - 2 * pad), (x2_bg, y1_text), color, -1)
        cv2.putText(
            frame,
            text,
            (x1 + pad, y1_text - pad),
            cv2.FONT_HERSHEY_SIMPLEX,
            label_font_scale,
            (255, 255, 255) if is_fire else (0, 0, 0),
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
    
    # Draw persistent fire detections (fading out)
    for det_id, det_data in _fire_detections.items():
        # Skip if this detection is in current active detections
        if det_id in active_fire_ids:
            continue
        
        # Calculate fade alpha based on time since last seen
        time_since_seen = current_time - det_data["last_seen"]
        if time_since_seen > 0:
            # Fade from 1.0 to 0.3 over persistence duration
            alpha = max(0.3, 1.0 - (time_since_seen / cfg.hud.fire_persistence_seconds) * 0.7)
            
            x1, y1, x2, y2 = map(int, det_data["bbox"])
            x1, y1, x2, y2 = _clip_box(x1, y1, x2, y2, width, height)
            box_w, box_h = max(1, x2 - x1), max(1, y2 - y1)
            conf = det_data["conf"]
            
            # Faded red color
            color = (0, 0, int(255 * alpha))
            box_thickness = int(thickness * 3 * alpha)
            
            # Draw faded box
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, box_thickness)
            
            # Draw faded corner markers
            corner_len = min(30, box_w // 4, box_h // 4)
            cv2.line(frame, (x1, y1), (x1 + corner_len, y1), color, box_thickness)
            cv2.line(frame, (x1, y1), (x1, y1 + corner_len), color, box_thickness)
            cv2.line(frame, (x2, y1), (x2 - corner_len, y1), color, box_thickness)
            cv2.line(frame, (x2, y1), (x2, y1 + corner_len), color, box_thickness)
            cv2.line(frame, (x1, y2), (x1 + corner_len, y2), color, box_thickness)
            cv2.line(frame, (x1, y2), (x1, y2 - corner_len), color, box_thickness)
            cv2.line(frame, (x2, y2), (x2 - corner_len, y2), color, box_thickness)
            cv2.line(frame, (x2, y2), (x2, y2 - corner_len), color, box_thickness)
            
            # Faded label with remaining time
            remaining_time = int(cfg.hud.fire_persistence_seconds - time_since_seen)
            text = f"FIRE:{conf:.2f} ({remaining_time}s)"
            label_font_scale = font_scale * 1.3
            (text_w, text_h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, label_font_scale, thickness)
            pad = 6
            x2_bg = x1 + text_w + 2 * pad
            y1_text = max(text_h + 6, y1)
            
            # Semi-transparent background
            overlay = frame.copy()
            cv2.rectangle(overlay, (x1, y1_text - text_h - 2 * pad), (x2_bg, y1_text), color, -1)
            cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0, frame)
            
            cv2.putText(
                frame,
                text,
                (x1 + pad, y1_text - pad),
                cv2.FONT_HERSHEY_SIMPLEX,
                label_font_scale,
                (255, 255, 255),
                thickness,
                cv2.LINE_AA,
            )
    
    # Draw alert banner if fire detected (current or persistent)
    # Keep banner visible for N seconds after last fire detection
    time_since_last_fire = current_time - _alert_state["last_fire_time"]
    
    if has_fire or len(_fire_detections) > 0 or time_since_last_fire < cfg.hud.alert_persistence_seconds:
        _alert_state["active"] = True
        draw_fire_alert(frame)
    else:
        _alert_state["active"] = False

    return frame


def draw_fire_alert(frame):
    """Draw animated fire alert banner at top of frame."""
    height, width = frame.shape[:2]
    current_time = time.time()
    
    # Blink effect (500ms interval)
    if current_time - _alert_state["last_blink"] > 0.5:
        _alert_state["blink_state"] = not _alert_state["blink_state"]
        _alert_state["last_blink"] = current_time
    
    # Only show if blinking is on
    if not _alert_state["blink_state"]:
        return
    
    # Alert banner dimensions
    banner_height = int(height * 0.08)  # 8% of frame height
    banner_y1 = 0
    banner_y2 = banner_height
    
    # Red background with transparency effect
    overlay = frame.copy()
    cv2.rectangle(overlay, (0, banner_y1), (width, banner_y2), (0, 0, 255), -1)
    cv2.addWeighted(overlay, 0.7, frame, 0.3, 0, frame)
    
    # Alert text
    alert_text = "⚠ FIRE DETECTED ⚠"
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = min(2.0, banner_height / 40.0)
    thickness = max(2, int(banner_height / 20))
    
    (text_w, text_h), _ = cv2.getTextSize(alert_text, font, font_scale, thickness)
    text_x = (width - text_w) // 2
    text_y = (banner_height + text_h) // 2
    
    # White text with black outline
    cv2.putText(frame, alert_text, (text_x, text_y), font, font_scale, (0, 0, 0), thickness + 2, cv2.LINE_AA)
    cv2.putText(frame, alert_text, (text_x, text_y), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)
