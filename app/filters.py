import cv2
import numpy as np


def bbox_area(xyxy) -> float:
    x1, y1, x2, y2 = xyxy
    return max(0.0, (x2 - x1)) * max(0.0, (y2 - y1))


def min_area_ok(xyxy, min_area: int) -> bool:
    return bbox_area(xyxy) >= float(min_area)


def enhance_frame_quality(frame: np.ndarray, enable: bool = True) -> np.ndarray:
    """
    Enhance frame quality with various filters.
    
    Args:
        frame: Input BGR frame
        enable: Enable enhancement (default True)
    
    Returns:
        Enhanced frame
    """
    if not enable or frame is None:
        return frame
    
    try:
        # 1. Denoise (reduce noise while preserving edges)
        # fastNlMeansDenoisingColored is good but slow
        # Use bilateral filter for speed/quality balance
        denoised = cv2.bilateralFilter(frame, d=5, sigmaColor=50, sigmaSpace=50)
        
        # 2. Sharpen (enhance edges and details)
        kernel = np.array([[-1,-1,-1],
                          [-1, 9,-1],
                          [-1,-1,-1]]) / 1.0
        sharpened = cv2.filter2D(denoised, -1, kernel)
        
        # 3. Contrast enhancement (CLAHE - Contrast Limited Adaptive Histogram Equalization)
        # Convert to LAB color space
        lab = cv2.cvtColor(sharpened, cv2.COLOR_BGR2LAB)
        l_channel, a_channel, b_channel = cv2.split(lab)
        
        # Apply CLAHE to L channel
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        l_enhanced = clahe.apply(l_channel)
        
        # Merge back
        enhanced_lab = cv2.merge([l_enhanced, a_channel, b_channel])
        enhanced = cv2.cvtColor(enhanced_lab, cv2.COLOR_LAB2BGR)
        
        return enhanced
    except Exception:
        # If enhancement fails, return original
        return frame


def enhance_frame_fast(frame: np.ndarray, enable: bool = True) -> np.ndarray:
    """
    Fast frame enhancement (lighter processing).
    
    Args:
        frame: Input BGR frame
        enable: Enable enhancement (default True)
    
    Returns:
        Enhanced frame
    """
    if not enable or frame is None:
        return frame
    
    try:
        # Fast sharpening only
        kernel = np.array([[0, -1, 0],
                          [-1, 5, -1],
                          [0, -1, 0]])
        sharpened = cv2.filter2D(frame, -1, kernel)
        
        # Slight contrast boost
        alpha = 1.1  # Contrast control (1.0-3.0)
        beta = 10    # Brightness control (0-100)
        enhanced = cv2.convertScaleAbs(sharpened, alpha=alpha, beta=beta)
        
        return enhanced
    except Exception:
        return frame
