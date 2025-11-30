import cv2
import time
from typing import Dict, List, Tuple
from collections import deque
from datetime import datetime

from .config import cfg
from .database import db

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

# Detection tracking system
_tracking_id_counter = 0
_tracked_detections = {}  # {track_id: {"bbox", "label", "conf", "first_seen", "last_seen", "frames_tracked"}}
_detection_history = deque(maxlen=10)  # Last 10 detections for timeline

# System metrics
_system_metrics = {
    "total_detections": 0,
    "active_tracks": 0,
    "model_status": "Active",
    "last_detection_time": None,
    "fps": 0.0,
    "frame_count": 0,
}


def _thickness_for(frame_shape: Tuple[int, int, int]) -> Tuple[int, float]:
    height, width = frame_shape[:2]
    thickness = max(1, int(round(0.0015 * (height + width))))
    font_scale = max(0.4, min(1.2, 0.0009 * (height + width)))
    return thickness, font_scale


def _clip_box(x1, y1, x2, y2, width, height):
    return max(0, x1), max(0, y1), min(width - 1, x2), min(height - 1, y2)


def _calculate_iou(box1, box2):
    """Calculate IoU between two boxes."""
    x1_min, y1_min, x1_max, y1_max = box1
    x2_min, y2_min, x2_max, y2_max = box2
    
    # Intersection
    inter_x_min = max(x1_min, x2_min)
    inter_y_min = max(y1_min, y2_min)
    inter_x_max = min(x1_max, x2_max)
    inter_y_max = min(y1_max, y2_max)
    
    if inter_x_max < inter_x_min or inter_y_max < inter_y_min:
        return 0.0
    
    inter_area = (inter_x_max - inter_x_min) * (inter_y_max - inter_y_min)
    box1_area = (x1_max - x1_min) * (y1_max - y1_min)
    box2_area = (x2_max - x2_min) * (y2_max - y2_min)
    union_area = box1_area + box2_area - inter_area
    
    return inter_area / union_area if union_area > 0 else 0.0


def _assign_track_id(bbox, label, conf):
    """Assign track ID to detection using IoU matching."""
    global _tracking_id_counter
    
    current_time = time.time()
    best_match_id = None
    best_iou = 0.0
    
    # Try to match with existing tracks
    for track_id, track_data in list(_tracked_detections.items()):
        if track_data["label"] != label:
            continue
        
        # Remove stale tracks (>5 seconds)
        if current_time - track_data["last_seen"] > 5.0:
            del _tracked_detections[track_id]
            continue
        
        iou = _calculate_iou(bbox, track_data["bbox"])
        if iou > best_iou and iou > 0.3:  # IoU threshold for matching
            best_iou = iou
            best_match_id = track_id
    
    if best_match_id is not None:
        # Update existing track
        _tracked_detections[best_match_id]["bbox"] = bbox
        _tracked_detections[best_match_id]["conf"] = max(_tracked_detections[best_match_id]["conf"], conf)
        _tracked_detections[best_match_id]["last_seen"] = current_time
        _tracked_detections[best_match_id]["frames_tracked"] += 1
        return best_match_id
    else:
        # Create new track
        _tracking_id_counter += 1
        track_id = _tracking_id_counter
        _tracked_detections[track_id] = {
            "bbox": bbox,
            "label": label,
            "conf": conf,
            "first_seen": current_time,
            "last_seen": current_time,
            "frames_tracked": 1
        }
        
        # Add to detection history
        _detection_history.append({
            "track_id": track_id,
            "label": label,
            "time": datetime.now().strftime("%H:%M:%S"),
            "conf": conf
        })
        
        # Update metrics
        _system_metrics["total_detections"] += 1
        _system_metrics["last_detection_time"] = current_time
        
        return track_id


def draw_fps(frame, fps: float):
    """Draw FPS counter (now integrated into enterprise dashboard)."""
    _system_metrics["fps"] = fps
    _system_metrics["frame_count"] += 1
    
    # Log FPS to database every 10 seconds
    if _system_metrics["frame_count"] % 250 == 0:  # Assuming ~25 FPS
        try:
            db.log_metric("fps", fps)
        except Exception:
            pass  # Silently fail if database is not available


