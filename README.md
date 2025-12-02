# Fire and Smoke Detector

Enterprise-grade real-time fire and smoke detection system with advanced HUD, REST API, and database management. Monitors RTSP streams (or any OpenCV source) using YOLO-based models with temporal filtering, static object filtering, and comprehensive configuration control.

## Features

### Detection System
- **Multi-source input**: RTSP, webcam, or file with automatic reconnect
- **Advanced filtering**: Temporal smoothing + static object filtering
- **Per-class thresholds**: Confidence, minimum area, cooldown
- **Multi-model support**: Day/night models + backup model validation
- **RTP loopback**: OP500 integration with auto-close

### Enterprise HUD
- **Clean professional design**: No emojis, enterprise-ready
- **Compact status bar**: FPS, tracks, total detections, model status
- **Detection tracking**: Unique IDs with IoU-based tracking
- **Detection log**: Bottom-right panel with recent events
- **Fire alerts**: Professional alert banner with indicators
- **Minimal footprint**: 90% more viewing area vs old design

### API & Database
- **REST API**: Control detection and view/update configuration
- **SQLite database**: Configuration storage and change tracking
- **Simple endpoints**: 6 essential API endpoints
- **Real-time updates**: Changes applied instantly to runtime
- **Interactive docs**: Swagger UI at `/docs`

### Security & Reliability
- **Webhook alerts**: HMAC-signed notifications
- **Thread-safe operations**: Safe concurrent access
- **Automatic recovery**: Stream reconnection logic
- **Production-ready**: Enterprise deployment capable

## Getting Started

### Prerequisites
- Python 3.10 or newer
- CUDA-capable GPU (recommended)
- FFmpeg with CUDA support (optional)

### Installation

1. **Create virtual environment**:
   ```bash
   python -m venv venv
   source venv/bin/activate  # Linux/Mac
   venv\Scripts\activate     # Windows
   ```

2. **Install dependencies**:
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

3. **Setup models**:
   - Place YOLO weights in `models/` directory
   - Supported formats: `.pt`, `.onnx`, `.engine`
   - Example: `models/best-old.pt`, `models/best-night.pt`

4. **Configure system**:
   - Edit `config.yaml` with your settings
   - Update stream sources, thresholds, webhook URL
   - Configure API host/port if needed

5. **Run the system**:
   ```bash
   python -m app.run
   ```

   The system will start:
   - REST API server on `http://0.0.0.0:8000`
   - SQLite database (`config.db`)
   - **Note:** Detection is disabled by default. Stream processing will not start until detection is enabled via API.

6. **Enable detection**:
   ```bash
   curl -X POST http://localhost:8000/enable
   ```
   
   Once enabled:
   - StreamReader starts reading from RTP/stream
   - Detection pipeline begins processing
   - Enterprise HUD displays (if enabled)

### Quick Test

```bash
# Check API status
curl http://localhost:8000/

# View detection status
curl http://localhost:8000/status

# View configuration
curl http://localhost:8000/config

# Enable/disable detection
curl -X POST http://localhost:8000/enable
curl -X POST http://localhost:8000/disable

# Update configuration
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{"detection": {"confidence_threshold": {"fire": 0.5}}}'
```

## Configuration

### YAML Configuration (`config.yaml`)

#### App Settings
- `app.model_path`: Primary YOLO model path
- `app.night_model_path`: Night mode model (optional)
- `app.backup_model_path`: Backup validation model (optional)
- `app.device`: `cuda` or `cpu`
- `app.enable_hud`: Enable enterprise HUD display
- `app.imgsz`: Model inference size (640, 832, 1280, etc.)
- `app.enhance_quality`: Image enhancement (`off`, `fast`, `full`)

#### Detection Settings
- `detect.classes`: Detection classes (e.g., `["fire", "smoke"]`)
- `detect.conf`: Per-class confidence thresholds
- `detect.min_area`: Minimum detection area in pixels
- `detect.cooldown_seconds`: Alert cooldown per class
- `detect.temporal_window`: Temporal smoothing window size
- `detect.temporal_min_hits`: Required hits in temporal window
- `detect.frame_skip`: Frame skip factor (0 = process all)
- `detect.static_filter`: Static object filtering settings

#### HUD Settings
- `hud.fire_persistence_seconds`: Fire box persistence duration
- `hud.alert_persistence_seconds`: Alert banner persistence

#### Webhook & OP500
- `webhook.url`: Alert destination URL
- `webhook.hmac_secret`: HMAC signature secret
- `op500.enabled`: Enable OP500 integration
- `op500.base_url`: OP500 API base URL
- `op500.rtp_auto_close_seconds`: RTP auto-close timeout

#### Streams
- `streams[].camera_id`: Camera identifier
- `streams[].source`: RTSP URL, file path, or `webcam:0`
- `streams[].rtp_port`: RTP port for OP500
- `streams[].rtp_loopback_enabled`: Enable RTP loopback

### API Configuration

Configuration can be viewed and updated via REST API:

```bash
# View all configuration
curl http://localhost:8000/config

# Update fire confidence threshold
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{"detection": {"confidence_threshold": {"fire": 0.50}}}'

# Update minimum area
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{"detection": {"min_area": {"fire": 200}}}'

# Update cooldown timers
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{"alert": {"cooldown_seconds": {"fire": 120}}}'

# Update multiple settings at once
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{
    "detection": {
      "confidence_threshold": {"fire": 0.5, "smoke": 0.9},
      "temporal_window": 10
    },
    "alert": {
      "cooldown_seconds": {"fire": 120}
    }
  }'
```

