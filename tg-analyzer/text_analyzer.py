import requests
import json
import re
from config import OLLAMA_URL, TEXT_MODEL

class TextAnalyzer:
    def __init__(self):
        self.ollama_url = OLLAMA_URL
        self.text_model = TEXT_MODEL
        
    def analyze_text_content(self, text_content):
        """Анализирует текстовое содержимое постов"""
        if not text_content.strip():
            return None
        
        prompt = f"""
        Проанализируй следующий текст из Telegram-канала и создай детальный психологический и социальный портрет автора/аудитории.
        Предоставь ответ в формате JSON со следующими полями:
        {{
            "author_profile": {{
                "communication_style": "стиль общения (формальный, неформальный, ироничный, серьезный и т.д.)",
                "emotional_tone": "преобладающий эмоциональный тон (позитивный, негативный, нейтральный, саркастичный и т.д.)",
                "personality_traits": ["черт характера, которые можно определить из текста"],
                "values_priorities": ["ценности и приоритеты автора"],
                "education_level": "предполагаемый уровень образования на основе лексики и стиля",
                "cultural_background": "культурный контект (российский, западный, азиатский и т.д.)"
            }},
            "content_analysis": {{
                "main_topics": ["основные темы обсуждений"],
                "interests_hobbies": ["интересы и хобби, упоминаемые в текстах"],
                "lifestyle_indicators": ["показатели образа жизни (активный, домашний, путешествия, спорт и т.д.)"],
                "social_attitudes": ["социальные взгляды и отношение к обществу"],
                "humor_style": "стиль юмора (черный, самоирония, абсурд, сарказм и т.д.) если присутствует"
            }},
            "audience_insights": {{
                "target_demographic": "предполагаемая целевая аудитория",
                "engagement_style": "как автор взаимодействует с аудиторией",
                "community_values": ["ценности сообщества вокруг канала"]
            }},
            "new_year_relevant": {{
                "celebration_preferences": "предпочтения в праздновании Нового года (на основе упоминаний)",
                "gift_ideas": ["идеи подарков, которые могут понравиться автору/аудитории"],
                "conversation_topics": ["темы для разговора на празднике"],
                "avoid_topics": ["темы, которых лучше избегать"]
            }}
        }}
        
        Текст для анализа:
        {text_content}
        
        Важно: анализ должен быть объективным, основанным только на представленном тексте. Учитывай контекст Нового года и предстоящей встречи.
        """
        
        try:
            response = requests.post(
                f"{self.ollama_url}/api/generate",
                json={
                    "model": self.text_model,
                    "prompt": prompt,
                    "stream": False
                },
                timeout=60
            )
            
            if response.status_code == 200:
                result = response.json()
                if 'response' in result:
                    return self._parse_ollama_response(result['response'])
            
            print(f"❌ Ошибка анализа текста: {response.status_code}")
            print(f"Ответ: {response.text}")
            return None
            
        except Exception as e:
            print(f"❌ Ошибка при анализе текста: {e}")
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
        except json.JSONDecodeError as e:
            print(f"❌ Ошибка парсинга JSON: {e}")
            print(f"Текст ответа: {response_text}")
            return None
    
    def extract_entities(self, text):
        """Извлекает важные сущности из текста"""
        entities = {
            "mentions": [],
            "hashtags": [],
            "urls": [],
            "dates": [],
            "locations": []
        }
        
        # Извлечение хештегов
        hashtags = re.findall(r'#\w+', text)
        entities["hashtags"] = [tag.lower() for tag in hashtags]
        
        # Извлечение упоминаний
        mentions = re.findall(r'@\w+', text)
        entities["mentions"] = mentions
        
        # Извлечение URL
        urls = re.findall(r'https?://\S+', text)
        entities["urls"] = urls
        
        # Извлечение дат
        dates = re.findall(r'\d{1,2}[./-]\d{1,2}[./-]\d{2,4}', text)
        entities["dates"] = dates
        
        return entities

print("📝 Модуль анализа текста инициализирован")
