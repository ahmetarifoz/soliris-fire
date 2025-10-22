from __future__ import annotations

import pathlib
from typing import Dict, List, Literal, Optional, Union, Callable

import yaml
from pydantic import (
    BaseModel,
    HttpUrl,
    ValidationError,
    field_validator,
    model_validator,
)

Num = Union[int, float]
NumMap = Union[Num, Dict[str, Num]]


# ---------------- App / Detect / Webhook ----------------


class AppCfg(BaseModel):
    model_path: str
    night_model_path: str = ""
    backup_model_path: str = ""  # Optional: Backup model for cross-check validation
    device: Literal["cuda", "cpu"] = "cuda"
    enable_hud: bool = False
    imgsz: int = 640  # Model inference size (640, 1280, etc.)
    enhance_quality: Literal["off", "fast", "full"] = "off"


class HudCfg(BaseModel):
    fire_persistence_seconds: float = 30.0  # How long fire boxes stay visible after detection
    alert_persistence_seconds: float = 30.0  # How long alert banner stays after last fire


class DetectCfg(BaseModel):
    classes: List[str] = ["smoke", "fire"]

    conf: NumMap = 0.45
    min_area: NumMap = 30000
    cooldown_seconds: NumMap = 30
    temporal_min_hits: NumMap = 2

    temporal_window: int = 8
    frame_skip: int = 2
    
    # Static filter settings
    static_filter: Dict[str, Union[bool, float, int]] = {
        'enabled': True,
        'flow_threshold': 2.0,
        'area_change_threshold': 0.08,
        'iou_threshold': 0.85,
        'flicker_window': 12,
        'std_v_threshold': 0.08,
        'std_s_threshold': 0.10,
    }

    conf_map: Dict[str, float] = {}
    min_area_map: Dict[str, int] = {}
    cooldown_map: Dict[str, int] = {}
    min_hits_map: Dict[str, int] = {}

    @staticmethod
    def _to_map(
        value: NumMap, classes: List[str], caster: Callable[[Num], Num]
    ) -> Dict[str, Num]:
        if isinstance(value, dict):
            first_val = caster(next(iter(value.values()))) if value else caster(0)
            return {name: caster(value.get(name, first_val)) for name in classes}
        return {name: caster(value) for name in classes}

    @field_validator("classes")
    @classmethod
    def _classes_nonempty(cls, value: List[str]) -> List[str]:
        if not value:
            raise ValueError("detect.classes must contain at least one class name")
        return value

    @model_validator(mode="after")
    def build_maps(self):
        self.conf_map = self._to_map(self.conf, self.classes, float)
        self.min_area_map = self._to_map(self.min_area, self.classes, int)
        self.cooldown_map = self._to_map(self.cooldown_seconds, self.classes, int)
        self.min_hits_map = self._to_map(self.temporal_min_hits, self.classes, int)

        for label, threshold in self.conf_map.items():
            if not (0.0 <= threshold <= 1.0):
                raise ValueError(f"conf[{label}] must be between 0 and 1")
        for label, hits in self.min_hits_map.items():
            if hits < 1:
                raise ValueError(f"temporal_min_hits[{label}] must be >= 1")
        return self


class WebhookCfg(BaseModel):
    url: HttpUrl
    hmac_secret: str = ""


class Op500Cfg(BaseModel):
    enabled: bool = False
    base_url: Optional[HttpUrl] = None
    rtp_auto_close_seconds: int = 120  # RTP loopback otomatik kapanma süresi


# ---------------- Ingest (FFmpeg/OpenCV) ----------------


class FFmpegCfg(BaseModel):
    hw: Optional[Literal["cuda"]] = "cuda"  # None => CPU
    loglevel: Literal[
        "quiet",
        "panic",
        "fatal",
        "error",
        "warning",
        "info",
        "verbose",
        "debug",
        "trace",
    ] = "warning"
    width: int = 1920
    height: int = 1080
    queue_size: int = 3
    reconnect_seconds: float = 2.0


class IngestCfg(BaseModel):
    backend: Literal["ffmpeg", "opencv"] = "ffmpeg"
    ffmpeg: FFmpegCfg = FFmpegCfg()


# ---------------- Streams + overrides ----------------


class StreamCfg(BaseModel):
    camera_id: str
    source: str
    backend: Optional[Literal["ffmpeg", "opencv"]] = None
    width: Optional[int] = None
    height: Optional[int] = None
    ffmpeg_hw: Optional[Literal["cuda"]] = None
    queue_size: Optional[int] = None
    reconnect_seconds: Optional[float] = None
    rtp_port: Optional[int] = None  # RTP port for OP500 trigger mapping
    rtp_loopback_enabled: bool = False  # Enable RTP loopback (send frames back to RTP port)

    @field_validator(
        "backend", "ffmpeg_hw", "queue_size", "reconnect_seconds", mode="before"
    )
    @classmethod
    def _inherit_to_none(cls, v):
        if isinstance(v, str) and v.strip().lower() == "inherit":
            return None
        return v


class Cfg(BaseModel):
    app: AppCfg
    ingest: IngestCfg = IngestCfg()
    detect: DetectCfg
    webhook: WebhookCfg
    op500: Optional[Op500Cfg] = None
    hud: HudCfg = HudCfg()
    streams: List[StreamCfg]


def load_config(path: str = "config.yaml") -> Cfg:
    fp = pathlib.Path(path)
    if not fp.exists():
        raise FileNotFoundError(f"Config not found: {fp}")
    raw = yaml.safe_load(fp.read_text(encoding="utf-8"))
    try:
        return Cfg.model_validate(raw)
    except ValidationError as exc:
        raise SystemExit(f"Config validation error:\n{exc}") from exc


def resolve_stream_ingest(
    cfg: Cfg, s: StreamCfg
) -> Dict[str, Union[str, int, float, None]]:
    """
    Tek bir stream için efektif ingest ayarlarını üretir.
    Çıktı: {
      'backend': 'ffmpeg'|'opencv',
      'width': int,
      'height': int,
      'ffmpeg_hw': 'cuda'|None,
      'queue_size': int,
      'reconnect_seconds': float,
      'loglevel': str
    }
    """
    backend = s.backend or cfg.ingest.backend
    if backend == "ffmpeg":
        base = cfg.ingest.ffmpeg
        return {
            "backend": "ffmpeg",
            "width": s.width or base.width,
            "height": s.height or base.height,
            "ffmpeg_hw": (base.hw if s.ffmpeg_hw is None else s.ffmpeg_hw),
            "queue_size": s.queue_size or base.queue_size,
            "reconnect_seconds": s.reconnect_seconds or base.reconnect_seconds,
            "loglevel": base.loglevel,
        }
    else:
        # OpenCV tarafı için sadece boyut override'ları anlamlı olabilir
        base = cfg.ingest.ffmpeg  # width/height için reuse
        return {
            "backend": "opencv",
            "width": s.width or base.width,
            "height": s.height or base.height,
            "ffmpeg_hw": None,
            "queue_size": s.queue_size or base.queue_size,
            "reconnect_seconds": s.reconnect_seconds or base.reconnect_seconds,
            "loglevel": cfg.ingest.ffmpeg.loglevel,
        }


# ---- load ----
cfg = load_config()
