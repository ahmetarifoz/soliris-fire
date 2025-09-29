from collections import deque


class TemporalSmoother:
    def __init__(self, window: int = 6, min_hits: int = 2):
        self.window = window
        self.min_hits = min_hits
        self.buffers = {}  # label -> deque

    def update(self, label: str, hit: bool) -> bool:
        buf = self.buffers.setdefault(label, deque(maxlen=self.window))
        buf.append(1 if hit else 0)
        return sum(buf) >= self.min_hits
