# Detection Control API - Kullanım Kılavuzu

## Genel Bakış

Fire Detection sistemi artık dışarıdan HTTP API ile kontrol edilebiliyor. Detection varsayılan olarak **KAPALI** başlar ve API üzerinden aktif edilmelidir.

API Server: `http://localhost:8000` (veya sunucu IP'si)

## Endpoint'ler

### 1. Health Check
```bash
GET http://localhost:8000/
```

**Yanıt:**
```json
{
  "status": "ok",
  "service": "fire-detection-control"
}
```

---

### 2. Detection Durumunu Sorgula
```bash
GET http://localhost:8000/detection/status
```

**Yanıt:**
```json
{
  "enabled": false,
  "camera_id": "camera_01"
}
```

---

### 3. Detection'ı Aktif Et
```bash
POST http://localhost:8000/detection/enable
```

**Yanıt:**
```json
{
  "enabled": true,
  "message": "Detection enabled successfully"
}
```

---

### 4. Detection'ı Pasif Et
```bash
POST http://localhost:8000/detection/disable
```

**Yanıt:**
```json
{
  "enabled": false,
  "message": "Detection disabled successfully"
}
```

---

### 5. Cooldown Timer'larını Sıfırla
```bash
POST http://localhost:8000/detection/reset-cooldown
```

**Yanıt:**
```json
{
  "success": true,
  "message": "All cooldown timers reset successfully",
  "classes_reset": ["fire", "smoke"]
}
```

**Açıklama:** Bu endpoint tüm sınıflar (fire, smoke) için cooldown timer'larını sıfırlar. Böylece bir sonraki detection hemen alarm verebilir. Cooldown süresi dolmadan test yapmak veya acil durumda yeniden alarm almak için kullanılır.

---

## Kullanım Örnekleri

### PowerShell
```powershell
# Detection'ı aktif et
Invoke-RestMethod -Uri "http://localhost:8000/detection/enable" -Method POST

# Detection'ı pasif et
Invoke-RestMethod -Uri "http://localhost:8000/detection/disable" -Method POST

# Cooldown'ları sıfırla
Invoke-RestMethod -Uri "http://localhost:8000/detection/reset-cooldown" -Method POST

# Durumu kontrol et
Invoke-RestMethod -Uri "http://localhost:8000/detection/status" -Method GET
```

### cURL (Windows)
```bash
# Detection'ı aktif et
curl -X POST http://localhost:8000/detection/enable

# Detection'ı pasif et
curl -X POST http://localhost:8000/detection/disable

# Cooldown'ları sıfırla
curl -X POST http://localhost:8000/detection/reset-cooldown

# Durumu kontrol et
curl http://localhost:8000/detection/status
```

### Python
```python
import requests

BASE_URL = "http://localhost:8000"

# Detection'ı aktif et
response = requests.post(f"{BASE_URL}/detection/enable")
print(response.json())

# Detection'ı pasif et
response = requests.post(f"{BASE_URL}/detection/disable")
print(response.json())

# Cooldown'ları sıfırla
response = requests.post(f"{BASE_URL}/detection/reset-cooldown")
print(response.json())

# Durumu kontrol et
response = requests.get(f"{BASE_URL}/detection/status")
print(response.json())
```

### JavaScript/Node.js
```javascript
const BASE_URL = "http://localhost:8000";

// Detection'ı aktif et
fetch(`${BASE_URL}/detection/enable`, { method: 'POST' })
  .then(res => res.json())
  .then(data => console.log(data));

// Detection'ı pasif et
fetch(`${BASE_URL}/detection/disable`, { method: 'POST' })
  .then(res => res.json())
  .then(data => console.log(data));

// Cooldown'ları sıfırla
fetch(`${BASE_URL}/detection/reset-cooldown`, { method: 'POST' })
  .then(res => res.json())
  .then(data => console.log(data));

// Durumu kontrol et
fetch(`${BASE_URL}/detection/status`)
  .then(res => res.json())
  .then(data => console.log(data));
```

---

## Önemli Notlar

1. **Varsayılan Durum**: Sistem başladığında detection **KAPALI**dır. Mutlaka `/detection/enable` endpoint'ine istek atılmalıdır.

2. **OP500 Delay Sorunu Çözüldü**: `send_op500_trigger` fonksiyonundaki delay artık background task olarak çalışıyor ve sistemi dondurmuyor.

3. **Thread Safety**: API server ayrı bir daemon thread'de çalışıyor, ana detection loop'u etkilemiyor.

4. **Logging**: Tüm API işlemleri loglanıyor. Detection aktif/pasif durumu değiştiğinde log'larda görünecektir.

---

## Hata Durumları

### 503 Service Unavailable
Detector henüz başlatılmamış. Sistem tamamen başlayana kadar bekleyin.

```json
{
  "detail": "Detector not initialized"
}
```

---

## API Dokümantasyonu (Swagger)

Sistem çalışırken otomatik API dokümantasyonuna erişebilirsiniz:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI JSON**: http://localhost:8000/openapi.json