**Note:** API changes apply to runtime immediately but are not persisted to `config.yaml`. 
Update `config.yaml` manually for persistent changes.

See `API.md` for complete API reference.

## Repository Layout

```
app/
├── api.py              # REST API server (FastAPI)
├── database.py         # SQLite database management
├── detection.py        # Detection pipeline with multi-model support
├── hud.py              # Enterprise HUD with tracking
├── stream.py           # Stream reader (FFmpeg/OpenCV)
├── config.py           # Configuration management
├── alert.py            # Webhook alerts
├── filters.py          # Detection filters
├── static_filter.py    # Static object filtering
├── smoothing.py        # Temporal smoothing
└── run.py              # Main application entry point

models/                 # YOLO model weights (.pt, .onnx, .engine)
config.yaml             # Main configuration file
config.db               # SQLite database (auto-created)
requirements.txt        # Python dependencies

# Documentation
README.md               # This file
API.md                  # Complete API reference
CLEAN_HUD_DESIGN.md     # HUD design documentation
HUD_OPTIMIZATION_REPORT.md  # HUD performance optimization
```

## API Endpoints

The API provides 6 essential endpoints for detection control and configuration:

### Detection Control
- `GET /status` - Get detection status
- `POST /enable` - Enable detection
- `POST /disable` - Disable detection
- `POST /reset-cooldown` - Reset cooldown timers

### Configuration
- `GET /config` - View configuration (thresholds, cooldowns, alerts, model info)
- `PUT /config` - Update configuration (detection thresholds, alert settings)

### Interactive Documentation
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

See `API.md` for detailed endpoint documentation and examples.

## Database

### SQLite Tables

- **config**: Current configuration values
- **config_history**: Configuration change tracking
- **detection_events**: Detection event logs
- **system_metrics**: Performance metrics (FPS, etc.)

### Querying Database

```bash
# View configuration
sqlite3 config.db "SELECT * FROM config;"

# View recent detections
sqlite3 config.db "SELECT * FROM detection_events ORDER BY timestamp DESC LIMIT 10;"

# View configuration changes
sqlite3 config.db "SELECT * FROM config_history ORDER BY changed_at DESC LIMIT 10;"
```

## Enterprise HUD

### Features
- **Top status bar**: FPS, active tracks, total detections, model status
- **Detection tracking**: Unique IDs with frame count
- **Detection log**: Recent detections with timestamps
- **Fire alerts**: Professional alert banner
- **Minimal design**: Clean, no emojis, enterprise-ready

### Layout
```
┌────────────────────────────────────────────────────┐
│ FPS: 25.3 | TRACKS: 2 | TOTAL: 15 | MODEL: ACTIVE │
├────────────────────────────────────────────────────┤
│                                                    │
│  ID:001 | FIRE | 0.95                             │
│  ╔════════════╗                                   │
│  ║  Detection ║                                   │
│  ╚════════════╝                                   │
│                                  ┌──────────────┐ │
│                                  │ DETECTION LOG│ │
│                                  │ ID:015 FIRE  │ │
│                                  └──────────────┘ │
└────────────────────────────────────────────────────┘
```

See `CLEAN_HUD_DESIGN.md` for detailed HUD documentation.

## Monitoring

### Real-time Monitoring

```bash
# Watch detection status
watch -n 1 'curl -s http://10.40.240.79:8000/detection/status | jq'

# Monitor recent detections
watch -n 5 'curl -s "http://10.40.240.79:8000/events/detections?limit=5" | jq'

# System statistics
watch -n 10 'curl -s http://10.40.240.79:8000/system/stats | jq'
```

### Log Files

```bash
# Application logs
tail -f logs/app.log

# Detection events (database)
sqlite3 config.db "SELECT * FROM detection_events ORDER BY timestamp DESC LIMIT 20;"
```

## Development

### Testing
- `test.py`: Quick YOLO prediction utility
- Test detection thresholds via API
- Monitor logs for debugging

### Adding Features
1. Update configuration schema in `app/config.py`
2. Add API endpoints in `app/api.py`
3. Update database schema in `app/database.py` if needed
4. Document changes in API_DOCUMENTATION.md

### Best Practices
- Use API for configuration changes
- Save important configs to YAML
- Monitor database size periodically
- Backup `config.db` regularly
- Test changes in development first

## Troubleshooting

### API Not Responding
```bash
# Check if API is running
curl http://10.40.240.79:8000/

# Check process
ps aux | grep "python -m app.run"
```

### Detection Not Working
```bash
# Check detection status
curl http://10.40.240.79:8000/detection/status

# Enable detection
curl -X POST http://10.40.240.79:8000/detection/enable

# Reset cooldown
curl -X POST http://10.40.240.79:8000/detection/reset-cooldown
```

### Database Issues
```bash
# Check database file
ls -lh config.db

# Verify database integrity
sqlite3 config.db "PRAGMA integrity_check;"

# Backup database
cp config.db config.db.backup
```

## Documentation

- **README.md** (this file): Overview and quick start
- **API_DOCUMENTATION.md**: Complete API reference with examples
- **API_README.md**: API quick start guide
- **CLEAN_HUD_DESIGN.md**: Enterprise HUD design documentation
- **config.yaml**: Configuration file with inline comments

## Support

For issues or questions:
1. Check logs: `tail -f logs/app.log`
2. Verify configuration: `curl http://10.40.240.79:8000/config`
3. Check system stats: `curl http://10.40.240.79:8000/system/stats`
4. Review documentation in `API_DOCUMENTATION.md`

## License

Add a license file (for example, MIT) before publishing the repository.
