#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ДАР v0.5 — Оптимизированная слуховая кора + Мозг
Всё на ThinkPad. Фокус на скорость и стабильность.
"""
import time
import base64
import io
import wave
import json
import os
import ollama
import paho.mqtt.client as mqtt
from vosk import Model, KaldiRecognizer

# === НАСТРОЙКИ ===
BROKER_IP = "127.0.0.1"
AUDIO_TOPIC = "dar/edge/audio"
RESPONSE_TOPIC = "dar/server/response"

MODEL_PATH = os.path.expanduser("~/projects/vosk_models/vosk-model-ru-0.42")
LLM_MODEL = "qwen2.5:1.5b"  # Быстрая версия для CPU

# === ИНИЦИАЛИЗАЦИЯ ===
print("🧠 Загрузка Vosk...")
vosk_model = Model(MODEL_PATH)
rec = KaldiRecognizer(vosk_model, 16000)
print("✅ Vosk готов.")

try:
    ollama.list()
    print("✅ Ollama доступен.")
except Exception as e:
    print(f"❌ Ollama не запущен: {e}")
    exit(1)

# === СИСТЕМНЫЙ ПРОМПТ (короткий и строгий) ===
DAR_SYSTEM_PROMPT = """Ты — Дар. Отвечай МАКСИМУМ 2 предложениями. 
Тон: спокойный, по делу. Не повторяй инструкции. Отвечай на вопрос."""

def get_dar_response(user_text: str) -> str:
    """Быстрый ответ от Ollama"""
    try:
        response = ollama.chat(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": DAR_SYSTEM_PROMPT},
                {"role": "user", "content": user_text}
            ],
            options={
                "temperature": 0.3,
                "num_predict": 50,   # Жёсткий лимит длины
                "num_ctx": 2048,     # Чтобы контекст не обрезался
                "top_p": 0.9
            }
        )
        return response['message']['content'].strip()
    except Exception as e:
        return f"⚠️ Ошибка мозга: {e}"

def on_message(client, userdata, msg):
    """Обработчик MQTT"""
    if msg.topic == AUDIO_TOPIC:
        start_total = time.time()
        print("\n Получено аудио...")
        
        try:
            wav_bytes = base64.b64decode(msg.payload)
            
            # Фильтр шума: игнорируем слишком короткие пакеты (<0.4 сек)
            if len(wav_bytes) < 12800:  # ~0.4 сек * 16000 Гц * 2 байта
                print("⏭️ Пропуск: слишком короткий пакет (шум/эхо)")
                return

            wav_io = io.BytesIO(wav_bytes)
            
            # Распознавание
            start_vosk = time.time()
            recognized_text = ""
            with wave.open(wav_io, 'rb') as wf:
                # Проверка длительности
                n_frames = wf.getnframes()
                duration = n_frames / wf.getframerate()
                
                while True:
                    data = wf.readframes(4000)
                    if not data: break
                    if rec.AcceptWaveform(data):
                        res = json.loads(rec.Result())
                        recognized_text = res.get("text", "")
            
            final_res = json.loads(rec.FinalResult())
            if not recognized_text and final_res.get("text"):
                recognized_text = final_res["text"]
            
            vosk_time = time.time() - start_vosk
            
            if recognized_text.strip() and duration >= 0.8:
                print(f"🗣️ '{recognized_text}' (дл: {duration:.1f}с | Vosk: {vosk_time:.2f}с)")
                
                print(" Дар думает...")
                start_llm = time.time()
                dar_reply = get_dar_response(recognized_text)
                llm_time = time.time() - start_llm
                
                print(f"🐾 Дар: {dar_reply}")
                print(f"⏱️ Всего: {time.time() - start_total:.2f}с (Vosk: {vosk_time:.2f}с | LLM: {llm_time:.2f}с)")
                
                client.publish(RESPONSE_TOPIC, dar_reply)
            else:
                print(f"⚠️ Игнор: шум или слишком коротко ({duration:.1f}с)")
                
        except Exception as e:
            print(f" Ошибка: {e}")

# === ЗАПУСК ===
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_message = on_message

print(f"📡 Подключение к {BROKER_IP}...")
client.connect(BROKER_IP, 1883, 60)
client.subscribe(AUDIO_TOPIC)

print(" Слушаю. Говори чётко.")
try:
    client.loop_forever()
except KeyboardInterrupt:
    print("\n Стоп")
