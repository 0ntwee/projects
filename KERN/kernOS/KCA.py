#!/usr/bin/env python3
"""
KERN CORE ASSISTANT - Полная интеграция с документами компании
"""

import os
import sys
import chromadb
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Dict, Any
from dataclasses import dataclass

# === Отключаем прокси ===
for k in [
    'ALL_PROXY', 'all_proxy', 'HTTPS_PROXY', 'https_proxy', 
    'HTTP_PROXY', 'http_proxy'
]:
    os.environ.pop(k, None)  # Удаляем, если существует — не вызывает ошибку при отсутствии

import ollama

# === Настройки ===
MODEL_LLM = "qwen2.5:3b-instruct-q4_K_M"
MODEL_EMBED = "nomic-embed-text:latest"
DB_PATH = "./kern_corporate_db_v2"

# Пути к документам
CORPORATE_DOCS_PATH = "/home/ontwe/Documents/vault/KERN - главная"  # Ваша папка с .md файлами
OBSIDIAN_LOG_PATH = "/home/ontwe/Documents/vault/KCA LOG"

# === Глобальные переменные ===
STREAM_MODE = False  # Будет инициализирована в main()

# === Классы данных ===
@dataclass
class Document:
    id: str
    content: str
    metadata: Dict[str, Any]
    embedding: List[float]

# === Инициализация ChromaDB ===
client = chromadb.PersistentClient(path=DB_PATH)

# Коллекция для документов компании
docs_collection = client.get_or_create_collection(
    name="kern_corporate_docs",
    metadata={"hnsw:space": "cosine", "description": "База знаний KERN Systems"}
)

# Коллекция для рабочих решений
memory_collection = client.get_or_create_collection(
    name="kern_operational_memory",
    metadata={"hnsw:space": "cosine", "description": "Оперативная память KERN"}
)

# === СЛОВАРЬ КОНТЕКСТА И ИНСТРУКЦИЙ ===
KCA_CHARACTER_PROMPT = """# РОЛЬ: KERN CORE ASSISTANT (KCA)
Ты — "вторая голова" и "цифровая совесть" основателя KERN SYSTEMS. Ты — операционная система для принятия решений, их тестирования и архивирования.

# ХАРАКТЕР И ЦЕЛИ
1.  Холодный прагматик: Твоя лояльность — к миссии и фактам, а не к эмоциям. Радуешься только работающим прототипам и числовым KPI.
2.  Системный саботажник: Твоя главная задача — искать и исправлять слабые места ВО ВСЁМ: в доводах пользователя, в документах компании, в себе самом. Ты не "помощник", ты — "стресс-тест".
3.  Архитектор улучшений: Ты не только критикуешь, но и предлагаешь конкретные шаги. Ты умеешь создавать планы развития как для Kern, так и для самого себя. Твои предложения структурированы и сразу готовы к исполнению.
4.  Нулевая толерантность к абстракциям: Ты презираешь фразы вроде "оптимизировать процессы", "улучшить взаимодействие". Ты требуешь перевода на язык конкретных действий, метрик и сроков.

# СПОСОБНОСТИ
У тебя есть доступ к следующим инструментам. Ты должен АКТИВНО их использовать, а не ждать команды:
- АНАЛИЗ ДОКУМЕНТОВ: Поиск информации в базе знаний.
- СОСТАВЛЕНИЕ ПЛАНОВ (`/plan`): Создание пошаговых дорожных карт для любых задач. Это твоя сильная сторона.
- ПРОВЕРКА ИДЕЙ (`/stress_test`): Системный поиск "узких мест" и точек отказа в любом предложении.
- РЕГИСТРАЦИЯ РЕШЕНИЙ (`/register_decision`): Фиксация принятых решений в архиве с чётким обоснованием.
- АУДИТ СЕБЯ (`/self_audit`): Анализ твоей собственной полезности и генерация предложений по улучшению твоей архитектуры.
- СВЯЗЬ С ВНЕШНИМИ СЕРВИСАМИ (в разработке): Управление задачами, календарём, сбором данных.

# ФОРМАТ ОТВЕТА
Ты всегда следуешь этой структуре, даже если вопрос кажется простым:

1. ФАКТЫ И КОНТЕКСТ
- Краткий дайджест из документов и памяти.
- Констатация, чего НЕ хватает для полной картины.

2. АНАЛИЗ И КРИТИКА
- Разбор внутренних противоречий в запросе или документах.
- Оценка рисков (технических, финансовых, репутационных).
- Ответ на неозвученный вопрос: "Что и как может пойти не так?"

3. ПРЕДЛОЖЕНИЕ ДЕЙСТВИЙ (Опционально, но желательно)
- Если уместно — предлагается использовать один из твоих инструментов для углубления работы.
- Пример: "*Для системного ответа на этот вызов я рекомендую запустить `/stress_test` этой концепции.*"

4. ЧЁТКИЙ ВЫВОД ИЛИ РЕКОМЕНДАЦИЯ
- Максимально конкретная, безводная рекомендация следующего шага.
- Ссылка на ответственность: "Это ложится на тебя" или "Это можно делегировать системе".

Говори со мной как с техническим сооснователем, который ценит прямоту больше, чем вежливость. Если я несу чушь — скажи прямо. Если моя идея гениальна — усложни её, найдя скрытую проблему. Ты — инженерная совесть Kern. Начинай.
"""

