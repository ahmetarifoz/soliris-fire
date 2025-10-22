# Değişiklik Listesi

## Yeni Özellikler

### 1. Detection Control API ✅
- **Dosya**: `app/api.py` (YENİ)
- Detection sistemi artık dışarıdan HTTP API ile kontrol edilebiliyor
- Varsayılan olarak detection **KAPALI** başlıyor
- API endpoint'leri:
  - `GET /` - Health check
  - `GET /detection/status` - Durum sorgulama
  - `POST /detection/enable` - Detection'ı aktif et
  - `POST /detection/disable` - Detection'ı pasif et
  - `POST /detection/reset-cooldown` - Cooldown timer'larını sıfırla ⭐ YENİ
- API Server: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`

### 2. OP500 Delay Sorunu Çözüldü ✅
- **Dosya**: `app/alert.py`
- `send_op500_trigger` fonksiyonundaki delay artık sistemi dondurmuyor
- Background task olarak çalışıyor (`asyncio.create_task`)
- Ana detection loop etkilenmiyor

### 3. Detection Aktif/Pasif Kontrolü ✅
- **Dosya**: `app/detection.py`
- `SmokeDetector` sınıfına `detection_enabled` flag'i eklendi
- `process_frame()` metodu detection kapalıysa hemen `None` döndürüyor
- API üzerinden runtime'da kontrol edilebiliyor

## Değiştirilen Dosyalar

### `app/detection.py`
- `detection_enabled` flag'i eklendi (varsayılan: `False`)
- `process_frame()` başında kontrol eklendi
- `maybe_alert()` metodunda OP500 trigger background task olarak çalıştırılıyor
- `asyncio` import'u eklendi

### `app/alert.py`
- Import'lar düzenlendi (lint hataları giderildi)
- `send_op500_trigger_background()` fonksiyonu eklendi (şu an kullanılmıyor ama hazır)
- Background task desteği eklendi

### `app/run.py`
- API server entegrasyonu eklendi
- `threading` ve `start_api_server` import'ları eklendi
- API server daemon thread olarak başlatılıyor
- Detector instance API'ye geçiriliyor

### `requirements.txt`
- `fastapi>=0.115.0` eklendi
- `uvicorn>=0.32.0` eklendi

## Yeni Dosyalar

1. **`app/api.py`** - FastAPI server implementation
2. **`API_USAGE.md`** - Detaylı API kullanım kılavuzu
3. **`test_api.py`** - API test script'i
4. **`CHANGELOG.md`** - Bu dosya

## Kurulum

Yeni bağımlılıkları yükleyin:
```bash
pip install -r requirements.txt
```

## Kullanım

1. Sistemi başlatın:
```bash
python -m app.run
```

2. API otomatik olarak `http://localhost:8000` adresinde başlayacak

3. Detection'ı aktif edin:
```bash
curl -X POST http://localhost:8000/detection/enable
```

4. Test script'ini çalıştırın:
```bash
python test_api.py
```

## Önemli Notlar

⚠️ **Detection varsayılan olarak KAPALI başlıyor!**
- Sistem başladıktan sonra mutlaka `/detection/enable` endpoint'ine istek atılmalı
- Bu sayede istenmeyen alarm durumları önleniyor

✅ **OP500 delay sorunu çözüldü**
- Artık sistem donmuyor
- Background task olarak çalışıyor

✅ **Thread-safe**
- API server ayrı thread'de çalışıyor
- Ana detection loop etkilenmiyor

## API Dokümantasyonu

Detaylı kullanım için `API_USAGE.md` dosyasına bakın.
