# Fire and Smoke Detection System - Agent Documentation

## System Overview

Enterprise-grade real-time fire and smoke detection system with YOLO-based inference, advanced filtering, REST API control, and comprehensive monitoring capabilities.

**Core Capabilities:**
- Multi-model YOLO inference (day/night/backup models)
- Static object filtering (eliminates false positives from signs, lights)
- Temporal smoothing (confirms detections across multiple frames)
- REST API for runtime configuration and control
- SQLite database for configuration management and event logging
- Enterprise-grade HUD with detection tracking
- OP500 integration with RTP loopback
- HMAC-signed webhook alerts

---

## Architecture

### Component Overview

```
┌─────────────────────────────────────────────────────────────┐
│                     Main Application                         │
│                      (app/run.py)                           │
└──────────────┬──────────────────────────────────────────────┘
               │
               ├─► StreamReader (app/stream.py)
               │   ├─► FFmpeg backend (CUDA-accelerated)
               │   ├─► OpenCV backend (fallback)
               │   └─► RTP loopback sender
               │
               ├─► SmokeDetector (app/detection.py)
               │   ├─► YOLO models (primary/night/backup)
               │   ├─► NightModeDetector
               │   ├─► StaticObjectFilter
               │   ├─► TemporalSmoother
               │   └─► Alert system (webhook + OP500)
               │
               ├─► HUD System (app/hud.py, app/hud_optimized.py)
               │   ├─► Detection tracking
               │   ├─► Enterprise dashboard
               │   └─► Performance monitoring
               │
               ├─► API Server (app/api.py)
               │   ├─► FastAPI endpoints
               │   ├─► Configuration management
               │   └─► Detection control
               │
               └─► Database (app/database.py)
                   ├─► Configuration storage
                   ├─► Event logging
                   └─► Change tracking
```

---

## Core Components

### 1. StreamReader (`app/stream.py`)

**Purpose:** Resilient video stream ingestion with automatic reconnection and hardware acceleration.

**Key Features:**
- **Dual Backend Support:**
  - FFmpeg: CUDA-accelerated decoding, RTSP/RTP/SDP support
  - OpenCV: Fallback for webcams and local files
- **Automatic Reconnection:** Exponential backoff on stream failures
- **RTP Loopback:** Send frames back to RTP for OP500 integration
- **Frame Queue:** Bounded queue with automatic frame dropping
- **Hardware Acceleration:** CUDA/D3D11 video decode support

**Configuration:**
```yaml
ingest:
  backend: ffmpeg  # ffmpeg | opencv
  ffmpeg:
    hw: cuda
    bin_path: "C:/ffmpeg/bin/ffmpeg.exe"
    width: 1280
    height: 720
    queue_size: 5
    reconnect_seconds: 2.0
```

**Key Methods:**
- `frames()`: Generator yielding frames with automatic reconnection
- `start_rtp_sender()`: Initialize RTP loopback
- `stop_rtp_sender()`: Stop RTP loopback

---

### 2. SmokeDetector (`app/detection.py`)

**Purpose:** Multi-model YOLO inference with advanced filtering and alert management.

**Key Features:**
- **Multi-Model Inference:**
  - Primary model: General detection
  - Night model: Low-light optimized
  - Backup model: Validation (highest confidence wins)
- **Per-Class Configuration:**
  - Confidence thresholds
  - Minimum area requirements
  - Cooldown timers
  - Temporal smoothing parameters
- **Advanced Filtering:**
  - Static object filter (eliminates signs, lights, reflections)
  - Temporal smoother (requires N hits in M frames)
  - Size-based classification (small/medium/large fires)
- **Alert System:**
  - Webhook with HMAC signature
  - OP500 trigger integration
  - Cooldown enforcement

**Configuration:**
```yaml
detect:
  classes: ["fire", "smoke"]
  conf: { fire: 0.45, smoke: 0.85 }
  min_area: { fire: 150, smoke: 1000 }
  cooldown_seconds: { fire: 60, smoke: 1200 }
  temporal_window: 8
  temporal_min_hits: { fire: 3, smoke: 3 }
```

**Key Methods:**
- `detect(frame)`: Run inference and return filtered detections
- `_should_alert(label)`: Check cooldown status
- `_send_alert(label, bbox, conf, frame)`: Send webhook/OP500 alert