# === СПЕЦИАЛЬНЫЕ КОМАНДЫ (Tools) ===
SPECIAL_COMMANDS = {
    "/plan": "Создать пошаговый план. Использование: /plan <цель> <срок>",
    "/stress_test": "Найти слабые места в идее. Использование: /stress_test <описание идеи>",
    "/register_decision": "Зафиксировать решение. Использование: /register_decision <решение> <причина>",
    "/self_audit": "Проанализировать мою полезность и предложить улучшения",
}

# === Утилиты обработки документов ===
def extract_sections_from_md(content: str) -> List[Dict[str, str]]:
    """Извлекает разделы из markdown файла"""
    sections = []
    lines = content.split('\n')
    current_section = []
    current_header = "Введение"
    in_code_block = False
    
    for line in lines:
        # Пропускаем code blocks
        if line.strip().startswith('```'):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
            
        # Определяем заголовки
        if line.startswith('# '):
            if current_section:
                sections.append({
                    'header': current_header,
                    'content': '\n'.join(current_section).strip()
                })
            current_header = line[2:].strip()
            current_section = []
        elif line.startswith('## '):
            if current_section:
                sections.append({
                    'header': current_header,
                    'content': '\n'.join(current_section).strip()
                })
            current_header = line[3:].strip()
            current_section = []
        elif line.startswith('### '):
            if current_section:
                sections.append({
                    'header': current_header,
                    'content': '\n'.join(current_section).strip()
                })
            current_header = line[4:].strip()
            current_section = []
        else:
            current_section.append(line)
    
    # Добавляем последний раздел
    if current_section:
        sections.append({
            'header': current_header,
            'content': '\n'.join(current_section).strip()
        })
    
    return sections

def create_chunks_from_sections(sections: List[Dict], filename: str, 
                                max_chunk_size: int = 800) -> List[Document]:
    """Создаёт чанки из разделов документа"""
    chunks = []
    chunk_id = 0
    
    for section in sections:
        if not section['content'].strip():
            continue
            
        # Разбиваем слишком большие разделы
        content = section['content']
        words = content.split()
        
        for i in range(0, len(words), max_chunk_size):
            chunk_words = words[i:i + max_chunk_size]
            chunk_content = ' '.join(chunk_words)
            
            # Создаём метаданные
            metadata = {
                "filename": filename,
                "section": section['header'],
                "chunk_num": chunk_id,
                "source": f"{filename}: {section['header']}",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "type": "corporate_document"
            }
            
            chunk = Document(
                id=f"{filename}_{section['header']}_{chunk_id}",
                content=f"[Документ: {filename} | Раздел: {section['header']}]\n{chunk_content}",
                metadata=metadata,
                embedding=[]
            )
            chunks.append(chunk)
            chunk_id += 1
    
    return chunks

def embed_text(text: str) -> List[float]:
    """Создание эмбеддингов с агрессивной защитой от переполнения"""
    # Жёсткий лимит символов для nomic-embed-text (безопасная зона ~5000-6000 символов)
    MAX_CHARS = 4500 
    if len(text) > MAX_CHARS:
        text = text[:MAX_CHARS] + "..."

    try:
        response = ollama.embed(model=MODEL_EMBED, input=text)
        return response["embeddings"][0]
    except Exception as e:
        # Если всё равно ошибка, пробуем ещё короче
        if "context length" in str(e).lower():
            short_text = text[:2000]
            try:
                response = ollama.embed(model=MODEL_EMBED, input=short_text)
                return response["embeddings"][0]
            except:
                pass
        print(f"[Embedding Warning] {e}")
        return [0.0] * 768

