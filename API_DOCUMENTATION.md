# Fire Detection API Documentation

## Overview
Comprehensive REST API for controlling and configuring the fire detection system with SQLite database backend.

**Base URL**: `http://10.40.240.79:8000`  
**Version**: 2.0

## Features
- ✅ Detection control (enable/disable)
- ✅ Configuration management (all settings)
- ✅ Database storage (SQLite)
- ✅ Event logging (detections, metrics)
- ✅ Configuration history tracking
- ✅ Real-time system stats

---

## Endpoints

### Health Check

#### `GET /`
Health check and API information.

**Response**:
```json
{
  "status": "ok",
  "service": "fire-detection-control",
  "version": "2.0",
  "features": [
    "detection_control",
    "config_management",
    "database_storage",
    "event_logging",
    "metrics_tracking"
  ]
}
```

---

## Detection Control

### Get Detection Status
#### `GET /detection/status`
Get current detection system status.

**Response**:
```json
{
  "enabled": true,
  "camera_id": "RTP-10160",
  "classes": ["fire", "smoke"],
  "rtp_active": false,
  "last_detection": 1701234567.89,
  "time_since_detection": 12.5
}
```

### Enable Detection
#### `POST /detection/enable`
Enable fire detection.

**Response**:
```json
{
  "enabled": true,
  "message": "Detection enabled successfully"
}
```

### Disable Detection
#### `POST /detection/disable`
Disable fire detection.

**Response**:
```json
{
  "enabled": false,
  "message": "Detection disabled successfully"
}
```

### Reset Cooldown
#### `POST /detection/reset-cooldown`
Reset all cooldown timers to allow immediate detection.

**Response**:
```json
{
  "success": true,
  "message": "All cooldown timers reset successfully",
  "classes_reset": ["fire", "smoke"]
}
```

### Get Active Detectors
#### `GET /detectors`
Get list of active RTP loopback senders.

**Response**:
```json
{
  "active_senders": [
    {
      "port": 10160,
      "camera_id": "RTP-10160",
      "active": true,
      "last_detection_seconds_ago": 5.2,
      "auto_close_in_seconds": 114.8,
      "auto_close_threshold": 120
    }
  ],
  "count": 1
}
```

---

## Detection Configuration

### Get Detection Config
#### `GET /detection/config`
Get current detection configuration.

**Response**:
```json
{
  "conf": {
    "fire": 0.45,
    "smoke": 0.85
  },
  "min_area": {
    "fire": 150,
    "smoke": 1000
  },
  "cooldown_seconds": {
    "fire": 60,
    "smoke": 1200
  },
  "temporal_min_hits": {
    "fire": 3,
    "smoke": 3
  },
  "temporal_window": 8
}
```

### Update Detection Config
#### `PUT /detection/config`
Update detection configuration.

**Request Body**:
```json
{
  "conf": {
    "fire": 0.50,
    "smoke": 0.80
  },
  "min_area": {
    "fire": 200
  },
  "cooldown_seconds": {
    "fire": 30
  },
  "temporal_min_hits": {
    "fire": 2
  },
  "temporal_window": 10,
  "frame_skip": 1
}
```

**Response**:
```json
{
  "success": true,
  "message": "Detection configuration updated",
  "updated_fields": [
    "conf.fire",
    "conf.smoke",
    "min_area.fire",
    "cooldown.fire",
    "temporal_min_hits.fire",
    "temporal_window"
  ]
}
```

---

## App Configuration

### Get App Config
#### `GET /app/config`
Get current app configuration.

**Response**:
```json
{
  "model_path": "./models/best-old.pt",
  "device": "cuda",
  "enable_hud": true,
  "imgsz": 832,
  "enhance_quality": "off"
}
```

### Update App Config
#### `PUT /app/config`
Update app configuration.

**Request Body**:
```json
{
  "device": "cuda",
  "enable_hud": true,
  "imgsz": 1280,
  "enhance_quality": "fast"
}
```

**Response**:
```json
{
  "success": true,
  "message": "App configuration updated",
  "updated_fields": ["device", "enable_hud", "imgsz", "enhance_quality"],
  "note": "Some changes require restart to take effect"
}
```

