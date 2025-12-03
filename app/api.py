"""FastAPI server for controlling detection system."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional, Dict
from loguru import logger
import uvicorn
import yaml

from .database import db

app = FastAPI(title="Fire Detection API", version="3.0")

# CORS middleware configuration
# Allow all origins including localhost:5173 (Vite dev server)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "*",  # Fallback for other origins
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS", "PATCH"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Global state - will be set by main app
detector = None
stream_reader = None
config_path = "config.yaml"


class DetectionStatus(BaseModel):
    enabled: bool
    message: str


class DetectionSettings(BaseModel):
    """Detection threshold settings."""
    confidence_threshold: Optional[Dict[str, float]] = Field(
        None,
        example={"fire": 0.5, "smoke": 0.9},
        description="Confidence thresholds per class (0.0-1.0)"
    )
    min_area: Optional[Dict[str, int]] = Field(
        None,
        example={"fire": 200, "smoke": 1500},
        description="Minimum detection area in pixels per class"
    )
    temporal_min_hits: Optional[Dict[str, int]] = Field(
        None,
        example={"fire": 4, "smoke": 4},
        description="Minimum frames needed to confirm detection per class"
    )
    temporal_window: Optional[int] = Field(
        None,
        example=10,
        description="Rolling window size for temporal filtering (frames)"
    )


class AlertSettings(BaseModel):
    """Alert configuration settings."""
    cooldown_seconds: Optional[Dict[str, int]] = Field(
        None,
        example={"fire": 120, "smoke": 1800},
        description="Minimum seconds between alerts per class"
    )
    op500_alert_type: Optional[str] = Field(
        None,
        example="PPE",
        description="OP500 alert type (e.g., PPE, FIRE, SMOKE)"
    )
    rtp_port: Optional[int] = Field(
        None,
        example=10160,
        description="RTP port for OP500 integration"
    )


class ConfigUpdate(BaseModel):
    """Configuration update request."""
    detection: Optional[DetectionSettings] = None
    alert: Optional[AlertSettings] = None
    
    class Config:
        schema_extra = {
            "example": {
                "detection": {
                    "confidence_threshold": {
                        "fire": 0.5,
                        "smoke": 0.9
                    },
                    "min_area": {
                        "fire": 200,
                        "smoke": 1500
                    },
                    "temporal_min_hits": {
                        "fire": 4,
                        "smoke": 4
                    },
                    "temporal_window": 10
                },
                "alert": {
                    "cooldown_seconds": {
                        "fire": 120,
                        "smoke": 1800
                    },
                    "op500_alert_type": "PPE",
                    "rtp_port": 10160
                }
            }
        }


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "status": "ok", 
        "service": "fire-detection-control",
        "version": "2.0",
        "endpoints": [
            "GET /status - Detection status",
            "GET /system/status - System health check",
            "POST /enable - Enable detection",
            "POST /disable - Disable detection",
            "POST /reset-cooldown - Reset cooldown timers",
            "GET /config - View detection config",
            "PUT /config - Update detection config"
        ]
    }


@app.get("/system/status")
async def system_status():
    """System health check endpoint (for external monitoring)."""
    import time
    return {
        "status": "ok",
        "service": "fire-detection",
        "version": "3.0",
        "timestamp": time.time(),
        "detection_enabled": detector.detection_enabled if detector else False,
        "detector_ready": detector is not None,
        "stream_reader_ready": stream_reader is not None
    }


@app.get("/status")
async def get_status():
    """Get detection status."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    import time
    return {
        "enabled": detector.detection_enabled,
        "camera_id": detector.camera_id,
        "classes": list(detector.classes),
        "last_detection": detector.last_detection_time if hasattr(detector, 'last_detection_time') else 0,
        "time_since_detection": time.time() - detector.last_detection_time if hasattr(detector, 'last_detection_time') and detector.last_detection_time > 0 else None
    }


@app.post("/enable")
async def enable_detection():
    """Enable detection."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    detector.detection_enabled = True
    logger.info("Detection ENABLED via API")
    
    return DetectionStatus(
        enabled=True,
        message="Detection enabled"
    )


@app.post("/disable")
async def disable_detection():
    """Disable detection."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    detector.detection_enabled = False
    logger.info("Detection DISABLED via API")
    
    return DetectionStatus(
        enabled=False,
        message="Detection disabled"
    )