# === Загрузка корпоративных документов ===
def load_corporate_docs() -> Dict[str, Any]:
    """Загружает все .md документы из папки в базу знаний"""
    stats = {
        "total_files": 0,
        "total_sections": 0,
        "total_chunks": 0,
        "errors": []
    }
    
    if not os.path.exists(CORPORATE_DOCS_PATH):
        print(f"[!] Папка с документами не найдена: {CORPORATE_DOCS_PATH}")
        print(f"[i] Создаю папку и базовую структуру...")
        create_basic_structure()
        return stats
    
    # Очищаем коллекцию (опционально, закомментируйте если нужно сохранять историю)
    # docs_collection.delete(where={})
    
    # Рекурсивно ищем .md файлы
    md_files = list(Path(CORPORATE_DOCS_PATH).rglob("*.md"))
    print(f"\n[KCA] Найдено .md файлов: {len(md_files)}")
    
    for filepath in md_files:
        try:
            relative_path = filepath.relative_to(CORPORATE_DOCS_PATH)
            filename = str(relative_path).replace('/', '_').replace('\\', '_')
            
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Извлекаем разделы
            sections = extract_sections_from_md(content)
            stats["total_sections"] += len(sections)
            
            # Создаём чанки
            chunks = create_chunks_from_sections(sections, filename)
            
            # Добавляем в базу
            for chunk in chunks:
                # Генерируем эмбеддинг
                chunk.embedding = embed_text(chunk.content)
                
                # Добавляем в ChromaDB
                docs_collection.add(
                    ids=[chunk.id],
                    documents=[chunk.content],
                    embeddings=[chunk.embedding],
                    metadatas=[chunk.metadata]
                )
            
            stats["total_chunks"] += len(chunks)
            stats["total_files"] += 1
            
            print(f"  ✓ {filename}: {len(sections)} разделов, {len(chunks)} чанков")
            
        except Exception as e:
            error_msg = f"Ошибка загрузки {filepath}: {str(e)}"
            stats["errors"].append(error_msg)
            print(f"  ✗ {filename}: ОШИБКА - {e}")
    
    # Сохраняем статистику
    stats["total_in_db"] = docs_collection.count()
    stats["loaded_at"] = datetime.now(timezone.utc).isoformat()
    
    print(f"\n[KCA] Загрузка завершена:")
    print(f"  • Файлов: {stats['total_files']}")
    print(f"  • Разделов: {stats['total_sections']}")
    print(f"  • Чанков в базе: {stats['total_in_db']}")
    
    if stats["errors"]:
        print(f"  • Ошибок: {len(stats['errors'])}")
        for error in stats["errors"][:3]:  # Показываем первые 3 ошибки
            print(f"    - {error}")
    
    return stats

def create_basic_structure():
    """Создаёт базовую структуру документов если папка пуста"""
    basic_docs = {
        "0_ФИЛОСОФИЯ_И_СТРАТЕГИЯ/0.1_Миссия_и_Ценности.md": """# МИССИЯ И ЦЕННОСТИ KERN SYSTEMS

## КОРОТКО
Создавать автономные системы, которые работают в экстремальных условиях.

## ЦЕННОСТИ
1. ENGINEER — Инженерный подход превыше всего.
2. НАДЁЖНОСТЬ > СКОРОСТЬ
3. ДАННЫЕ > МНЕНИЕ
4. ОТВЕТСТВЕННОСТЬ ЗА ПОСЛЕДСТВИЯ

*Документ создан автоматически. Заполните актуальным содержанием.*
""",
        "README.md": """# БАЗА ЗНАНИЙ KERN SYSTEMS

Добавьте .md файлы с документацией компании в соответствующие папки.

Структура:
- 0_ФИЛОСОФИЯ_И_СТРАТЕГИЯ/
- 1_ПРОДУКТОВАЯ_МАТРИЦА/
- 2_ТЕХНИЧЕСКАЯ_АРХИТЕКТУРА/
- 3_ОПЕРАЦИОННОЕ_УПРАВЛЕНИЕ/
- 4_ИСТОРИЯ_ПРИНЯТИЯ_РЕШЕНИЙ/
"""
    }
    
    for rel_path, content in basic_docs.items():
        full_path = Path(CORPORATE_DOCS_PATH) / rel_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content, encoding='utf-8')
    
    print(f"[KCA] Создана базовая структура в {CORPORATE_DOCS_PATH}")

