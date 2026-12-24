#!/usr/bin/env python3
import cv2
import numpy as np
import matplotlib.pyplot as plt
import matplotlib
import sys
import argparse
import subprocess
import os

# Используем TkAgg для GUI
matplotlib.use('TkAgg')
plt.ion()

# Аргументы
parser = argparse.ArgumentParser()
parser.add_argument("--method", choices=["haar", "mediapipe", "dnn"], default="haar",
                    help="Метод детекции: haar, mediapipe, dnn")
args = parser.parse_args()

# === HAAR ===
if args.method == "haar":
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

# === DNN ===
elif args.method == "dnn":
    model_path = "res10_300x300_ssd_iter_140000_fp16.caffemodel"
    config_path = "deploy.prototxt"
    if not (os.path.exists(model_path) and os.path.exists(config_path)):
        print("Скачиваем DNN модель...")
        subprocess.run(["wget", "-q", "https://raw.githubusercontent.com/opencv/opencv/master/samples/dnn/face_detector/deploy.prototxt"])
        subprocess.run(["wget", "-q", "https://github.com/opencv/opencv_3rdparty/raw/dnn_samples_face_detector_20170830/res10_300x300_ssd_iter_140000_fp16.caffemodel"])
    net = cv2.dnn.readNetFromCaffe(config_path, model_path)

# === MEDIAPIPE ===
elif args.method == "mediapipe":
    try:
        import mediapipe as mp
        mp_face_detection = mp.solutions.face_detection
        mp_drawing = mp.solutions.drawing_utils
    except ImportError:
        print("Ошибка: не установлен mediapipe. Установите: pip install mediapipe", file=sys.stderr)
        sys.exit(1)

# Камера
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    print("Ошибка: камера не открыта", file=sys.stderr)
    sys.exit(1)

print(f"Тест метода: {args.method.upper()}")
print("Нажмите 'q' в окне графика для выхода.")

# График
fig, ax = plt.subplots(figsize=(8, 6))
ret, frame = cap.read()
img_plot = ax.imshow(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
ax.axis('off')
fig.tight_layout()

try:
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        display = frame.copy()

        if args.method == "haar":
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30)
            )
            for (x, y, w, h) in faces:
                cv2.rectangle(display, (x, y), (x + w, y + h), (0, 255, 0), 2)

        elif args.method == "dnn":
            h, w = frame.shape[:2]
            blob = cv2.dnn.blobFromImage(cv2.resize(frame, (300, 300)), 1.0,
                                         (300, 300), (104.0, 177.0, 123.0))
            net.setInput(blob)
            detections = net.forward()
            for i in range(detections.shape[2]):
                confidence = detections[0, 0, i, 2]
                if confidence > 0.5:
                    box = detections[0, 0, i, 3:7] * np.array([w, h, w, h])
                    (x, y, x1, y1) = box.astype("int")
                    cv2.rectangle(display, (x, y), (x1, y1), (0, 255, 0), 2)

        elif args.method == "mediapipe":
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            with mp_face_detection.FaceDetection(min_detection_confidence=0.5) as face_detection:
                results = face_detection.process(frame_rgb)
                if results.detections:
                    for detection in results.detections:
                        bboxC = detection.location_data.relative_bounding_box
                        h, w = frame.shape[:2]
                        x = int(bboxC.xmin * w)
                        y = int(bboxC.ymin * h)
                        w_box = int(bboxC.width * w)
                        h_box = int(bboxC.height * h)
                        cv2.rectangle(display, (x, y), (x + w_box, y + h_box), (0, 255, 0), 2)

        # Обновление
        img_plot.set_data(cv2.cvtColor(display, cv2.COLOR_BGR2RGB))
        plt.pause(0.001)

        if plt.waitforbuttonpress(0.01):
            break

except KeyboardInterrupt:
    pass

cap.release()
plt.close()
