#!/usr/bin/env python3
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import numpy as np
import os
import urllib.request
import time
import sys

# === 0. Обход проблем Wayland ===
os.environ['QT_QPA_PLATFORM'] = 'xcb'
cv2.namedWindow('Gaze Tracker', cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
cv2.resizeWindow('Gaze Tracker', 1280, 720)

# === 1. Скачиваем модель ===
MODEL_PATH = "face_landmarker.task"
if not os.path.exists(MODEL_PATH):
    print("Скачиваю модель...")
    urllib.request.urlretrieve(
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task",
        MODEL_PATH
    )
    print("✅ Модель готова")

# === 2. Инициализация детектора ===
detector = vision.FaceLandmarker.create_from_options(
    vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=MODEL_PATH),
        num_faces=2,
        min_face_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
)

# === 3. Камера ===
cap = cv2.VideoCapture(0, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

if not cap.isOpened():
    print("❌ Камера не открывается!")
    sys.exit(1)

screen_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
screen_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

# === 4. БЕЗОПАСНАЯ ПРОВЕРКА PYAUTOGUI ===
def check_pyautogui():
    try:
        import pyautogui
        # Проверяем доступ к дисплею
        pyautogui.size()
        return True, pyautogui
    except Exception as e:
        print(f"⚠️ pyautogui недоступен: {e}")
        print("Управление курсором отключено. Для включения:")
        print("1. Переключись на сессию X11 (GNOME on Xorg)")
        print("2. Или установи: xhost +SI:localuser:$USER")
        return False, None

PYAUTOGUI_AVAILABLE, pyautogui_module = check_pyautogui()

# === 5. СТАБИЛЬНАЯ КАЛИБРОВКА (без нестабильной компенсации головы) ===
def calibrate():
    print("\n" + "="*70)
    print("КАЛИБРОВКА ВЗГЛЯДА (9 точек)")
    print("❗ ВАЖНО: держи голову НЕПОДВИЖНО на каждой точке")
    print("1. Смотри ЧЁТКО на красную точку 3 секунды")
    print("2. Нажми ПРОБЕЛ для подтверждения")
    print("="*70 + "\n")
    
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
        
        cv2.circle(frame, points[point_idx], 25, (0, 0, 255), -1)
        cv2.circle(frame, points[point_idx], 30, (255, 255, 255), 2)
        cv2.putText(frame, f"Точка {point_idx+1}/9", (10, 30), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
        cv2.putText(frame, "Смотри на точку → нажми ПРОБЕЛ", (10, 60),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 0), 2)
        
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
                # СТАБИЛЬНАЯ МОДЕЛЬ: только смещение зрачка относительно глаза
                left_center = (np.array([lm[33].x, lm[33].y]) + 
                              np.array([lm[133].x, lm[133].y])) / 2
                right_center = (np.array([lm[263].x, lm[263].y]) + 
                               np.array([lm[362].x, lm[362].y])) / 2
                iris_left = np.array([lm[468].x, lm[468].y])
                iris_right = np.array([lm[473].x, lm[473].y])
                offset = (iris_left - left_center + iris_right - right_center) / 2
                
                screen_pos = np.array(points[point_idx]) / np.array([screen_w, screen_h])
                samples.append((offset, screen_pos))
            
            if samples:
                avg_offset = np.mean([s[0] for s in samples], axis=0)
                center = (screen_w//2, screen_h//2)
                end_x = int(center[0] + avg_offset[0] * 300)
                end_y = int(center[1] - avg_offset[1] * 200)
                cv2.line(frame, center, (end_x, end_y), (0, 255, 0), 2)
                cv2.circle(frame, (end_x, end_y), 8, (0, 255, 0), -1)
            
            cv2.imshow('Gaze Tracker', frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                return None
            elif key == ord(' '):
                break
        
        if len(samples) >= 25:
            offsets = np.array([s[0] for s in samples])
            screen_pos = np.array([s[1] for s in samples])
            calib_data.append((
                np.median(offsets, axis=0),
                np.mean(screen_pos, axis=0)
            ))
            print(f"✅ Точка {point_idx+1} ({len(samples)} сэмплов)")
            point_idx += 1
        else:
            print(f"❌ Точка {point_idx+1}: недостаточно данных")
            return None
    
    # Строим модель БЕЗ компенсации головы (стабильнее!)
    X = np.array([d[0] for d in calib_data])
    y = np.array([d[1] for d in calib_data])
    
    # Проверка на адекватность коэффициентов
    try:
        kx, bx = np.polyfit(X[:, 0], y[:, 0], 1)
        ky, by = np.polyfit(X[:, 1], y[:, 1], 1)
        
        # Валидация коэффициентов
        if abs(kx) > 50 or abs(ky) > 50 or abs(bx) > 2 or abs(by) > 2:
            print("\n⚠️ НЕСТАБИЛЬНАЯ КАЛИБРОВКА!")
            print("Коэффициенты вне допустимого диапазона:")
            print(f"   X = {kx:.2f} * offset_x + {bx:.2f}")
            print(f"   Y = {ky:.2f} * offset_y + {by:.2f}")
            print("Повтори калибровку, держа голову НЕПОДВИЖНО!")
            return None
        
        print("\n✅ Калибровка завершена!")
        print(f"   Коэффициенты: X = {kx:.2f} * offset_x + {bx:.2f}")
        print(f"                 Y = {ky:.2f} * offset_y + {by:.2f}")
        print("="*70 + "\n")
        return (kx, bx, ky, by)
    except Exception as e:
        print(f"❌ Ошибка расчёта модели: {e}")
        return None

# === 6. ОСНОВНОЙ ЦИКЛ ===
def main():
    print("Запускаю калибровку...")
    calib = None
    while calib is None:
        calib = calibrate()
        if calib is None:
            print("\n❓ Повторить калибровку? (y/n): ", end='', flush=True)
            # Простой способ ожидания ввода без блокировки камеры
            time.sleep(2)
            ret, frame = cap.read()
            if ret:
                cv2.putText(frame, "Повторить калибровку? Нажми 'y' или 'n'", 
                           (50, screen_h//2), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
                cv2.imshow('Gaze Tracker', frame)
                key = cv2.waitKey(3000) & 0xFF
                if key != ord('y'):
                    cap.release()
                    cv2.destroyAllWindows()
                    return
    
    kx, bx, ky, by = calib
    smooth_gaze = None
    cursor_enabled = False
    stranger_detected = False
    last_stranger_time = 0
    
    print("👁️  ТРЕКИНГ АКТИВЕН")
    print("ESC = выход")
    if PYAUTOGUI_AVAILABLE:
        print("Пробел = вкл/выкл управление курсором")
    else:
        print("⚠️ Управление курсором недоступно (см. сообщение выше)")
    print()
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        results = detector.detect(mp_image)
        
        h, w = frame.shape[:2]
        num_faces = len(results.face_landmarks) if results.face_landmarks else 0
        
        # Обнаружение посторонних
        if num_faces > 1:
            stranger_detected = True
            last_stranger_time = time.time()
            cv2.putText(frame, "⚠️ ВНИМАНИЕ: Обнаружено несколько лиц!", 
                       (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            overlay = np.zeros_like(frame, dtype=np.uint8)
            overlay[:, :] = (0, 0, 80)
            frame = cv2.addWeighted(frame, 0.7, overlay, 0.3, 0)
        elif stranger_detected and time.time() - last_stranger_time > 3.0:
            stranger_detected = False
        
        # Трекинг взгляда
        if results.face_landmarks and num_faces == 1:
            lm = results.face_landmarks[0]
            
            # Смещение зрачка относительно глаза (стабильная модель)
            left_center = (np.array([lm[33].x, lm[33].y]) + 
                          np.array([lm[133].x, lm[133].y])) / 2
            right_center = (np.array([lm[263].x, lm[263].y]) + 
                           np.array([lm[362].x, lm[362].y])) / 2
            iris_left = np.array([lm[468].x, lm[468].y])
            iris_right = np.array([lm[473].x, lm[473].y])
            offset = (iris_left - left_center + iris_right - right_center) / 2
            
            # Применяем калибровку
            screen_x = kx * offset[0] + bx
            screen_y = ky * offset[1] + by
            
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
            cv2.putText(frame, f"Взгляд: ({smooth_x}, {smooth_y})", 
                       (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            # Глаза для отладки
            for idx in [468, 473]:
                x, y = int(lm[idx].x * w), int(lm[idx].y * h)
                cv2.circle(frame, (x, y), 6, (0, 0, 255), -1)
            
            # Управление курсором (только если доступно)
            if cursor_enabled and PYAUTOGUI_AVAILABLE:
                screen_width, screen_height = pyautogui_module.size()
                pyautogui_module.moveTo(
                    int(smooth_x * screen_width / screen_w),
                    int(smooth_y * screen_height / screen_h),
                    duration=0.1
                )
                cv2.putText(frame, "🖱️ УПРАВЛЕНИЕ КУРСОРОМ: ВКЛ", 
                           (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        
        # Статус
        status = f"Лиц: {num_faces}"
        if PYAUTOGUI_AVAILABLE:
            status += f" | Курсор: {'ВКЛ' if cursor_enabled else 'ВЫКЛ'}"
        if stranger_detected:
            status += " | 🚨 ПОСТОРОННИЙ!"
        cv2.putText(frame, status, 
                   (10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        cv2.imshow('Gaze Tracker', frame)
        
        key = cv2.waitKey(1) & 0xFF
        if key == 27:  # ESC
            print("👋 Выход")
            break
        elif key == ord(' ') and PYAUTOGUI_AVAILABLE:  # Пробел
            cursor_enabled = not cursor_enabled
            state = "ВКЛ" if cursor_enabled else "ВЫКЛ"
            print(f"🖱️ Управление курсором: {state}")
    
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    main()