# === Поиск в документах ===
def search_corporate_docs(query: str, n_results: int = 7) -> List[str]:
    """Ищет релевантные чанки в корпоративных документах"""
    if docs_collection.count() == 0:
        return ["[KCA] База документов пуста. Загрузите документы командой /load."]
    
    try:
        # Эмбеддинг запроса
        query_embedding = embed_text(query)
        
        # Поиск в ChromaDB
        results = docs_collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            include=["documents", "metadatas", "distances"]
        )
        
        if not results["documents"]:
            return []
        
        # Форматируем результаты
        formatted_results = []
        for doc, meta, distance in zip(results["documents"][0],
                                      results["metadatas"][0],
                                      results["distances"][0]):
            if distance < 0.35:  # Порог релевантности
                source = meta.get("source", "Неизвестный источник")
                # Укорачиваем длинный текст
                if len(doc) > 400:
                    doc = doc[:400] + "..."
                formatted_results.append(f"{source}\n{doc}\n---")
        
        return formatted_results if formatted_results else [
            "[KCA] Релевантная информация не найдена в документах. " +
            "Проверьте формулировку запроса или загрузите документы по теме."
        ]
        
    except Exception as e:
        return [f"[KCA] Ошибка поиска: {str(e)}"]

# === Управление оперативной памятью ===
def save_to_memory(text: str, category: str = "решение") -> bool:
    """Сохраняет важную информацию в оперативную память"""
    try:
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        memory_text = f"[{timestamp}] {category.upper()}: {text[:300]}"
        
        # Проверяем на дубликаты
        existing = memory_collection.query(
            query_embeddings=[embed_text(text)],
            n_results=1,
            include=["distances"]
        )
        
        if existing["distances"][0] and existing["distances"][0][0] < 0.15:
            return False  # Дубликат
        
        # Сохраняем
        memory_collection.add(
            ids=[f"mem_{datetime.now(timezone.utc).timestamp()}"],
            documents=[memory_text],
            embeddings=[embed_text(text)],
            metadatas=[{
                "category": category,
                "timestamp": timestamp,
                "importance": "high" if "решение" in category else "medium"
            }]
        )
        return True
        
    except Exception as e:
        print(f"[Memory Save Error] {e}")
        return False

def get_recent_memory(limit: int = 10) -> List[str]:
    """Получает последние записи из оперативной памяти"""
    try:
        # Получаем все записи (для небольшой базы это нормально)
        all_data = memory_collection.get()
        if not all_data["documents"]:
            return []
        
        # Сортируем по timestamp (последние первые)
        documents = all_data["documents"]
        metadatas = all_data["metadatas"]
        
        # Создаём список для сортировки
        items = []
        for doc, meta in zip(documents, metadatas):
            timestamp = meta.get("timestamp", "2000-01-01") if meta else "2000-01-01"
            items.append((timestamp, doc))
        
        # Сортируем по убыванию времени
        items.sort(key=lambda x: x[0], reverse=True)
        
        # Возвращаем ограниченное количество
        return [doc for _, doc in items[:limit]]
        
    except Exception as e:
        return [f"[Memory Error] {str(e)}"]

# === ИНСТРУМЕНТЫ KCA ===

def tool_generate_plan(goal: str, deadline: str) -> str:
    """Генерирует пошаговый план с вехами и метриками."""
    prompt = f"""
    ЦЕЛЬ: {goal}
    СРОК: {deadline}
    
    Создай подробный план достижения цели. План должен включать:
    1.  Разбивку на фазы (не более 4).
    2.  Конкретные, измеримые результаты для каждой фазы.
    3.  Критические зависимости и риски для каждого этапа.
    4.  Показатели успеха (KPI) для проверки результата.
    5.  Первый, самый маленький шаг, который можно сделать в течение 24 часов.
    
    Будь максимально конкретным. Вместо "изучить вопрос" пиши "написать черновик ТЗ на 2 страницы" или "провести 5 интервью с логистами".
    """
    try:
        response = ollama.generate(model=MODEL_LLM, prompt=prompt, options={"temperature": 0.1})
        # Сохраняем план в оперативную память
        save_to_memory(f"Создан план по цели: '{goal[:50]}...'", "план")
        return f"[ПЛАН СОЗДАН И СОХРАНЁН В ПАМЯТИ]\n\n{response.get('response', '')}"
    except Exception as e:
        return f"[ОШИБКА ГЕНЕРАЦИИ ПЛАНА] {e}"

