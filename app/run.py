import asyncio
import cv2
import time
import threading
import numpy as np

from .config import cfg, resolve_stream_ingest
from .stream import StreamReader
from .detection import SmokeDetector
from . import hud as hud_mod
from .filters import enhance_frame_fast, enhance_frame_quality
from .api import start_api_server

import os

os.environ["PATH"] = r"C:\ffmpeg\bin;" + os.environ.get("PATH", "")


def draw_disabled_screen(width: int, height: int) -> np.ndarray:
    """Draw a black screen with 'DETECTION DISABLED' message."""
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    
    # Main message
    text = "DETECTION DISABLED"
    font = cv2.FONT_HERSHEY_SIMPLEX
    font_scale = 1.5
    thickness = 3
    
    # Get text size for centering
    (text_w, text_h), baseline = cv2.getTextSize(text, font, font_scale, thickness)
    x = (width - text_w) // 2
    y = (height + text_h) // 2
    
    # Draw text with shadow
    cv2.putText(frame, text, (x + 2, y + 2), font, font_scale, (30, 30, 30), thickness)
    cv2.putText(frame, text, (x, y), font, font_scale, (100, 100, 100), thickness)
    
    # Sub message
    sub_text = "Waiting for API enable signal..."
    sub_font_scale = 0.7
    sub_thickness = 2
    (sub_w, sub_h), _ = cv2.getTextSize(sub_text, font, sub_font_scale, sub_thickness)
    sub_x = (width - sub_w) // 2
    sub_y = y + text_h + 30
    cv2.putText(frame, sub_text, (sub_x, sub_y), font, sub_font_scale, (80, 80, 80), sub_thickness)
    
    # API hint
    hint_text = "POST /enable to start detection"
    hint_font_scale = 0.5
    (hint_w, hint_h), _ = cv2.getTextSize(hint_text, font, hint_font_scale, 1)
    hint_x = (width - hint_w) // 2
    hint_y = sub_y + sub_h + 20
    cv2.putText(frame, hint_text, (hint_x, hint_y), font, hint_font_scale, (60, 60, 60), 1)
    
    return frame


