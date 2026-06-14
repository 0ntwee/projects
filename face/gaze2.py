#!/usr/bin/env python3
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import numpy as np
import os
import urllib.request
import time  # <-- ИСПРАВЛЕНО: добавлен импорт

# === 1. Скачиваем модель один раз ===
MODEL_PATH = "face_landmarker.task"
if not os.path.exists(MODEL_PATH):
    print("Downloading model...")
    urllib.request.urlretrieve(
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task",
        MODEL_PATH
    )
    print("Model ready")

# === 2. Инициализация детектора ===
detector = vision.FaceLandmarker.create_from_options(
    vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=MODEL_PATH),
        num_faces=1,
        min_face_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
)

# === 3. Настройка камеры ===
cap = cv2.VideoCapture(0, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

if not cap.isOpened():
    print("ERROR: Camera not found")
    exit()

screen_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
screen_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

# === 4. КАЛИБРОВКА (9 точек, 30 сэмплов, медиана) ===
def calibrate():
    print("\n" + "="*50)
    print("КАЛИБРОВКА (9 точек)")
    print("1. Смотри ЧЁТКО на красную точку 3 секунды")
    print("2. Нажми ПРОБЕЛ для подтверждения")
    print("3. Держи голову НЕПОДВИЖНО")
    print("="*50 + "\n")
    
    points = [
        (screen_w//2, screen_h//2),          # Центр
        (int(screen_w*0.2), int(screen_h*0.2)),  # Верх-лево
        (int(screen_w*0.8), int(screen_h*0.2)),  # Верх-право
        (int(screen_w*0.2), int(screen_h*0.8)),  # Низ-лево
        (int(screen_w*0.8), int(screen_h*0.8)),  # Низ-право
        (screen_w//2, int(screen_h*0.2)),     # Верх-центр
        (screen_w//2, int(screen_h*0.8)),     # Низ-центр
        (int(screen_w*0.2), screen_h//2),     # Лево-центр
        (int(screen_w*0.8), screen_h//2),     # Право-центр
    ]
    
    calib_data = []
    point_idx = 0
    
    while point_idx < len(points):
        ret, frame = cap.read()
        if not ret:
            continue
        frame = cv2.flip(frame, 1)
        
        # Рисуем точку калибровки
        cv2.circle(frame, points[point_idx], 25, (0, 0, 255), -1)
        cv2.circle(frame, points[point_idx], 30, (255, 255, 255), 2)
        cv2.putText(frame, f"Point {point_idx+1}/9", (10, 30), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
        cv2.putText(frame, "Look AT red dot -> SPACE", (10, 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
        
        # Собираем 30 стабильных сэмплов
        samples = []
        start_time = time.time()
        while len(samples) < 30 and time.time() - start_time < 5:
            ret, f = cap.read()
            if not ret:
                continue
            f = cv2.flip(f, 1)
            rgb = cv2.cvtColor(f, cv2.COLOR_BGR2RGB)
            mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            res = detector.detect(mp_img)
            
            if res.face_landmarks:
                lm = res.face_landmarks[0]
                # ТОЛЬКО смещение зрачка (без компенсации головы!)
                left_center = (np.array([lm[33].x, lm[33].y]) + 
                              np.array([lm[133].x, lm[133].y])) / 2
                right_center = (np.array([lm[263].x, lm[263].y]) + 
                               np.array([lm[362].x, lm[362].y])) / 2
                iris_left = np.array([lm[468].x, lm[468].y])
                iris_right = np.array([lm[473].x, lm[473].y])
                
                offset_left = iris_left - left_center
                offset_right = iris_right - right_center
                avg_offset = (offset_left + offset_right) / 2.0
                
                screen_pos = np.array(points[point_idx]) / np.array([screen_w, screen_h])
                samples.append((avg_offset, screen_pos))
            
            # Визуальная обратная связь
            if samples:
                avg_offset = np.mean(samples, axis=0)[0]
                center = (screen_w//2, screen_h//2)
                end_x = int(center[0] + avg_offset[0] * 300)
                end_y = int(center[1] - avg_offset[1] * 200)
                cv2.line(frame, center, (end_x, end_y), (0, 255, 0), 2)
                cv2.circle(frame, (end_x, end_y), 8, (0, 255, 0), -1)
            
            cv2.imshow('CALIBRATION', frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:  # ESC
                return None
            elif key == ord(' '):  # SPACE — принудительно завершить сбор сэмплов для этой точки
                break
        
        if len(samples) >= 25:
            offsets = np.array([s[0] for s in samples])
            screen_pos = np.array([s[1] for s in samples])
            calib_data.append((
                np.median(offsets, axis=0),  # Медиана вместо среднего
                np.mean(screen_pos, axis=0)
            ))
            print(f"✅ Point {point_idx+1} ({len(samples)} samples)")
            point_idx += 1
        else:
            print(f"❌ Point {point_idx+1}: too few samples ({len(samples)}), retry")
    
    # Строим линейную модель (отдельно для X и Y)
    X = np.array([d[0] for d in calib_data])
    y = np.array([d[1] for d in calib_data])
    
    kx, bx = np.polyfit(X[:, 0], y[:, 0], 1)
    ky, by = np.polyfit(X[:, 1], y[:, 1], 1)
    
    print("\n✅ Calibration complete!")
    print(f"   Model: X = {kx:.2f} * offset_x + {bx:.2f}")
    print(f"          Y = {ky:.2f} * offset_y + {by:.2f}")
    print("="*50 + "\n")
    return (kx, bx, ky, by)

# === 5. ОСНОВНОЙ ЦИКЛ ===
def main():
    calib = calibrate()
    if not calib:
        cap.release()
        cv2.destroyAllWindows()
        return
    
    kx, bx, ky, by = calib
    smooth_gaze = None
    
    print("TRACKING MODE ACTIVE")
    print("Press ESC to exit\n")
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        results = detector.detect(mp_image)
        
        h, w = frame.shape[:2]
        
        if results.face_landmarks:
            lm = results.face_landmarks[0]
            
            # Вычисляем смещение зрачка
            left_center = (np.array([lm[33].x, lm[33].y]) + 
                          np.array([lm[133].x, lm[133].y])) / 2
            right_center = (np.array([lm[263].x, lm[263].y]) + 
                           np.array([lm[362].x, lm[362].y])) / 2
            iris_left = np.array([lm[468].x, lm[468].y])
            iris_right = np.array([lm[473].x, lm[473].y])
            
            offset_left = iris_left - left_center
            offset_right = iris_right - right_center
            avg_offset = (offset_left + offset_right) / 2.0
            
            # Применяем калибровку
            screen_x = kx * avg_offset[0] + bx
            screen_y = ky * avg_offset[1] + by
            
            screen_x = np.clip(screen_x, 0.0, 1.0)
            screen_y = np.clip(screen_y, 0.0, 1.0)
            
            gaze_x = int(screen_x * screen_w)
            gaze_y = int(screen_y * screen_h)
            
            # Сглаживание
            if smooth_gaze is None:
                smooth_gaze = np.array([gaze_x, gaze_y], dtype=float)
            else:
                smooth_gaze = 0.3 * np.array([gaze_x, gaze_y]) + 0.7 * smooth_gaze
            
            smooth_x, smooth_y = smooth_gaze.astype(int)
            
            # Визуализация
            cv2.circle(frame, (smooth_x, smooth_y), 25, (0, 255, 0), 2)
            cv2.circle(frame, (smooth_x, smooth_y), 5, (0, 255, 0), -1)
            cv2.putText(frame, f"LOOKING AT: ({smooth_x}, {smooth_y})", 
                       (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            # Рисуем глаза для отладки
            for idx, color in [(468, (0, 0, 255)), (473, (0, 0, 255))]:
                x, y = int(lm[idx].x * w), int(lm[idx].y * h)
                cv2.circle(frame, (x, y), 6, color, -1)
        
        cv2.putText(frame, "ESC to exit", (10, h - 15), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        cv2.imshow('Gaze Tracker', frame)
        
        if cv2.waitKey(1) & 0xFF == 27:
            print("Exiting...")
            break
    
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    os.environ['QT_QPA_PLATFORM'] = 'xcb'  # Обход проблем Wayland
    main()