def draw_enterprise_dashboard(frame, detector=None):
    """Draw clean enterprise-level dashboard with system metrics."""
    height, width = frame.shape[:2]
    thickness, font_scale = _thickness_for(frame.shape)
    
    # Top bar - compact status bar
    bar_height = 50  # Increased for second row
    bar_margin = 10
    
    # Semi-transparent top bar
    overlay = frame.copy()
    cv2.rectangle(overlay, (bar_margin, bar_margin), (width - bar_margin, bar_margin + bar_height), (25, 25, 25), -1)
    cv2.addWeighted(overlay, 0.90, frame, 0.10, 0, frame)
    
    # Subtle border
    cv2.rectangle(frame, (bar_margin, bar_margin), (width - bar_margin, bar_margin + bar_height), (60, 60, 60), 1)
    
    # Calculate active tracks
    active_tracks = len([t for t in _tracked_detections.values() if time.time() - t["last_seen"] < 2.0])
    _system_metrics["active_tracks"] = active_tracks
    
    # Status indicators - left side
    x_pos = bar_margin + 15
    y_text = bar_margin + 23
    
    # FPS
    fps_color = (0, 255, 0) if _system_metrics['fps'] > 20 else (0, 200, 255) if _system_metrics['fps'] > 10 else (0, 100, 255)
    cv2.putText(frame, f"FPS: {_system_metrics['fps']:.1f}", (x_pos, y_text),
                cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.5, fps_color, thickness, cv2.LINE_AA)
    x_pos += 120
    
    # Separator
    cv2.line(frame, (x_pos - 10, bar_margin + 8), (x_pos - 10, bar_margin + bar_height - 8), (60, 60, 60), 1)
    
    # Active Tracks
    track_color = (0, 200, 255) if active_tracks > 0 else (100, 100, 100)
    cv2.putText(frame, f"TRACKS: {active_tracks}", (x_pos, y_text),
                cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.5, track_color, thickness, cv2.LINE_AA)
    x_pos += 130
    
    # Separator
    cv2.line(frame, (x_pos - 10, bar_margin + 8), (x_pos - 10, bar_margin + bar_height - 8), (60, 60, 60), 1)
    
    # Total Detections
    cv2.putText(frame, f"TOTAL: {_system_metrics['total_detections']}", (x_pos, y_text),
                cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.5, (200, 200, 200), thickness, cv2.LINE_AA)
    x_pos += 130
    
    # Separator
    cv2.line(frame, (x_pos - 10, bar_margin + 8), (x_pos - 10, bar_margin + bar_height - 8), (60, 60, 60), 1)
    
    # Model Status
    status_color = (0, 255, 0) if _system_metrics['model_status'] == "Active" else (0, 100, 255)
    cv2.putText(frame, f"MODEL: {_system_metrics['model_status'].upper()}", (x_pos, y_text),
                cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.5, status_color, thickness, cv2.LINE_AA)
    
    # Second row - Cooldown and RTP status
    if detector:
        x_pos = bar_margin + 15
        y_text2 = bar_margin + 40
        
        # Cooldown status for fire and smoke
        current_time = time.time()
        cooldown_texts = []
        
        for label in ["fire", "smoke"]:
            if label in detector.last_alert:
                elapsed = current_time - detector.last_alert[label]
                cooldown_total = detector.cooldown_map.get(label, 0)
                remaining = max(0, cooldown_total - elapsed)
                
                if remaining > 0:
                    cooldown_texts.append(f"{label.upper()}: {int(remaining)}s")
                    color = (0, 150, 255)  # Orange for active cooldown
                else:
                    cooldown_texts.append(f"{label.upper()}: READY")
                    color = (0, 255, 0)  # Green for ready
                
                cv2.putText(frame, cooldown_texts[-1], (x_pos, y_text2),
                           cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.45, color, thickness, cv2.LINE_AA)
                x_pos += 140
        
        # RTP Status
        if hasattr(detector, 'rtp_loopback_active'):
            x_pos += 10
            cv2.line(frame, (x_pos - 10, bar_margin + 28), (x_pos - 10, bar_margin + bar_height - 8), (60, 60, 60), 1)
            
            rtp_status = "RTP: ACTIVE" if detector.rtp_loopback_active else "RTP: IDLE"
            rtp_color = (0, 255, 0) if detector.rtp_loopback_active else (100, 100, 100)
            cv2.putText(frame, rtp_status, (x_pos, y_text2),
                       cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.45, rtp_color, thickness, cv2.LINE_AA)
    
    # Last detection time - right side
    if _system_metrics["last_detection_time"]:
        elapsed = time.time() - _system_metrics["last_detection_time"]
        if elapsed < 60:
            time_text = f"LAST: {int(elapsed)}s"
        elif elapsed < 3600:
            time_text = f"LAST: {int(elapsed/60)}m"
        else:
            time_text = "LAST: >1h"
        
        (text_w, text_h), _ = cv2.getTextSize(time_text, cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.5, thickness)
        x_right = width - bar_margin - text_w - 15
        cv2.putText(frame, time_text, (x_right, y_text),
                    cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.5, (255, 200, 0), thickness, cv2.LINE_AA)
    
    # Detection history panel - bottom right (compact)
    if len(_detection_history) > 0:
        history_width = 280
        history_height = 150
        history_x = width - history_width - 15
        history_y = height - history_height - 15
        
        # Semi-transparent background
        overlay = frame.copy()
        cv2.rectangle(overlay, (history_x, history_y), (history_x + history_width, history_y + history_height), (25, 25, 25), -1)
        cv2.addWeighted(overlay, 0.90, frame, 0.10, 0, frame)
        
        # Border
        cv2.rectangle(frame, (history_x, history_y), (history_x + history_width, history_y + history_height), (60, 60, 60), 1)
        
        # Title
        cv2.putText(frame, "DETECTION LOG", (history_x + 10, history_y + 20),
                    cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.5, (150, 150, 150), thickness, cv2.LINE_AA)
        
        # Separator line
        cv2.line(frame, (history_x + 10, history_y + 28), (history_x + history_width - 10, history_y + 28), (60, 60, 60), 1)
        
        # Show last 5 detections
        y_offset = history_y + 45
        for i, det in enumerate(list(_detection_history)[-5:]):
            # Status indicator
            indicator_color = (0, 0, 255) if det["label"] == "fire" else (128, 128, 128)
            cv2.circle(frame, (history_x + 18, y_offset - 4), 3, indicator_color, -1)
            
            # Detection info
            text = f"ID:{det['track_id']:03d}  {det['label'].upper():5s}  {det['time']}"
            cv2.putText(frame, text, (history_x + 30, y_offset),
                        cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.45, (200, 200, 200), 1, cv2.LINE_AA)
            y_offset += 22