---

### 3. StaticObjectFilter (`app/static_filter.py`)

**Purpose:** Eliminate false positives from static red/orange objects (signs, lights, reflections).

**Detection Rules:**
1. **Color Gate (HSV):** H∈[0,40], S>0.35, V>0.65
2. **Motion Score:** Optical flow < threshold
3. **ROI Stability:** Area change < 3%, IoU > 0.95
4. **Flicker Analysis:** std(V) < 0.04, std(S) < 0.05

**Configuration:**
```yaml
detect:
  static_filter:
    enabled: true
    flow_threshold: 0.5
    area_change_threshold: 0.02
    iou_threshold: 0.95
    flicker_window: 10
    std_v_threshold: 0.02
    std_s_threshold: 0.02
```

**Key Methods:**
- `is_static(frame, bbox, label)`: Returns True if object is static
- `_compute_optical_flow(roi)`: Calculate motion score
- `_compute_iou(bbox1, bbox2)`: Calculate intersection over union

---

### 4. TemporalSmoother (`app/smoothing.py`)

**Purpose:** Suppress one-off false positives by requiring consistent detections.

**Algorithm:**
- Maintains sliding window of recent hits per class
- Each frame contributes 1 (hit) or 0 (miss)
- Detection confirmed when sum ≥ min_hits within window

**Configuration:**
```yaml
detect:
  temporal_window: 8        # frames
  temporal_min_hits: { fire: 3, smoke: 3 }  # hits required
```

**Example:**
```
Window: [0, 1, 1, 0, 1, 1, 1, 0]
Sum: 5 hits in 8 frames
Min hits: 3
Result: CONFIRMED ✓
```

---

### 5. NightModeDetector (`app/night_mode_detector.py`)

**Purpose:** Automatically switch to night-optimized model in low-light conditions.

**Detection Criteria:**
- Low saturation (< 0.18)
- Low brightness (< 0.30)
- High correlation between frames (> 0.985)
- Persistent for N frames

**Key Methods:**
- `is_night_mode(frame)`: Returns True if night mode detected
- `reset()`: Reset night mode state

---

### 6. API Server (`app/api.py`)

**Purpose:** REST API for detection control and configuration management.

**Initial State:**
- Detection is **disabled** by default on startup
- StreamReader waits for detection to be enabled before reading from RTP/stream
- Use `POST /enable` to start detection and stream processing

**Endpoints:**

#### Detection Control
- `GET /status` - Get detection status
- `POST /enable` - Enable detection (starts stream processing)
- `POST /disable` - Disable detection (pauses stream processing)
- `POST /reset-cooldown` - Reset cooldown timers

#### Configuration Management
- `GET /config` - View configuration (thresholds, cooldowns, alerts)
- `PUT /config` - Update configuration (runtime changes)

**Request Schema (PUT /config):**
```json
{
  "detection": {
    "confidence_threshold": {"fire": 0.5, "smoke": 0.9},
    "min_area": {"fire": 200, "smoke": 1500},
    "temporal_min_hits": {"fire": 4, "smoke": 4},
    "temporal_window": 10
  },
  "alert": {
    "cooldown_seconds": {"fire": 120, "smoke": 1800}
  }
}
```

**Interactive Documentation:**
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

---

### 7. Database (`app/database.py`)

**Purpose:** SQLite-based configuration storage and event logging.

**Tables:**

#### config
- Current configuration values
- Section/key/value structure
- Type information and descriptions

#### config_history
- Configuration change tracking
- Old/new values
- Changed by (user/api)
- Timestamps

#### detection_events
- Detection event logs
- Camera ID, label, confidence
- Bounding box, timestamp
- Alert status

#### system_metrics
- Performance metrics
- FPS, latency, memory
- Timestamps

**Key Methods:**
- `get_config(section, key)`: Retrieve configuration value
- `set_config(section, key, value, changed_by)`: Update configuration
- `log_detection(camera_id, label, confidence, bbox)`: Log detection event
- `log_metric(name, value)`: Log system metric

---

### 8. HUD System (`app/hud.py`, `app/hud_optimized.py`)

**Purpose:** Enterprise-grade heads-up display with detection tracking.

