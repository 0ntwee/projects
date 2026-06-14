import os
from dotenv import load_dotenv

load_dotenv()

# Telegram API credentials
API_ID = os.getenv('TELEGRAM_API_ID', '1234567')  # Замени на свои
API_HASH = os.getenv('TELEGRAM_API_HASH', 'your_api_hash_here')
PHONE_NUMBER = os.getenv('TELEGRAM_PHONE', '+79991234567')

# Ollama settings
OLLAMA_URL = os.getenv('OLLAMA_URL', 'http://localhost:11434')
TEXT_MODEL = os.getenv('TEXT_MODEL', 'llama3')
VISION_MODEL = os.getenv('VISION_MODEL', 'llava')  # Для анализа изображений

# Target channel
TARGET_CHANNEL = os.getenv('TARGET_CHANNEL', '@channel_username')  # Например: '@lifestyle_blog'

# Analysis settings
POST_LIMIT = 50  # Сколько постов анализировать
IMAGE_ANALYSIS_ENABLED = True
TEXT_ANALYSIS_ENABLED = True

# Output directories
RAW_DATA_DIR = 'data/raw'
PROCESSED_DATA_DIR = 'data/processed'
REPORTS_DIR = 'data/reports'

# Create directories if they don't exist
os.makedirs(RAW_DATA_DIR, exist_ok=True)
os.makedirs(PROCESSED_DATA_DIR, exist_ok=True)
os.makedirs(REPORTS_DIR, exist_ok=True)

print("✅ Конфигурация загружена")
