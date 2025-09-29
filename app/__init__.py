"""Fire and smoke detection package."""

from .config import cfg, load_config
from .detection import SmokeDetector
from .stream import StreamReader

__all__ = ["cfg", "load_config", "SmokeDetector", "StreamReader"]