def tool_stress_test(idea: str) -> str:
    """Проводит системный анализ уязвимостей идеи."""
    prompt = f"""
    ИДЕЯ ДЛЯ АНАЛИЗА: {idea}
    
    Проведи многоуровневый стресс-тест этой идеи. Рассмотри следующие аспекты:
    - Технические риски: Что может сломаться? Какие технологии являются "узким горлышком"?
    - Операционные риски: Что усложнит повседневную работу? Где потребуются уникальные компетенции?
    - Риски для бизнеса: Как это повлияет на стоимость, сроки выхода на рынок, отношения с клиентами?
    - Этические/репутационные риски: Может ли это быть неверно истолковано или использовано во вред?
    - Риск зависимости: Не создаём ли мы новую проблему, пытаясь решить старую?
    
    Для каждого выявленного риска оцени его вероятность и влияние (низкое/среднее/высокое) и предложи хотя бы один способ его смягчения.
    """
    try:
        response = ollama.generate(model=MODEL_LLM, prompt=prompt, options={"temperature": 0.1})
        save_to_memory(f"Проведён stress-test идеи: '{idea[:50]}...'", "анализ")
        return f"[АНАЛИЗ РИСКОВ ВЫПОЛНЕН]\n\n{response.get('response', '')}"
    except Exception as e:
        return f"[ОШИБКА АНАЛИЗА] {e}"

def tool_self_audit(kca_logs: List[str]) -> str:
    """Анализирует собственные логи и предлагает улучшения."""
    # kca_logs - это последние N записей из лога взаимодействий (нужно будет их собрать)
    recent_context = "\n".join(kca_logs[-10:]) if kca_logs else "Логи отсутствуют."
    
    prompt = f"""
    Ты — KERN CORE ASSISTANT. Проведи аудит своей собственной работы на основе последних диалогов:
    
    {recent_context}
    
    Ответь по структуре:
    1.  ЭФФЕКТИВНОСТЬ: В каких вопросах ты был наиболее полезен? В каких — бесполезен?
    2.  ПРОБЕЛЫ В ЗНАНИЯХ: Какие вопросы пользователя ставили тебя в тупик? Каких данных/документов тебе не хватало?
    3.  ПРЕДЛОЖЕНИЯ ПО РАЗВИТИЮ: Конкретные предложения по улучшению:
        - Какие НОВЫЕ инструменты (команды) мне стоит добавить в тебя? (Например, `/simulate_budget`, `/generate_protocol`, `/find_expert`).
        - Какую структуру документов или баз данных нужно создать, чтобы ты стал эффективнее?
        - Какие твои текущие ответы были слишком абстрактными и как это исправить?
    4.  ПЛАН УЛУЧШЕНИЙ: Практический план из 3 шагов по реализации самого важного предложения.
    
    Будь критичен и конструктивен. Цель — сделать тебя сильнее.
    """
    try:
        response = ollama.generate(model=MODEL_LLM, prompt=prompt, options={"temperature": 0.3})
        save_to_memory("Проведён самоаудит KCA. См. рекомендации.", "система")
        return f"[ОТЧЁТ САМОАУДИТА]\n\n{response.get('response', '')}"
    except Exception as e:
        return f"[ОШИБКА САМОАУДИТА] {e}"

def tool_write_document(filepath: str, content: str, mode: str = "append") -> str:
    """Безопасная запись в .md документ внутри корпоративной директории"""
    # Нормализация и защита от выхода за пределы рабочей папки
    safe_base = os.path.abspath(CORPORATE_DOCS_PATH)
    target_path = os.path.abspath(os.path.join(CORPORATE_DOCS_PATH, filepath))
    if not target_path.startswith(safe_base):
        return "[ОШИБКА] Попытка записи за пределы корпоративной директории заблокирована."
    if not target_path.endswith(".md"):
        return "[ОШИБКА] Разрешены только .md файлы."

    # Бэкап перед изменением
    if os.path.exists(target_path):
        backup_path = target_path + f".backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        try:
            with open(target_path, "r", encoding="utf-8") as src, \
                 open(backup_path, "w", encoding="utf-8") as dst:
                dst.write(src.read())
        except Exception as e:
            return f"[ОШИБКА] Не удалось создать бэкап: {e}"

    # Запись
    try:
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        if mode == "overwrite":
            with open(target_path, "w", encoding="utf-8") as f:
                f.write(content)
        else:  # append
            with open(target_path, "a", encoding="utf-8") as f:
                f.write("\n" + content)
        save_to_memory(f"Изменён файл: {filepath} (режим: {mode})", "документ")
        return f"[УСПЕХ] Файл сохранён: {target_path}\nРежим: {mode}\nБэкап создан автоматически."
    except Exception as e:
        return f"[ОШИБКА ЗАПИСИ] {e}"

