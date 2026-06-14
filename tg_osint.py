#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Telegram OSINT Analyzer — единый скрипт для анализа публичных каналов
с поддержкой текста и изображений через Ollama.
Работает без venv, только с --user пакетами.
"""

import os
import sys
import json
import time
import asyncio
import base64
import hashlib
import random
import argparse
from datetime import datetime
from pathlib import Path

# === ПОПЫТКА ИМПОРТА ЗАВИСИМОСТЕЙ ===
try:
    import requests
    from telethon.sync import TelegramClient
    from telethon.tl.functions.channels import GetFullChannelRequest
    from telethon.tl.types import Channel
    from PIL import Image
    import cv2
    import numpy as np
    from sklearn.cluster import KMeans
except ImportError as e:
    print(f"❌ Ошибка импорта: {e}")
    print("\n💡 Установи зависимости командой:")
    print("pip install --user telethon requests pillow opencv-python-headless scikit-learn python-dotenv")
    sys.exit(1)

# === НАСТРОЙКИ (можно менять здесь) ===
class Config:
    # Telegram API — замени на свои!
    API_ID = 1347285
    API_HASH = "bfa911cd9b52818f2632319dc7354e87"
    PHONE_NUMBER = "+79831829982"
    
    # Целевой канал
    TARGET_CHANNEL = "@unsynq"  # ← СЮДА ВСТАВЬ СВОЙ КАНАЛ!
    
    # Ollama
    OLLAMA_URL = "http://localhost:11434"
    TEXT_MODEL = "gpt-oss:120b-cloud"
    VISION_MODEL = "llava"
    
    # Анализ
    POST_LIMIT = 9999
    IMAGE_ANALYSIS_ENABLED = True
    TEXT_ANALYSIS_ENABLED = True
    
    # Папки
    DATA_DIR = Path("tg_osint_data")
    RAW_DIR = DATA_DIR / "raw"
    REPORTS_DIR = DATA_DIR / "reports"
    
    @classmethod
    def setup_dirs(cls):
        cls.RAW_DIR.mkdir(parents=True, exist_ok=True)
        cls.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

# === АНАЛИЗ ИЗОБРАЖЕНИЙ ===
class ImageAnalyzer:
    def __init__(self):
        self.ollama_url = Config.OLLAMA_URL
        self.vision_model = Config.VISION_MODEL
    
    def image_to_base64(self, image_path):
        with open(image_path, "rb") as f:
            return base64.b64encode(f.read()).decode('utf-8')
    
    def analyze_image_with_ollama(self, image_path, context=""):
        if not os.path.exists(image_path):
            return None
        
        base64_img = self.image_to_base64(image_path)
        prompt = f"""
        Проанализируй изображение и выдай JSON с полями:
        {{
            "objects": ["объекты"],
            "scene_description": "описание сцены",
            "emotions_mood": "настроение",
            "colors_palette": ["цвета"],
            "style": "стиль",
            "potential_interests": ["интересы"],
            "social_context": "соц. контекст"
        }}
        Контекст: {context}
        """
        
        try:
            r = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.vision_model,
                    "prompt": prompt,
                    "images": [base64_img],
                    "stream": False
                },
                timeout=90
            )
            if r.status_code == 200:
                text = r.json().get("response", "")
                start = text.find("{")
                end = text.rfind("}") + 1
                if start != -1 and end != 1:
                    return json.loads(text[start:end])
            return None
        except Exception as e:
            print(f"🖼️ Ошибка анализа изображения: {e}")
            return None
    
    def _analyze_color_palette(self, img):
        small = cv2.resize(img, (100, 100))
        pixels = small.reshape(-1, 3)
        kmeans = KMeans(n_clusters=5, n_init=10, random_state=42)
        kmeans.fit(pixels)
        return kmeans.cluster_centers_.astype(int).tolist()

# === АНАЛИЗ ТЕКСТА ===
class TextAnalyzer:
    def __init__(self):
        self.ollama_url = Config.OLLAMA_URL
        self.text_model = Config.TEXT_MODEL
    
    def analyze_text_content(self, text):
        if not text.strip():
            return None
        
        prompt = f"""
        Проанализируй текст из Telegram-канала и выдай JSON с портретом автора, темами,
        интересами и рекомендациями по общению (темы для разговора, подарки, что избегать).
        Основывайся только на тексте. Ответ строго в JSON.
        
        Текст:
        {text}
        """
        try:
            r = requests.post(
                f"{self.ollama_url}/api/generate",
                json={"model": self.text_model, "prompt": prompt, "stream": False},
                timeout=120
            )
            if r.status_code == 200:
                text_resp = r.json().get("200", r.json().get("response", ""))
                start = text_resp.find("{")
                end = text_resp.rfind("}") + 1
                if start != -1 and end != 1:
                    return json.loads(text_resp[start:end])
            return None
        except Exception as e:
            print(f"📝 Ошибка анализа текста: {e}")
            return None

# === ОСНОВНОЙ АНАЛИЗАТОР ===
class TelegramOSINTAnalyzer:
    def __init__(self):
        self.client = TelegramClient('tg_osint_session', Config.API_ID, Config.API_HASH)
        self.image_analyzer = ImageAnalyzer()
        self.text_analyzer = TextAnalyzer()
    
    async def run(self):
        Config.setup_dirs()
        print("🚀 Запуск анализа Telegram-канала...")
        
        # Подключаемся
        await self.client.start(phone=Config.PHONE_NUMBER)
        print("✅ Telegram подключен")
        
        # Получаем канал
        channel = await self.client.get_entity(Config.TARGET_CHANNEL)
        if not isinstance(channel, Channel):
            print("❌ Это не канал")
            return
        
        # Собираем посты
        posts = []
        images = []
        print(f"📥 Сбор до {Config.POST_LIMIT} постов...")
        
        async for msg in self.client.iter_messages(channel, limit=Config.POST_LIMIT):
            post = {
                'id': msg.id,
                'date': msg.date.isoformat(),
                'text': msg.message or '',
                'media_paths': []
            }
            
            if msg.media and hasattr(msg.media, 'photo'):
                path = Config.RAW_DIR / f"photo_{msg.id}.jpg"
                await self.client.download_media(msg.media, str(path))
                if path.exists():
                    post['media_paths'] = [str(path)]
                    images.append(str(path))
            
            posts.append(post)
            await asyncio.sleep(0.3)
        
        # Анализ текста
        text_analysis = None
        if Config.TEXT_ANALYSIS_ENABLED:
            all_text = "\n\n".join(p['text'] for p in posts if p['text'])
            if all_text:
                print("🧠 Анализ текста...")
                text_analysis = self.text_analyzer.analyze_text_content(all_text)
        
        # Анализ изображений
        image_analysis = None
        if Config.IMAGE_ANALYSIS_ENABLED and images:
            print(f"🖼️ Анализ {len(images)} изображений...")
            results = []
            for img_path in images[:10]:  # максимум 10 для скорости
                res = self.image_analyzer.analyze_image_with_ollama(
                    img_path, "анализ для встречи на Новый год"
                )
                results.append({"path": img_path, "analysis": res})
            image_analysis = {"results": results}
        
        # Сохраняем отчёт
        report = {
            "channel": {"title": channel.title, "username": channel.username},
            "text_analysis": text_analysis,
            "image_analysis": image_analysis,
            "metadata": {"posts_analyzed": len(posts), "images_analyzed": len(images)}
        }
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = Config.REPORTS_DIR / f"report_{timestamp}.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        
        print(f"✅ Отчёт сохранён: {report_path}")
        print("\n🎯 Анализ завершён! Изучи JSON-файл для подготовки к встрече.")

# === ЗАПУСК ===
if __name__ == "__main__":
    # Быстрая проверка Ollama
    try:
        requests.get(Config.OLLAMA_URL, timeout=3)
    except:
        print("❌ Ollama не запущен! Запусти: ollama serve")
        sys.exit(1)
    
    # Запуск
    analyzer = TelegramOSINTAnalyzer()
    asyncio.run(analyzer.run())
