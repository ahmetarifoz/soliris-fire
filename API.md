# Fire Detection API Documentation

## Base URL
```
http://localhost:8000
```

## Endpoints

### 1. Health Check
```http
GET /
```

**Response:**
```json
{
  "status": "ok",
  "service": "fire-detection-control",
  "version": "2.0",
  "endpoints": [...]
}
```

---

### 2. Get Detection Status
```http
GET /status
```

**Response:**
```json
{
  "enabled": true,
  "camera_id": "RTP-10160",
  "classes": ["fire", "smoke"],
  "last_detection": 1701234567.89,
  "time_since_detection": 45.2
}
```

---

### 3. Enable Detection
```http
POST /enable
```

**Response:**
```json
{
  "enabled": true,
  "message": "Detection enabled"
}
```

**Example:**
```bash
curl -X POST http://localhost:8000/enable
```

---

### 4. Disable Detection
```http
POST /disable
```

**Response:**
```json
{
  "enabled": false,
  "message": "Detection disabled"
}
```

**Example:**
```bash
curl -X POST http://localhost:8000/disable
```

---

### 5. Reset Cooldown Timers
```http
POST /reset-cooldown
```

**Response:**
```json
{
  "success": true,
  "message": "Cooldown timers reset",
  "classes": ["fire", "smoke"]
}
```

**Example:**
```bash
curl -X POST http://localhost:8000/reset-cooldown
```

---

### 6. Get Configuration
```http
GET /config
```

**Response:**
```json
{
  "detection": {
    "confidence_threshold": {
      "fire": 0.45,
      "smoke": 0.85
    },
    "min_area": {
      "fire": 150,
      "smoke": 1000
    },
    "temporal_min_hits": {
      "fire": 3,
      "smoke": 3
    },
    "temporal_window": 8
  },
  "alert": {
    "cooldown_seconds": {
      "fire": 60,
      "smoke": 1200
    },
    "webhook_url": "http://localhost:8005/alert",
    "camera_id": "RTP-10160"
  },
  "model": {
    "device": "cuda",
    "classes": ["fire", "smoke"],
    "imgsz": 832
  }
}
```

**Example:**
```bash
curl http://localhost:8000/config
```

---

### 7. Update Configuration
```http
PUT /config
```

**Request Body Schema:**
```json
{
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
    }
  }
}
```

**Field Definitions:**
- `detection.confidence_threshold`: Dict[str, float] - Confidence thresholds per class
- `detection.min_area`: Dict[str, int] - Minimum area per class
- `detection.temporal_min_hits`: Dict[str, int] - Temporal hits per class
- `detection.temporal_window`: int - Temporal window size
- `alert.cooldown_seconds`: Dict[str, int] - Cooldown seconds per class

**All fields are optional** - only send the fields you want to update.

**Response:**
```json
{
  "success": true,
  "message": "Configuration updated",
  "updated_fields": [
    "confidence_threshold.fire",
    "confidence_threshold.smoke",
    "min_area.fire",
    "min_area.smoke",
    "temporal_min_hits.fire",
    "temporal_min_hits.smoke",
    "temporal_window",
    "cooldown_seconds.fire",
    "cooldown_seconds.smoke"
  ],
  "note": "Changes applied to runtime. Restart required for persistence."
}
```

**Examples:**

Update only confidence thresholds:
```bash
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{
    "detection": {
      "confidence_threshold": {
        "fire": 0.5,
        "smoke": 0.9
      }
    }
  }'
```

Update only cooldown timers:
```bash
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{
    "alert": {
      "cooldown_seconds": {
        "fire": 120,
        "smoke": 1800
      }
    }
  }'
```

Update multiple settings:
```bash
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{
    "detection": {
      "confidence_threshold": {"fire": 0.5},
      "min_area": {"fire": 200},
      "temporal_window": 10
    },
    "alert": {
      "cooldown_seconds": {"fire": 120}
    }
  }'
```

---

## Configuration Parameters

### Detection Thresholds

#### `confidence_threshold`
- **Type:** `float` (0.0 - 1.0)
- **Description:** Minimum confidence score for detection
- **Default:**
  - `fire: 0.45` - Lower threshold (more sensitive)
  - `smoke: 0.85` - Higher threshold (less false positives)

#### `min_area`
- **Type:** `int` (pixels)
- **Description:** Minimum detection area
- **Default:**
  - `fire: 150` - Detect small fires
  - `smoke: 1000` - Only larger smoke clouds

#### `temporal_min_hits`
- **Type:** `int` (frames)
- **Description:** Minimum frames needed to confirm detection
- **Default:**
  - `fire: 3` - Must see fire in 3 frames
  - `smoke: 3` - Must see smoke in 3 frames

