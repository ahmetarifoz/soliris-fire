import os
import platform
import time

import cv2
from loguru import logger


def _open_capture(source: str):
    """Create an OpenCV VideoCapture for webcam, file, or RTSP sources."""

    if source.startswith("webcam:") or source.isdigit():
        index = int(source.split(":")[1]) if ":" in source else int(source)
        backend = cv2.CAP_DSHOW if platform.system() == "Windows" else cv2.CAP_V4L2
        return cv2.VideoCapture(index, backend)

    if os.path.isfile(source):
        return cv2.VideoCapture(source)

    return cv2.VideoCapture(source, cv2.CAP_FFMPEG)


class StreamReader:
    def __init__(self, source: str, reconnect_delay: float = 1.0, loop_file: bool = True):
        self.source = source
        self.reconnect_delay = reconnect_delay
        self.loop_file = loop_file
        self.cap = None
        self._is_file = os.path.isfile(source)

    def _open(self) -> bool:
        self.cap = _open_capture(self.source)
        if not self.cap or not self.cap.isOpened():
            logger.error("Failed to open video source: {}", self.source)
            return False
        return True

    def frames(self):
        if not self.cap and not self._open():
            yield None
            return
        while True:
            ok, frame = self.cap.read()
            if not ok:
                if self._is_file and self.loop_file:
                    logger.info("File reached EOF, looping back to the start.")
                    self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                logger.warning("Frame read failed. Attempting to reopen stream...")
                try:
                    self.cap.release()
                except Exception:
                    pass
                time.sleep(self.reconnect_delay)
                if not self._open():
                    time.sleep(self.reconnect_delay)
                continue
            yield frame
