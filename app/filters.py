def bbox_area(xyxy) -> float:
    x1, y1, x2, y2 = xyxy
    return max(0.0, (x2 - x1)) * max(0.0, (y2 - y1))


def min_area_ok(xyxy, min_area: int) -> bool:
    return bbox_area(xyxy) >= float(min_area)
