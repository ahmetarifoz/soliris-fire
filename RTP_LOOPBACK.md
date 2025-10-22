# RTP Loopback Otomatik Yönetim

## Amaç

RTP loopback'i akıllıca yönet:
- Detection varsa → RTP açık kalsın
- 120 saniye detection yoksa → RTP otomatik kapansın
- Yeni detection gelirse → Sadece HUD güncellensin, yeni OP500 trigger atılmasın

## Nasıl Çalışır?

### 1. İlk Detection
```
Detection → RTP loopback başlat (POST /detectors/sender/{port})
         → OP500 trigger gönder
         → last_detection_time = now
```

### 2. Sonraki Detection'lar (RTP Açıkken)
```
Detection → Sadece HUD güncelle
         → last_detection_time = now (RTP'yi canlı tut)
         → YENİ OP500 trigger ATILMAZ
```

### 3. Detection Yoksa (120 saniye)
```
Her frame → Check: (now - last_detection_time) > 120s?
         → Evet → RTP loopback kapat (DELETE /detectors/sender/{port})
```

### 4. RTP Kapandıktan Sonra Yeni Detection
```
Detection → RTP loopback tekrar başlat (POST)
         → OP500 trigger gönder
         → Döngü başa döner
```

## Konfigürasyon

### config.yaml
```yaml
op500:
  enabled: true
  base_url: http://10.40.240.80:8884/api/v1/
  rtp_auto_close_seconds: 120  # 120 saniye detection yoksa RTP kapat
```

### Parametreyi Ayarlama

**Daha hızlı kapat (60 saniye):**
```yaml
rtp_auto_close_seconds: 60
```

**Daha geç kapat (300 saniye = 5 dakika):**
```yaml
rtp_auto_close_seconds: 300
```

**Hiç kapatma (manuel kapatılana kadar açık kalsın):**
```yaml
rtp_auto_close_seconds: 999999  # Çok büyük değer
```

## API Endpoints

### GET /detectors
Aktif RTP loopback sender'ları listele.

**Request:**
```bash
curl http://localhost:8000/detectors
```

**Response:**
```json
{
  "active_senders": [
    {
      "port": 10160,
      "camera_id": "RTP-10160",
      "active": true,
      "last_detection_seconds_ago": 45.2,
      "auto_close_in_seconds": 74.8,
      "auto_close_threshold": 120
    }
  ],
  "count": 1
}
```

**Response (RTP kapalıyken):**
```json
{
  "active_senders": [],
  "count": 0
}
```

## Log Örnekleri

### İlk Detection - RTP Başlatma
```
INFO | Alert prepared for fire (conf=0.650) via day
INFO | RTP loopback started: port=10160
INFO | OP500 trigger sent: port=10160
```

### Sonraki Detection'lar - RTP Zaten Açık
```
INFO | Alert prepared for fire (conf=0.620) via day
# RTP zaten açık, yeni POST atılmaz
```

### Otomatik Kapanma
```
INFO | RTP loopback auto-close: no detection for 120s (threshold=120s)
INFO | RTP loopback stopped: port=10160
```

### RTP Kapandıktan Sonra Yeni Detection
```
INFO | Alert prepared for fire (conf=0.680) via day
INFO | RTP loopback started: port=10160
INFO | OP500 trigger sent: port=10160
```

## Akış Diyagramı

```
START
  |
  v
[Detection var mı?]
  |
  +-- Hayır --> [RTP açık mı?]
  |               |
  |               +-- Evet --> [120s geçti mi?]
  |               |             |
  |               |             +-- Evet --> [RTP KAPAT]
  |               |             |
  |               |             +-- Hayır --> [Devam]
  |               |
  |               +-- Hayır --> [Devam]
  |
  +-- Evet --> [RTP açık mı?]
                |
                +-- Hayır --> [RTP BAŞLAT]
                |             [OP500 Trigger]
                |             [last_detection_time = now]
                |
                +-- Evet --> [Sadece HUD güncelle]
                             [last_detection_time = now]
                             [YENİ trigger YOK]
```

## Avantajlar

1. **Bandwidth tasarrufu:** Detection yoksa RTP kapalı
2. **Otomatik yönetim:** Manuel müdahale gereksiz
3. **Akıllı trigger:** Gereksiz OP500 trigger'ları önlenir
4. **Sürekli monitoring:** Detection varken RTP canlı kalır

## Test Senaryoları

### Senaryo 1: Normal Ateş Detection
```
T=0s:   Detection → RTP başlat
T=10s:  Detection → RTP açık (yeni trigger yok)
T=20s:  Detection → RTP açık (yeni trigger yok)
T=30s:  Detection yok
T=150s: Detection yok (120s geçti) → RTP kapat
```

### Senaryo 2: Aralıklı Detection
```
T=0s:   Detection → RTP başlat
T=60s:  Detection yok
T=100s: Detection → RTP açık (timer reset)
T=150s: Detection yok
T=220s: Detection yok (120s geçti) → RTP kapat
```

### Senaryo 3: Sürekli Detection
```
T=0s:   Detection → RTP başlat
T=30s:  Detection → RTP açık
T=60s:  Detection → RTP açık
T=90s:  Detection → RTP açık
T=120s: Detection → RTP açık (hiç kapanmaz)
```

## Sorun Giderme

### RTP Çok Erken Kapanıyor
**Çözüm:** Threshold'u artır
```yaml
rtp_auto_close_seconds: 180  # 120 → 180
```

### RTP Hiç Kapanmıyor
**Çözüm:** Threshold'u düşür veya logları kontrol et
```yaml
rtp_auto_close_seconds: 60  # 120 → 60
```

### GET /detectors Boş Dönüyor
**Neden:** RTP kapalı (normal)
**Kontrol:**
```bash
# Log'larda "RTP loopback stopped" var mı?
grep "RTP loopback" logs.txt
```

## Özet

| Özellik | Değer |
|---------|-------|
| **Otomatik başlatma** | İlk detection'da |
| **Otomatik kapanma** | 120s detection yoksa |
| **Yeni trigger** | Sadece RTP kapalıyken |
| **HUD güncelleme** | Her detection'da |
| **API endpoint** | GET /detectors |

**Sonuç:** RTP loopback akıllıca yönetilir, gereksiz trigger'lar önlenir, bandwidth tasarrufu sağlanır.
