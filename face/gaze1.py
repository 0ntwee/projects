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
        num_faces=1,
        min_face_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
)

# === 3. Camera setup ===
cap = cv2.VideoCapture(0, cv2.CAP_V4L2)
cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)  # Higher res for better accuracy
cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

if not cap.isOpened():
    print("ERROR: Camera not found")
    sys.exit(1)

screen_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
screen_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
calibration_data = []
gaze_model = None

# === 4. 9-POINT CALIBRATION (critical for accuracy) ===
def run_calibration():
    global calibration_data
    calibration_data = []
    points = [
        (int(screen_w * 0.5), int(screen_h * 0.5)),   # Center
        (int(screen_w * 0.1), int(screen_h * 0.1)),   # Top-left
        (int(screen_w * 0.9), int(screen_h * 0.1)),   # Top-right
        (int(screen_w * 0.1), int(screen_h * 0.9)),   # Bottom-left
        (int(screen_w * 0.9), int(screen_h * 0.9)),   # Bottom-right
        (int(screen_w * 0.5), int(screen_h * 0.1)),   # Top-center
        (int(screen_w * 0.5), int(screen_h * 0.9)),   # Bottom-center
        (int(screen_w * 0.1), int(screen_h * 0.5)),   # Left-center
        (int(screen_w * 0.9), int(screen_h * 0.5)),   # Right-center
    ]
    
    print("CALIBRATION: Look at red dot -> Press SPACE when ready")
    print("Order: Center, Corners, Edges (9 points total)")
    
    for idx, (px, py) in enumerate(points):
        samples = []
        while len(samples) < 25:  # 25 stable samples per point
            ret, frame = cap.read()
            if not ret:
                continue
            frame = cv2.flip(frame, 1)
            
            # Draw calibration dot
            cv2.circle(frame, (px, py), 25, (0, 0, 255), -1)
            cv2.circle(frame, (px, py), 30, (255, 255, 255), 2)
            cv2.putText(frame, f"Point {idx+1}/9", (10, 30), 
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
            cv2.putText(frame, f"Samples: {len(samples)}/25", (10, 60),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 1)
            
            # Process frame for gaze estimation
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            results = detector.detect(mp_image)
            
            if results.face_landmarks:
                lm = results.face_landmarks[0]
                # Get eye centers and irises
                left_center = ((np.array([lm[33].x, lm[33].y]) + 
                               np.array([lm[133].x, lm[133].y])) / 2.0)
                right_center = ((np.array([lm[263].x, lm[263].y]) + 
                                np.array([lm[362].x, lm[362].y])) / 2.0)
                left_iris = np.array([lm[468].x, lm[468].y])
                right_iris = np.array([lm[473].x, lm[473].y])
                
                # Gaze vector (relative to eye center)
                left_vec = left_iris - left_center
                right_vec = right_iris - right_center
                avg_vec = (left_vec + right_vec) / 2.0
                
                # Head rotation compensation (nose vs eye line)
                nose = np.array([lm[1].x, lm[1].y])
                eye_mid = (left_center + right_center) / 2.0
                head_vec = nose - eye_mid
                
                samples.append((avg_vec.copy(), head_vec.copy(), np.array([px/screen_w, py/screen_h])))
            
            cv2.imshow('Gaze Calibration', frame)
            if cv2.waitKey(1) & 0xFF == ord(' '):
                if len(samples) >= 15:
                    break  # Accept early if enough samples
        
        if samples:
            calibration_data.extend(samples)
            print(f"Point {idx+1}: {len(samples)} samples captured")
        else:
            print(f"Point {idx+1}: FAILED - retry calibration")
            return False
    
    cv2.destroyAllWindows()
    return True

# === 5. Build gaze model ===
def build_gaze_model():
    global gaze_model
    if len(calibration_data) < 50:
        print("ERROR: Not enough calibration data")
        return False
    
    # Features: [gaze_x, gaze_y, head_x, head_y]
    X = []
    y = []
    
    for gaze_vec, head_vec, screen_pos in calibration_data:
        X.append([gaze_vec[0], gaze_vec[1], head_vec[0], head_vec[1]])
        y.append(screen_pos)
    
    X = np.array(X)
    y = np.array(y)
    
    # Simple linear regression per axis
    A_x, residuals, rank, s = np.linalg.lstsq(
        np.hstack([X, np.ones((X.shape[0], 1))]),
        y[:, 0],
        rcond=None
    )
    A_y, residuals, rank, s = np.linalg.lstsq(
        np.hstack([X, np.ones((X.shape[0], 1))]),
        y[:, 1],
        rcond=None
    )
    
    gaze_model = (A_x, A_y)
    print(f"Gaze model built with {len(calibration_data)} samples")
    return True

# === 6. Main loop ===
def main():
    global gaze_model
    
    # Calibration phase
    if not run_calibration():
        print("Calibration failed - exiting")
        cap.release()
        cv2.destroyAllWindows()
        return
    
    if not build_gaze_model():
        print("Model building failed")
        cap.release()
        cv2.destroyAllWindows()
        return
    
    # Tracking phase
    print("\nTRACKING MODE ACTIVE")
    print("Press ESC to exit")
    
    smooth_gaze = None
    last_time = time.time()
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        results = detector.detect(mp_image)
        
        h, w = frame.shape[:2]
        current_gaze = None
        
        if results.face_landmarks and gaze_model:
            lm = results.face_landmarks[0]
            
            # Eye centers
            left_center = ((np.array([lm[33].x, lm[33].y]) + 
                           np.array([lm[133].x, lm[133].y])) / 2.0)
            right_center = ((np.array([lm[263].x, lm[263].y]) + 
                            np.array([lm[362].x, lm[362].y])) / 2.0)
            left_iris = np.array([lm[468].x, lm[468].y])
            right_iris = np.array([lm[473].x, lm[473].y])
            
            # Gaze vectors
            left_vec = left_iris - left_center
            right_vec = right_iris - right_center
            avg_gaze_vec = (left_vec + right_vec) / 2.0
            
            # Head rotation vector
            nose = np.array([lm[1].x, lm[1].y])
            eye_mid = (left_center + right_center) / 2.0
            head_vec = nose - eye_mid
            
            # Predict screen position using calibrated model
            A_x, A_y = gaze_model
            features = np.array([avg_gaze_vec[0], avg_gaze_vec[1], head_vec[0], head_vec[1], 1.0])
            screen_x_norm = np.clip(np.dot(A_x, features), 0.0, 1.0)
            screen_y_norm = np.clip(np.dot(A_y, features), 0.0, 1.0)
            
            # Convert to pixels
            gaze_x = int(screen_x_norm * screen_w)
            gaze_y = int(screen_y_norm * screen_h)
            current_gaze = (gaze_x, gaze_y)
            
            # Exponential smoothing (adaptive based on head movement)
            head_speed = np.linalg.norm(head_vec) * 100
            alpha = 0.3 if head_speed > 0.1 else 0.6  # Faster smoothing when head stable
            
            if smooth_gaze is None:
                smooth_gaze = np.array([gaze_x, gaze_y], dtype=float)
            else:
                smooth_gaze = alpha * np.array([gaze_x, gaze_y]) + (1 - alpha) * smooth_gaze
            
            smooth_x, smooth_y = smooth_gaze.astype(int)
            
            # Draw gaze point with accuracy indicator
            cv2.circle(frame, (smooth_x, smooth_y), 25, (0, 255, 0), 2)
            cv2.circle(frame, (smooth_x, smooth_y), 5, (0, 255, 0), -1)
            cv2.putText(frame, f"LOOKING AT: ({smooth_x}, {smooth_y})", 
                       (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            
            # Draw eyes for debugging
            for coords, color in [
                (left_center * [w, h], (255, 100, 100)),
                (right_center * [w, h], (255, 100, 100)),
                (left_iris * [w, h], (0, 0, 255)),
                (right_iris * [w, h], (0, 0, 255))
            ]:
                cv2.circle(frame, tuple(coords.astype(int)), 5, color, -1)
        
        # Status bar
        fps = 1.0 / (time.time() - last_time + 0.001)
        last_time = time.time()
        cv2.putText(frame, f"FPS: {fps:.1f} | ESC to exit", 
                   (10, h - 15), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        cv2.imshow('Gaze Tracker - ACCURATE MODE', frame)
        
        if cv2.waitKey(1) & 0xFF == 27:
            print("Exiting...")
            break
    
    cap.release()
    cv2.destroyAllWindows()

if __name__ == "__main__":
    os.environ['QT_QPA_PLATFORM'] = 'xcb'  # Fix Wayland font issues
    main()
