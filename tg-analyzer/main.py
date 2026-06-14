import os
import json
import time
import asyncio
from telethon.sync import TelegramClient
from telethon.tl.functions.channels import GetFullChannelRequest
from telethon.tl.types import Channel
from config import *
from image_analyzer import ImageAnalyzer
from text_analyzer import TextAnalyzer
from report_generator import ReportGenerator

class TelegramOSINTAnalyzer:
    def __init__(self):
        self.client = self._init_telegram_client()
        self.image_analyzer = ImageAnalyzer()
        self.text_analyzer = TextAnalyzer()
        self.report_generator = ReportGenerator()
        
        print("🚀 Telegram OSINT Analyzer инициализирован")
    
    def _init_telegram_client(self):
        """Инициализирует Telegram клиент"""
        try:
            client = TelegramClient('session_name', API_ID, API_HASH)
            client.connect()
            
            if not client.is_user_authorized():
                client.send_code_request(PHONE_NUMBER)
                code = input('Введите код из Telegram: ')
                client.sign_in(PHONE_NUMBER, code)
            
            print("✅ Telegram клиент успешно подключен")
            return client
            
        except Exception as e:
            print(f"❌ Ошибка подключения к Telegram: {e}")
            raise
    
    async def get_channel_info(self, channel_username):
        """Получает информацию о канале"""
        try:
            entity = await self.client.get_entity(channel_username)
            if isinstance(entity, Channel):
                full_channel = await self.client(GetFullChannelRequest(entity))
                
                channel_info = {
                    'id': entity.id,
                    'title': entity.title,
                    'username': entity.username,
                    'url': f"https://t.me/{entity.username}" if entity.username else '',
                    'description': full_channel.full_chat.about if hasattr(full_channel.full_chat, 'about') else '',
                    'participants_count': full_channel.full_chat.participants_count if hasattr(full_channel.full_chat, 'participants_count') else 0,
                    'date': entity.date.isoformat() if hasattr(entity, 'date') else '',
                    'verified': entity.verified if hasattr(entity, 'verified') else False,
                    'is_public': not entity.private if hasattr(entity, 'private') else True
                }
                
                print(f"✅ Информация о канале получена: {channel_info['title']}")
                return channel_info
            
            print("❌ Указанная сущность не является каналом")
            return None
            
        except Exception as e:
            print(f"❌ Ошибка получения информации о канале: {e}")
            return None
    
    async def collect_channel_posts(self, channel_username, limit=POST_LIMIT):
        """Собирает посты из канала"""
        try:
            entity = await self.client.get_entity(channel_username)
            posts = []
            images = []
            
            print(f"📥 Сбор постов из канала: {channel_username} (лимит: {limit})")
            
            async for message in self.client.iter_messages(entity, limit=limit):
                post_data = {
                    'id': message.id,
                    'date': message.date.isoformat() if message.date else '',
                    'text': message.message or '',
                    'has_media': False,
                    'media_paths': [],
                    'views': message.views if hasattr(message, 'views') else 0,
                    'forwards': message.forwards if hasattr(message, 'forwards') else 0,
                    'reactions': self._extract_reactions(message)
                }
                
                # Обработка медиа
                if message.media:
                    post_data['has_media'] = True
                    media_paths = await self._download_media(message, post_data['id'])
                    if media_paths:
                        post_data['media_paths'] = media_paths
                        images.extend(media_paths)
                
                posts.append(post_data)
                print(f"✅ Собран пост #{message.id} ({len(posts)}/{limit})")
                
                # Небольшая задержка для избежания блокировки
                await asyncio.sleep(0.5)
            
            print(f"✅ Собрано {len(posts)} постов и {len(images)} изображений")
            return posts, images
            
        except Exception as e:
            print(f"❌ Ошибка сбора постов: {e}")
            return [], []
    
    async def _download_media(self, message, post_id):
        """Скачивает медиа из поста"""
        media_paths = []
        try:
            if hasattr(message.media, 'photo'):
                # Скачиваем фото
                filename = f"{RAW_DATA_DIR}/photo_{post_id}_{int(time.time())}.jpg"
                await self.client.download_media(message.media, filename)
                if os.path.exists(filename):
                    media_paths.append(filename)
                    print(f"🖼️ Скачано фото: {filename}")
            
            elif hasattr(message.media, 'document'):
                # Проверяем, является ли документ изображением
                if any(attr.value.endswith(('.jpg', '.jpeg', '.png', '.gif')) 
                      for attr in getattr(message.media.document, 'attributes', [])):
                    filename = f"{RAW_DATA_DIR}/image_{post_id}_{int(time.time())}.jpg"
                    await self.client.download_media(message.media, filename)
                    if os.path.exists(filename):
                        media_paths.append(filename)
                        print(f"🖼️ Скачано изображение: {filename}")
            
            return media_paths
            
        except Exception as e:
            print(f"❌ Ошибка скачивания медиа: {e}")
            return []
    
    def _extract_reactions(self, message):
        """Извлекает реакции из сообщения"""
        if hasattr(message, 'reactions') and message.reactions:
            return {
                'total': message.reactions.total if hasattr(message.reactions, 'total') else 0,
                'results': [
                    {
                        'reaction': result.reaction.emoticon if hasattr(result.reaction, 'emoticon') else str(result.reaction),
                        'count': result.count
                    }
                    for result in message.reactions.results
                ] if hasattr(message.reactions, 'results') else []
            }
        return {}
    
    def analyze_posts_content(self, posts):
        """Анализирует текстовое содержимое постов"""
        if not TEXT_ANALYSIS_ENABLED:
            print("⏭️ Анализ текста отключен в конфигурации")
            return None
        
        all_text = ""
        for post in posts:
            if post['text'].strip():
                all_text += f"\n\n--- Пост от {post['date']} ---\n"
                all_text += post['text']
        
        if not all_text.strip():
            print("❌ Нет текстового содержимого для анализа")
            return None
        
        print("🧠 Анализ текстового содержимого с помощью Ollama...")
        text_analysis = self.text_analyzer.analyze_text_content(all_text)
        
        if text_analysis:
            print("✅ Анализ текста завершен успешно")
            return text_analysis
        else:
            print("❌ Ошибка анализа текста")
            return None
    
    def analyze_images_content(self, image_paths):
        """Анализирует содержимое изображений"""
        if not IMAGE_ANALYSIS_ENABLED or not image_paths:
            print("⏭️ Анализ изображений отключен или нет изображений для анализа")
            return None
        
        print(f"🖼️ Анализ {len(image_paths)} изображений с помощью Ollama...")
        
        results = []
        for i, image_path in enumerate(image_paths[:10]):  # Ограничиваем до 10 изображений для скорости
            print(f"🔍 Анализ изображения {i+1}/{min(len(image_paths), 10)}: {os.path.basename(image_path)}")
            
            # Анализ с помощью Ollama
            ollama_result = self.image_analyzer.analyze_image_with_ollama(
                image_path, 
                "анализ для OSINT-портрета человека перед Новым Годом"
            )
            
            # Дополнительный анализ с помощью OpenCV
            cv_result = self.image_analyzer.extract_visual_features(image_path)
            
            results.append({
                'image_path': image_path,
                'ollama_analysis': ollama_result,
                'cv_analysis': cv_result
            })
            
            # Задержка между анализами
            time.sleep(1)
        
        # Генерируем сводку по анализу изображений
        summary = self._generate_image_analysis_summary(results)
        
        print("✅ Анализ изображений завершен")
        return {
            'detailed_results': results,
            'summary': summary
        }
    
    def _generate_image_analysis_summary(self, results):
        """Генерирует сводку по анализу изображений"""
        summary = {
            'total_images_analyzed': len(results),
            'common_themes': [],
            'dominant_objects': [],
            'dominant_colors_overall': [],
            'avg_objects_per_image': 0
        }
        
        all_objects = []
        all_colors = []
        total_objects = 0
        
        for result in results:
            ollama_analysis = result.get('ollama_analysis', {})
            
            if ollama_analysis:
                # Собираем объекты
                objects = ollama_analysis.get('objects', [])
                all_objects.extend(objects)
                total_objects += len(objects)
                
                # Собираем темы
                themes = []
                if ollama_analysis.get('scene_description'):
                    themes.append(ollama_analysis['scene_description'])
                if ollama_analysis.get('social_context'):
                    themes.append(ollama_analysis['social_context'])
                summary['common_themes'].extend(themes)
                
                # Собираем цвета
                colors = ollama_analysis.get('colors_palette', [])
                all_colors.extend(colors)
        
        # Обрабатываем собранные данные
        if all_objects:
            from collections import Counter
            object_counts = Counter(all_objects)
            summary['dominant_objects'] = [obj for obj, count in object_counts.most_common(10)]
        
        if all_colors:
            color_counts = Counter(all_colors)
            summary['dominant_colors_overall'] = [color for color, count in color_counts.most_common(5)]
        
        if total_objects > 0:
            summary['avg_objects_per_image'] = total_objects / len(results)
        
        # Удаляем дубликаты в темах
        summary['common_themes'] = list(set(summary['common_themes']))
        
        return summary
    
    def run_analysis(self, channel_username):
        """Запускает полный анализ канала"""
        print(f"\n{'='*50}")
        print(f"🎯 ЗАПУСК АНАЛИЗА КАНАЛА: {channel_username}")
        print(f"{'='*50}\n")
        
        try:
            # Получаем информацию о канале
            print("📋 Получение информации о канале...")
            channel_info = asyncio.run(self.get_channel_info(channel_username))
            if not channel_info:
                print("❌ Не удалось получить информацию о канале")
                return
            
            # Собираем посты
            print("\n📥 Сбор постов из канала...")
            posts, image_paths = asyncio.run(self.collect_channel_posts(channel_username, POST_LIMIT))
            
            # Анализируем текст
            text_analysis = None
            if TEXT_ANALYSIS_ENABLED and posts:
                print("\n📝 Анализ текстового содержимого...")
                text_analysis = self.analyze_posts_content(posts)
            
            # Анализируем изображения
            image_analysis = None
            if IMAGE_ANALYSIS_ENABLED and image_paths:
                print("\n🖼️ Анализ изображений...")
                image_analysis = self.analyze_images_content(image_paths)
            
            # Формируем результаты
            analysis_results = {
                'total_posts': len(posts),
                'total_images': len(image_paths),
                'text_analysis': text_analysis,
                'image_analysis': image_analysis
            }
            
            # Генерируем отчет
            print("\n📊 Генерация отчета...")
            report_paths = self.report_generator.generate_comprehensive_report(analysis_results, channel_info)
            
            print(f"\n{'='*50}")
            print("✅ АНАЛИЗ ЗАВЕРШЕН УСПЕШНО!")
            print(f"{'='*50}")
            print(f"📄 Отчеты сохранены в:")
            for path_type, path in report_paths.items():
                print(f"   {path_type}: {path}")
            
            return report_paths
            
        except Exception as e:
            print(f"\n{'='*50}")
            print(f"❌ КРИТИЧЕСКАЯ ОШИБКА: {e}")
            print(f"{'='*50}")
            return None

if __name__ == "__main__":
    # Запуск анализа
    analyzer = TelegramOSINTAnalyzer()
    
    # Используем название канала из конфигурации
    target_channel = TARGET_CHANNEL
    
    print("\n" + "="*60)
    print(f"🚀 ЗАПУСК TELEGRAM OSINT ANALYZER")
    print(f"🎯 Целевой канал: {target_channel}")
    print("="*60 + "\n")
    
    # Подтверждение запуска
    confirm = input("Вы уверены, что хотите запустить анализ? (y/n): ")
    if confirm.lower() != 'y':
        print("❌ Анализ отменен пользователем")
        exit()
    
    # Запуск анализа
    results = analyzer.run_analysis(target_channel)
    
    if results:
        print("\n✨ Анализ завершен! Вы можете открыть HTML отчет для удобного просмотра.")
    else:
        print("\n❌ Анализ не выполнен из-за ошибок.")
