# 🎯 Enterprise HUD - Görsel Özellikler

## Ana Ekran Bileşenleri

```
┌─────────────────────────────────────────────────────────────────────┐
│  ⚠ FIRE DETECTED ⚠  (Yanıp sönen kırmızı banner)                   │
├─────────────────────────────────────────────────────────────────────┤
│                                                                       │
│  ┌──────────────────┐                    ┌────────────────────────┐ │
│  │ #1 FIRE 0.95    │                    │ SYSTEM MONITOR         │ │
│  │ ╔═══════════╗   │                    ├────────────────────────┤ │
│  │ ║           ║   │                    │ FPS:              25.3 │ │
│  │ ║   FIRE    ║   │                    │ Active Tracks:       2 │ │
│  │ ║           ║   │                    │ Total Detections:   15 │ │
│  │ ╚═══════════╝   │                    │ Model Status:   Active │ │
│  │ Tracked: 45f    │                    │ Last Detection:  2s ago│ │
│  └──────────────────┘                    ├────────────────────────┤ │
│                                          │ RECENT DETECTIONS      │ │
│                                          │ #15 FIRE 14:23:45      │ │
│                                          │ #14 SMOKE 14:23:42     │ │
│                                          │ #13 FIRE 14:23:38      │ │
│                                          │ #12 FIRE 14:23:35      │ │
│                                          │ #11 SMOKE 14:23:30     │ │
│                                          └────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────┘
```

## 🔥 Detection Box Özellikleri

### Fire Detection (Yangın)
```
┌─────────────────────┐
│ #1 FIRE 0.95       │ ← Track ID + Label + Confidence
╔═══════════════════╗
║                   ║
║   Kalın Kırmızı   ║ ← 3x kalınlıkta çerçeve
║   Köşe İşaretleri ║ ← Corner markers
║                   ║
╚═══════════════════╝
│ Tracked: 45f      │ ← Takip süresi (5+ frame için)
│ ████████████░░░░  │ ← Confidence bar
└─────────────────────┘
```

### Smoke Detection (Duman)
```
┌─────────────────────┐
│ #2 smoke 0.87      │ ← Track ID + Label + Confidence
┌───────────────────┐
│                   │
│   Normal Gri      │ ← Normal kalınlıkta çerçeve
│   Çerçeve         │
│                   │
└───────────────────┘
│ ██████████████░░  │ ← Confidence bar
└─────────────────────┘
```

## 📊 Dashboard Detayları

### System Monitor Panel
```
╔══════════════════════════╗
║ SYSTEM MONITOR           ║ ← Cyan başlık barı
╠══════════════════════════╣
║ FPS:              25.3   ║ ← Yeşil (iyi performans)
║ Active Tracks:       2   ║ ← Cyan (aktif takipler)
║ Total Detections:   15   ║ ← Sarı (toplam sayı)
║ Model Status:   Active   ║ ← Yeşil (aktif durum)
║ Last Detection:  2s ago  ║ ← Sarı (son detection)
╠══════════════════════════╣
║ RECENT DETECTIONS        ║ ← Cyan başlık
║ #15 FIRE 14:23:45        ║ ← Kırmızı (fire)
║ #14 SMOKE 14:23:42       ║ ← Gri (smoke)
║ #13 FIRE 14:23:38        ║ ← Kırmızı (fire)
║ #12 FIRE 14:23:35        ║ ← Kırmızı (fire)
║ #11 SMOKE 14:23:30       ║ ← Gri (smoke)
╚══════════════════════════╝
```

## 🎨 Renk Paleti

### Detection Colors
- **Fire**: `RGB(255, 0, 0)` - Parlak Kırmızı
- **Smoke**: `RGB(128, 128, 128)` - Gri
- **Default**: `RGB(0, 120, 255)` - Turuncu

### Dashboard Colors
- **Background**: `RGB(20, 20, 20)` - Koyu Gri (85% opacity)
- **Border**: `RGB(0, 180, 255)` - Cyan
- **Title Bar**: `RGB(0, 180, 255)` - Cyan
- **Text**: `RGB(200, 200, 200)` - Açık Gri

### Metric Colors
- **FPS**: `RGB(0, 255, 0)` - Yeşil
- **Active Tracks**: `RGB(0, 180, 255)` - Cyan
- **Total Detections**: `RGB(255, 200, 0)` - Sarı
- **Model Status**: `RGB(0, 255, 0)` - Yeşil
- **Last Detection**: `RGB(255, 255, 0)` - Sarı

### Alert Banner
- **Background**: `RGB(255, 0, 0)` - Kırmızı (70% opacity)
- **Text**: `RGB(255, 255, 255)` - Beyaz
- **Outline**: `RGB(0, 0, 0)` - Siyah

## 📐 Layout Dimensions

### Dashboard Panel
- **Width**: 25% of frame width
- **Height**: 35% of frame height
- **Position**: Top-right corner
- **Margin**: 20px from edges
- **Opacity**: 85% (semi-transparent)

### Detection Boxes
- **Fire Box Thickness**: 3x base thickness
- **Smoke Box Thickness**: 1x base thickness
- **Corner Marker Length**: min(30px, box_width/4, box_height/4)
- **Label Padding**: 6px (fire), 4px (smoke)

### Alert Banner
- **Height**: 8% of frame height
- **Position**: Top of frame
- **Opacity**: 70%
- **Blink Interval**: 500ms

## 🔄 Tracking System

### Track ID Assignment
```
Frame 1: Detection → New Track #1
Frame 2: Same position → Update Track #1 (frames_tracked: 2)
Frame 3: Same position → Update Track #1 (frames_tracked: 3)
...
Frame 50: Same position → Update Track #1 (frames_tracked: 50)
Frame 51: No detection → Track #1 kept (timeout: 5s)
Frame 52-100: No detection → Track #1 expires after 5s
```

### IoU Matching
```
Detection A: [100, 100, 200, 200]
Track #1:    [105, 105, 205, 205]
IoU = 0.85 > 0.3 threshold → Match! Update Track #1

Detection B: [500, 500, 600, 600]
Track #1:    [105, 105, 205, 205]
IoU = 0.0 < 0.3 threshold → New Track #2
```

## 📈 Performance Metrics

### FPS Display
- Real-time calculation
- Smoothed over 1 second
- Color: Green (good), Yellow (medium), Red (low)

### Active Tracks
- Tracks seen in last 2 seconds
- Auto-cleanup after 5 seconds
- Real-time count

### Total Detections
- Cumulative count since start
- Never resets during session
- Includes all detected objects

## 🎯 Use Cases

### 1. Security Monitoring
- Real-time fire detection
- Track multiple fire sources
- Historical detection log

### 2. Performance Analysis
- Monitor FPS
- Track system load
- Verify model status

### 3. Debugging
- Track ID for each detection
- Frame count for persistence
- Detection timeline

### 4. Enterprise Reporting
- Professional appearance
- Clear metrics display
- Historical context

## 🚀 Advantages Over Old HUD

| Feature | Old HUD | Enterprise HUD |
|---------|---------|----------------|
| FPS Display | Simple text | Integrated dashboard |
| Detection Tracking | None | Full tracking with IDs |
| History | None | Last 10 detections |
| Metrics | Basic | Comprehensive |
| Design | Basic | Professional |
| Persistence | Fire only | All detections |
| Timeline | None | Real-time timeline |
| Status Info | None | System status |

## 📝 Configuration

No additional configuration needed! The enterprise HUD works automatically when:

```yaml
app:
  enable_hud: true
```

All features are enabled by default and adapt to your screen resolution.