**Features:**
- **Status Bar:** FPS, active tracks, total detections, model status
- **Detection Tracking:** Unique IDs with IoU-based tracking
- **Detection Log:** Recent events in bottom-right panel
- **Alert Banner:** Professional fire alert indicators
- **Performance Optimized:**
  - Font caching
  - Pre-allocated colors
  - Single overlay layer
  - Batch rendering

**Configuration:**
```yaml
hud:
  fire_persistence_seconds: 80.0
  alert_persistence_seconds: 80.0
```

**Key Methods:**
- `draw_boxes(frame, detections)`: Draw detection boxes and labels
- `draw_enterprise_dashboard(frame)`: Draw status bar and metrics
- `update_tracking(detections)`: Update detection tracking

---

### 9. Alert System (`app/alert.py`)

**Purpose:** Send alerts via webhook and OP500 integration.

**Webhook Alert:**
```json
{
  "camera_id": "RTP-10160",
  "timestamp": "2025-11-30T00:00:00Z",
  "label": "fire",
  "confidence": 0.87,
  "bbox": [x1, y1, x2, y2],
  "size": {
    "box_area_pct": 0.012,
    "box_area_px": 8450,
    "category": "small"
  },
  "crop_base64": "optional-base64-image"
}
```

**Headers:**
- `Content-Type: application/json`
- `X-Signature: HMAC-SHA256(body, secret)`

**OP500 Integration:**
- Trigger RTP sender on detection
- Auto-close after N seconds without detection
- Register/unregister endpoints

**Configuration:**
```yaml
webhook:
  url: http://localhost:8005/alert
  hmac_secret: change-me

op500:
  enabled: false
  base_url: http://10.40.240.80:8884/api/v1/
  rtp_auto_close_seconds: 120
```

---

## Detection-RTP-OP500 State Machine

### System Lifecycle

**INITIAL State (Startup):**
```
detection_enabled = False
rtp_loopback_active = False
_rtp_active = False
_rtp_registered = False
_rtp_proc = None
```
- HUD aktif, detection disabled
- OP500 tarafında hiçbir sender yok

**Detection ENABLE edilince:**
- Detection pipeline aktif
- RTP henüz başlamaz (detection gerçekleşene kadar)

### Detection Flow

```
Detection gerçekleştiğinde:
  │
  ├─► Cooldown kontrolü
  │     └─► Cooldown aktifse → İşlem yapılmaz, RTP tetiklenmez
  │
  └─► Detection valid ise:
        │
        ├─► RTP aktif mi?
        │     │
        │     ├─► HAYIR (ilk detection):
        │     │     1. sender/add → POST /detectors/sender/add
        │     │     2. _rtp_registered = True
        │     │     3. FFmpeg process başlat
        │     │     4. _rtp_active = True
        │     │     5. OP500 trigger gönder → POST /trigger/<port>
        │     │
        │     └─► EVET (RTP zaten aktif):
        │           1. Stream süresi extend edilir
        │           2. Trigger gönderilmez!
        │
        └─► Webhook gönder
```

### Auto-Stop Sequence (120s inactivity)

```
now - last_detection_time > rtp_auto_close_seconds
  │
  └─► Auto-stop tetiklenir:
        1. FFmpeg process durdurulur
        2. OP500 sender unregister → DELETE /detectors/sender/<port>
        3. _rtp_registered = False (kritik!)
        4. _rtp_active = False
        5. _rtp_proc = None
```

### New Detection (After Auto-Stop)

```
State:
  _rtp_active = False
  _rtp_registered = False

Yeni detection geldiğinde:
  1. sender/add yapılır (tekrar register)
  2. RTP başlar
  3. OP500 trigger gönderilir
  4. Cycle yeniden başlar
```

### Critical Rules

| Kural | Açıklama |
|-------|----------|
| **Kural 1** | Cooldown süresinde RTP başlatılamaz |
| **Kural 2** | RTP aktifken tekrar sender/add yapılamaz |
| **Kural 3** | RTP aktif değilken OP500 trigger gönderilemez |
| **Kural 4** | Auto-stop sonrası `_rtp_registered = False` yapılmalı |
| **Kural 5** | sender/delete yapmadan `_rtp_registered = False` denemez |
| **Kural 6** | Detection yokken RTP başlatılamaz |
| **Kural 7** | Detection enable edilmeden pipeline başlatılamaz |

