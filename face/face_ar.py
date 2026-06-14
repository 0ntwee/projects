#!/usr/bin/env python3
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import os
import sys

# Автоматическая загрузка модели, если её нет
MODEL_PATH = "face_landmarker.task"
if not os.path.exists(MODEL_PATH):
    print("⚠️ Модель не найдена. Скачиваю...")
    import urllib.request
    url = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task"
    try:
        urllib.request.urlretrieve(url, MODEL_PATH)
        print("✅ Модель скачана")
    except Exception as e:
        print(f"❌ Ошибка загрузки модели: {e}")
        sys.exit(1)

# Настройка детектора
base_options = python.BaseOptions(model_asset_path=MODEL_PATH)
options = vision.FaceLandmarkerOptions(
    base_options=base_options,
    num_faces=1,
    min_face_detection_confidence=0.5,
    min_tracking_confidence=0.5,
)
detector = vision.FaceLandmarker.create_from_options(options)

# Камера
cap = cv2.VideoCapture(0)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

print("📸 Нажми ESC для выхода")

while cap.isOpened():
    success, frame = cap.read()
    if not success:
        continue

    # Зеркальное отображение
    frame = cv2.flip(frame, 1)
    
    # Конвертация в RGB
    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
    
    # Детекция
    detection_result = detector.detect(mp_image)
    
    # Визуализация
    if detection_result.face_landmarks:
        for landmarks in detection_result.face_landmarks:
            h, w = frame.shape[:2]
            
            # Индексы ключевых точек глаз (по схеме MediaPipe)
            LEFT_IRIS = 468    # центр левого ириса
            RIGHT_IRIS = 473   # центр правого ириса
            LEFT_EYE_OUTER = 33
            RIGHT_EYE_OUTER = 263
            
            # Рисуем зрачки
            for idx, color in [(LEFT_IRIS, (255, 0, 0)), (RIGHT_IRIS, (255, 0, 0))]:
                lm = landmarks[idx]
                x, y = int(lm.x * w), int(lm.y * h)
                cv2.circle(frame, (x, y), 8, color, -1)
            
            # Рисуем "очки"
            left = landmarks[LEFT_EYE_OUTER]
            right = landmarks[RIGHT_EYE_OUTER]
            x1, y1 = int(left.x * w), int(left.y * h)
            x2, y2 = int(right.x * w), int(right.y * h)
            cv2.line(frame, (x1, y1), (x2, y2), (0, 255, 255), 3)
            
            # Добавляем "усы" для прикола 😄
            nose_tip = landmarks[1]
            nx, ny = int(nose_tip.x * w), int(nose_tip.y * h)
            cv2.line(frame, (nx - 30, ny + 10), (nx + 30, ny + 10), (0, 0, 255), 2)

    cv2.imshow('Face AR Tracker (MediaPipe 0.10+)', frame)
    
    if cv2.waitKey(5) & 0xFF == 27:  # ESC
        break

cap.release()
cv2.destroyAllWindows()
print("👋 Выход")