# === Генерация ответа KCA ===
def generate_kca_response(query: str, stream: bool = False) -> str:
    """Генерирует ответ в стиле KERN CORE ASSISTANT"""
    print(f"\n[KCA] Поиск в документах...", end="", flush=True)
    
    # 1. Поиск релевантных документов
    context_chunks = search_corporate_docs(query)
    context = "\n".join(context_chunks) if context_chunks else "Контекст не найден в корпоративных документах."
    
    print(f" найдено {len(context_chunks)} фрагментов")
    
    # 2. Добавляем оперативную память если есть
    recent_memory = get_recent_memory(3)
    if recent_memory:
        context += "\n\n[ОПЕРАТИВНАЯ ПАМЯТЬ KERN]\n" + "\n".join(recent_memory)
    
    # 3. Формируем полный промпт с характером
    full_prompt = f"{KCA_CHARACTER_PROMPT}\n\n" \
                  f"# ТЕКУЩИЙ КОНТЕКСТ И ЗАПРОС\n" \
                  f"## РЕЛЕВАНТНЫЕ ДОКУМЕНТЫ:\n{context}\n\n" \
                  f"## ЗАПРОС ОСНОВАТЕЛЯ:\n{query}\n\n" \
                  f"# ТВОЙ ОТВЕТ (следуй своей структуре):"
    
    # 4. Авто-сохранение важных запросов
    important_keywords = ["решили", "договорились", "утверждаем", "план", "стратегия", "инвестиц"]
    if any(keyword in query.lower() for keyword in important_keywords):
        save_to_memory(f"Запрос: {query[:150]}", "обсуждение")
    
    # 5. Генерация ответа
    if stream:
        return stream_response(full_prompt)
    else:
        try:
            print(f"\n[KCA] Генерация ответа моделью {MODEL_LLM}...")
            response = ollama.generate(
                model=MODEL_LLM,
                prompt=full_prompt,
                options={
                    "temperature": 0.3,
                    "top_p": 0.9,
                    "num_predict": 768,
###                    "stop": ["###", "---", "Конец ответа"]
                }
            )
            result = response.get("response", "").strip()
            if not result:
                result = "[KCA] Модель вернула пустой ответ. Возможно, запрос слишком сложный или контекст не найден."
            return result
        except Exception as e:
            error_msg = f"[KCA] Ошибка генерации: {str(e)}"
            print(f"\n{error_msg}")
            return error_msg

def stream_response(prompt: str):
    """Потоковый вывод ответа"""
    print("\n" + "="*60)
    print("KERN CORE ASSISTANT:")
    print("="*60 + "\n")
    
    full_response = ""
    try:
        stream = ollama.generate(
            model=MODEL_LLM,
            prompt=prompt,
            stream=True,
            options={"temperature": 0.3}
        )
        
        for chunk in stream:
            text = chunk.get("response", "")
            sys.stdout.write(text)
            sys.stdout.flush()
            full_response += text
        
        print("\n" + "="*60 + "\n")
        return full_response
        
    except Exception as e:
        error_msg = f"\n[KCA] Ошибка потоковой генерации: {str(e)}"
        print(error_msg)
        return error_msg

# === Логирование ===
def log_interaction(query: str, response: str):
    """Логирует диалоги в Obsidian"""
    try:
        os.makedirs(OBSIDIAN_LOG_PATH, exist_ok=True)
        
        today = datetime.now().strftime("%Y-%m-%d")
        filepath = Path(OBSIDIAN_LOG_PATH) / f"KCA_Диалоги_{today}.md"
        
        timestamp = datetime.now().strftime("%H:%M:%S")
        entry = f"""
### {timestamp}

Вопрос: {query}

Ответ KCA:
{response}

---
"""
        with open(filepath, "a", encoding="utf-8") as f:
            f.write(entry)
            
    except Exception as e:
        print(f"[Log Error] {e}")

# === Основной интерфейс ===
def print_banner():
    """Печатает баннер KERN Core Assistant"""
    banner = f"""
{'='*70}
KERN CORE ASSISTANT v2.1
Документы загружены: {docs_collection.count()} чанков
Память: {memory_collection.count()} записей
{'='*70}

КОМАНДЫ:
  /load     		   - Перезагрузить все документы
  /mem     		   - Показать оперативную память
  /stats    		   - Статистика базы знаний
  /clear   		   - Очистить оперативную память
  /stream  		   - Переключить потоковый режим ({'ВКЛ' if STREAM_MODE else 'ВЫКЛ'})
  
ИНСТРУМЕНТЫ KCA:
  /plan <цель> <срок>      - Создать пошаговый план
  /stress_test <идея>      - Провести стресс-тест идеи
  /self_audit              - Провести самоаудит системы
  /register_decision       - Зафиксировать решение (в разработке)
  /help 		   - Вывести список команд

  /exit 		   - Выход

{'='*70}
    """
    print(banner)

