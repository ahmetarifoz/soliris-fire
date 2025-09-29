import asyncio, cv2
from .config import cfg
from .stream import StreamReader
from .detection import SmokeDetector
from . import hud as hud_mod


def main():
    stream = cfg.streams[0]
    sr = StreamReader(stream.source)
    det = SmokeDetector(
        model_path=cfg.app.model_path,
        device=cfg.app.device,
        conf=cfg.detect.conf,
        cooldown_seconds=cfg.detect.cooldown_seconds,
        min_area=cfg.detect.min_area,
        temporal_window=cfg.detect.temporal_window,
        temporal_min_hits=cfg.detect.temporal_min_hits,
        webhook_url=cfg.webhook.url.unicode_string(),
        webhook_secret=cfg.webhook.hmac_secret,
        camera_id=stream.camera_id,
        send_crop=False,
        classes=cfg.detect.classes,
    )

    frame_idx = 0
    for frame in sr.frames():
        if frame is None:
            continue
        frame_idx += 1
        if cfg.detect.frame_skip and frame_idx % (cfg.detect.frame_skip + 1) != 0:
            continue
        payload = det.process_frame(frame)
        dets = [payload] if payload else []
        if payload:
            asyncio.run(det.maybe_alert(payload))
        if cfg.app.enable_hud:
            vis = hud_mod.draw_boxes(frame.copy(), dets)
            cv2.imshow(stream.camera_id, vis)
            if cv2.waitKey(1) & 0xFF == 27:
                break
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