def main():
    stream = cfg.streams[0]
    ingest = resolve_stream_ingest(cfg, stream)
   

    # StreamReader: FFmpeg/CUDA veya OpenCV, config'e göre
    sr = StreamReader(
        source=stream.source,
        backend=ingest["backend"],  # "ffmpeg" | "opencv"
        ffmpeg_hw=ingest["ffmpeg_hw"],  # "cuda" | None
        width=ingest["width"],
        height=ingest["height"],
        ffmpeg_loglevel=ingest["loglevel"],
        reconnect_delay=ingest["reconnect_seconds"],
        loop_file=True,  # Video dosyası bitince başa dön
        # OpenCV yolunda da kullanılacak genel ayarlar:
        prefer_hw_accel=(cfg.app.device == "cuda"),
        # RTP output configuration (only if loopback enabled)
        # Host will be auto-detected from SDP/source, port from config
        rtp_output_host=None,  # Auto-detect from source
        rtp_output_port=stream.rtp_port if stream.rtp_loopback_enabled else None,
    )

    # Detectör: per-class map'leri kullan
    det = SmokeDetector(
        model_path=cfg.app.model_path,
        device=cfg.app.device,
        conf=cfg.detect.conf_map,
        cooldown_seconds=cfg.detect.cooldown_map,
        min_area=cfg.detect.min_area_map,
        temporal_window=cfg.detect.temporal_window,
        temporal_min_hits=cfg.detect.min_hits_map,
        webhook_url=cfg.webhook.url.unicode_string(),
        webhook_secret=cfg.webhook.hmac_secret,
        camera_id=stream.camera_id,
        classes=cfg.detect.classes,
        imgsz=cfg.app.imgsz,
        night_model_path=cfg.app.night_model_path,
        backup_model_path=cfg.app.backup_model_path,
        static_filter_config=cfg.detect.static_filter,
    )

    # OP500 wiring from config
    if cfg.op500 and cfg.op500.enabled and cfg.op500.base_url is not None:
        det.op500_enabled = True
        det.op500_base_url = cfg.op500.base_url.unicode_string()
        det.op500_rtp_port = stream.rtp_port
        det.op500_rtp_auto_close_seconds = cfg.op500.rtp_auto_close_seconds
        
        # Also configure StreamReader for OP500 sender registration
        sr.op500_enabled = True
        sr.op500_base_url = cfg.op500.base_url.unicode_string()
    
    # Set StreamReader reference in detector (for RTP loopback control)
    det.stream_reader = sr
    
    # Set detector reference in StreamReader (for detection state checking)
    sr._detector = det

    # Start API server in background thread
    api_thread = threading.Thread(
        target=start_api_server,
        args=(det,),
        kwargs={
            "stream_reader_instance": sr,
            "config_file": "config.yaml",
            "host": "10.40.240.79",  # Bind to all interfaces
            "port": 8000
        },
        daemon=True
    )
    api_thread.start()

    # RTP sender will be started automatically on first detection (detection-triggered mode)
    frame_idx = 0
    target_fps = 25.0  # Target FPS for video playback
    frame_interval = 1.0 / target_fps
    
    # FPS calculation
    fps_prev_time = time.time()
    fps_value = 0.0
    
    # Check if source is a file (for timing control)
    is_file_source = not (stream.source.startswith("rtsp://") or 
                          stream.source.startswith("sdp://") or 
                          stream.source.lower().endswith(".sdp") or
                          "webcam:" in stream.source or
                          stream.source.isdigit())
    
    # Get enhancement mode from config
    enhance_mode = getattr(cfg.app, 'enhance_quality', 'off').lower()
    
    # Stream generator (will be started when detection is enabled)
    stream_gen = None
    
    try:
        while True:
            frame_start = time.time()
            
            # Check if detection is enabled
            if not det.detection_enabled:
                # Show disabled screen
                disabled_frame = draw_disabled_screen(ingest["width"], ingest["height"])
                
                # Stop stream if running
                if stream_gen is not None:
                    sr._stop_ffmpeg()
                    stream_gen = None
                
                if cfg.app.enable_hud:
                    cv2.imshow(stream.camera_id, disabled_frame)
                    if cv2.waitKey(100) & 0xFF == 27:
                        break
                else:
                    time.sleep(0.1)
                continue
            
            # Detection enabled - start stream if not running
            if stream_gen is None:
                stream_gen = sr.frames()
            
            # Get next frame
            try:
                frame = next(stream_gen)
            except StopIteration:
                stream_gen = None
                continue
            
            if frame is None:
                continue
            
            # Apply quality enhancement before detection
            if enhance_mode == 'fast':
                frame = enhance_frame_fast(frame, enable=True)
            elif enhance_mode == 'full':
                frame = enhance_frame_quality(frame, enable=True)
            # else: 'off' - no enhancement

            # frame skip
            frame_idx += 1
            if cfg.detect.frame_skip and frame_idx % (cfg.detect.frame_skip + 1) != 0:
                continue

            payload = det.process_frame(frame)
            dets = [payload] if payload else []

            if payload:
                # Trigger RTP streaming on detection
                if stream.rtp_loopback_enabled and stream.rtp_port:
                    sr.trigger_rtp_stream()
                # tek seferlik kısa async çağrı
                asyncio.run(det.maybe_alert(payload))    

            # Calculate FPS
            fps_now = time.time()
            fps_value = 1.0 / max(1e-6, (fps_now - fps_prev_time))
            fps_prev_time = fps_now
            
            # Update FPS in enterprise dashboard
            hud_mod.draw_fps(frame, fps_value)
            
            # Draw detection boxes for RTP output and HUD
            # Always call draw_boxes to show persistent fire detections
            vis = hud_mod.draw_boxes(frame, dets, detector=det)
            
            # Send frame with detections to RTP if streaming is active
            if stream.rtp_loopback_enabled and stream.rtp_port:
                sr._send_frame_to_rtp(vis)

            if cfg.app.enable_hud:
                cv2.imshow(stream.camera_id, vis)
                
                # Calculate wait time for proper frame pacing
                if is_file_source and ingest["backend"] == "ffmpeg":
                    elapsed = time.time() - frame_start
                    wait_ms = max(1, int((frame_interval - elapsed) * 1000))
                else:
                    wait_ms = 1
                
                if cv2.waitKey(wait_ms) & 0xFF == 27:
                    break
            else:
                # No HUD - manual timing control for file sources
                if is_file_source and ingest["backend"] == "ffmpeg":
                    elapsed = time.time() - frame_start
                    if elapsed < frame_interval:
                        time.sleep(frame_interval - elapsed)
    finally:
        try:
            sr.close()
        except Exception:
            pass
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