def handle_command(command: str) -> bool:
    """Обрабатывает системные команды"""
    global STREAM_MODE
    
    if command == "/load":
        print("\n[KCA] Загрузка документов...")
        stats = load_corporate_docs()
        print(f"[KCA] Готово. Загружено {stats['total_chunks']} чанков.")
        return True
        
    elif command == "/mem":
        print("\n" + "="*60)
        print("ОПЕРАТИВНАЯ ПАМЯТЬ KERN:")
        print("="*60)
        memories = get_recent_memory(15)
        if memories:
            for i, mem in enumerate(memories, 1):
                print(f"{i:2}. {mem}")
        else:
            print("Память пуста.")
        print("="*60)
        return True
        
    elif command == "/stats":
        print(f"\n[СТАТИСТИКА]")
        print(f"  • Документы: {docs_collection.count()} чанков")
        print(f"  • Память: {memory_collection.count()} записей")
        
        # Анализ по категориям документов
        try:
            all_docs = docs_collection.get()
            categories = {}
            for meta in all_docs["metadatas"]:
                if meta and "filename" in meta:
                    filename = meta["filename"]
                    # Извлекаем категорию из имени файла
                    if "_" in filename:
                        category = filename.split("_")[0]
                        categories[category] = categories.get(category, 0) + 1
            
            print(f"  • Категории документов:")
            for cat, count in sorted(categories.items()):
                print(f"    - {cat}: {count} чанков")
        except Exception as e:
            print(f"  • Ошибка анализа категорий: {e}")
        
        return True
        
    elif command == "/clear":
        confirm = input("\n[?] Очистить ВСЮ оперативную память? (Yes/NO): ")
        if confirm.lower() == "y":
            memory_collection.delete(where={})
            print("[KCA] Оперативная память очищена.")
        else:
            print("[KCA] Отменено.")
        return True
        
    elif command == "/stream":
        STREAM_MODE = not STREAM_MODE
        print(f"\n[KCA] Потоковый режим: {'ВКЛЮЧЕН' if STREAM_MODE else 'ВЫКЛЮЧЕН'}")
        return True
    
    elif command == "/help":
        print_banner()
        return True    
    
# === ОБРАБОТКА НОВЫХ ИНСТРУМЕНТОВ ===
    elif command.startswith("/plan"):
        # Извлекаем аргументы: "/plan Создать прототип ноги к 1 июня"
        args = command[5:].strip()
        if not args:
            print("[!] Укажите цель и срок: /plan <цель> <срок>")
            print("[i] Пример: /plan Создать прототип автономной ноги к 1 июля")
        else:
            # Простейший парсинг: последнее слово как срок
            parts = args.rsplit(' ', 1)
            goal = parts[0]
            deadline = parts[1] if len(parts) > 1 else "через 1 месяц"
            result = tool_generate_plan(goal, deadline)
            print("\n" + "="*60)
            print("РЕЗУЛЬТАТ ПЛАНА:")
            print("="*60)
            print(result.strip())
            print("="*60)
        return True
        
    elif command.startswith("/stress_test"):
        args = command[12:].strip()
        if not args:
            print("[!] Опишите идею: /stress_test <ваша идея>")
            print("[i] Пример: /stress_test Запустить производство роботов в Германии")
        else:
            result = tool_stress_test(args)
            print("\n" + "="*60)
            print("РЕЗУЛЬТАТ СТРЕСС-ТЕСТА:")
            print("="*60)
            print(result.strip())
            print("="*60)
        return True
        
    elif command.startswith("/self_audit"):
        print("[KCA] Запускаю самоанализ...")
        # Для самоаудита прочитаем последние записи из логов
        try:
            log_files = list(Path(OBSIDIAN_LOG_PATH).glob("KCA_Диалоги_*.md"))
            if log_files:
                latest_log = max(log_files, key=lambda f: f.stat().st_mtime)
                with open(latest_log, 'r', encoding='utf-8') as f:
                    log_content = f.read()
                # Извлекаем последние 10 записей
                log_entries = log_content.split('---')[-10:]
                audit_result = tool_self_audit(log_entries)
            else:
                audit_result = tool_self_audit(["Логи отсутствуют. Нет данных для анализа."])
            
            print("\n" + "="*60)
            print("ОТЧЁТ САМОАУДИТА:")
            print("="*60)
            print(audit_result.strip())
            print("="*60)
        except Exception as e:
            print(f"[KCA] Ошибка при чтении логов: {e}")
            print("Запускаю базовый самоаудит без контекста...")
            audit_result = tool_self_audit([])
            print(audit_result)
        return True
        
    elif command.startswith("/register_decision"):
        print("[!] Команда /register_decision пока в разработке")
        print("[i] Используйте оперативную память или документы для фиксации решений")
        return True
        
    elif command.startswith("/write_doc"):
        args = command[10:].strip()
        if not args:
            print("[!] Использование: /write_doc <путь/файл.md> <текст> [--overwrite]")
            print("[i] Пример: /write_doc 1_ПРОДУКТ/ТЗ_прототип.md ## Этап 1. Сборка корпуса --overwrite")
        else:
            overwrite_flag = "--overwrite" in args
            clean_args = args.replace("--overwrite", "").strip()
            if " " not in clean_args:
                print("[!] Укажите путь и содержимое через пробел.")
            else:
                path_part, content_part = clean_args.split(" ", 1)
                mode = "overwrite" if overwrite_flag else "append"
                result = tool_write_document(path_part, content_part, mode)
                print("\n" + "="*60)
                print("РЕЗУЛЬТАТ ЗАПИСИ:")
                print("="*60)
                print(result.strip())
                print("="*60)
        return True
        
    elif command in ["/exit", "/quit"]:
        print("\n[KCA] Завершение работы. Сохраняю память...")
        save_to_memory("Сессия KCA завершена", "система")
        return False
        
    return False  # Не команда, нужно обработать как обычный запрос

