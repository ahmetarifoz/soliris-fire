# Fire and Smoke Detector

Real-time detection pipeline that monitors RTSP streams (or any OpenCV source) for smoke and fire. The application runs a YOLO-based model, applies temporal and geometric filters to cut false positives, and notifies a webhook endpoint when a verified event occurs.

## Features
- RTSP, webcam, or file input with automatic reconnect logic.
- Per-class confidence, minimum area, and cooldown thresholds.
- Temporal smoothing window to prevent spurious alerts.
- Optional on-screen heads-up display (HUD) for debugging.
- Secure webhook alerts with optional HMAC signature.

## Getting Started
1. Install Python 3.10 or newer.
2. Create and activate a virtual environment (recommended).
3. Install requirements:
   `ash
   pip install --upgrade pip
   pip install -r requirements.txt
   `
4. Place your trained YOLO weights under models/. (By default all .pt/.engine/.onnx files in that directory are git-ignored; keep a .gitkeep to retain the folder.)
5. Review config.yaml, update the stream sources, thresholds, and webhook URL to match your environment.
6. Run the detector:
   `ash
   python -m app.run
   `

## Configuration
The top-level configuration file is config.yaml.

- pp.model_path: Path to the YOLO weight file (.pt, .onnx, or TensorRT engine).
- pp.device: cuda or cpu.
- pp.enable_hud: Set to 	rue to draw detections on the screen.
- detect.classes: Ordered list of class names expected from the model.
- detect.conf: Per-class (or global) minimum confidence.
- detect.min_area: Minimum box area in pixels required for an alert.
- detect.cooldown_seconds: Minimum delay between consecutive alerts of the same class.
- detect.temporal_window: Number of frames tracked by the temporal smoother.
- detect.temporal_min_hits: Minimum positives inside the window to accept an alert.
- detect.frame_skip: Skip factor to reduce inference load (processed frames = 1 / (frame_skip + 1)).
- webhook.url: Destination URL for alerts.
- webhook.hmac_secret: Optional shared secret. When set, the app sends an X-Signature header with an HMAC SHA-256 digest.
- streams: List of sources (webcam:N, RTSP URL, or file path). Only the first entry is used in the single-stream runner.

For production deployments you can keep a private copy (config.local.yaml) that overrides sensitive fields and is ignored by git.

## Repository Layout
`
app/                # Application modules (stream reader, detector, HUD, webhook client)
models/             # Model weights (ignored by git; keep placeholder files only)
config.yaml         # Sample configuration
requirements.txt    # Runtime dependencies
AGENT.md            # Deep dive documentation (architecture, behaviours)
`

## Development
- 	est.py contains a quick utility to run raw YOLO predictions against an image, video, or live stream.
- Ensure loguru logging output remains readable; adjust logging level as needed via environment variables.
- Consider adding automated tests around the filtering logic (temporal smoother, HMAC signing) before large refactors.

## License
Add a license file (for example, MIT) before publishing the repository.