---

## General Configuration Management

### Get All Configuration
#### `GET /config`
Get all configuration values grouped by section.

**Response**:
```json
{
  "app": {
    "model_path": "./models/best-old.pt",
    "device": "cuda",
    "enable_hud": true
  },
  "detect": {
    "conf_fire": 0.45,
    "conf_smoke": 0.85,
    "min_area_fire": 150
  },
  "webhook": {
    "url": "http://localhost:8005/alert"
  }
}
```

### Get Configuration Section
#### `GET /config/{section}`
Get all configuration values in a specific section.

**Example**: `GET /config/detect`

**Response**:
```json
{
  "conf_fire": 0.45,
  "conf_smoke": 0.85,
  "min_area_fire": 150,
  "min_area_smoke": 1000,
  "cooldown_fire": 60,
  "cooldown_smoke": 1200
}
```

### Get Configuration Value
#### `GET /config/{section}/{key}`
Get specific configuration value.

**Example**: `GET /config/detect/conf_fire`

**Response**:
```json
{
  "section": "detect",
  "key": "conf_fire",
  "value": 0.45
}
```

### Update Configuration
#### `POST /config`
Update any configuration value.

**Request Body**:
```json
{
  "section": "detect",
  "key": "conf_fire",
  "value": 0.50,
  "changed_by": "admin"
}
```

**Response**:
```json
{
  "success": true,
  "message": "Configuration updated: detect.conf_fire",
  "value": 0.50
}
```

### Delete Configuration
#### `DELETE /config/{section}/{key}?changed_by=admin`
Delete configuration value.

**Response**:
```json
{
  "success": true,
  "message": "Configuration deleted: detect.conf_fire"
}
```

### Get Configuration History
#### `GET /config/history?section=detect&key=conf_fire&limit=50`
Get configuration change history.

**Query Parameters**:
- `section` (optional): Filter by section
- `key` (optional): Filter by key
- `limit` (optional): Max results (default: 100, max: 1000)

**Response**:
```json
[
  {
    "id": 123,
    "section": "detect",
    "key": "conf_fire",
    "old_value": "0.45",
    "new_value": "0.50",
    "changed_by": "admin",
    "changed_at": "2024-11-29 20:15:30"
  },
  {
    "id": 122,
    "section": "detect",
    "key": "conf_fire",
    "old_value": "0.40",
    "new_value": "0.45",
    "changed_by": "api",
    "changed_at": "2024-11-29 19:30:15"
  }
]
```

---

## Event Logging

### Get Detection Events
#### `GET /events/detections?camera_id=RTP-10160&label=fire&limit=100`
Get detection event history.

**Query Parameters**:
- `camera_id` (optional): Filter by camera
- `label` (optional): Filter by label (fire/smoke)
- `limit` (optional): Max results (default: 100, max: 1000)

**Response**:
```json
[
  {
    "id": 456,
    "camera_id": "RTP-10160",
    "label": "fire",
    "confidence": 0.95,
    "bbox": [100, 200, 300, 400],
    "timestamp": "2024-11-29 20:30:45"
  },
  {
    "id": 455,
    "camera_id": "RTP-10160",
    "label": "smoke",
    "confidence": 0.87,
    "bbox": [150, 250, 350, 450],
    "timestamp": "2024-11-29 20:28:30"
  }
]
```

### Get System Metrics
#### `GET /events/metrics?metric_name=fps&limit=100`
Get system metrics history.

**Query Parameters**:
- `metric_name` (optional): Filter by metric name
- `limit` (optional): Max results (default: 100, max: 1000)

**Response**:
```json
[
  {
    "id": 789,
    "metric_name": "fps",
    "metric_value": 25.3,
    "timestamp": "2024-11-29 20:35:00"
  },
  {
    "id": 788,
    "metric_name": "fps",
    "metric_value": 24.8,
    "timestamp": "2024-11-29 20:34:50"
  }
]
```

---

## System Management