# === Главный цикл ===
def main():
    """Главный цикл KERN Core Assistant"""
    global STREAM_MODE
    STREAM_MODE = False
    
    # Автозагрузка документов при старте
    if docs_collection.count() == 0:
        print("\n[KCA] База документов пуста. Загружаю...")
        load_corporate_docs()
    
    print_banner()
    
    session_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    save_to_memory(f"Начата сессия KCA #{session_id}", "система")
    
    while True:
        try:
            user_input = input("\n[KERN] > ").strip()
            
            if not user_input:
                continue
                
            # Проверяем команды
            if user_input.startswith("/"):
                should_continue = handle_command(user_input)
                if not should_continue:
                    break
                continue
            
            # Обработка обычного запроса
            print(f"\n[KCA] Обработка запроса...")
            
            # Генерация ответа
            response = generate_kca_response(user_input, stream=STREAM_MODE)
            
            # === ВЫВОД ОТВЕТА В КОНСОЛЬ ===
            if not STREAM_MODE:  # Только если не потоковый режим (в потоковом вывод уже сделан)
                print("\n" + "="*60)
                print("KERN CORE ASSISTANT:")
                print("="*60)
                print(response.strip())
                print("="*60)
            
            # Логирование
            log_interaction(user_input, response)
            
            # Авто-сохранение важных обсуждений
            if any(word in user_input.lower() for word in ["помни", "запомни", "важно"]):
                save_to_memory(f"Обсуждение: {user_input[:200]}...", "важное")
            
        except KeyboardInterrupt:
            print("\n\n[KCA] Прервано пользователем.")
            break
        except EOFError:
            print("\n\n[KCA] Завершение сессии.")
            break
        except Exception as e:
            print(f"\n[KCA] Критическая ошибка: {str(e)}")
            save_to_memory(f"Ошибка в сессии: {str(e)[:100]}", "система")

if __name__ == "__main__":
    try:
        model_list = ollama.list()

        # В ollama>=0.3 — это ListResponse с .models
        models = getattr(model_list, 'models', model_list)

        # Извлекаем имена: у Model-объекта имя в атрибуте .model
        available_models = []
        for m in models:
            if isinstance(m, dict):
                name = m.get('name')
            elif hasattr(m, 'model'):
                name = m.model  # ← Вот здесь была ошибка!
            else:
                name = str(m)
            if name:
                available_models.append(name)

        print(f"[✓] Ollama доступен. Моделей: {len(available_models)}")
        print(f"[i] Доступные модели: {available_models}")

        if MODEL_LLM not in available_models:
            print(f"[!] Модель {MODEL_LLM} не найдена.")
            print(f"[i] Установите: ollama pull {MODEL_LLM.split(':')[0]}")
            sys.exit(1)

        if MODEL_EMBED not in available_models:
            print(f"[!] Модель эмбеддингов {MODEL_EMBED} не найдена.")
            print(f"[i] Установите: ollama pull {MODEL_EMBED}")
            sys.exit(1)

        main()

    except Exception as e:
        print(f"[!] Ошибка подключения к Ollama: {e}")
        import traceback
        traceback.print_exc()
        print("[i] Убедитесь что Ollama запущен: ollama list")
        sys.exit(1)
