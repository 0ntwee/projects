import json
import os
import markdown
from datetime import datetime
from config import REPORTS_DIR

class ReportGenerator:
    def __init__(self):
        self.report_dir = REPORTS_DIR
        
    def generate_comprehensive_report(self, analysis_results, channel_info):
        """Генерирует комплексный отчет в форматах JSON и Markdown"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        channel_name = channel_info.get('title', 'unknown_channel').replace(' ', '_')
        
        # Формируем структуру отчета
        report_data = {
            "metadata": {
                "channel": channel_info,
                "analysis_date": datetime.now().isoformat(),
                "posts_analyzed": analysis_results.get('total_posts', 0),
                "images_analyzed": analysis_results.get('total_images', 0),
                "generated_by": "TG OSINT Analyzer"
            },
            "text_analysis": analysis_results.get('text_analysis', {}),
            "image_analysis": analysis_results.get('image_analysis', {}),
            "combined_insights": self._generate_combined_insights(analysis_results),
            "recommendations": self._generate_recommendations(analysis_results)
        }
        
        # Сохраняем в JSON
        json_path = os.path.join(self.report_dir, f"{channel_name}_report_{timestamp}.json")
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, ensure_ascii=False, indent=2)
        
        # Генерируем Markdown отчет
        md_content = self._generate_markdown_report(report_data)
        md_path = os.path.join(self.report_dir, f"{channel_name}_report_{timestamp}.md")
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(md_content)
        
        # Генерируем HTML версию
        html_content = markdown.markdown(md_content)
        html_path = os.path.join(self.report_dir, f"{channel_name}_report_{timestamp}.html")
        with open(html_path, 'w', encoding='utf-8') as f:
            f.write(f"""
            <!DOCTYPE html>
            <html>
            <head>
                <meta charset="utf-8">
                <title>OSINT Отчет: {channel_info.get('title', 'Без названия')}</title>
                <style>
                    body {{ font-family: Arial, sans-serif; margin: 20px; }}
                    .container {{ max-width: 1000px; margin: 0 auto; }}
                    h1 {{ color: #2c3e50; }}
                    h2 {{ color: #3498db; border-bottom: 2px solid #3498db; padding-bottom: 5px; }}
                    h3 {{ color: #27ae60; }}
                    .insight-box {{ background-color: #f8f9fa; padding: 15px; border-radius: 5px; margin: 10px 0; }}
                    .recommendation {{ background-color: #e3f2fd; padding: 10px; border-left: 4px solid #2196f3; margin: 10px 0; }}
                    .warning {{ background-color: #ffebee; color: #c62828; padding: 10px; border-left: 4px solid #f44336; }}
                    table {{ width: 100%; border-collapse: collapse; margin: 10px 0; }}
                    th, td {{ border: 1px solid #ddd; padding: 8px; text-align: left; }}
                    th {{ background-color: #f2f2f2; }}
                </style>
            </head>
            <body>
                <div class="container">
                    {html_content}
                </div>
            </body>
            </html>
            """)
        
        print(f"✅ Отчеты сохранены:")
        print(f"   📄 JSON: {json_path}")
        print(f"   📝 Markdown: {md_path}")
        print(f"   🌐 HTML: {html_path}")
        
        return {
            "json_path": json_path,
            "md_path": md_path,
            "html_path": html_path
        }
    
    def _generate_combined_insights(self, analysis_results):
        """Генерирует комбинированные инсайты из текстового и визуального анализа"""
        insights = []
        
        text_analysis = analysis_results.get('text_analysis', {})
        image_analysis = analysis_results.get('image_analysis', {}).get('summary', {})
        
        # Анализ стиля жизни
        lifestyle_indicators = []
        
        if text_analysis.get('content_analysis', {}).get('lifestyle_indicators'):
            lifestyle_indicators.extend(text_analysis['content_analysis']['lifestyle_indicators'])
        
        if image_analysis.get('common_themes'):
            lifestyle_indicators.extend(image_analysis['common_themes'])
        
        if lifestyle_indicators:
            insights.append({
                "category": "Образ жизни",
                "description": f"На основе анализа текста и изображений можно предположить: {', '.join(set(lifestyle_indicators))}"
            })
        
        # Анализ интересов
        interests = []
        
        if text_analysis.get('content_analysis', {}).get('interests_hobbies'):
            interests.extend(text_analysis['content_analysis']['interests_hobbies'])
        
        if image_analysis.get('dominant_objects'):
            interests.extend(image_analysis['dominant_objects'])
        
        if interests:
            insights.append({
                "category": "Интересы и увлечения",
                "description": f"Основные интересы: {', '.join(set(interests))}"
            })
        
        # Анализ для Нового года
        new_year_insights = []
        
        if text_analysis.get('new_year_relevant', {}):
            ny_data = text_analysis['new_year_relevant']
            if ny_data.get('celebration_preferences'):
                new_year_insights.append(f"Предпочтения в праздновании: {ny_data['celebration_preferences']}")
            if ny_data.get('conversation_topics'):
                new_year_insights.append(f"Темы для разговора: {', '.join(ny_data['conversation_topics'])}")
            if ny_data.get('avoid_topics'):
                new_year_insights.append(f"Темы для избегания: {', '.join(ny_data['avoid_topics'])}")
        
        if new_year_insights:
            insights.append({
                "category": "Рекомендации для Нового года",
                "description": "\n".join(new_year_insights)
            })
        
        return insights
    
    def _generate_recommendations(self, analysis_results):
        """Генерирует практические рекомендации"""
        recommendations = []
        
        text_analysis = analysis_results.get('text_analysis', {})
        author_profile = text_analysis.get('author_profile', {})
        
        if author_profile:
            # Рекомендации по общению
            comm_style = author_profile.get('communication_style', '').lower()
            emotional_tone = author_profile.get('emotional_tone', '').lower()
            
            if 'ироничный' in comm_style or 'саркастичный' in comm_style:
                recommendations.append({
                    "type": "communication",
                    "text": "🗣️ Стиль общения ироничный/саркастичный. Поддерживайте легкий юмор, но избегайте слишком серьезного тона."
                })
            
            if 'позитивный' in emotional_tone:
                recommendations.append({
                    "type": "mood",
                    "text": "😊 Преобладает позитивный настрой. Можно использовать оптимистичные темы и шутки."
                })
            elif 'негативный' in emotional_tone:
                recommendations.append({
                    "type": "caution",
                    "text": "⚠️ Обнаружен негативный эмоциональный фон. Будьте осторожны с критикой и острыми темами."
                })
        
        # Рекомендации по подаркам
        if text_analysis.get('new_year_relevant', {}).get('gift_ideas'):
            gift_ideas = text_analysis['new_year_relevant']['gift_ideas']
            recommendations.append({
                "type": "gifts",
                "text": f"🎁 Идеи подарков: {', '.join(gift_ideas)}"
            })
        
        return recommendations
    
    def _generate_markdown_report(self, report_data):
        """Генерирует Markdown отчет"""
        metadata = report_data["metadata"]
        channel = metadata["channel"]
        
        md = f"""
# 🕵️‍♂️ OSINT Отчет по Telegram-каналу: {channel.get('title', 'Без названия')}

**Дата анализа:** {metadata['analysis_date']}
**Анализировано постов:** {metadata['posts_analyzed']}
**Анализировано изображений:** {metadata.get('images_analyzed', 0)}
**Ссылка на канал:** {channel.get('url', 'Не указана')}

---

## 📊 Общая информация о канале

- **Название:** {channel.get('title', 'Не указано')}
- **Описание:** {channel.get('description', 'Нет описания')}
- **Участников:** {channel.get('participants_count', 'Неизвестно')}
- **Дата создания:** {channel.get('date', 'Неизвестно')}

---

## 🧠 Анализ текстового контента

"""
        
        text_analysis = report_data.get("text_analysis", {})
        if text_analysis:
            author_profile = text_analysis.get("author_profile", {})
            content_analysis = text_analysis.get("content_analysis", {})
            new_year_data = text_analysis.get("new_year_relevant", {})
            
            if author_profile:
                md += f"""
### 👤 Психологический портрет автора/аудитории

- **Стиль общения:** {author_profile.get('communication_style', 'Не определен')}
- **Эмоциональный тон:** {author_profile.get('emotional_tone', 'Не определен')}
- **Черты характера:** {', '.join(author_profile.get('personality_traits', [])) if author_profile.get('personality_traits') else 'Не определены'}
- **Ценности:** {', '.join(author_profile.get('values_priorities', [])) if author_profile.get('values_priorities') else 'Не определены'}
- **Уровень образования:** {author_profile.get('education_level', 'Не определен')}
- **Культурный контекст:** {author_profile.get('cultural_background', 'Не определен')}
"""
            
            if content_analysis:
                md += f"""
### 📝 Анализ содержимого

- **Основные темы:** {', '.join(content_analysis.get('main_topics', [])) if content_analysis.get('main_topics') else 'Не определены'}
- **Интересы и хобби:** {', '.join(content_analysis.get('interests_hobbies', [])) if content_analysis.get('interests_hobbies') else 'Не определены'}
- **Образ жизни:** {', '.join(content_analysis.get('lifestyle_indicators', [])) if content_analysis.get('lifestyle_indicators') else 'Не определен'}
- **Социальные взгляды:** {', '.join(content_analysis.get('social_attitudes', [])) if content_analysis.get('social_attitudes') else 'Не определены'}
- **Стиль юмора:** {content_analysis.get('humor_style', 'Не определен')}
"""
            
            if new_year_
                md += f"""
### 🎄 Рекомендации для Нового года

- **Предпочтения в праздновании:** {new_year_data.get('celebration_preferences', 'Не определены')}
- **Темы для разговора:** {', '.join(new_year_data.get('conversation_topics', [])) if new_year_data.get('conversation_topics') else 'Не определены'}
- **Темы для избегания:** {', '.join(new_year_data.get('avoid_topics', [])) if new_year_data.get('avoid_topics') else 'Нет'}
- **Идеи подарков:** {', '.join(new_year_data.get('gift_ideas', [])) if new_year_data.get('gift_ideas') else 'Не предложены'}
"""
        
        # Анализ изображений
        image_analysis = report_data.get("image_analysis", {})
        if image_analysis and image_analysis.get("summary"):
            summary = image_analysis["summary"]
            md += f"""
---

## 🖼️ Анализ визуального контента

### 📊 Общая статистика по изображениям
- **Проанализировано изображений:** {summary.get('total_images_analyzed', 0)}
- **Среднее количество объектов на изображении:** {summary.get('avg_objects_per_image', 0)}
- **Доминирующие цвета:** {', '.join(summary.get('dominant_colors_overall', [])) if summary.get('dominant_colors_overall') else 'Не определены'}

### 🎨 Основные визуальные темы
{chr(10).join([f'- {theme}' for theme in summary.get('common_themes', [])]) if summary.get('common_themes') else 'Не определены'}

### 🖼️ Часто встречающиеся объекты
{chr(10).join([f'- {obj}' for obj in summary.get('dominant_objects', [])]) if summary.get('dominant_objects') else 'Не определены'}
"""
        
        # Комбинированные инсайты
        combined_insights = report_data.get("combined_insights", [])
        if combined_insights:
            md += "\n---\n\n## 🔍 Комбинированные инсайты\n\n"
            for insight in combined_insights:
                md += f"""
### {insight.get('category', 'Инсайт')}
{insight.get('description', 'Нет описания')}
"""
        
        # Рекомендации
        recommendations = report_data.get("recommendations", [])
        if recommendations:
            md += "\n---\n\n## 💡 Практические рекомендации\n\n"
            for rec in recommendations:
                md += f"""
### {rec.get('type', 'Рекомендация').title()}
{rec.get('text', 'Нет рекомендации')}
"""
        
        md += f"""
---

## ⚠️ Этические замечания

Данный анализ выполнен исключительно для личного ознакомления и подготовки к предстоящей встрече. Вся информация получена из публично доступных источников. 

**Важно:**
- Не используйте полученную информацию для манипуляций или давления
- Уважайте личные границы людей при личной встрече
- Анализ не является абсолютно точным и может содержать ошибки
- Информация должна использоваться только для комфортного общения

---

*Отчет сгенерирован автоматически с помощью TG OSINT Analyzer*
*Дата генерации: {datetime.now().strftime("%d.%m.%Y %H:%M:%S")}*
"""
        
        return md

print("📊 Модуль генерации отчетов инициализирован")
