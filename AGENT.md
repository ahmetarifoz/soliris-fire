# Fire and Smoke Detection Agent

## Purpose
Monitor RTSP (or any OpenCV-compatible) feeds, detect smoke or fire, filter noisy detections, and deliver idempotent webhook alerts with optional HMAC signatures.

## Components
- pp/stream.py: Resilient stream reader with automatic reconnect and optional loop-back for files.
- pp/detection.py: YOLO inference, per-class thresholding, temporal smoothing, cooldown handling, and payload construction.
- pp/smoothing.py: Sliding-window hit counter that suppresses one-off false positives.
- pp/filters.py: Bounding-box helpers (areas, thresholds).
- pp/alert.py: Webhook client with retries, exponential backoff, and optional HMAC signature header.
- pp/config.py: YAML configuration loader and schema validation powered by Pydantic.
- pp/hud.py: Optional on-screen visualisation for debugging (bounding boxes, confidence bars, FPS overlay).
- pp/run.py: Single-stream event loop that wires the pieces together.

## Running
`ash
python -m app.run
`

### Configuration (config.yaml)
`yaml
app:
  model_path: ./models/best.engine   # .pt is also supported
  device: cuda                      # cuda | cpu
  enable_hud: false

detect:
  conf: 0.35                        # scalar or per-class dict
  min_area: 6000
  frame_skip: 2
  cooldown_seconds: 20
  temporal_window: 6
  temporal_min_hits: 2

webhook:
  url: http://127.0.0.1:8000/alert
  hmac_secret: change-me

streams:
  - camera_id: cam1
    source: rtsp://user:pass@host/stream1
`

### Alert Payload
`json
{
  "camera_id": "cam1",
  "timestamp": "2025-09-22T18:30:00Z",
  "label": "smoke",
  "confidence": 0.87,
  "bbox": [x1, y1, x2, y2],
  "size": {
    "box_area_pct": 0.012,
    "box_area_px": 8450
  },
  "crop_base64": "optional-hex-base64"
}
`

Headers:
- Content-Type: application/json
- X-Signature: <HMAC-SHA256(body, hmac_secret)> (optional)

## Decision Logic
1. Keep detections only for the configured labels.
2. Reject if confidence below per-class threshold.
3. Reject if bounding-box area below per-class minimum.
4. Feed temporal smoother; require 	emporal_min_hits positives within 	emporal_window frames.
5. Enforce cooldown before emitting another alert for the same class.
6. If all checks pass, build payload and push via webhook.

## Temporal Smoothing
Maintain a deque of recent hits per label. Each frame contributes 1 (hit) or 0 (miss). When the sum within the window reaches the configured minimum hits, the detection is considered confirmed.

## Failure Handling
- Stream interruptions trigger a reconnect loop with backoff.
- Webhook failures retry with exponential backoff before logging a hard error.
- Configuration validation happens at startup and aborts with detailed messages if invalid.

## Test Plan
- **Dry run:** feed a prerecorded video, inspect logged payloads and HUD overlays.
- **Webhook contract:** mock receiver (e.g., FastAPI) asserts payload structure and signature.
- **False positive tuning:** use control footage, adjust min_area, 	emporal_*, and confidence thresholds.
- **Cooldown sanity:** ensure repeated events do not spam downstream systems.

## Extensions
- Multi-stream support via ThreadPoolExecutor or asyncio.
- Additional classes (e.g., ire) with dedicated thresholds and cooldowns.
- Persist cropped frames to storage and reference them in payloads.
- Metrics export (Prometheus) for FPS, alert counts, webhook latency.
- Model versioning: store weights under models/ as est_YYYY-MM-DD_<gitsha>.engine.
- Split configs per environment (config.dev.yaml, config.prod.yaml).
