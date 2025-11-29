# Enterprise HUD - Özellikler

## 🎯 Yeni Özellikler

### 1. **Detection Tracking System (Takip Sistemi)**
- Her detection'a benzersiz **Track ID** atanır (#1, #2, #3, vb.)
- IoU (Intersection over Union) algoritması ile frame'ler arası takip
- Aynı nesne farklı frame'lerde aynı ID'yi korur
- 5 saniye boyunca görünmeyen track'ler otomatik silinir

### 2. **Enterprise Dashboard (Sağ Üst Panel)**
- **FPS**: Gerçek zamanlı frame rate
- **Active Tracks**: Aktif takip edilen detection sayısı
- **Total Detections**: Toplam detection sayısı
- **Model Status**: Model durumu (Active/Inactive)
- **Last Detection**: Son detection'dan beri geçen süre

### 3. **Detection History Timeline**
- Son 5 detection'ın zaman çizelgesi
- Her detection için:
  - Track ID (#1, #2, vb.)
  - Label (FIRE/SMOKE)
  - Zaman damgası (HH:MM:SS)

### 4. **Gelişmiş Detection Görselleştirme**
- **Track ID** her detection'ın üzerinde gösterilir
- **Tracked Duration**: 5 frame'den fazla takip edilen nesneler için süre gösterimi
- Örnek: "Tracked: 45f" (45 frame boyunca takip edildi)

### 5. **Professional Design**
- Semi-transparent dark panel (85% opacity)
- Modern cyan border (#00B4FF)
- Color-coded metrics:
  - FPS: Yeşil
  - Active Tracks: Cyan
  - Total Detections: Sarı
  - Model Status: Yeşil
- Responsive layout (ekran boyutuna göre ölçeklenir)

## 📊 Teknik Detaylar

### Tracking Algorithm
```python
# IoU-based tracking
- IoU threshold: 0.3 (30% overlap)
- Track timeout: 5 seconds
- Frame tracking counter
```

### Dashboard Metrics
```python
- Panel width: 25% of frame width
- Panel height: 35% of frame height
- Position: Top-right corner (20px margin)
- Background: RGB(20, 20, 20) with 85% opacity
```

### Detection History
```python
- Max history: 10 detections
- Display: Last 5 detections
- Format: "#ID LABEL HH:MM:SS"
```

## 🎨 Görsel Özellikler

### Detection Boxes
- **Fire**: Kalın kırmızı çerçeve (3x thickness)
- **Smoke**: Normal gri çerçeve
- Corner markers (köşe işaretleri)
- Track ID label (#1, #2, vb.)
- Confidence score
- Tracking duration (5+ frames için)

### Alert Banner
- Yanıp sönen kırmızı banner (500ms interval)
- "⚠ FIRE DETECTED ⚠" metni
- Semi-transparent background (70% opacity)
- Beyaz metin + siyah outline

## 🔧 Kullanım

Sistem otomatik olarak çalışır, ek konfigürasyon gerekmez:

```yaml
# config.yaml
app:
  enable_hud: true  # HUD'u aktif et
```

## 📈 Performans

- Minimal overhead (~2-3ms per frame)
- Efficient IoU calculation
- Smart track cleanup (stale tracks removed)
- Optimized rendering (only active elements)

## 🚀 Avantajlar

1. **Enterprise-grade monitoring**: Profesyonel sistem izleme
2. **Real-time tracking**: Gerçek zamanlı nesne takibi
3. **Historical context**: Geçmiş detection'lar görünür
4. **Performance metrics**: FPS ve sistem metrikleri
5. **Clean design**: Modern ve temiz arayüz
6. **Scalable**: Büyük ekranlarda da iyi görünür

## 📝 Notlar

- Track ID'ler session boyunca benzersizdir
- Detection history en fazla 10 kayıt tutar
- Dashboard otomatik olarak ekran boyutuna uyum sağlar
- Tüm metrikler gerçek zamanlı güncellenir
