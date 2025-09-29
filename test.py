"""Utility script to run YOLO predictions on images, videos, or live streams."""

import sys
import time

import cv2
from ultralytics import YOLO


def open_source(src_str: str):
    """Return an OpenCV capture for webcam indexes, RTSP URLs, or file paths."""

    if src_str.startswith("webcam:"):
        index = int(src_str.split("webcam:")[1])
        return cv2.VideoCapture(index)
    try:
        index = int(src_str)
        return cv2.VideoCapture(index)
    except ValueError:
        return cv2.VideoCapture(src_str)


def draw_fps(frame, fps: float):
    cv2.putText(
        frame,
        f"{fps:.1f} FPS",
        (8, 24),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )


def predict_frame(model, frame, use_cuda: bool = True, imgsz: int = 640):
    device = 0 if use_cuda else "cpu"
    result = model.predict(
        frame,
        imgsz=imgsz,
        iou=0.60,
        conf=0.25,
        device=device,
        half=use_cuda,
        verbose=False,
    )[0]
    return result


def show_annotated(result):
    return result.plot()


def run_image(model, path: str, use_cuda: bool = True, imgsz: int = 640):
    image = cv2.imread(path)
    result = predict_frame(model, image, use_cuda, imgsz)
    print("boxes tensor [x1,y1,x2,y2,conf,cls]:")
    print(result.boxes.data.cpu().numpy())
    annotated = show_annotated(result)
    cv2.imshow("result", annotated)
    cv2.waitKey(0)


def run_stream(model, src: str, use_cuda: bool = True, imgsz: int = 640):
    cap = open_source(src)
    if not cap.isOpened():
        print("Failed to open source:", src)
        return
    prev = time.time()
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        result = predict_frame(model, frame, use_cuda, imgsz)
        annotated = show_annotated(result)
        log_boxes(result, model.names)
        now = time.time()
        fps = 1.0 / max(1e-6, (now - prev))
        prev = now
        draw_fps(annotated, fps)

        cv2.imshow("result", annotated)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()


def log_boxes(result, names):
    if not result.boxes or len(result.boxes) == 0:
        return
    for box in result.boxes:
        cls_id = int(box.cls.item())
        label = names.get(cls_id, str(cls_id)) if isinstance(names, dict) else names[cls_id]
        conf = float(box.conf.item())
        print(f"[PRED] label={label} conf={conf:.3f}")


def main():
    if len(sys.argv) < 3:
        print("Usage:")
        print(
            "  python test.py <weights.pt> <image|video|rtsp|webcam:0|0>"
        )
        return

    weights = sys.argv[1]
    source = sys.argv[2]

    model = YOLO(weights)
    print("Model classes:", model.names)

    try:
        import torch

        use_cuda = torch.cuda.is_available()
    except Exception:
        use_cuda = False

    if source.lower().endswith((".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")):
        run_image(model, source, use_cuda=use_cuda, imgsz=640)
    else:
        run_stream(model, source, use_cuda=use_cuda, imgsz=640)


if __name__ == "__main__":
    main()
