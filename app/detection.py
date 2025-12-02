from __future__ import annotations

import base64
import time
from collections import deque
from typing import Dict, Iterable, Optional, Union

import cv2
from loguru import logger
from ultralytics import YOLO

from .alert import send_webhook, send_op500_trigger
from .filters import min_area_ok
from .fire_size_calculator import pixel_metrics
from .smoothing import TemporalSmoother
from .night_mode_detector import NightModeDetector
from .static_filter import StaticObjectFilter
from .database import db

Number = Union[int, float]


def _norm(value: str) -> str:
    return str(value).strip().lower()


def _to_map(
    value: Union[Number, Dict[str, Number], None],
    classes: Iterable[str],
    default: Optional[Number] = None,
) -> Dict[str, Number]:
    """Broadcast scalar thresholds or normalise dicts keyed by class name."""

    classes_norm = [_norm(name) for name in classes]
    if isinstance(value, dict):
        src = {_norm(key): val for key, val in value.items()}
        result: Dict[str, Number] = {}
        for cls in classes_norm:
            if cls in src:
                result[cls] = src[cls]
            elif default is not None:
                result[cls] = default
            else:
                result[cls] = 0
        return result
    return {cls: (value if value is not None else default) for cls in classes_norm}


class SmokeDetector:
    """Inference pipeline that filters detections and optionally pushes alerts."""

    def __init__(
        self,
        model_path: str,
        device: str,
        conf: Union[Number, Dict[str, Number]] = 0.28,
        cooldown_seconds: Union[int, Dict[str, int]] = 30,
        min_area: Union[int, Dict[str, int]] = 1500,
        temporal_window: int = 8,
        temporal_min_hits: Union[int, Dict[str, int]] = 2,
        webhook_url: str = "",
        webhook_secret: str = "",
        camera_id: str = "",
        send_crop: bool = False,
        classes: Iterable[str] = ("fire", "smoke"),
        imgsz: int = 640,
        iou: float = 0.45,
        tta: bool = False,
        night_model_path: str = "",
        backup_model_path: str = "",
        static_filter_config: dict = None,
    ):
        self.device = device.lower()
        self.use_cuda = self.device == "cuda"
        self.pred_device = 0 if self.use_cuda else "cpu"
        self.half = self.use_cuda
        self.imgsz = int(imgsz)
        self.iou = float(iou)
        self.tta = bool(tta)

        self.model = YOLO(model_path)
        self.model.to("cuda" if self.use_cuda else "cpu")
        self.nightdet = NightModeDetector(
            sat_thresh=0.18, bright_thresh=0.30, corr_thresh=0.985, persist=2
        )
        # Load night mode model if provided
        self.night_model = None
        self.night_model_path = night_model_path
        if night_model_path:
            self.night_model = YOLO(night_model_path)
            self.night_model.to("cuda" if self.use_cuda else "cpu")
            logger.info("Loaded night mode model: {}", night_model_path)
        
        # Load backup model if provided (for multi-model detection)
        self.backup_model = None
        self.backup_model_path = backup_model_path
        if backup_model_path:
            self.backup_model = YOLO(backup_model_path)
            self.backup_model.to("cuda" if self.use_cuda else "cpu")
            logger.info("Loaded backup model: {}", backup_model_path)
            logger.info("Multi-model mode: 3 models will run, best confidence will be used")

        # Normalise class strings once so comparisons stay consistent
        self.classes = tuple(_norm(name) for name in classes)

        # Per-class thresholds derived from the provided inputs
        self.conf_map = _to_map(conf, self.classes, 0.28)
        self.min_area_map = _to_map(min_area, self.classes, 1500)
        self.cooldown_map = _to_map(cooldown_seconds, self.classes, 30)
        self.min_hits_map = _to_map(temporal_min_hits, self.classes, 2)

        # Temporal state and cooldown timers
        self.temporal = {
            cls: TemporalSmoother(temporal_window, int(self.min_hits_map[cls]))
            for cls in self.classes
        }
        self.last_alert = {cls: 0.0 for cls in self.classes}

        self.webhook_url = webhook_url
        self.webhook_secret = webhook_secret
        self.camera_id = camera_id
        self.send_crop = send_crop
        # OP500 integration
        self.op500_enabled: bool = False
        self.op500_base_url: Optional[str] = None
        self.op500_rtp_port: int = 10160  # Default RTP port
        self.op500_rtp_auto_close_seconds: int = 120
        self.op500_alert_type: str = "PPE"  # Default alert type
        # RTP loopback state tracking
        self.rtp_loopback_active: bool = False
        self.last_detection_time: float = 0.0  # Son detection zamanı
        # Detection control flag
        self.detection_enabled: bool = False  # Default: disabled until API enables it
        # StreamReader reference (will be set externally)
        self.stream_reader = None

        # Internally we keep a low confidence threshold and apply the strict checks outside
        self._min_conf_for_model = 0.02  # Dengeli threshold (false positive azaltmak için)

        # Static object filter (statik kırmızı objeleri filtrele)
        if static_filter_config is None:
            static_filter_config = {
                'enabled': True,
                'flow_threshold': 2.0,
                'area_change_threshold': 0.08,
                'iou_threshold': 0.85,
                'flicker_window': 12,
                'std_v_threshold': 0.08,
                'std_s_threshold': 0.10,
            }
        
        self.static_filter_enabled = static_filter_config.get('enabled', True)
        self.static_filter = StaticObjectFilter(
            flow_threshold=static_filter_config.get('flow_threshold', 2.0),
            area_change_threshold=static_filter_config.get('area_change_threshold', 0.08),
            iou_threshold=static_filter_config.get('iou_threshold', 0.85),
            flicker_window=static_filter_config.get('flicker_window', 12),
            std_v_threshold=static_filter_config.get('std_v_threshold', 0.08),
            std_s_threshold=static_filter_config.get('std_s_threshold', 0.10),
        )
        logger.info("Static filter: enabled={}, flow_th={:.1f}, std_v_th={:.2f}", 
                   self.static_filter_enabled,
                   static_filter_config.get('flow_threshold', 2.0),
                   static_filter_config.get('std_v_threshold', 0.08))

        logger.info(
            "Loaded model {} (device={}, half={}, imgsz={}, iou={:.2f})",
            model_path,
            self.pred_device,
            self.half,
            self.imgsz,
            self.iou,
        )
    
    def _start_rtp_loopback(self):
        """RTP loopback başlat - RTP sender register (sender/add ile hem sender hem detector kaydı)."""
        logger.info("[LOOPBACK START] Checking RTP loopback state...")
        logger.info("[LOOPBACK START] Current state: rtp_loopback_active={}", self.rtp_loopback_active)
        
        # StreamReader'ın RTP durumunu kontrol et (asıl kaynak)
        if self.stream_reader:
            logger.info("[LOOPBACK START] StreamReader state: _rtp_active={}, _rtp_proc={}, _rtp_registered={}",
                       self.stream_reader._rtp_active,
                       self.stream_reader._rtp_proc is not None,
                       getattr(self.stream_reader, '_rtp_registered', 'NOT_SET'))
        
        if self.stream_reader and self.stream_reader._rtp_active:
            logger.info("[LOOPBACK START] ✓ RTP loopback already active, skipping")
            self.rtp_loopback_active = True  # Sync flag
            return False  # Zaten aktif, yeni başlatma yok
        
        if not self.op500_enabled or not self.op500_base_url or not self.op500_rtp_port:
            logger.warning("[LOOPBACK START] ✗ OP500 not configured, skipping RTP loopback")
            logger.warning("[LOOPBACK START]   op500_enabled={}, base_url={}, rtp_port={}",
                         self.op500_enabled, self.op500_base_url, self.op500_rtp_port)
            return False
        
        if not self.stream_reader:
            logger.warning("[LOOPBACK START] ✗ StreamReader not set, cannot start RTP loopback")
            return False
        
        try:
            # StreamReader'da RTP sender başlat (sender/add ile register olacak)
            logger.info("[LOOPBACK START] → Starting RTP sender (will register via sender/add)...")
            self.stream_reader._start_rtp_sender()
            
            # Başarılı başlatma kontrolü
            logger.info("[LOOPBACK START] Checking if RTP sender started successfully...")
            logger.info("[LOOPBACK START] After start: _rtp_active={}, _rtp_proc={}",
                       self.stream_reader._rtp_active,
                       self.stream_reader._rtp_proc is not None)
            
            if self.stream_reader._rtp_active and self.stream_reader._rtp_proc:
                logger.info("[LOOPBACK START] ✅ RTP sender started and registered (port={})", self.op500_rtp_port)
                self.rtp_loopback_active = True
                return True  # Yeni başlatıldı!
            else:
                logger.warning("[LOOPBACK START] ❌ RTP sender failed to start")
                self.rtp_loopback_active = False
                return False
        except Exception as e:
            logger.error("[LOOPBACK START] ❌ RTP loopback start error: {}", e)
            import traceback
            logger.error("[LOOPBACK START] Traceback: {}", traceback.format_exc())
            self.rtp_loopback_active = False  # Hata durumunda geri al
            return False
    
    def _stop_rtp_loopback(self):
        """RTP loopback durdur (OP500 sender DELETE + FFmpeg stop).
        
        Kural 5 - Auto-Stop Sequence:
        1. FFmpeg durdurulur
        2. OP500 sender unregister edilir (DELETE /detectors/sender/<port>)
        3. _registered = False yapılır (kritik!)
        4. _active = False, _process = None
        """
        logger.info("[LOOPBACK STOP] Attempting to stop RTP loopback...")
        logger.info("[LOOPBACK STOP] Current state: rtp_loopback_active={}", self.rtp_loopback_active)
        
        if not self.rtp_loopback_active:
            logger.debug("[LOOPBACK STOP] RTP loopback already inactive, skipping")
            return  # Zaten kapalı
        
        # Step 1: FFmpeg process'i durdur
        if self.stream_reader:
            logger.info("[LOOPBACK STOP] Step 1: Stopping FFmpeg process...")
            self.stream_reader._stop_rtp_sender()
            logger.info("[LOOPBACK STOP] Step 1 complete: FFmpeg stopped, _rtp_registered reset")
        
        # Step 2: OP500 sender unregister (DELETE)
        if self.op500_enabled and self.op500_base_url and self.op500_rtp_port:
            try:
                import requests
                url = f"{self.op500_base_url}detectors/sender/{self.op500_rtp_port}"
                logger.info("[LOOPBACK STOP] Step 2: Unregistering sender: DELETE {}", url)
                response = requests.delete(url, timeout=4)
                logger.info("[LOOPBACK STOP] DELETE response: status={}", response.status_code)
                
                if response.status_code in (200, 204):
                    logger.info("[LOOPBACK STOP] ✅ OP500 sender unregistered (port={})", self.op500_rtp_port)
                else:
                    logger.warning("[LOOPBACK STOP] ⚠️ OP500 unregister returned status={}", response.status_code)
            except Exception as e:
                logger.error("[LOOPBACK STOP] ❌ OP500 unregister error: {}", e)
        
        # Step 3: Local state reset
        self.rtp_loopback_active = False
        logger.info("[LOOPBACK STOP] ✅ RTP loopback fully stopped")
    
    def _check_rtp_auto_close(self):
        """RTP loopback otomatik kapanma kontrolü."""
        if not self.rtp_loopback_active:
            return
        
        # Son detection'dan beri geçen süre
        elapsed = time.time() - self.last_detection_time
        
        if elapsed > self.op500_rtp_auto_close_seconds:
            logger.info(
                "[AUTO-CLOSE] ⏱️  RTP auto-close triggered: no detection for {:.0f}s (threshold={}s)",
                elapsed, self.op500_rtp_auto_close_seconds
            )
            logger.info("[AUTO-CLOSE] Calling _stop_rtp_loopback()...")
            self._stop_rtp_loopback()
            logger.info("[AUTO-CLOSE] _stop_rtp_loopback() completed")
      
    def _prepare_payload(self, frame, label: str, conf: float, xyxy):
        x1, y1, x2, y2 = map(float, xyxy)
        height, width = frame.shape[:2]
        metrics = pixel_metrics((width, height), (x1, y1, x2, y2))
        payload = {
            "camera_id": self.camera_id,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "label": label,
            "confidence": round(float(conf), 3),
            "bbox": [x1, y1, x2, y2],
            "size": {
                "box_area_pct": metrics["box_area_pct"],
                "box_area_px": metrics["box_area_px"],
            },
        }
        # Send crop for fire class only
        if label == "fire":
            x1i, y1i, x2i, y2i = map(lambda value: max(0, int(value)), (x1, y1, x2, y2))
            crop = frame[y1i:y2i, x1i:x2i]
            if crop.size > 0:
                success, buf = cv2.imencode(
                    ".jpg", crop, [int(cv2.IMWRITE_JPEG_QUALITY), 80]
                )
                if success:
                    # Base64 encode the crop image
                    payload["crop_base64"] = base64.b64encode(buf.tobytes()).decode('utf-8')
        return payload

    def _normalize_model_name(self, cls_idx: int, model=None) -> str:
        """Ultralytics models may expose class names as a list or dict."""
       
        if model is None:
            model = self.model
        names = model.names
        if isinstance(names, dict):
            raw = names.get(cls_idx, str(cls_idx))
        else:
            try:
                raw = names[cls_idx]
            except Exception:
                raw = str(cls_idx)
        return _norm(raw)

    def process_frame(self, frame) -> Optional[dict]:
        """Run two models in priority order and return first valid alert payload."""
        # Check if detection is enabled
        if not self.detection_enabled:
            return None
        
        # RTP loopback otomatik kapanma kontrolü
        self._check_rtp_auto_close()
        
        # Update static filter (optical flow için)
        self.static_filter.update_frame(frame)
        
        # 1) Gece modu sinyali ve model sırası
        is_night = (self.night_model is not None) and self.nightdet.update(frame)
        pri, sec = (self.night_model, self.model) if is_night else (self.model, self.night_model)

        # Night mode log (sadece mod değiştiğinde)
        if is_night and not getattr(self, '_night_mode_logged', False):
            logger.info("🌙 Night mode activated, using night model")
            self._night_mode_logged = True
        elif not is_night and getattr(self, '_night_mode_logged', False):
            logger.info("☀️ Day mode activated, using day model")
            self._night_mode_logged = False

        def run_model(m) -> Optional[dict]:
            if m is None:
                return None
            res = m.predict(
                source=frame,
                imgsz=self.imgsz,
                conf=self._min_conf_for_model,
                iou=self.iou,
                device=self.pred_device,
                half=self.half,
                verbose=False,
                augment=self.tta,
            )[0]

            seen_true = {cls: False for cls in self.classes}

            if not res.boxes or len(res.boxes) == 0:
                for cls in self.classes:
                    self.temporal[cls].update(cls, False)
                return None

            for det in res.boxes:
                conf = float(det.conf.item())
                cls_idx = int(det.cls.item())
                label = self._normalize_model_name(cls_idx, m)
                if label not in self.classes:
                    continue

                xyxy = det.xyxy[0].detach().cpu().numpy().tolist()
                if conf < float(self.conf_map[label]):
                    continue
                if not min_area_ok(xyxy, int(self.min_area_map[label])):
                    continue

                # Static object filter (sadece fire için ve enabled ise)
                if label == "fire" and self.static_filter_enabled:
                    is_static, static_scores = self.static_filter.is_static_object(frame, xyxy, label)
                    if is_static:
                        logger.info(
                            "Static fire object filtered: flow={:.2f}, std_v={:.3f}, std_s={:.3f}, iou={:.2f}",
                            static_scores['flow'], static_scores['std_v'], 
                            static_scores['std_s'], static_scores['iou']
                        )
                        continue  # Statik obje, bastır

                # Check cooldown BEFORE temporal update
                now = time.time()
                if now - self.last_alert[label] < float(self.cooldown_map[label]):
                    # Still in cooldown, skip this detection entirely
                    seen_true[label] = True
                    continue

                if self.temporal[label].update(label, True):
                    seen_true[label] = True
                    
                    logger.info("Detection CONFIRMED: {} (conf={:.3f}, model={})", 
                               label, conf, "night" if m is self.night_model else "day")
                    
                    # Log detection to database
                    try:
                        db.log_detection(self.camera_id, label, conf, xyxy)
                    except Exception as e:
                        logger.warning(f"Failed to log detection to database: {e}")
                    
                    # RTP loopback başlat (return: True=yeni başlatıldı, False=zaten aktif)
                    logger.info("  ├─ Step 1: Starting RTP loopback...")
                    rtp_just_started = self._start_rtp_loopback()
                    self.last_detection_time = now
                    
                    logger.info("  ├─ Step 2: Preparing alert payload...")
                    payload = self._prepare_payload(frame, label, conf, xyxy)
                    payload['_trigger_op500'] = rtp_just_started  # Trigger sadece RTP yeni başlatıldıysa
                    self.last_alert[label] = now
                    
                    logger.info("  └─ Step 3: Alert ready to send (cooldown={}s, trigger_op500={})", 
                               self.cooldown_map[label], rtp_just_started)
                    return payload
                else:
                    seen_true[label] = True
                    # Detection var ama temporal threshold geçmedi, yine de RTP'yi canlı tut
                    self.last_detection_time = now
                    buf = self.temporal[label].buffers.get(label, deque())
                    logger.debug("Detection seen but temporal threshold not met ({}/{})", 
                                sum(buf), self.temporal[label].min_hits)

            for cls in self.classes:
                if not seen_true[cls]:
                    self.temporal[cls].update(cls, False)
            return None

        # 2) Multi-model mode: Run all models and log results
        if self.backup_model is not None:
            models_to_check = [self.model, self.night_model, self.backup_model]
            models_to_check = [m for m in models_to_check if m is not None]
            
            # Model names for logging
            model_names = []
            for m in models_to_check:
                if m is self.model:
                    model_names.append("day")
                elif m is self.night_model:
                    model_names.append("night")
                elif m is self.backup_model:
                    model_names.append("backup")
                else:
                    model_names.append("unknown")
            
            # Collect detections from all models
            all_payloads = []
            detection_details = []
            for i, m in enumerate(models_to_check):
                p = run_model(m)
                if p is not None:
                    all_payloads.append(p)
                    detection_details.append(f"{model_names[i]}={p.get('confidence', 0):.3f}")
                else:
                    detection_details.append(f"{model_names[i]}=NO")
            
            # Log all model results
            if len(all_payloads) > 0:
                logger.info("Multi-model results: [{}]", " | ".join(detection_details))
                # Return the detection with highest confidence
                best_payload = max(all_payloads, key=lambda x: x.get('confidence', 0))
                logger.info("Using best detection: {} (conf={:.3f})", 
                           best_payload.get('label'), best_payload.get('confidence', 0))
                return best_payload
            else:
                # No detection from any model
                return None
        
        # 3) Normal mode: Önce birincil, sonra ikincil
        payload = run_model(pri)
        if payload is not None:
            return payload
        return run_model(sec)
        
    async def maybe_alert(self, payload: dict):
        # Always keep legacy webhook
        await send_webhook(self.webhook_url, payload, self.webhook_secret)
        
        # OP500 trigger - ONLY when RTP was just started (Kural 7)
        # RTP zaten aktifse trigger gönderilmez
        try:
            if self.op500_enabled and self.op500_base_url and self.op500_rtp_port:
                # Only trigger if RTP was just started (not already active)
                should_trigger = payload.pop('_trigger_op500', False)
                if not should_trigger:
                    logger.debug("RTP already active, skipping OP500 trigger")
                    return
                
                event_type = payload.get("label", "")
                if event_type:
                    logger.info("RTP just started, sending OP500 trigger (type={})", self.op500_alert_type)
                    await send_op500_trigger(
                        base_url=self.op500_base_url,
                        port=int(self.op500_rtp_port),
                        event_type=self.op500_alert_type,
                        delay_sec=5
                    )
        except Exception as e:
            logger.warning("OP500 trigger error: {}", e)
