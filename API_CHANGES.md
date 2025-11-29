# API Configuration Changes

## Summary

API artık **sadece okuma (read-only)** modunda çalışıyor. Tüm configuration değiştirme endpoint'leri kaldırıldı.

## Removed Endpoints (Kaldırılan)

### ❌ Configuration Modification
- `PUT /detection/config` - Detection ayarlarını değiştirme
- `PUT /app/config` - App ayarlarını değiştirme
- `POST /config` - Genel config değiştirme
- `DELETE /config/{section}/{key}` - Config silme
- `POST /system/save-config` - Config'i YAML'a kaydetme
- `POST /system/reload-config` - YAML'dan config yükleme

## Available Endpoints (Mevcut)

### ✅ Detection Control
- `GET /detection/status` - Detection durumunu görüntüle
- `POST /detection/enable` - Detection'ı aktifleştir
- `POST /detection/disable` - Detection'ı devre dışı bırak
- `POST /detection/reset-cooldown/{label}` - Cooldown sıfırla

### ✅ Configuration Viewing (Read-Only)
- `GET /config` - Tüm config'i görüntüle
- `GET /config/{section}` - Belirli section'ı görüntüle
- `GET /config/{section}/{key}` - Belirli değeri görüntüle
- `GET /config/history` - Config değişiklik geçmişi
- `GET /detection/config` - Detection config'i görüntüle
- `GET /app/config` - App config'i görüntüle

### ✅ Event Logging
- `GET /events/detections` - Detection olayları
- `GET /events/metrics` - System metrikleri

### ✅ System Information
- `GET /system/stats` - System istatistikleri
- `GET /detectors` - Aktif detector listesi

### ✅ RTP Management
- `GET /rtp/senders` - Aktif RTP sender'lar

## Configuration Management

### ⚙️ Config Değiştirme (Doğru Yöntem)

Config değişiklikleri için `config.yaml` dosyasını manuel olarak düzenleyin:

```bash
# 1. Config dosyasını düzenle
nano config.yaml

# 2. Sistemi yeniden başlat
python -m app.run
```

### 📊 Config Görüntüleme (API ile)

```bash
# Tüm config'i görüntüle
curl http://localhost:8000/config

# Detection config'i görüntüle
curl http://localhost:8000/detection/config

# App config'i görüntüle
curl http://localhost:8000/app/config

# Config değişiklik geçmişi
curl http://localhost:8000/config/history
```

## Rationale (Neden?)

### 🔒 Güvenlik
- Config değişiklikleri kritik sistem ayarlarını etkiler
- API üzerinden yapılan değişiklikler kontrol dışı olabilir
- YAML dosyası üzerinden yapılan değişiklikler daha güvenli ve izlenebilir

### 📝 Versiyon Kontrolü
- YAML dosyası Git ile versiyon kontrolüne alınabilir
- Değişiklikler commit history'de görünür
- Rollback daha kolay

### 🎯 Basitlik
- Tek bir truth source (config.yaml)
- API ve dosya arasında senkronizasyon sorunu yok
- Daha az karmaşık kod

### 🔄 Restart Gerekliliği
- Çoğu config değişikliği zaten restart gerektiriyor
- Model path, device, imgsz gibi ayarlar runtime'da değiştirilemez
- Restart ile tüm değişiklikler garantili şekilde uygulanır

## Migration Guide

### Eski Kullanım (Artık Çalışmıyor)
```bash
# ❌ Bu artık çalışmıyor
curl -X PUT http://localhost:8000/detection/config \
  -H "Content-Type: application/json" \
  -d '{"conf": {"fire": 0.5}}'
```

### Yeni Kullanım (Doğru Yöntem)
```bash
# ✅ Config dosyasını düzenle
nano config.yaml

# detect:
#   conf:
#     fire: 0.5
#     smoke: 0.85

# ✅ Sistemi yeniden başlat
python -m app.run
```

## API Response Changes

### Root Endpoint
```json
{
  "status": "ok",
  "service": "fire-detection-control",
  "version": "2.0",
  "features": [
    "detection_control",
    "config_viewing",
    "database_storage",
    "event_logging",
    "metrics_tracking"
  ],
  "note": "Configuration is read-only via API. Edit config.yaml file directly."
}
```

## Benefits

### ✅ Avantajlar
1. **Daha güvenli** - Yanlışlıkla kritik ayarları değiştirme riski yok
2. **Daha basit** - Tek bir config source
3. **Daha izlenebilir** - Git history ile tüm değişiklikler görünür
4. **Daha tutarlı** - Restart ile tüm değişiklikler garantili
5. **Daha az hata** - API/dosya senkronizasyon sorunu yok

### 📊 Monitoring Hala Mevcut
- Tüm config değerleri API üzerinden okunabilir
- Config değişiklik geçmişi database'de saklanıyor
- Detection events ve metrics takip ediliyor

## Summary

API artık **monitoring ve control** için kullanılıyor, **configuration** için değil.

**Control**: Detection enable/disable, cooldown reset  
**Monitoring**: Config görüntüleme, event logs, metrics  
**Configuration**: config.yaml dosyası (manuel düzenleme)

Bu yaklaşım daha güvenli, daha basit ve daha maintainable! 🎯