def draw_boxes(
    frame,
    dets: List[Dict],
    class_colors: Dict[str, Tuple[int, int, int]] = None,
    show_conf_bar: bool = True,
    show_center: bool = False,
    detector=None,
):
    """Annotate detections on top of the BGR frame with tracking."""

    # Don't return early - we need to draw persistent fire detections even if dets is empty
    height, width = frame.shape[:2]
    thickness, font_scale = _thickness_for(frame.shape)
    colors = class_colors or DEFAULT_COLORS
    
    # Ensure dets is a list (not None)
    if dets is None:
        dets = []
    
    current_time = time.time()
    
    # Assign track IDs to current detections
    tracked_dets = []
    for det in dets:
        bbox = det["bbox"]
        label = det.get("label", "obj")
        conf = det.get("confidence", 0.0)
        track_id = _assign_track_id(bbox, label, conf)
        tracked_dets.append({**det, "track_id": track_id})
    
    # Check if fire is detected for alert
    has_fire = any(det.get("label") == "fire" for det in tracked_dets)
    if has_fire:
        _alert_state["active"] = True
        _alert_state["label"] = "FIRE"
        _alert_state["start_time"] = current_time
        _alert_state["last_fire_time"] = current_time  # Update last fire time
    
    # Update fire detections with persistence
    # Use bbox center as ID to track same fire across frames
    active_fire_ids = set()
    for det in tracked_dets:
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

    # Draw all detections (current + persistent) with tracking info
    for det in tracked_dets:
        x1, y1, x2, y2 = map(int, det["bbox"])
        x1, y1, x2, y2 = _clip_box(x1, y1, x2, y2, width, height)
        box_w, box_h = max(1, x2 - x1), max(1, y2 - y1)
        label = str(det.get("label", "obj"))
        conf = float(det.get("confidence", 0.0))
        track_id = det.get("track_id", 0)
        color = colors.get(label, colors["__default__"])
        
        # Get tracking info
        track_info = _tracked_detections.get(track_id, {})
        frames_tracked = track_info.get("frames_tracked", 0)
        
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

        # Clean label with tracking ID
        text = f"ID:{track_id:03d} | {label.upper()} | {conf:.2f}"
        label_font_scale = font_scale * 0.8 if is_fire else font_scale * 0.7
        (text_w, text_h), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, label_font_scale, 1)
        pad = 5
        
        # Label position (top of box)
        x2_bg = x1 + text_w + 2 * pad
        y1_text = max(text_h + 8, y1 - 2)
        
        # Semi-transparent background
        overlay = frame.copy()
        cv2.rectangle(overlay, (x1, y1_text - text_h - pad), (x2_bg, y1_text + pad), color, -1)
        cv2.addWeighted(overlay, 0.85, frame, 0.15, 0, frame)
        
        # Border for label
        cv2.rectangle(frame, (x1, y1_text - text_h - pad), (x2_bg, y1_text + pad), color, 1)
        
        # Text
        cv2.putText(
            frame,
            text,
            (x1 + pad, y1_text - 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            label_font_scale,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )
        
        # Tracking duration indicator (bottom right of box)
        if frames_tracked > 10:  # Only show for well-established tracks
            duration_text = f"{frames_tracked}f"
            (dur_w, dur_h), _ = cv2.getTextSize(duration_text, cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.5, 1)
            dur_x = x2 - dur_w - 8
            dur_y = y2 - 8
            
            # Small badge
            overlay = frame.copy()
            cv2.rectangle(overlay, (dur_x - 4, dur_y - dur_h - 2), (dur_x + dur_w + 4, dur_y + 2), (40, 40, 40), -1)
            cv2.addWeighted(overlay, 0.85, frame, 0.15, 0, frame)
            
            cv2.putText(frame, duration_text, (dur_x, dur_y - 2),
                        cv2.FONT_HERSHEY_SIMPLEX, font_scale * 0.5, (0, 255, 200), 1, cv2.LINE_AA)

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
    
    # Draw enterprise dashboard
    draw_enterprise_dashboard(frame, detector)

    return frame


def draw_fire_alert(frame):
    """Draw clean fire alert banner."""
    height, width = frame.shape[:2]
    current_time = time.time()
    thickness, font_scale = _thickness_for(frame.shape)
    
    # Blink effect (600ms interval for smoother animation)
    if current_time - _alert_state["last_blink"] > 0.6:
        _alert_state["blink_state"] = not _alert_state["blink_state"]
        _alert_state["last_blink"] = current_time
    
    # Only show if blinking is on
    if not _alert_state["blink_state"]:
        return
    
    # Alert banner dimensions - thinner, more professional
    banner_height = 50
    banner_margin = 10
    banner_y = 60  # Below the status bar
    
    # Red background with transparency
    overlay = frame.copy()
    cv2.rectangle(overlay, (banner_margin, banner_y), (width - banner_margin, banner_y + banner_height), (0, 0, 200), -1)
    cv2.addWeighted(overlay, 0.85, frame, 0.15, 0, frame)
    
    # Border
    cv2.rectangle(frame, (banner_margin, banner_y), (width - banner_margin, banner_y + banner_height), (0, 0, 255), 2)
    
    # Alert indicator (left side)
    indicator_size = 12
    indicator_x = banner_margin + 20
    indicator_y = banner_y + banner_height // 2
    cv2.circle(frame, (indicator_x, indicator_y), indicator_size, (0, 0, 255), -1)
    cv2.circle(frame, (indicator_x, indicator_y), indicator_size + 2, (255, 255, 255), 2)
    
    # Alert text (centered)
    alert_text = "FIRE ALERT - IMMEDIATE ATTENTION REQUIRED"
    font = cv2.FONT_HERSHEY_SIMPLEX
    text_font_scale = font_scale * 0.8
    text_thickness = thickness + 1
    
    (text_w, text_h), _ = cv2.getTextSize(alert_text, font, text_font_scale, text_thickness)
    text_x = (width - text_w) // 2
    text_y = banner_y + (banner_height + text_h) // 2 - 2
    
    # White text
    cv2.putText(frame, alert_text, (text_x, text_y), font, text_font_scale, (255, 255, 255), text_thickness, cv2.LINE_AA)