### Save Configuration to YAML
#### `POST /system/save-config`
Save current database configuration to YAML file.

**Response**:
```json
{
  "success": true,
  "message": "Configuration saved to config.yaml",
  "path": "config.yaml"
}
```

### Reload Configuration from YAML
#### `POST /system/reload-config`
Reload configuration from YAML file into database.

**Response**:
```json
{
  "success": true,
  "message": "Configuration reloaded from config.yaml",
  "note": "Restart required for some changes to take effect"
}
```

### Get System Statistics
#### `GET /system/stats`
Get system statistics and status.

**Response**:
```json
{
  "config_entries": 45,
  "detection_events": 1234,
  "config_changes": 89,
  "detector": {
    "enabled": true,
    "camera_id": "RTP-10160",
    "classes": ["fire", "smoke"],
    "rtp_active": false
  }
}
```

---

## Database Schema

### Tables

#### `config`
Stores configuration values.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| section | TEXT | Config section (app, detect, etc.) |
| key | TEXT | Config key |
| value | TEXT | JSON-encoded value |
| value_type | TEXT | Type of value |
| description | TEXT | Optional description |
| updated_at | TIMESTAMP | Last update time |

#### `config_history`
Tracks configuration changes.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| section | TEXT | Config section |
| key | TEXT | Config key |
| old_value | TEXT | Previous value |
| new_value | TEXT | New value |
| changed_by | TEXT | Who made the change |
| changed_at | TIMESTAMP | Change time |

#### `detection_events`
Logs detection events.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| camera_id | TEXT | Camera identifier |
| label | TEXT | Detection label (fire/smoke) |
| confidence | REAL | Confidence score |
| bbox | TEXT | JSON-encoded bounding box |
| timestamp | TIMESTAMP | Detection time |

#### `system_metrics`
Logs system metrics.

| Column | Type | Description |
|--------|------|-------------|
| id | INTEGER | Primary key |
| metric_name | TEXT | Metric name (fps, etc.) |
| metric_value | REAL | Metric value |
| timestamp | TIMESTAMP | Measurement time |

---

## Usage Examples

### Python
```python
import requests

BASE_URL = "http://10.40.240.79:8000"

# Enable detection
response = requests.post(f"{BASE_URL}/detection/enable")
print(response.json())

# Update fire confidence threshold
response = requests.put(f"{BASE_URL}/detection/config", json={
    "conf": {"fire": 0.50}
})
print(response.json())

# Get detection events
response = requests.get(f"{BASE_URL}/events/detections?label=fire&limit=10")
print(response.json())
```

### cURL
```bash
# Get detection status
curl http://10.40.240.79:8000/detection/status

# Update configuration
curl -X POST http://10.40.240.79:8000/config \
  -H "Content-Type: application/json" \
  -d '{
    "section": "detect",
    "key": "conf_fire",
    "value": 0.50,
    "changed_by": "admin"
  }'

# Get configuration history
curl "http://10.40.240.79:8000/config/history?section=detect&limit=20"
```

### JavaScript
```javascript
const BASE_URL = "http://10.40.240.79:8000";

// Enable detection
fetch(`${BASE_URL}/detection/enable`, {
  method: 'POST'
})
  .then(res => res.json())
  .then(data => console.log(data));

// Update detection config
fetch(`${BASE_URL}/detection/config`, {
  method: 'PUT',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({
    conf: {fire: 0.50},
    min_area: {fire: 200}
  })
})
  .then(res => res.json())
  .then(data => console.log(data));
```

---

## Error Responses

### 404 Not Found
```json
{
  "detail": "Config 'detect.invalid_key' not found"
}
```

### 500 Internal Server Error
```json
{
  "detail": "Database connection error"
}
```

### 503 Service Unavailable
```json
{
  "detail": "Detector not initialized"
}
```

---

## Notes

- All timestamps are in UTC
- Configuration changes are logged in `config_history` table
- Detection events are logged in `detection_events` table
- Some configuration changes require system restart
- Database file: `config.db` (SQLite)
- Thread-safe database operations
- Automatic database initialization from YAML on startup
