import cv2
import numpy as np
from collections import deque

class NightModeDetector:
    def __init__(
        self,
        sat_thresh=0.18,          # ort. S altı
        bright_thresh=0.35,       # ort. V altı
        corr_thresh=0.985,        # RGB korelasyon eşiği
        persist=3,                # art arda gereken isabet sayısı
        sample_w=320              # analiz genişliği
    ):
        self.sat_thresh = sat_thresh
        self.bright_thresh = bright_thresh
        self.corr_thresh = corr_thresh
        self.persist = persist
        self.sample_w = sample_w
        self.buf = deque(maxlen=persist)

    @staticmethod
    def _rgb_corr(r, g, b):
        # piksel korelasyonunu hızlıca tahmin et (kanalları 1D vektörleştir)
        r = r.reshape(-1).astype(np.float32)
        g = g.reshape(-1).astype(np.float32)
        b = b.reshape(-1).astype(np.float32)
        def corr(a, c):
            av, cv = a.mean(), c.mean()
            an, cn = a - av, c - cv
            denom = (np.sqrt((an*an).mean()) * np.sqrt((cn*cn).mean())) + 1e-6
            return float((an*cn).mean() / denom)
        return (corr(r,g) + corr(g,b) + corr(r,b)) / 3.0

    def _features(self, frame_bgr):
        # downscale
        h, w = frame_bgr.shape[:2]
        if w > self.sample_w:
            fw = self.sample_w
            fh = int(h * (fw / w))
            f = cv2.resize(frame_bgr, (fw, fh), interpolation=cv2.INTER_AREA)
        else:
            f = frame_bgr

        hsv = cv2.cvtColor(f, cv2.COLOR_BGR2HSV)
        s_mean = float(hsv[...,1].mean()) / 255.0
        v_mean = float(hsv[...,2].mean()) / 255.0

        b,g,r = cv2.split(f)
        rgb_corr = self._rgb_corr(r,g,b)

        # renk enerjisi (R-G ve R-B farklarının std’si; doygunluktan bağımsız ek sinyal)
        rg_std = float(np.std(r.astype(np.float32) - g.astype(np.float32))) / 255.0
        rb_std = float(np.std(r.astype(np.float32) - b.astype(np.float32))) / 255.0
        chroma_std = 0.5*(rg_std + rb_std)

        return s_mean, v_mean, rgb_corr, chroma_std

    def update(self, frame_bgr) -> bool:
        s, v, corr, cstd = self._features(frame_bgr)

        # iki yol: (1) düşük S+V (ama çok parlak değil - alevler parlak olabilir), 
        #         (2) çok yüksek RGB korelasyonu ve düşük renk farkı
        # Parlak sahneleri (V > 0.6) gece olarak algılama - bunlar beyaz alevler olabilir
        rule1 = (s < self.sat_thresh) and (v < self.bright_thresh) and (v < 0.6)
        rule2 = (corr > self.corr_thresh) and (cstd < 0.03) and (v < 0.5)  # ~gri benzeri ama karanlık

        is_night_like = bool(rule1 or rule2)
        self.buf.append(is_night_like)

        # zamansal onay
        return len(self.buf) == self.buf.maxlen and all(self.buf)

