import os
import requests
import json
import cv2
import numpy as np
from PIL import Image
import base64
from config import OLLAMA_URL, VISION_MODEL, PROCESSED_DATA_DIR

class ImageAnalyzer:
    def __init__(self):
        self.ollama_url = OLLAMA_URL
        self.vision_model = VISION_MODEL
        
    def image_to_base64(self, image_path):
        """Конвертирует изображение в base64"""
        try:
            with open(image_path, "rb") as image_file:
                return base64.b64encode(image_file.read()).decode('utf-8')
        except Exception as e:
            print(f"❌ Ошибка при конвертации изображения: {e}")
            return None
    
    def analyze_image_with_ollama(self, image_path, context=""):
        """Анализирует изображение с помощью Ollama (модель llava)"""
        if not os.path.exists(image_path):
            print(f"❌ Файл изображения не найден: {image_path}")
            return None
        
        base64_image = self.image_to_base64(image_path)
        if not base64_image:
            return None
        
        # Промпт для анализа изображения
        prompt = f"""
        Проанализируй это изображение и предоставь детальный анализ в формате JSON:
        {{
            "objects": ["список объектов на изображении"],
            "scene_description": "подробное описание сцены",
            "emotions_mood": "эмоции и настроение, которые передает изображение",
            "colors_palette": ["основные цвета"],
            "style": "стиль изображения (реализм, мультяшный, минимализм и т.д.)",
            "potential_interests": ["интересы человека, основанные на содержимом изображения"],
            "social_context": "социальный контекст изображения (праздник, работа, отдых и т.д.)"
        }}
        
        Контекст анализа: {context}
        """
        
        try:
            response = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.vision_model,
                    "prompt": prompt,
                    "images": [base64_image],
                    "stream": False
                },
                timeout=120  # Увеличенный таймаут для анализа изображений
            )
            
            if response.status_code == 200:
                result = response.json()
                if 'response' in result:
                    return self._parse_ollama_response(result['response'])
            
            print(f"❌ Ошибка анализа изображения: {response.status_code}")
            print(f"Ответ: {response.text}")
            return None
            
        except Exception as e:
            print(f"❌ Ошибка при запросе к Ollama: {e}")
            return None
    
    def _parse_ollama_response(self, response_text):
        """Парсит ответ от Ollama в JSON"""
        try:
            # Ищем JSON внутри текста
            start_idx = response_text.find('{')
            end_idx = response_text.rfind('}') + 1
            
            if start_idx != -1 and end_idx != -1:
                json_str = response_text[start_idx:end_idx]
                return json.loads(json_str)
            return None
        except json.JSONDecodeError:
            print("❌ Ошибка парсинга JSON ответа")
            return None
    
    def extract_visual_features(self, image_path):
        """Дополнительный анализ изображения с помощью OpenCV"""
        if not os.path.exists(image_path):
            return None
        
        try:
            # Загружаем изображение
            img = cv2.imread(image_path)
            if img is None:
                return None
            
            # Анализ цветовой палитры
            colors = self._analyze_color_palette(img)
            
            # Анализ композиции
            composition = self._analyze_composition(img)
            
            return {
                "dominant_colors": colors,
                "composition": composition,
                "dimensions": {"width": img.shape[1], "height": img.shape[0]},
                "brightness": self._calculate_brightness(img),
                "contrast": self._calculate_contrast(img)
            }
            
        except Exception as e:
            print(f"❌ Ошибка при анализе изображения OpenCV: {e}")
            return None
    
    def _analyze_color_palette(self, img):
        """Анализирует доминирующие цвета"""
        try:
            # Уменьшаем размер для ускорения
            small_img = cv2.resize(img, (100, 100))
            pixels = small_img.reshape(-1, 3)
            
            # Кластеризация K-means для нахождения доминирующих цветов
            from sklearn.cluster import KMeans
            kmeans = KMeans(n_clusters=5, n_init=10)
            kmeans.fit(pixels)
            
            # Получаем доминирующие цвета
            colors = kmeans.cluster_centers_.astype(int)
            return colors.tolist()
        except:
            return []
    
    def _analyze_composition(self, img):
        """Анализирует композицию изображения"""
        height, width = img.shape[:2]
        
        # Правило третей
        third_width = width // 3
        third_height = height // 3
        
        return {
            "rule_of_thirds_zones": [
                {"x": 0, "y": 0, "width": third_width, "height": third_height},
                {"x": third_width, "y": 0, "width": third_width, "height": third_height},
                {"x": 2 * third_width, "y": 0, "width": third_width, "height": third_height},
                {"x": 0, "y": third_height, "width": third_width, "height": third_height},
                {"x": third_width, "y": third_height, "width": third_width, "height": third_height},
                {"x": 2 * third_width, "y": third_height, "width": third_width, "height": third_height},
                {"x": 0, "y": 2 * third_height, "width": third_width, "height": third_height},
                {"x": third_width, "y": 2 * third_height, "width": third_width, "height": third_height},
                {"x": 2 * third_width, "y": 2 * third_height, "width": third_width, "height": third_height}
            ]
        }
    
    def _calculate_brightness(self, img):
        """Рассчитывает яркость изображения"""
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        return float(np.mean(hsv[:, :, 2]))
    
    def _calculate_contrast(self, img):
        """Рассчитывает контраст изображения"""
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        return float(gray.std())

print("🖼️ Модуль анализа изображений инициализирован")
