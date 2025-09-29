"""Helpers for estimating pixel and physical dimensions of bounding boxes."""

from __future__ import annotations

import math
from typing import Dict, Optional, Tuple

BBox = Tuple[float, float, float, float]
Size = Tuple[int, int]


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _vfov_from_hfov(hfov_deg: float, width: int, height: int) -> float:
    """Compute the vertical FOV (degrees) from a known horizontal FOV and aspect ratio."""

    if width <= 0 or height <= 0 or hfov_deg <= 0:
        return 0.0
    hfov = math.radians(hfov_deg)
    vfov = 2.0 * math.atan(math.tan(hfov * 0.5) * (height / float(width)))
    return math.degrees(vfov)


def _angular_size_deg(px_len: float, axis_pixels: int, fov_deg_axis: float) -> float:
    """Convert a pixel length to an angular length given a field of view."""

    if axis_pixels <= 0 or fov_deg_axis <= 0:
        return 0.0
    return fov_deg_axis * (px_len / float(axis_pixels))


def _linear_size_m(theta_deg: float, distance_m: float) -> float:
    """Exact linear size at distance using the chord formula."""

    if distance_m is None or distance_m <= 0 or theta_deg <= 0:
        return 0.0
    theta = math.radians(theta_deg)
    return 2.0 * distance_m * math.tan(theta * 0.5)


def pixel_metrics(frame_size: Size, bbox: BBox) -> Dict[str, float]:
    """Return pixel-based metrics for a bounding box."""

    width, height = frame_size
    x1, y1, x2, y2 = bbox
    x1, y1 = _clamp(x1, 0, width), _clamp(y1, 0, height)
    x2, y2 = _clamp(x2, 0, width), _clamp(y2, 0, height)
    w = max(0.0, x2 - x1)
    h = max(0.0, y2 - y1)
    area = w * h
    frame_area = max(1.0, float(width) * float(height))
    return {
        "box_w_px": w,
        "box_h_px": h,
        "box_area_px": area,
        "frame_area_px": frame_area,
        "box_area_pct": area / frame_area,
    }


def metric_estimates(
    frame_size: Size,
    bbox: BBox,
    hfov_deg: Optional[float],
    distance_m: Optional[float],
) -> Dict[str, float]:
    """Estimate physical size estimates (in metres) if HFOV and distance are known."""

    width, height = frame_size
    x1, y1, x2, y2 = bbox
    w_px = max(0.0, min(float(width), x2) - max(0.0, x1))
    h_px = max(0.0, min(float(height), y2) - max(0.0, y1))

    if not hfov_deg or hfov_deg <= 0 or not distance_m or distance_m <= 0:
        return {
            "est_width_m": 0.0,
            "est_height_m": 0.0,
            "est_area_m2": 0.0,
            "ang_width_deg": 0.0,
            "ang_height_deg": 0.0,
            "vfov_deg": 0.0,
        }

    vfov_deg = _vfov_from_hfov(hfov_deg, width, height)
    ang_w = _angular_size_deg(w_px, width, hfov_deg)
    ang_h = _angular_size_deg(h_px, height, vfov_deg)

    est_w_m = _linear_size_m(ang_w, distance_m)
    est_h_m = _linear_size_m(ang_h, distance_m)

    return {
        "est_width_m": est_w_m,
        "est_height_m": est_h_m,
        "est_area_m2": est_w_m * est_h_m,
        "ang_width_deg": ang_w,
        "ang_height_deg": ang_h,
        "vfov_deg": vfov_deg,
    }


def compute_sizes(
    frame_size: Size,
    bbox: BBox,
    hfov_deg: Optional[float] = None,
    distance_m: Optional[float] = None,
) -> Dict[str, float]:
    """Convenience helper that merges pixel and physical metrics."""

    pixels = pixel_metrics(frame_size, bbox)
    metres = metric_estimates(frame_size, bbox, hfov_deg, distance_m)
    out = {}
    out.update(pixels)
    out.update(metres)
    return out
