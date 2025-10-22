from __future__ import annotations

import base64
import time
from typing import Dict, Iterable, Optional, Union

import cv2
from loguru import logger
from ultralytics import YOLO

from .alert import send_webhook, send_op500_trigger
import asyncio
from .filters import min_area_ok
from .fire_size_calculator import pixel_metrics
from .smoothing import TemporalSmoother
from .night_mode_detector import NightModeDetector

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
        iou: float = 0.50,
        tta: bool = False,
        night_model_path: str = "",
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
        self.op500_rtp_port: Optional[int] = None
        # Detection control flag
        self.detection_enabled: bool = False  # Default: disabled until API enables it

        # Internally we keep a low confidence threshold and apply the strict checks outside
        self._min_conf_for_model = 0.02  # Dengeli threshold (false positive azaltmak için)

        logger.info(
            "Loaded model {} (device={}, half={}, imgsz={}, iou={:.2f})",
            model_path,
            self.pred_device,
            self.half,
            self.imgsz,
            self.iou,
        )
      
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
        
        # 1) Gece modu sinyali ve model sırası
        is_night = (self.night_model is not None) and self.nightdet.update(frame)
        pri, sec = (self.night_model, self.model) if is_night else (self.model, self.night_model)

        if is_night:
            logger.debug("Night mode detected, prioritizing night model")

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

                # Check cooldown BEFORE temporal update
                now = time.time()
                if now - self.last_alert[label] < float(self.cooldown_map[label]):
                    # Still in cooldown, skip this detection entirely
                    seen_true[label] = True
                    continue

                if self.temporal[label].update(label, True):
                    seen_true[label] = True
                    payload = self._prepare_payload(frame, label, conf, xyxy)
                    self.last_alert[label] = now
                    logger.debug("Alert prepared for {} (conf={:.3f}) via {}", label, conf, "night" if m is self.night_model else "day")
                    return payload
                else:
                    seen_true[label] = True

            for cls in self.classes:
                if not seen_true[cls]:
                    self.temporal[cls].update(cls, False)
            return None

        # 2) Önce birincil, sonra ikincil
        payload = run_model(pri)
        if payload is not None:
            return payload
        return run_model(sec)
        
    async def maybe_alert(self, payload: dict):
        # Always keep legacy webhook
        await send_webhook(self.webhook_url, payload, self.webhook_secret)
        # Optional OP500 trigger - run as background task to avoid blocking
        try:
            if self.op500_enabled and self.op500_base_url and self.op500_rtp_port:
                event_type = payload.get("label", "")
                if event_type:
                    # Create background task - doesn't block the main flow
                    task = asyncio.create_task(
                        send_op500_trigger(
                            base_url=self.op500_base_url,
                            port=int(self.op500_rtp_port),
                            event_type="TEST",
                            delay_sec=5
                        )
                    )
                    # Add callback to log any exceptions in background task
                    task.add_done_callback(self._log_task_exception)
                    logger.debug("OP500 trigger scheduled as background task")
        except Exception as e:
            logger.warning("OP500 trigger error: {}", e)
    
    def _log_task_exception(self, task: asyncio.Task):
        """Log exceptions from background tasks."""
        try:
            task.result()  # This will raise if task failed
        except Exception as e:
            logger.error("Background task failed: {}", e)