@app.post("/reset-cooldown")
async def reset_cooldown():
    """Reset cooldown timers."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    for cls in detector.last_alert:
        detector.last_alert[cls] = 0.0
    
    logger.info("Cooldown timers RESET via API")
    
    return {
        "success": True,
        "message": "Cooldown timers reset",
        "classes": list(detector.last_alert.keys())
    }


@app.get("/config")
async def get_config():
    """Get detection configuration (thresholds, cooldowns, alerts)."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    # Detection thresholds
    detection = {
        "confidence_threshold": detector.conf_map,
        "min_area": detector.min_area_map,
        "temporal_min_hits": detector.min_hits_map,
        "temporal_window": list(detector.temporal.values())[0].window if detector.temporal else 0,
    }
    
    # Alert configuration
    alert = {
        "cooldown_seconds": detector.cooldown_map,
        "webhook_url": detector.webhook_url,
        "camera_id": detector.camera_id,
    }
    
    # OP500 configuration
    op500 = {
        "enabled": detector.op500_enabled if hasattr(detector, 'op500_enabled') else False,
        "alert_type": detector.op500_alert_type if hasattr(detector, 'op500_alert_type') else 1,
        "rtp_port": detector.op500_rtp_port if hasattr(detector, 'op500_rtp_port') else None,
        "rtp_active": detector.rtp_loopback_active if hasattr(detector, 'rtp_loopback_active') else False,
    }
    
    # Model info
    model = {
        "device": "cuda" if detector.use_cuda else "cpu",
        "classes": list(detector.classes),
        "imgsz": detector.imgsz,
    }
    
    return {
        "detection": detection,
        "alert": alert,
        "model": model,
        "op500": op500
    }


@app.put("/config")
async def update_config(config: ConfigUpdate):
    """Update detection configuration (thresholds, cooldowns, alerts)."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    updated = []
    
    # Update detection thresholds
    if config.detection:
        if config.detection.confidence_threshold:
            for label, value in config.detection.confidence_threshold.items():
                if label in detector.conf_map:
                    detector.conf_map[label] = float(value)
                    db.set_config("detect", "conf", detector.conf_map, changed_by="api")
                    updated.append(f"confidence_threshold.{label}")
        
        if config.detection.min_area:
            for label, value in config.detection.min_area.items():
                if label in detector.min_area_map:
                    detector.min_area_map[label] = int(value)
                    db.set_config("detect", "min_area", detector.min_area_map, changed_by="api")
                    updated.append(f"min_area.{label}")
        
        if config.detection.temporal_min_hits:
            for label, value in config.detection.temporal_min_hits.items():
                if label in detector.min_hits_map:
                    detector.min_hits_map[label] = int(value)
                    if label in detector.temporal:
                        detector.temporal[label].min_hits = int(value)
                    db.set_config("detect", "temporal_min_hits", detector.min_hits_map, changed_by="api")
                    updated.append(f"temporal_min_hits.{label}")
        
        if config.detection.temporal_window is not None:
            window = int(config.detection.temporal_window)
            for label in detector.temporal:
                detector.temporal[label].window = window
            db.set_config("detect", "temporal_window", window, changed_by="api")
            updated.append("temporal_window")
    
    # Update alert configuration
    if config.alert:
        if config.alert.cooldown_seconds:
            for label, value in config.alert.cooldown_seconds.items():
                if label in detector.cooldown_map:
                    detector.cooldown_map[label] = int(value)
                    db.set_config("detect", "cooldown_seconds", detector.cooldown_map, changed_by="api")
                    updated.append(f"cooldown_seconds.{label}")
        
        if config.alert.op500_alert_type is not None:
            if hasattr(detector, 'op500_alert_type'):
                detector.op500_alert_type = str(config.alert.op500_alert_type)
                updated.append("op500_alert_type")
                logger.info(f"OP500 alert type updated to: {detector.op500_alert_type}")
        
        if config.alert.rtp_port is not None:
            if hasattr(detector, 'op500_rtp_port'):
                detector.op500_rtp_port = int(config.alert.rtp_port)
                updated.append("rtp_port")
                logger.info(f"RTP port updated to: {detector.op500_rtp_port}")
    
    logger.info(f"Config updated via API: {updated}")
    
    return {
        "success": True,
        "message": "Configuration updated",
        "updated_fields": updated,
        "note": "Changes applied to runtime. Restart required for persistence."
    }


# ==================== Server Initialization ====================

def start_api_server(detector_instance, stream_reader_instance=None, 
                    config_file="config.yaml",
                    host: str = "10.40.240.79", port: int = 8000):
    """Start the API server in a separate thread."""
    global detector, stream_reader, config_path
    detector = detector_instance
    stream_reader = stream_reader_instance
    config_path = config_file
    
    # Initialize database from current config
    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config_dict = yaml.safe_load(f)
        db.initialize_from_yaml(config_dict)
    except Exception as e:
        logger.warning(f"Could not initialize database from config: {e}")
    
    logger.info(f"Starting API server on {host}:{port}")
    logger.info(f"Database: {db.db_path}")
    uvicorn.run(app, host=host, port=port, log_level="info")
