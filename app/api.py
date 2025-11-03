"""FastAPI server for controlling detection system."""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from loguru import logger
import uvicorn

app = FastAPI(title="Fire Detection Control API")

# CORS middleware configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://10.40.240.80:8885",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global state - will be set by main app
detector = None


class DetectionStatus(BaseModel):
    enabled: bool
    message: str


@app.get("/")
async def root():
    """Health check endpoint."""
    return {"status": "ok", "service": "fire-detection-control"}


@app.get("/detection/status")
async def get_detection_status():
    """Get current detection status."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    return {
        "enabled": detector.detection_enabled,
        "camera_id": detector.camera_id
    }


@app.post("/detection/enable")
async def enable_detection():
    """Enable detection."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    detector.detection_enabled = True
    logger.info("Detection ENABLED via API")
    
    return DetectionStatus(
        enabled=True,
        message="Detection enabled successfully"
    )


@app.post("/detection/disable")
async def disable_detection():
    """Disable detection."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    detector.detection_enabled = False
    logger.info("Detection DISABLED via API")
    
    return DetectionStatus(
        enabled=False,
        message="Detection disabled successfully"
    )


@app.post("/detection/reset-cooldown")
async def reset_cooldown():
    """Reset all cooldown timers to allow immediate detection."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    # Reset all cooldown timers to 0
    for cls in detector.last_alert:
        detector.last_alert[cls] = 0.0
    
    logger.info("Cooldown timers RESET via API")
    
    return {
        "success": True,
        "message": "All cooldown timers reset successfully",
        "classes_reset": list(detector.last_alert.keys())
    }


@app.get("/detectors")
async def get_detectors():
    """Get list of active RTP loopback senders."""
    if detector is None:
        raise HTTPException(status_code=503, detail="Detector not initialized")
    
    import time
    
    # RTP loopback durumu
    senders = []
    if detector.op500_enabled and detector.rtp_loopback_active:
        elapsed = time.time() - detector.last_detection_time if detector.last_detection_time > 0 else 0
        time_until_close = max(0, detector.op500_rtp_auto_close_seconds - elapsed)
        
        senders.append({
            "port": detector.op500_rtp_port,
            "camera_id": detector.camera_id,
            "active": True,
            "last_detection_seconds_ago": round(elapsed, 1),
            "auto_close_in_seconds": round(time_until_close, 1),
            "auto_close_threshold": detector.op500_rtp_auto_close_seconds
        })
    
    return {
        "active_senders": senders,
        "count": len(senders)
    }


def start_api_server(detector_instance, host: str = "10.40.240.79", port: int = 8000):
    """Start the API server in a separate thread."""
    global detector
    detector = detector_instance
    
    logger.info(f"Starting API server on {host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
