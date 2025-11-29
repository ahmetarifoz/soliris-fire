# API & Database System - Quick Start

## Overview
Complete API and database system for fire detection configuration management.

## Features

### ✅ Configuration Management
- **Read/Write** all settings via API
- **Database storage** (SQLite)
- **Change history** tracking
- **YAML sync** (save/reload)

### ✅ Detection Control
- Enable/disable detection
- Update thresholds in real-time
- Reset cooldown timers
- Monitor RTP status

### ✅ Event Logging
- Detection events history
- System metrics tracking
- FPS monitoring
- Query and filter events

### ✅ Enterprise Features
- Thread-safe operations
- Automatic initialization
- Change auditing
- RESTful API

---

## Quick Start

### 1. Start the System
```bash
python -m app.run
```

The API server will start automatically on `http://10.40.240.79:8000`

### 2. Check API Status
```bash
curl http://10.40.240.79:8000/
```

Response:
```json
{
  "status": "ok",
  "service": "fire-detection-control",
  "version": "2.0"
}
```

### 3. View Current Configuration
```bash
curl http://10.40.240.79:8000/config
```

### 4. Update Fire Confidence
```bash
curl -X PUT http://10.40.240.79:8000/detection/config \
  -H "Content-Type: application/json" \
  -d '{"conf": {"fire": 0.50}}'
```

### 5. View Detection Events
```bash
curl http://10.40.240.79:8000/events/detections?limit=10
```

---

## Common Operations

### Enable/Disable Detection
```bash
# Enable
curl -X POST http://10.40.240.79:8000/detection/enable

# Disable
curl -X POST http://10.40.240.79:8000/detection/disable
```

### Update Detection Thresholds
```bash
curl -X PUT http://10.40.240.79:8000/detection/config \
  -H "Content-Type: application/json" \
  -d '{
    "conf": {"fire": 0.50, "smoke": 0.80},
    "min_area": {"fire": 200},
    "cooldown_seconds": {"fire": 30}
  }'
```

### Update App Settings
```bash
curl -X PUT http://10.40.240.79:8000/app/config \
  -H "Content-Type: application/json" \
  -d '{
    "enable_hud": true,
    "imgsz": 1280,
    "enhance_quality": "fast"
  }'
```

### Save Configuration to YAML
```bash
curl -X POST http://10.40.240.79:8000/system/save-config
```

### View Configuration History
```bash
curl "http://10.40.240.79:8000/config/history?section=detect&limit=20"
```

### Get System Statistics
```bash
curl http://10.40.240.79:8000/system/stats
```

---

## Database

### Location
`config.db` (SQLite file in project root)

### Tables
- **config**: Current configuration values
- **config_history**: Change history
- **detection_events**: Detection logs
- **system_metrics**: Performance metrics

### Viewing Database
```bash
# Using sqlite3 command line
sqlite3 config.db

# View config
SELECT * FROM config;

# View recent detections
SELECT * FROM detection_events ORDER BY timestamp DESC LIMIT 10;

# View config changes
SELECT * FROM config_history ORDER BY changed_at DESC LIMIT 10;
```

---

## API Endpoints Summary

### Detection Control
- `GET /detection/status` - Get status
- `POST /detection/enable` - Enable
- `POST /detection/disable` - Disable
- `POST /detection/reset-cooldown` - Reset timers
- `GET /detectors` - List active detectors

### Configuration
- `GET /config` - Get all config
- `GET /config/{section}` - Get section
- `GET /config/{section}/{key}` - Get value
- `POST /config` - Update value
- `DELETE /config/{section}/{key}` - Delete value
- `GET /config/history` - Get history

### Detection Config
- `GET /detection/config` - Get detection config
- `PUT /detection/config` - Update detection config

### App Config
- `GET /app/config` - Get app config
- `PUT /app/config` - Update app config

### Events
- `GET /events/detections` - Get detection events
- `GET /events/metrics` - Get system metrics

### System
- `POST /system/save-config` - Save to YAML
- `POST /system/reload-config` - Reload from YAML
- `GET /system/stats` - Get statistics