### State Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                        INITIAL                               │
│  active=False, registered=False, detection_enabled=False    │
└──────────────────────────┬──────────────────────────────────┘
                           │ POST /enable
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                    DETECTION ENABLED                         │
│  active=False, registered=False, detection_enabled=True     │
└──────────────────────────┬──────────────────────────────────┘
                           │ Valid detection (not in cooldown)
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                     RTP STARTING                             │
│  1. sender/add                                               │
│  2. FFmpeg start                                             │
│  3. OP500 trigger                                            │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                      RTP ACTIVE                              │
│  active=True, registered=True                                │
│  - New detections extend stream                              │
│  - No new triggers sent                                      │
└──────────────────────────┬──────────────────────────────────┘
                           │ 120s no detection
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                      AUTO-STOP                               │
│  1. FFmpeg stop                                              │
│  2. sender/delete                                            │
│  3. registered=False, active=False                           │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
                    Back to DETECTION ENABLED
```

---

## Detection Pipeline

### Frame Processing Flow

```
1. Frame Ingestion (StreamReader)
   ├─► FFmpeg decode (CUDA)
   └─► Queue management

2. Night Mode Detection
   ├─► Analyze saturation/brightness
   └─► Switch model if needed

3. Multi-Model Inference
   ├─► Primary model
   ├─► Night model (if night mode)
   ├─► Backup model (if configured)
   └─► Select highest confidence

4. Static Object Filter
   ├─► Color gate (HSV)
   ├─► Motion analysis (optical flow)
   ├─► ROI stability (IoU)
   └─► Flicker detection

5. Confidence & Area Filter
   ├─► Check per-class confidence threshold
   └─► Check per-class minimum area

6. Temporal Smoothing
   ├─► Add to sliding window
   ├─► Check hit count
   └─► Confirm if threshold met

7. Cooldown Check
   ├─► Check last alert time
   └─► Enforce per-class cooldown

8. Alert Dispatch
   ├─► Build payload
   ├─► Send webhook (HMAC signed)
   ├─► Trigger OP500 (if enabled)
   └─► Log to database

9. HUD Rendering
   ├─► Draw bounding boxes
   ├─► Update tracking
   ├─► Render dashboard
   └─► Display alerts
```

---

## Configuration Management

### YAML Configuration (`config.yaml`)

**Structure:**
```yaml
app:           # Application settings
  model_path: ./models/best-old.pt
  night_model_path: ./models/best-night.pt
  backup_model_path: ./models/best.pt
  device: cuda
  enable_hud: true
  imgsz: 832

ingest:        # Stream ingestion
  backend: ffmpeg
  ffmpeg: {...}

detect:        # Detection parameters
  classes: ["fire", "smoke"]
  conf: {...}
  min_area: {...}
  cooldown_seconds: {...}
  temporal_window: 8
  temporal_min_hits: {...}
  static_filter: {...}

hud:           # HUD settings
  fire_persistence_seconds: 80.0
  alert_persistence_seconds: 80.0

webhook:       # Alert webhook
  url: http://localhost:8005/alert
  hmac_secret: change-me

op500:         # OP500 integration
  enabled: false
  base_url: http://10.40.240.80:8884/api/v1/
  rtp_auto_close_seconds: 120

streams:       # Stream sources
  - camera_id: RTP-10160
    source: rtsp://admin:admin@192.168.5.190:554/main
    backend: ffmpeg
    rtp_port: 10160
    rtp_loopback_enabled: false
```

### Runtime Configuration (API)

**View Configuration:**
```bash
curl http://localhost:8000/config
```

**Update Configuration:**
```bash
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{
    "detection": {
      "confidence_threshold": {"fire": 0.5, "smoke": 0.9}
    }
  }'
```

**Note:** API changes apply to runtime immediately but are NOT persisted to `config.yaml`. Update YAML manually for persistence.

---

## Deployment

### Running the System

```bash
# Activate virtual environment
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# Run the application
python -m app.run
```

**System starts:**
- Detection pipeline
- Enterprise HUD (if enabled)
- REST API server on `http://0.0.0.0:8000`
- SQLite database (`config.db`)

### Docker Deployment

```bash
# Build image
docker build -t fire-detection .

# Run container
docker run -d \
  --gpus all \
  -p 8000:8000 \
  -v $(pwd)/config.yaml:/app/config.yaml \
  -v $(pwd)/models:/app/models \
  fire-detection
```

