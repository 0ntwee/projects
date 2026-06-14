#!/usr/bin/env python3
import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import numpy as np
import os
import sys
import urllib.request
import time

# === 1. Model download ===
MODEL_PATH = "face_landmarker.task"
if not os.path.exists(MODEL_PATH):
    print("Downloading model...")
    urllib.request.urlretrieve(
        "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task",
        MODEL_PATH
    )
    print("Model ready")

# === 2. Detector init ===
detector = vision.FaceLandmarker.create_from_options(
    vision.FaceLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=MODEL_PATH),
        num_faces=2,  # detect strangers
        min_face_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
)

# === 3. Camera setup ===
cap = cv2.VideoCapture(0, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

if not cap.isOpened():
    print("ERROR: Camera not found. Run: sudo usermod -aG video $USER")
    sys.exit(1)

screen_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
screen_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
gaze_smooth = None
stranger_timer = 0

print("Gaze Tracker started. Press ESC to exit...")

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
    
    # === Stranger detection ===
    if num_faces > 1:
        stranger_timer = time.time()
        cv2.putText(frame, "ALERT: Multiple faces detected!", 
                   (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        # Visual warning overlay
        overlay = np.zeros_like(frame, dtype=np.uint8)
        overlay[:, :] = (0, 0, 80)  # dark blue tint
        frame = cv2.addWeighted(frame, 0.7, overlay, 0.3, 0)
    elif time.time() - stranger_timer < 3.0:
        cv2.putText(frame, "Clear", (10, 30), 
                   cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
    
    # === Gaze tracking (only for single face) ===
    if num_faces == 1:
        lm = results.face_landmarks[0]
        
        # Left eye landmarks
        left_outer = np.array([lm[33].x * w, lm[33].y * h])
        left_inner = np.array([lm[133].x * w, lm[133].y * h])
        left_iris = np.array([lm[468].x * w, lm[468].y * h])
        
        # Right eye landmarks
        right_outer = np.array([lm[263].x * w, lm[263].y * h])
        right_inner = np.array([lm[362].x * w, lm[362].y * h])
        right_iris = np.array([lm[473].x * w, lm[473].y * h])
        
        # Draw eye contours
        cv2.circle(frame, tuple(left_outer.astype(int)), 35, (100, 100, 255), 1)
        cv2.circle(frame, tuple(right_outer.astype(int)), 35, (100, 100, 255), 1)
        
        # Draw irises
        cv2.circle(frame, tuple(left_iris.astype(int)), 8, (0, 0, 255), -1)
        cv2.circle(frame, tuple(right_iris.astype(int)), 8, (0, 0, 255), -1)
        
        # Calculate gaze direction (relative to eye center)
        left_center = (left_outer + left_inner) / 2
        right_center = (right_outer + right_inner) / 2
        
        left_offset = (left_iris - left_center) / 40.0  # normalize by eye size
        right_offset = (right_iris - right_center) / 40.0
        avg_offset = (left_offset + right_offset) / 2.0
        
        # Map to screen coordinates (simple linear mapping)
        gaze_x = int(np.clip(0.5 + avg_offset[0] * 1.8, 0.0, 1.0) * screen_w)
        gaze_y = int(np.clip(0.5 - avg_offset[1] * 1.5, 0.0, 1.0) * screen_h)
        
        # Smooth movement
        if gaze_smooth is None:
            gaze_smooth = np.array([gaze_x, gaze_y], dtype=float)
        else:
            gaze_smooth = 0.4 * np.array([gaze_x, gaze_y]) + 0.6 * gaze_smooth
        
        smooth_x, smooth_y = gaze_smooth.astype(int)
        
        # Draw gaze point
        cv2.circle(frame, (smooth_x, smooth_y), 20, (0, 255, 0), 2)
        cv2.circle(frame, (smooth_x, smooth_y), 5, (0, 255, 0), -1)
        cv2.putText(frame, f"Gaze: ({smooth_x},{smooth_y})", 
                   (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
    
    # Status bar
    status = f"Faces: {num_faces} | Press ESC to exit"
    cv2.putText(frame, status, (10, h - 15), 
               cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    
    # Show frame
    cv2.imshow('Gaze Tracker', frame)
    
    # Exit on ESC
    if cv2.waitKey(1) & 0xFF == 27:
        print("Exiting...")
        break

cap.release()
cv2.destroyAllWindows()