---

## Configuration Examples

### Fire Detection Sensitivity
```bash
# More sensitive (lower threshold)
curl -X PUT http://10.40.240.79:8000/detection/config \
  -H "Content-Type: application/json" \
  -d '{"conf": {"fire": 0.40}}'

# Less sensitive (higher threshold)
curl -X PUT http://10.40.240.79:8000/detection/config \
  -H "Content-Type: application/json" \
  -d '{"conf": {"fire": 0.60}}'
```

### Minimum Detection Area
```bash
# Smaller objects
curl -X PUT http://10.40.240.79:8000/detection/config \
  -H "Content-Type: application/json" \
  -d '{"min_area": {"fire": 100}}'

# Larger objects only
curl -X PUT http://10.40.240.79:8000/detection/config \
  -H "Content-Type: application/json" \
  -d '{"min_area": {"fire": 500}}'
```

### Alert Cooldown
```bash
# Faster alerts (30 seconds)
curl -X PUT http://10.40.240.79:8000/detection/config \
  -H "Content-Type: application/json" \
  -d '{"cooldown_seconds": {"fire": 30}}'

# Slower alerts (120 seconds)
curl -X PUT http://10.40.240.79:8000/detection/config \
  -H "Content-Type: application/json" \
  -d '{"cooldown_seconds": {"fire": 120}}'
```

---

## Monitoring

### Real-time Detection Status
```bash
watch -n 1 'curl -s http://10.40.240.79:8000/detection/status | jq'
```

### Recent Detections
```bash
watch -n 5 'curl -s "http://10.40.240.79:8000/events/detections?limit=5" | jq'
```

### System Stats
```bash
watch -n 10 'curl -s http://10.40.240.79:8000/system/stats | jq'
```

---

## Integration Examples

### Python Script
```python
import requests
import time

BASE_URL = "http://10.40.240.79:8000"

# Monitor detections
while True:
    response = requests.get(f"{BASE_URL}/events/detections?limit=1")
    events = response.json()
    
    if events:
        latest = events[0]
        print(f"Detection: {latest['label']} at {latest['timestamp']}")
    
    time.sleep(5)
```

### Web Dashboard
```javascript
// Fetch and display current config
async function loadConfig() {
  const response = await fetch('http://10.40.240.79:8000/config');
  const config = await response.json();
  console.log('Current config:', config);
}

// Update fire threshold
async function updateFireThreshold(value) {
  const response = await fetch('http://10.40.240.79:8000/detection/config', {
    method: 'PUT',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({conf: {fire: value}})
  });
  const result = await response.json();
  console.log('Updated:', result);
}
```

---

## Troubleshooting

### API Not Responding
```bash
# Check if API is running
curl http://10.40.240.79:8000/

# Check logs
tail -f logs/app.log
```

### Database Locked
```bash
# Close all connections
pkill -f "python -m app.run"

# Restart system
python -m app.run
```

### Configuration Not Saving
```bash
# Check database permissions
ls -l config.db

# Manually save to YAML
curl -X POST http://10.40.240.79:8000/system/save-config
```

---

## Best Practices

### 1. Configuration Changes
- Test changes in development first
- Document changes in `changed_by` field
- Save to YAML after important changes
- Monitor system after changes

### 2. Database Maintenance
- Backup `config.db` regularly
- Clean old events periodically
- Monitor database size

### 3. API Usage
- Use appropriate HTTP methods (GET, POST, PUT, DELETE)
- Handle errors gracefully
- Implement retry logic for critical operations
- Use query parameters for filtering

### 4. Security
- Restrict API access via firewall
- Use HTTPS in production
- Implement authentication (future)
- Audit configuration changes

---

## Files

- `app/api.py` - API server implementation
- `app/database.py` - Database management
- `config.db` - SQLite database (auto-created)
- `config.yaml` - YAML configuration file
- `API_DOCUMENTATION.md` - Complete API reference

---

## Support

For detailed API documentation, see `API_DOCUMENTATION.md`

For issues or questions, check the logs:
```bash
tail -f logs/app.log
```
