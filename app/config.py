from __future__ import annotations

import pathlib
from typing import Dict, List, Literal, Union, Callable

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


class AppCfg(BaseModel):
    """Application-level settings."""

    model_path: str
    device: Literal["cuda", "cpu"] = "cuda"
    enable_hud: bool = False


class DetectCfg(BaseModel):
    """Detection thresholds and temporal filtering knobs."""

    classes: List[str] = ["smoke", "fire"]

    # Per-class overrides; scalar values are broadcast to every class
    conf: NumMap = 0.45
    min_area: NumMap = 30000
    cooldown_seconds: NumMap = 30
    temporal_min_hits: NumMap = 2

    # Shared options
    temporal_window: int = 8
    frame_skip: int = 2

    # Derived at runtime
    conf_map: Dict[str, float] = {}
    min_area_map: Dict[str, int] = {}
    cooldown_map: Dict[str, int] = {}
    min_hits_map: Dict[str, int] = {}

    @staticmethod
    def _to_map(value: NumMap, classes: List[str], caster: Callable[[Num], Num]) -> Dict[str, Num]:
        if isinstance(value, dict):
            # Fill missing keys with the first provided value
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


class StreamCfg(BaseModel):
    camera_id: str
    source: str  # rtsp://, webcam:N, integer index, or file path


class Cfg(BaseModel):
    app: AppCfg
    detect: DetectCfg
    webhook: WebhookCfg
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


cfg = load_config()
