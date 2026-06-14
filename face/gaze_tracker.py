#!/usr/bin/env python3
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import numpy as np
import os
import sys
import urllib.request
import subprocess
import time
import math

# === 0. Проверка зависимостей ===
try:
    import pyautogui
    PYAUTOGUI_AVAILABLE = True
except ImportError:
    print("⚠️ pyautogui не установлен. Управление курсором недоступно.")
    print("Установи: pip install --user pyautogui")
    PYAUTOGUI_AVAILABLE = False

# === 1. Скачиваем модель ===
MODEL_PATH = "face_landmarker.task"
if not os.path.exists(MODEL_PATH):
    print("Скачиваю модель трекинга лица...")
    urllib.request.urlretrieve(
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task",
        MODEL_PATH
    )
    print("✅ Модель готова")

# === 2. Инициализация детектора ===
detector = vision.FaceLandmarker.create_from_options(
    vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=MODEL_PATH),
        num_faces=1,
        min_face_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
)

# === 3. Открываем камеру ===
cap = cv2.VideoCapture(0, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

if not cap.isOpened():
    print("❌ Камера не открывается! Выполни: sudo usermod -aG video $USER и перезайди в систему")
    sys.exit(1)

# === 4. Калибровка взгляда ===
def calibrate(cap, detector):
    print("\n" + "="*50)
    print("КАЛИБРОВКА ВЗГЛЯДА")
    print("="*50)
    print("Посмотри на появляющуюся точку и нажми ПРОБЕЛ")
    print("Порядок: ЦЕНТР → ВЕРХ-ЛЕВО → ВЕРХ-ПРАВО → НИЗ-ЛЕВО → НИЗ-ПРАВО")
    
    screen_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    screen_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    points = [
        (screen_w//2, screen_h//2),          # Центр
        (int(screen_w*0.2), int(screen_h*0.2)),  # Верх-лево
        (int(screen_w*0.8), int(screen_h*0.2)),  # Верх-право
        (int(screen_w*0.2), int(screen_h*0.8)),  # Низ-лево
        (int(screen_w*0.8), int(screen_h*0.8)),  # Низ-право
    ]
    
    calibration_data = []
    point_idx = 0
    
    while point_idx < len(points):
        ret, frame = cap.read()
        if not ret:
            continue
        frame = cv2.flip(frame, 1)
        
        # Рисуем точку калибровки
        cv2.circle(frame, points[point_idx], 15, (0, 0, 255), -1)
        cv2.putText(frame, f"КАЛИБРОВКА: Точка {point_idx+1}/5", 
                   (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        cv2.putText(frame, "Нажми ПРОБЕЛ когда будешь смотреть на точку", 
                   (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 1)
        
        cv2.imshow('Gaze Security', frame)
        key = cv2.waitKey(1) & 0xFF
        
        if key == ord(' '):  # Пробел = зафиксировать точку
            # Ждём стабилизации взгляда
            gaze_samples = []
            for _ in range(15):
                ret, frame = cap.read()
                if not ret:
                    continue
                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                results = detector.detect(mp_image)
                
                if results.face_landmarks:
                    lm = results.face_landmarks[0]
                    left = np.array([lm[468].x, lm[468].y])  # левый ирис
                    right = np.array([lm[473].x, lm[473].y]) # правый ирис
                    avg = (left + right) / 2.0
                    gaze_samples.append(avg)
                time.sleep(0.03)
            
            if gaze_samples:
                avg_gaze = np.mean(gaze_samples, axis=0)
                calibration_data.append((avg_gaze, np.array(points[point_idx]) / np.array([screen_w, screen_h])))
                print(f"✅ Точка {point_idx+1} зафиксирована")
                point_idx += 1
            else:
                print("⚠️ Не удалось зафиксировать взгляд. Повтори.")
        
        elif key == 27:  # ESC = отмена калибровки
            print("Калибровка отменена")
            return None
    
    # Рассчитываем матрицу трансформации (линейная регрессия)
    gaze_coords = np.array([g for g, _ in calibration_data])
    screen_coords = np.array([s for _, s in calibration_data])
    
    # Простая линейная трансформация: screen = A * gaze + b
    A, residuals, rank, s = np.linalg.lstsq(
        np.hstack([gaze_coords, np.ones((len(gaze_coords), 1))]),
        screen_coords,
        rcond=None
    )
    
    print("✅ Калибровка завершена!")
    print("="*50 + "\n")
    return A, screen_w, screen_h

# === 5. Основной цикл ===
def main():
    # Калибровка при старте
    calib_result = calibrate(cap, detector)
    if calib_result is None:
        cap.release()
        cv2.destroyAllWindows()
        return
    
    A, screen_w, screen_h = calib_result
    cursor_enabled = False
    stranger_detected = False
    last_stranger_time = 0
    STRANGER_COOLDOWN = 3.0  # секунды между уведомлениями
    
    print("👁️ СИСТЕМА АКТИВНА")
    print("Пробел = вкл/выкл управление курсором")
    print("ESC = выход\n")
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        results = detector.detect(mp_image)
        
        h, w = frame.shape[:2]
        current_faces = len(results.face_landmarks) if results.face_landmarks else 0
        
        # === Обнаружение посторонних ===
        if current_faces > 1:
            stranger_detected = True
            last_stranger_time = time.time()
            cv2.putText(frame, "⚠️ ВНИМАНИЕ: Обнаружено несколько лиц!", 
                       (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            # Звуковое уведомление (один раз за кулдаун)
            if time.time() - last_stranger_time > STRANGER_COOLDOWN:
                os.system('play -q /usr/share/sounds/freedesktop/stereo/dialog-warning.oga 2>/dev/null || beep -f 1000 -l 200 2>/dev/null')
        elif stranger_detected and time.time() - last_stranger_time > 5.0:
            stranger_detected = False
        
        # === Трекинг взгляда ===
        gaze_point = None
        if results.face_landmarks and current_faces == 1:
            lm = results.face_landmarks[0]
            left = np.array([lm[468].x, lm[468].y])
            right = np.array([lm[473].x, lm[473].y])
            avg_gaze = (left + right) / 2.0
            
            # Применяем калибровку
            gaze_norm = np.dot(np.hstack([avg_gaze, 1]), A)
            gaze_x = int(np.clip(gaze_norm[0] * screen_w, 0, screen_w - 1))
            gaze_y = int(np.clip(gaze_norm[1] * screen_h, 0, screen_h - 1))
            gaze_point = (gaze_x, gaze_y)
            
            # Визуализация взгляда
            cv2.circle(frame, gaze_point, 15, (0, 255, 0), 2)
            cv2.circle(frame, gaze_point, 5, (0, 255, 0), -1)
            cv2.putText(frame, f"Взгляд: ({gaze_x}, {gaze_y})", 
                       (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            
            # Управление курсором
            if cursor_enabled and PYAUTOGUI_AVAILABLE:
                # Сглаживание движения
                screen_x = int(gaze_x * (pyautogui.size().width / screen_w))
                screen_y = int(gaze_y * (pyautogui.size().height / screen_h))
                pyautogui.moveTo(screen_x, screen_y, duration=0.1)
                cv2.putText(frame, "🖱️ УПРАВЛЕНИЕ КУРСОРОМ: ВКЛ", 
                           (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
        
        # === Статус системы ===
        status = f"Лиц: {current_faces} | Курсор: {'ВКЛ' if cursor_enabled else 'ВЫКЛ'}"
        if stranger_detected:
            status += " | 🚨 ПОСТОРОННИЙ!"
            # Затемнение экрана (визуальное предупреждение)
            overlay = frame.copy()
            cv2.rectangle(overlay, (0, 0), (w, h), (0, 0, 100), -1)
            cv2.addWeighted(overlay, 0.4, frame, 0.6, 0, frame)
        
        cv2.putText(frame, status, 
                   (10, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        
        # Отображение
        cv2.imshow('Gaze Security', frame)
        key = cv2.waitKey(1) & 0xFF
        
        if key == 27:  # ESC
            break
        elif key == ord(' '):  # Пробел = переключение курсора
            cursor_enabled = not cursor_enabled
            if cursor_enabled and not PYAUTOGUI_AVAILABLE:
                cursor_enabled = False
                print("❌ pyautogui не установлен. Установи: pip install --user pyautogui")
            else:
                state = "ВКЛЮЧЕНО" if cursor_enabled else "ВЫКЛЮЧЕНО"
                print(f"🖱️ Управление курсором: {state}")
    
    # Завершение
    cap.release()
    cv2.destroyAllWindows()
    print("\n👋 Система остановлена")

if __name__ == "__main__":
    # Обход проблем с Wayland
    os.environ['QT_QPA_PLATFORM'] = 'xcb'
    main()