#### `temporal_window`
- **Type:** `int` (frames)
- **Description:** Rolling window size for temporal filtering
- **Default:** `8` - Check last 8 frames

### Alert Configuration

#### `cooldown_seconds`
- **Type:** `int` (seconds)
- **Description:** Minimum time between alerts for the same class
- **Default:**
  - `fire: 60` - Max 1 alert per minute
  - `smoke: 1200` - Max 1 alert per 20 minutes

#### `webhook_url`
- **Type:** `string` (URL)
- **Description:** Webhook endpoint for alerts
- **Read-only** via API (edit config.yaml to change)

#### `camera_id`
- **Type:** `string`
- **Description:** Camera identifier
- **Read-only** via API (edit config.yaml to change)

### Model Information (Read-Only)

#### `device`
- **Type:** `string`
- **Values:** `cuda` or `cpu`
- **Description:** Inference device

#### `classes`
- **Type:** `array[string]`
- **Description:** Detection classes

#### `imgsz`
- **Type:** `int`
- **Description:** Model input size

---

## Usage Workflows

### Normal Operation
```bash
# 1. Check status
curl http://localhost:8000/status

# 2. Enable detection if needed
curl -X POST http://localhost:8000/enable

# 3. Monitor (detection runs automatically)
```

### Adjust Sensitivity
```bash
# Make fire detection more sensitive (lower threshold)
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{"detection": {"confidence_threshold": {"fire": 0.3}}}'

# Make smoke detection less sensitive (higher threshold)
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{"detection": {"confidence_threshold": {"smoke": 0.9}}}'
```

### Adjust Alert Frequency
```bash
# Increase fire alert frequency (shorter cooldown)
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{"alert": {"cooldown_seconds": {"fire": 30}}}'

# Decrease smoke alert frequency (longer cooldown)
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{"alert": {"cooldown_seconds": {"smoke": 3600}}}'
```

### Testing
```bash
# 1. Lower thresholds for testing
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{
    "detection": {
      "confidence_threshold": {"fire": 0.2, "smoke": 0.5},
      "temporal_min_hits": {"fire": 1, "smoke": 1}
    },
    "alert": {
      "cooldown_seconds": {"fire": 5, "smoke": 5}
    }
  }'

# 2. Test detection...

# 3. Reset to production values
curl -X PUT http://localhost:8000/config \
  -H "Content-Type: application/json" \
  -d '{
    "detection": {
      "confidence_threshold": {"fire": 0.45, "smoke": 0.85},
      "temporal_min_hits": {"fire": 3, "smoke": 3}
    },
    "alert": {
      "cooldown_seconds": {"fire": 60, "smoke": 1200}
    }
  }'
```

---

## Response Codes

- `200 OK` - Success
- `503 Service Unavailable` - Detector not initialized
- `422 Unprocessable Entity` - Invalid request body
- `500 Internal Server Error` - Server error

---

## Notes

### Runtime vs Persistent Changes
- **Runtime:** Changes via `PUT /config` apply immediately to the running system
- **Persistent:** Changes are NOT saved to `config.yaml` automatically
- **Recommendation:** After testing, update `config.yaml` manually for persistence

### Restart Behavior
- On restart, system loads values from `config.yaml`
- Runtime changes made via API are lost
- Database tracks all config changes for audit

### Best Practices
1. **Test first:** Use API to test different thresholds
2. **Document:** Note which values work best
3. **Persist:** Update `config.yaml` with tested values
4. **Restart:** Verify changes persist after restart

---

## Interactive Documentation

FastAPI provides interactive API documentation:

- **Swagger UI:** http://localhost:8000/docs
- **ReDoc:** http://localhost:8000/redoc

These interfaces allow you to:
- View all endpoints
- Test API calls directly in browser
- See request/response schemas
- Try different parameters

---

## Examples with Python

```python
import requests

BASE_URL = "http://localhost:8000"

# Get status
response = requests.get(f"{BASE_URL}/status")
print(response.json())

# Enable detection
response = requests.post(f"{BASE_URL}/enable")
print(response.json())

# Get config
response = requests.get(f"{BASE_URL}/config")
config = response.json()
print(config)

# Update config
new_config = {
    "detection": {
        "confidence_threshold": {
            "fire": 0.5,
            "smoke": 0.9
        }
    }
}
response = requests.put(f"{BASE_URL}/config", json=new_config)
print(response.json())

# Reset cooldown
response = requests.post(f"{BASE_URL}/reset-cooldown")
print(response.json())
```

---

## Summary

**6 Essential Endpoints:**
1. `GET /status` - Detection status
2. `POST /enable` - Enable detection
3. `POST /disable` - Disable detection
4. `POST /reset-cooldown` - Reset alert timers
5. `GET /config` - View configuration
6. `PUT /config` - Update configuration

**Simple. Powerful. Flexible.** 🔥
