"""
Static Object Filter test script.
Statik kırmızı objelerin filtrelendiğini test eder.
"""

import cv2
import numpy as np
from app.static_filter import StaticObjectFilter


def create_test_frame(width=1280, height=720, add_static_red=True, add_dynamic_fire=True):
    """Test frame oluştur."""
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :] = (50, 50, 50)  # Gri arka plan
    
    if add_static_red:
        # Statik kırmızı obje (tabela)
        cv2.rectangle(frame, (100, 100), (200, 200), (0, 0, 255), -1)
    
    if add_dynamic_fire:
        # Dinamik ateş (hareket + flicker)
        # Her frame'de biraz değişecek
        pass
    
    return frame


def test_static_object():
    """Statik obje testi."""
    print("=" * 60)
    print("TEST 1: Statik Kırmızı Obje (Tabela)")
    print("=" * 60)
    
    filter = StaticObjectFilter()
    
    # 15 frame boyunca aynı objeyi göster
    for i in range(15):
        frame = create_test_frame(add_static_red=True, add_dynamic_fire=False)
        filter.update_frame(frame)
        
        # Statik obje bbox
        bbox = [100, 100, 200, 200]
        
        is_static, scores = filter.is_static_object(frame, bbox, "fire")
        
        print(f"Frame {i+1:2d}: static={is_static}, flow={scores['flow']:.2f}, "
              f"std_v={scores['std_v']:.3f}, std_s={scores['std_s']:.3f}, iou={scores['iou']:.2f}")
        
        if i >= 12 and is_static:
            print("✅ Statik obje başarıyla tespit edildi!")
            break
    else:
        print("❌ Statik obje tespit edilemedi")


def test_dynamic_fire():
    """Dinamik ateş testi."""
    print("\n" + "=" * 60)
    print("TEST 2: Dinamik Ateş (Hareket + Flicker)")
    print("=" * 60)
    
    filter = StaticObjectFilter()
    
    # 15 frame boyunca değişen ateş
    for i in range(15):
        frame = create_test_frame(add_static_red=False, add_dynamic_fire=False)
        
        # Dinamik ateş - her frame'de biraz değişir
        x1 = 500 + np.random.randint(-10, 10)
        y1 = 300 + np.random.randint(-10, 10)
        x2 = x1 + 100 + np.random.randint(-5, 5)
        y2 = y1 + 100 + np.random.randint(-5, 5)
        
        # Renk de değişir (flicker)
        r = 255
        g = np.random.randint(50, 150)
        b = 0
        
        cv2.rectangle(frame, (x1, y1), (x2, y2), (b, g, r), -1)
        
        filter.update_frame(frame)
        
        bbox = [x1, y1, x2, y2]
        is_static, scores = filter.is_static_object(frame, bbox, "fire")
        
        print(f"Frame {i+1:2d}: static={is_static}, flow={scores['flow']:.2f}, "
              f"std_v={scores['std_v']:.3f}, std_s={scores['std_s']:.3f}, iou={scores['iou']:.2f}")
        
        if i >= 12 and not is_static:
            print("✅ Dinamik ateş başarıyla geçti!")
            break
    else:
        print("⚠️ Dinamik ateş statik olarak algılandı (beklenmedik)")


def test_mixed():
    """Karışık test - hem statik hem dinamik."""
    print("\n" + "=" * 60)
    print("TEST 3: Karışık (Statik Tabela + Dinamik Ateş)")
    print("=" * 60)
    
    filter = StaticObjectFilter()
    
    for i in range(15):
        frame = create_test_frame(add_static_red=False, add_dynamic_fire=False)
        
        # Statik tabela
        cv2.rectangle(frame, (100, 100), (200, 200), (0, 0, 255), -1)
        
        # Dinamik ateş
        x1 = 500 + np.random.randint(-10, 10)
        y1 = 300 + np.random.randint(-10, 10)
        x2 = x1 + 100 + np.random.randint(-5, 5)
        y2 = y1 + 100 + np.random.randint(-5, 5)
        r = 255
        g = np.random.randint(50, 150)
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, g, r), -1)
        
        filter.update_frame(frame)
        
        # Test 1: Statik tabela
        bbox_static = [100, 100, 200, 200]
        is_static_1, scores_1 = filter.is_static_object(frame, bbox_static, "fire")
        
        # Test 2: Dinamik ateş
        bbox_dynamic = [x1, y1, x2, y2]
        is_static_2, scores_2 = filter.is_static_object(frame, bbox_dynamic, "fire")
        
        print(f"Frame {i+1:2d}:")
        print(f"  Tabela:  static={is_static_1}, flow={scores_1['flow']:.2f}, std_v={scores_1['std_v']:.3f}")
        print(f"  Ateş:    static={is_static_2}, flow={scores_2['flow']:.2f}, std_v={scores_2['std_v']:.3f}")
        
        if i >= 12:
            if is_static_1 and not is_static_2:
                print("✅ Tabela bastırıldı, ateş geçti!")
                break
    else:
        print("⚠️ Beklenen sonuç alınamadı")


if __name__ == "__main__":
    print("\n🔥 Static Object Filter Test Suite 🔥\n")
    
    test_static_object()
    test_dynamic_fire()
    test_mixed()
    
    print("\n" + "=" * 60)
    print("Test tamamlandı!")
    print("=" * 60)
