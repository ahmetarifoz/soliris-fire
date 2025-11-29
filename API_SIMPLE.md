# Fire Detection API - Simple Guide

## 🎯 Temel Endpoint'ler

### 1. Health Check
```bash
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

### 2. Detection Status
```bash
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
```bash
POST /enable
```
**Response:**
```json
{
  "enabled": true,
  "message": "Detection enabled"
}
```

---

### 4. Disable Detection
```bash
POST /disable
```
**Response:**
```json
{
  "enabled": false,
  "message": "Detection disabled"
}
```

---

### 5. Reset Cooldown
```bash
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

---

### 6. View Configuration
```bash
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

---

## 📋 Quick Examples

### Check if detection is active
```bash
curl http://localhost:8000/status
```

### Enable detection
```bash
curl -X POST http://localhost:8000/enable
```

### Disable detection
```bash
curl -X POST http://localhost:8000/disable
```

### Reset cooldown (allow immediate re-detection)
```bash
curl -X POST http://localhost:8000/reset-cooldown
```

### View all settings
```bash
curl http://localhost:8000/config
```

---

## 🔧 Configuration

### Detection Thresholds
- **confidence_threshold**: Minimum confidence score (0.0-1.0)
  - `fire: 0.45` - Lower threshold for fire (more sensitive)
  - `smoke: 0.85` - Higher threshold for smoke (less false positives)

- **min_area**: Minimum detection area in pixels
  - `fire: 150` - Small fires detected
  - `smoke: 1000` - Only larger smoke clouds

- **temporal_min_hits**: Frames needed to confirm detection
  - `fire: 3` - Must see fire in 3 frames
  - `smoke: 3` - Must see smoke in 3 frames

- **temporal_window**: Rolling window size (frames)
  - `8` - Check last 8 frames

### Alert Settings
- **cooldown_seconds**: Time between alerts
  - `fire: 60` - Max 1 fire alert per minute
  - `smoke: 1200` - Max 1 smoke alert per 20 minutes

- **webhook_url**: Alert destination
- **camera_id**: Camera identifier

### Model Settings
- **device**: `cuda` or `cpu`
- **classes**: Detection classes
- **imgsz**: Model input size

---

## 🚀 Usage Workflow

### Normal Operation
```bash
# 1. Check status
curl http://localhost:8000/status

# 2. Enable detection if disabled
curl -X POST http://localhost:8000/enable

# 3. Monitor (detection runs automatically)
```

### Testing/Maintenance
```bash
# 1. Disable detection
curl -X POST http://localhost:8000/disable

# 2. Do maintenance...

# 3. Re-enable
curl -X POST http://localhost:8000/enable

# 4. Reset cooldown for immediate testing
curl -X POST http://localhost:8000/reset-cooldown
```

---

## 📊 Response Codes

- `200` - Success
- `503` - Detector not initialized
- `500` - Internal error

---

## 🔒 Security Note

**Configuration is read-only via API.**

To change settings:
1. Edit `config.yaml` file
2. Restart the application

This ensures:
- ✅ Configuration changes are tracked (Git)
- ✅ No accidental changes via API
- ✅ All changes require restart (consistency)

---

## 📝 Summary

**5 Essential Endpoints:**
1. `GET /status` - Check detection status
2. `POST /enable` - Turn on detection
3. `POST /disable` - Turn off detection
4. `POST /reset-cooldown` - Reset alert timers
5. `GET /config` - View all settings

**Simple. Clean. Effective.** 🎯