---

## Testing

### Unit Tests

```bash
# Test static filter
python test_static_filter.py

# Test API
python test_api.py
```

### Integration Testing

**1. Dry Run (Video File):**
```yaml
streams:
  - camera_id: test
    source: ./test-video.mp4
```

**2. Webhook Mock:**
```python
from fastapi import FastAPI
app = FastAPI()

@app.post("/alert")
async def receive_alert(payload: dict):
    print(f"Received: {payload}")
    return {"status": "ok"}
```

**3. Threshold Tuning:**
- Use control footage (no fire/smoke)
- Adjust `conf`, `min_area`, `temporal_*` to eliminate false positives
- Test with real fire footage to ensure true positives

**4. Cooldown Verification:**
- Trigger detection
- Verify no duplicate alerts within cooldown period
- Check database logs

---

## Performance Optimization

### Hardware Acceleration

**FFmpeg CUDA Decode:**
```yaml
ingest:
  ffmpeg:
    hw: cuda
```

**YOLO Inference:**
```yaml
app:
  device: cuda
```

**Expected Performance:**
- 1080p @ 25 FPS with CUDA
- 720p @ 30 FPS with CUDA
- Multi-model: ~15-20 FPS with CUDA

### HUD Optimization

**Optimized HUD (`hud_optimized.py`):**
- Font caching: Pre-compute text sizes
- Single overlay: Reduce memory allocations
- Color pre-allocation: Avoid per-frame tuple creation
- Batch rendering: Group draw operations

**Performance Gain:** ~2-3 FPS improvement

---

## Troubleshooting

### Common Issues

**1. Stream Connection Failures:**
```
ERROR: Failed to open stream
```
- Check RTSP URL and credentials
- Verify network connectivity
- Enable FFmpeg debug: `loglevel: debug`

**2. Low FPS:**
- Enable CUDA acceleration
- Reduce `imgsz` (832 → 640)
- Increase `frame_skip`
- Disable HUD for production

**3. False Positives:**
- Enable static filter
- Increase confidence thresholds
- Increase `min_area`
- Increase `temporal_min_hits`

**4. Missed Detections:**
- Decrease confidence thresholds
- Decrease `min_area`
- Decrease `temporal_min_hits`
- Check night mode model

**5. API Not Responding:**
```
curl http://localhost:8000/
```
- Check if API thread started
- Verify port 8000 not in use
- Check firewall settings

---

## Extensions & Future Work

### Planned Features
- Multi-stream support (ThreadPoolExecutor)
- Prometheus metrics export
- Model versioning system
- Configuration profiles (dev/staging/prod)
- Advanced analytics dashboard
- GPU-accelerated HUD rendering
- Cloud storage integration for crops
- Real-time streaming to web clients

### Model Management
```
models/
├── best_2025-11-30_abc123.pt      # Versioned weights
├── best-night_2025-11-30_def456.pt
└── best.pt -> best_2025-11-30_abc123.pt  # Symlink
```

### Multi-Environment Configs
```bash
python -m app.run --config config.prod.yaml
python -m app.run --config config.dev.yaml
```

---

## API Reference

### Quick Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Health check |
| GET | `/status` | Detection status |
| POST | `/enable` | Enable detection |
| POST | `/disable` | Disable detection |
| POST | `/reset-cooldown` | Reset cooldown timers |
| GET | `/config` | View configuration |
| PUT | `/config` | Update configuration |

### Interactive Documentation

- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc

---

## License & Contact

**Project:** Fire and Smoke Detection System  
**Version:** 3.0  
**Python:** 3.10+  
**CUDA:** 11.8+ (recommended)  

**Dependencies:**
- ultralytics (YOLO)
- opencv-python
- fastapi
- loguru
- pydantic
- requests

---

## Summary

This system provides enterprise-grade fire and smoke detection with:
- ✅ Multi-model YOLO inference
- ✅ Advanced filtering (static objects, temporal smoothing)
- ✅ REST API control
- ✅ SQLite configuration management
- ✅ Enterprise HUD with tracking
- ✅ OP500 integration
- ✅ HMAC-signed webhooks
- ✅ Hardware acceleration (CUDA)
- ✅ Automatic reconnection
- ✅ Production-ready deployment

**Simple. Powerful. Reliable.** 🔥
