"""FastAPI server for controlling detection system."""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from loguru import logger
import uvicorn

app = FastAPI(title="Fire Detection Control API")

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


def start_api_server(detector_instance, host: str = "0.0.0.0", port: int = 8000):
    """Start the API server in a separate thread."""
    global detector
    detector = detector_instance
    
    logger.info(f"Starting API server on {host}:{port}")
    uvicorn.run(app, host=host, port=port, log_level="info")
