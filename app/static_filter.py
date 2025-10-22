"""
Statik kırmızı/turuncu objeleri filtrelemek için kurallar.
Amaç: Tabelalar, lambalar, güneş yansımaları gibi statik objeleri ateş sanmamak.
"""

import cv2
import numpy as np
from collections import deque
from typing import Tuple, Dict
from loguru import logger


class StaticObjectFilter:
    """
    Statik kırmızı/turuncu objeleri tespit edip filtreler.
    
    Kurallar:
    1. Renk kapısı (HSV): H∈[0,40], S>0.35, V>0.65
    2. Hareket skoru: Optical flow < τ_flow
    3. ROI değişimi: Δarea < 3%, IoU > 0.95
    4. Flicker: std(V) < 0.04, std(S) < 0.05
    """
    
    def __init__(
        self,
        flow_threshold: float = 0.8,      # px/frame - hareket eşiği
        area_change_threshold: float = 0.03,  # 3% - alan değişim eşiği
        iou_threshold: float = 0.95,      # IoU eşiği (statik için)
        flicker_window: int = 12,         # Flicker için frame sayısı
        std_v_threshold: float = 0.04,    # V kanalı std eşiği
        std_s_threshold: float = 0.05,    # S kanalı std eşiği
        hsv_h_range: Tuple[int, int] = (0, 40),    # Hue range (kırmızı/turuncu)
        hsv_s_min: float = 0.35,          # Saturation minimum
        hsv_v_min: float = 0.65,          # Value minimum
    ):
        self.flow_threshold = flow_threshold
        self.area_change_threshold = area_change_threshold
        self.iou_threshold = iou_threshold
        self.flicker_window = flicker_window
        self.std_v_threshold = std_v_threshold
        self.std_s_threshold = std_s_threshold
        self.hsv_h_range = hsv_h_range
        self.hsv_s_min = hsv_s_min
        self.hsv_v_min = hsv_v_min
        
        # Tracking için geçmiş veriler
        self.prev_frame_gray = None
        self.roi_history: Dict[str, deque] = {}  # key: "x_y", value: deque of (bbox, hsv_stats)
        
    def _get_roi_key(self, bbox: list) -> str:
        """ROI için unique key oluştur (merkez koordinatları)."""
        x1, y1, x2, y2 = bbox
        cx = int((x1 + x2) / 2)
        cy = int((y1 + y2) / 2)
        # 50 piksel grid'e snap et (yakın ROI'ları birleştir)
        cx = (cx // 50) * 50
        cy = (cy // 50) * 50
        return f"{cx}_{cy}"
    
    def _calculate_iou(self, bbox1: list, bbox2: list) -> float:
        """İki bbox arasında IoU hesapla."""
        x1_1, y1_1, x2_1, y2_1 = bbox1
        x1_2, y1_2, x2_2, y2_2 = bbox2
        
        # Intersection
        x1_i = max(x1_1, x1_2)
        y1_i = max(y1_1, y1_2)
        x2_i = min(x2_1, x2_2)
        y2_i = min(y2_1, y2_2)
        
        if x2_i < x1_i or y2_i < y1_i:
            return 0.0
        
        intersection = (x2_i - x1_i) * (y2_i - y1_i)
        area1 = (x2_1 - x1_1) * (y2_1 - y1_1)
        area2 = (x2_2 - x1_2) * (y2_2 - y1_2)
        union = area1 + area2 - intersection
        
        return intersection / union if union > 0 else 0.0
    
    def _check_color_gate(self, frame: np.ndarray, bbox: list) -> bool:
        """
        Renk kapısı kontrolü: H∈[0,40], S>0.35, V>0.65
        Returns: True = geçer (ateş olabilir), False = bastır (statik kırmızı)
        """
        x1, y1, x2, y2 = [int(v) for v in bbox]
        roi = frame[y1:y2, x1:x2]
        
        if roi.size == 0:
            return True  # ROI boşsa geçir
        
        # BGR → HSV
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        h, s, v = cv2.split(hsv)
        
        # Normalize to [0, 1]
        h = h.astype(np.float32) / 180.0  # OpenCV H: 0-180
        s = s.astype(np.float32) / 255.0
        v = v.astype(np.float32) / 255.0
        
        # Ortalama değerler
        h_mean = np.mean(h)
        s_mean = np.mean(s)
        v_mean = np.mean(v)
        
        # Hue range kontrolü (kırmızı/turuncu: 0-40 derece)
        h_min, h_max = self.hsv_h_range
        h_in_range = (h_mean * 180) >= h_min and (h_mean * 180) <= h_max
        
        # Yüksek saturation + yüksek value = statik kırmızı obje (tabela, lamba)
        if h_in_range and s_mean > self.hsv_s_min and v_mean > self.hsv_v_min:
            # Statik kırmızı olabilir, diğer kurallara bak
            return True  # Henüz bastırma, flicker/flow kontrolüne bırak
        
        return True  # Renk kapısından geçer
    
    def _calculate_optical_flow(self, frame: np.ndarray, bbox: list) -> float:
        """
        ROI içinde optical flow hesapla.
        Returns: Ortalama flow magnitude (px/frame)
        """
        if self.prev_frame_gray is None:
            return 999.0  # İlk frame, flow hesaplanamaz - geçir
        
        x1, y1, x2, y2 = [int(v) for v in bbox]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        
        roi_prev = self.prev_frame_gray[y1:y2, x1:x2]
        roi_curr = gray[y1:y2, x1:x2]
        
        if roi_prev.size == 0 or roi_curr.size == 0:
            return 999.0
        
        # Farneback optical flow
        flow = cv2.calcOpticalFlowFarneback(
            roi_prev, roi_curr, None,
            pyr_scale=0.5, levels=3, winsize=15,
            iterations=3, poly_n=5, poly_sigma=1.2, flags=0
        )
        
        # Magnitude hesapla
        mag, _ = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        avg_flow = np.mean(mag)
        
        return float(avg_flow)
    
    def _calculate_flicker(self, roi_key: str) -> Tuple[float, float]:
        """
        Son N frame için ROI içi std(S) ve std(V) hesapla.
        Returns: (std_s, std_v)
        """
        if roi_key not in self.roi_history:
            return (999.0, 999.0)  # İlk görüş, flicker hesaplanamaz
        
        history = self.roi_history[roi_key]
        if len(history) < 3:
            return (999.0, 999.0)  # Yeterli veri yok
        
        # Son N frame'deki S ve V değerleri
        s_values = [item['s_mean'] for item in history]
        v_values = [item['v_mean'] for item in history]
        
        std_s = np.std(s_values)
        std_v = np.std(v_values)
        
        return (float(std_s), float(std_v))
    
    def _check_roi_stability(self, roi_key: str, bbox: list) -> Tuple[bool, float]:
        """
        ROI'nin statik olup olmadığını kontrol et.
        Returns: (is_static, iou)
        """
        if roi_key not in self.roi_history:
            return (False, 0.0)
        
        history = self.roi_history[roi_key]
        if len(history) == 0:
            return (False, 0.0)
        
        prev_item = history[-1]
        prev_bbox = prev_item['bbox']
        
        # IoU hesapla
        iou = self._calculate_iou(prev_bbox, bbox)
        
        # Alan değişimi
        area_prev = (prev_bbox[2] - prev_bbox[0]) * (prev_bbox[3] - prev_bbox[1])
        area_curr = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
        area_change = abs(area_curr - area_prev) / area_prev if area_prev > 0 else 1.0
        
        # Statik mi?
        is_static = (area_change < self.area_change_threshold) and (iou > self.iou_threshold)
        
        return (is_static, iou)
    
    def _update_history(self, roi_key: str, bbox: list, frame: np.ndarray):
        """ROI geçmişini güncelle."""
        if roi_key not in self.roi_history:
            self.roi_history[roi_key] = deque(maxlen=self.flicker_window)
        
        # HSV istatistikleri
        x1, y1, x2, y2 = [int(v) for v in bbox]
        roi = frame[y1:y2, x1:x2]
        
        if roi.size > 0:
            hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
            h, s, v = cv2.split(hsv)
            s = s.astype(np.float32) / 255.0
            v = v.astype(np.float32) / 255.0
            
            self.roi_history[roi_key].append({
                'bbox': bbox,
                's_mean': float(np.mean(s)),
                'v_mean': float(np.mean(v)),
            })
    
    def is_static_object(
        self, 
        frame: np.ndarray, 
        bbox: list,
        label: str = "fire"
    ) -> Tuple[bool, Dict[str, float]]:
        """
        Ana filtre fonksiyonu.
        
        Returns:
            (is_static, scores): 
                - is_static: True = statik obje (bastır), False = dinamik (ateş olabilir)
                - scores: Debug için skorlar
        """
        scores = {
            'flow': 999.0,
            'std_s': 999.0,
            'std_v': 999.0,
            'iou': 0.0,
            'is_static_roi': False,
        }
        
        # 1. Renk kapısı kontrolü
        if not self._check_color_gate(frame, bbox):
            return (True, scores)  # Renk kapısından geçemedi
        
        # 2. Optical flow hesapla
        flow_score = self._calculate_optical_flow(frame, bbox)
        scores['flow'] = flow_score
        
        # 3. ROI key ve geçmiş
        roi_key = self._get_roi_key(bbox)
        is_static_roi, iou = self._check_roi_stability(roi_key, bbox)
        scores['is_static_roi'] = is_static_roi
        scores['iou'] = iou
        
        # 4. Flicker hesapla
        std_s, std_v = self._calculate_flicker(roi_key)
        scores['std_s'] = std_s
        scores['std_v'] = std_v
        
        # 5. Geçmişi güncelle
        self._update_history(roi_key, bbox, frame)
        
        # 6. Karar ver
        # Statik ROI + düşük flow + düşük flicker = statik obje
        is_static = (
            is_static_roi and 
            flow_score < self.flow_threshold and
            std_v < self.std_v_threshold and
            std_s < self.std_s_threshold
        )
        
        if is_static:
            logger.debug(
                "Static object detected: flow={:.2f}, std_v={:.3f}, std_s={:.3f}, iou={:.2f}",
                flow_score, std_v, std_s, iou
            )
        
        return (is_static, scores)
    
    def update_frame(self, frame: np.ndarray):
        """Her frame'de çağrılmalı - optical flow için."""
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        self.prev_frame_gray = gray
    
    def reset(self):
        """Tüm geçmişi temizle."""
        self.prev_frame_gray = None
        self.roi_history.clear()
