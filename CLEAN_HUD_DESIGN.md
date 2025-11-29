# Clean Enterprise HUD Design

## Overview
Professional, minimal HUD design without emojis. Enterprise-grade monitoring interface.

## Layout Structure

```
┌────────────────────────────────────────────────────────────────────┐
│ FPS: 25.3 | TRACKS: 2 | TOTAL: 15 | MODEL: ACTIVE    LAST: 2s     │ ← Status Bar
├────────────────────────────────────────────────────────────────────┤
│                                                                      │
│ ┌─────────────────────────────────────────────────────────────┐   │
│ │ ● FIRE ALERT - IMMEDIATE ATTENTION REQUIRED                 │   │ ← Alert Banner
│ └─────────────────────────────────────────────────────────────┘   │
│                                                                      │
│  ┌──────────────────────┐                                          │
│  │ ID:001 | FIRE | 0.95 │                                          │
│  ╔══════════════════╗                                              │
│  ║                  ║                                              │
│  ║   Detection      ║                                              │
│  ║                  ║                                              │
│  ╚══════════════════╝                                              │
│                  45f                                                │
│                                                                      │
│                                        ┌──────────────────────┐    │
│                                        │ DETECTION LOG        │    │
│                                        ├──────────────────────┤    │
│                                        │ ● ID:015 FIRE  14:23 │    │
│                                        │ ● ID:014 SMOKE 14:22 │    │
│                                        │ ● ID:013 FIRE  14:21 │    │
│                                        │ ● ID:012 FIRE  14:20 │    │
│                                        │ ● ID:011 SMOKE 14:19 │    │
│                                        └──────────────────────┘    │
└────────────────────────────────────────────────────────────────────┘
```

## Components

### 1. Top Status Bar
**Position**: Top edge, full width
**Height**: 35px
**Background**: Dark gray (25, 25, 25) @ 90% opacity
**Border**: Subtle gray (60, 60, 60)

**Metrics** (left to right):
- `FPS: 25.3` - Green if >20, Cyan if >10, Blue otherwise
- `TRACKS: 2` - Cyan if active, Gray if none
- `TOTAL: 15` - Light gray
- `MODEL: ACTIVE` - Green if active
- `LAST: 2s` - Yellow (right aligned)

**Separators**: Vertical gray lines between metrics

### 2. Fire Alert Banner
**Position**: Below status bar (60px from top)
**Height**: 50px
**Background**: Dark red (0, 0, 200) @ 85% opacity
**Border**: Red (0, 0, 255) 2px

**Elements**:
- Red indicator circle (left side)
- Text: "FIRE ALERT - IMMEDIATE ATTENTION REQUIRED"
- Blinks every 600ms

### 3. Detection Boxes
**Fire Detection**:
- Thick red border (3x thickness)
- Corner markers
- Label: `ID:001 | FIRE | 0.95`
- Semi-transparent label background
- Duration badge (bottom right): `45f`

**Smoke Detection**:
- Normal gray border
- Label: `ID:002 | SMOKE | 0.87`
- Confidence bar below

### 4. Detection Log Panel
**Position**: Bottom right corner
**Size**: 280x150px
**Background**: Dark gray (25, 25, 25) @ 90% opacity
**Border**: Gray (60, 60, 60)

**Content**:
- Title: "DETECTION LOG"
- Last 5 detections
- Format: `● ID:015 FIRE  14:23:45`
- Color indicators: Red (fire), Gray (smoke)

## Color Palette

### Backgrounds
- Main panels: `RGB(25, 25, 25)` @ 90% opacity
- Overlays: `RGB(40, 40, 40)` @ 85% opacity

### Borders
- Subtle: `RGB(60, 60, 60)` 1px
- Alert: `RGB(0, 0, 255)` 2px

### Text Colors
- Primary: `RGB(200, 200, 200)`
- Secondary: `RGB(150, 150, 150)`
- White: `RGB(255, 255, 255)`

### Status Colors
- Green (good): `RGB(0, 255, 0)`
- Cyan (active): `RGB(0, 200, 255)`
- Yellow (warning): `RGB(255, 200, 0)`
- Red (alert): `RGB(0, 0, 255)` BGR format
- Gray (inactive): `RGB(100, 100, 100)`

### Detection Colors
- Fire: `RGB(0, 0, 255)` BGR - Red
- Smoke: `RGB(128, 128, 128)` - Gray
- Duration badge: `RGB(0, 255, 200)` - Cyan

## Typography

### Font
- All text: `cv2.FONT_HERSHEY_SIMPLEX`

### Sizes
- Status bar: `font_scale * 0.5`
- Alert banner: `font_scale * 0.8`
- Detection labels: `font_scale * 0.8` (fire), `font_scale * 0.7` (smoke)
- Log entries: `font_scale * 0.45`
- Duration badge: `font_scale * 0.5`

## Spacing & Margins

### Margins
- Screen edge: 10px
- Panel padding: 15px
- Text padding: 5px

### Heights
- Status bar: 35px
- Alert banner: 50px
- Log panel: 150px

### Widths
- Log panel: 280px
- Status bar: Full width - 20px

## Tracking System

### Track ID Format
- 3-digit zero-padded: `001`, `002`, `003`
- Display: `ID:001`

### Duration Display
- Shows after 10+ frames
- Format: `45f` (45 frames)
- Position: Bottom right of detection box
- Color: Cyan `RGB(0, 255, 200)`

### Detection Log
- Max history: 10 detections
- Display: Last 5
- Format: `● ID:015 FIRE  14:23:45`
- Sorted: Newest at top

## Animations

### Alert Banner
- Blink interval: 600ms
- On/off toggle
- Smooth transition

### Status Updates
- Real-time FPS
- Live track count
- Instant detection updates

## Professional Features

### No Emojis
- Clean text only
- Professional appearance
- Universal compatibility

### Minimal Design
- Essential information only
- No clutter
- Clear hierarchy

### High Contrast
- Easy to read
- Works in all lighting
- Clear status indicators

### Responsive
- Adapts to screen size
- Scales with resolution
- Maintains proportions

## Performance

### Overhead
- Minimal CPU usage
- Efficient rendering
- Optimized overlays

### Update Rate
- Real-time metrics
- 60 FPS capable
- No lag

## Use Cases

### Security Monitoring
- Clear alert system
- Track multiple threats
- Historical log

### Industrial Safety
- Professional appearance
- Regulatory compliance
- Clear documentation

### Research & Development
- Detailed metrics
- Track performance
- Debug information

### Enterprise Deployment
- Professional look
- Client-ready
- Production quality

## Advantages

### Over Previous Design
- Cleaner layout
- Better space usage
- More professional
- No emoji issues
- Better readability

### Enterprise Benefits
- Professional appearance
- Clear information hierarchy
- Easy to understand
- Suitable for presentations
- Client-ready interface

## Configuration

No configuration needed. Works automatically with:

```yaml
app:
  enable_hud: true
```

All features enabled by default.
