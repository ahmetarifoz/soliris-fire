import asyncio
import cv2

from .config import cfg, resolve_stream_ingest
from .stream import StreamReader
from .detection import SmokeDetector
from . import hud as hud_mod

import os

os.environ["PATH"] = r"C:\ffmpeg\bin;" + os.environ.get("PATH", "")


def main():
    stream = cfg.streams[0]
    ingest = resolve_stream_ingest(cfg, stream)

    # StreamReader: FFmpeg/CUDA veya OpenCV, config'e göre
    sr = StreamReader(
        source=stream.source,
        backend=ingest["backend"],  # "ffmpeg" | "opencv"
        ffmpeg_hw=ingest["ffmpeg_hw"],  # "cuda" | None
        width=ingest["width"],
        height=ingest["height"],
        ffmpeg_loglevel=ingest["loglevel"],
        reconnect_delay=ingest["reconnect_seconds"],
        # OpenCV yolunda da kullanılacak genel ayarlar:
        prefer_hw_accel=(cfg.app.device == "cuda"),
    )

    # Detectör: per-class map'leri kullan
    det = SmokeDetector(
        model_path=cfg.app.model_path,
        device=cfg.app.device,
        conf=cfg.detect.conf_map,
        cooldown_seconds=cfg.detect.cooldown_map,
        min_area=cfg.detect.min_area_map,
        temporal_window=cfg.detect.temporal_window,
        temporal_min_hits=cfg.detect.min_hits_map,
        webhook_url=cfg.webhook.url.unicode_string(),
        webhook_secret=cfg.webhook.hmac_secret,
        camera_id=stream.camera_id,
        send_crop=False,
        classes=cfg.detect.classes,
        night_model_path=cfg.app.night_model_path,
    )

    frame_idx = 0
    try:
        for frame in sr.frames():
            if frame is None:
                continue

            # frame skip
            frame_idx += 1
            if cfg.detect.frame_skip and frame_idx % (cfg.detect.frame_skip + 1) != 0:
                continue

            payload = det.process_frame(frame)
            dets = [payload] if payload else []

            if payload:
                # tek seferlik kısa async çağrı
                asyncio.run(det.maybe_alert(payload))

            if cfg.app.enable_hud:
                vis = hud_mod.draw_boxes(frame, dets)
                cv2.imshow(stream.camera_id, vis)
                if cv2.waitKey(1) & 0xFF == 27:
                    break
    finally:
        try:
            sr.close()
        except Exception:
            pass
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
