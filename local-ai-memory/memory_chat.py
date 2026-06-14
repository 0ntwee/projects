#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
local-ai-memory.py — Локальный чат с памятью (Ollama + Semantic Search)
Версия: 6.0 (Semantic Lite: all-MiniLM-L6-v2 для точного поиска документов)
"""

import os, re, json, sqlite3, requests, sys, time, threading, math
from datetime import datetime
from pathlib import Path
import numpy as np

try:
    import yaml
    from sentence_transformers import SentenceTransformer
except ImportError:
    print("❌ Отсутствуют зависимости. Установи: pip install sentence-transformers pyyaml requests")
    sys.exit(1)

# ======================== НАСТРОЙКИ ========================
DEBUG = True
CONFIG_PATH = "config.yaml"
DB_PATH = "db/memory.db"
LOG_PATH = "memory_log.jsonl"
INDEX_PATH = "db/semantic_index.json" # Кэш векторов файлов

DEFAULT_CONFIG = {
    "model": "qwen2.5:1.5b-instruct-q4_K_M",
    "ollama_url": "http://localhost:11434/api/generate",
    "obsidian_vault": os.path.expanduser("~/Documents/vault"),
    "max_context_items": 5,
    "max_semantic_files": 3,      # Сколько файлов подмешивать по смыслу
    "enable_edit_confirm": True,
    "auto_extract_facts": True,
    "request_timeout": 120,
    "max_context_chars": 2500
}

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                loaded = yaml.safe_load(f)
                if loaded: cfg.update(loaded)
        except Exception as e:
            print(f"⚠️ Ошибка чтения {CONFIG_PATH}: {e}")
    else:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            yaml.dump(DEFAULT_CONFIG, f, allow_unicode=True)
    return cfg

CFG = load_config()
OBSIDIAN = Path(CFG["obsidian_vault"]).resolve()

# Загрузка модели эмбеддингов (один раз при старте)
print("⏳ Загрузка модели эмбеддингов (all-MiniLM-L6-v2)...")
EMBED_MODEL = SentenceTransformer('all-MiniLM-L6-v2')
print("✓ Модель готова.")

def debug_print(*args, **kwargs):
    if DEBUG: print("\n🔍 [DEBUG]", *args, **kwargs)

# ======================== БАЗА ДАННЫХ (Для краткосрочной памяти) ========================
def init_db():
    os.makedirs("db", exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS memory (
        id INTEGER PRIMARY KEY AUTOINCREMENT, content TEXT NOT NULL,
        category TEXT DEFAULT 'notes', tags TEXT DEFAULT '', timestamp TEXT NOT NULL)""")
    c.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
        content, category, tags, timestamp, content='memory', content_rowid='id')""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS memory_ai AFTER INSERT ON memory
        BEGIN INSERT INTO memory_fts(rowid, content, category, tags, timestamp)
        VALUES (new.id, new.content, new.category, new.tags, new.timestamp); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS memory_ad AFTER DELETE ON memory
        BEGIN INSERT INTO memory_fts(memory_fts, rowid, content, category, tags, timestamp)
        VALUES ('delete', old.id, old.content, old.category, old.tags, old.timestamp); END""")
    conn.commit()
    return conn

def log_memory(content, category, tags):
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": datetime.now().isoformat(), "content": content, "category": category, "tags": tags}, ensure_ascii=False) + "\n")

VALID_CATEGORIES = {"profile", "project", "task", "tech", "personal", "obsidian"}

def save_to_db(content, category, tags, conn):
    content = content.strip()
    if not content or len(content) < 8 or len(content) > 200: return
    if category not in VALID_CATEGORIES: return
    if re.match(r'^(как|где|почему|что|если|в каком|ответь|перескажи)', content, re.IGNORECASE): return
    if '?' in content: return
    if not re.search(r'(?:есть|использует|называется|работает на|имеет|версия|модель|проект|cpu|ram|gpu)', content, re.IGNORECASE):
        return
    c = conn.cursor()
    c.execute("INSERT INTO memory (content, category, tags, timestamp) VALUES (?, ?, ?, ?)",
              (content, category, ",".join(tags), datetime.now().isoformat()))
    conn.commit()
    log_memory(content, category, tags)
    debug_print(f"💾 Сохранено: [{category}] {content[:60]}...")

# ======================== СЕМАНТИЧЕСКИЙ ПОИСК (Ядро v6.0) ========================
def cosine_similarity(vec1, vec2):
    """Быстрое вычисление косинусного сходства"""
    dot_product = np.dot(vec1, vec2)
    norm1 = np.linalg.norm(vec1)
    norm2 = np.linalg.norm(vec2)
    if norm1 == 0 or norm2 == 0: return 0.0
    return dot_product / (norm1 * norm2)

def build_semantic_index():
    """Сканирует Obsidian, создаёт векторы и сохраняет в JSON"""
    debug_print("📂 Индексация файлов Obsidian...")
    index = []
    try:
        for md in OBSIDIAN.rglob("*.md"):
            if any(s in str(md) for s in [".git", "backups", ".ai", "templates"]): continue
            try:
                text = md.read_text(encoding="utf-8", errors="ignore")
                if not text.strip(): continue
                
                # Берём первые 1500 символов для вектора (чтобы не перегружать CPU)
                # Для больших файлов можно разбивать на чанки, но для начала хватит заголовка+начала
                chunk_text = text[:1500]
                
                # Генерируем вектор
                embedding = EMBED_MODEL.encode(chunk_text, convert_to_numpy=True)
                
                index.append({
                    "path": str(md.relative_to(OBSIDIAN)),
                    "embedding": embedding.tolist(),
                    "preview": text[:800] # Превью для контекста
                })
            except Exception as e:
                debug_print(f"⚠️ Ошибка файла {md.name}: {e}")
        
        # Сохраняем индекс
        os.makedirs("db", exist_ok=True)
        with open(INDEX_PATH, "w", encoding="utf-8") as f:
            # np.array нельзя сериализовать в json напрямую, поэтому сохраняем как list
            json.dump(index, f)
        debug_print(f"✓ Проиндексировано {len(index)} файлов.")
        return index
    except Exception as e:
        debug_print(f"❌ Ошибка индексации: {e}")
        return []

def load_semantic_index():
    """Загружает индекс из файла или создаёт новый"""
    if os.path.exists(INDEX_PATH):
        try:
            with open(INDEX_PATH, "r", encoding="utf-8") as f:
                index = json.load(f)
            debug_print(f"📂 Загружен индекс из файла ({len(index)} файлов)")
            return index
        except: pass
    
    # Если файла нет или он битый — пересоздаём
    return build_semantic_index()

def search_semantic(query: str, index: list, limit=3):
    """Ищет самые похожие файлы по вектору запроса"""
    if not index: return []
    
    # Векторизуем запрос
    query_vec = EMBED_MODEL.encode(query, convert_to_numpy=True)
    
    # Считаем сходство для всех файлов
    scored_files = []
    for item in index:
        file_vec = np.array(item["embedding"])
        score = cosine_similarity(query_vec, file_vec)
        scored_files.append((score, item))
    
    # Сортируем по убыванию сходства
    scored_files.sort(reverse=True, key=lambda x: x[0])
    
    # Берём топ-N
    results = []
    for score, item in scored_files[:limit]:
        if score > 0.1: # Минимальный порог релевантности
            results.append({
                "path": item["path"],
                "content": item["preview"],
                "score": round(score, 3)
            })
            
    debug_print(f"🔎 Семантический поиск: найдено {len(results)} файлов (топ: {results[0]['score'] if results else 0})")
    return results

# ======================== КОНТЕКСТ ========================
def build_context(query: str, conn, semantic_index):
    parts = []
    
    # 1. Краткосрочная память (SQLite)
    mem_results = []
    c = conn.cursor()
    try:
        words = [w for w in re.findall(r'[а-яёa-z0-9]+', query.lower()) if len(w) > 2]
        if words:
            fts_q = " OR ".join(words)
            c.execute("SELECT content, category, tags FROM memory_fts WHERE memory_fts MATCH ? ORDER BY rank LIMIT ?",
                      (fts_q, CFG["max_context_items"]))
            mem_results = c.fetchall()
    except: pass
    
    if mem_results:
        parts.append("--- Память (Факты) ---")
        for r in mem_results: parts.append(f"- [{r[1]}] {r[0]}")
        
    # 2. Долгосрочная память (Obsidian через Semantic Search)
    obs_results = search_semantic(query, semantic_index, CFG["max_semantic_files"])
    if obs_results:
        parts.append("--- Файлы Obsidian (ИСТОЧНИК ПРАВДЫ) ---")
        for o in obs_results:
            parts.append(f"### ФАЙЛ: {o['path']} (Сходство: {o['score']})\n{o['content']}")
        
    ctx = "\n\n".join(parts) if parts else "Нет релевантных записей."
    
    if len(ctx) > CFG["max_context_chars"]:
        ctx = ctx[:CFG["max_context_chars"]] + "\n...[контекст обрезан]"
        
    debug_print(f"📦 Контекст: ~{len(ctx)} символов, файлов: {len(obs_results)}")
    return ctx

# ======================== МОДЕЛЬ ========================
SYSTEM_PROMPT = """Ты ассистент, отвечающий СТРОГО по предоставленному контексту.
ПРАВИЛА:
1. Если в контексте есть раздел "--- Файлы Obsidian ---", ты ОБЯЗАН использовать только эти данные.
2. ЗАПРЕЩЕНО использовать свои внутренние знания. Если в файлах нет ответа, скажи: "Нет данных в файлах."
3. Не выдумывай характеристики. Цитируй файлы дословно.
4. Отвечай кратко."""

def chat(query: str, conn, semantic_index):
    context = build_context(query, conn, semantic_index)
    full_prompt = f"{SYSTEM_PROMPT}\n\n--- КОНТЕКСТ ---\n{context}\n\n--- ВОПРОС ---\n{query}"
    debug_print(f"📤 Промпт: {len(full_prompt)} символов")

    stop_event = threading.Event()
    t = None
    if DEBUG:
        def progress():
            while not stop_event.is_set():
                print(".", end="", flush=True)
                stop_event.wait(1)
        t = threading.Thread(target=progress, daemon=True)
        t.start()
        print("⏳ Генерация...", end="", flush=True)

    payload = {"model": CFG["model"], "prompt": full_prompt, "stream": False,
               "options": {"temperature": 0.1, "num_ctx": 4096}}

    start = time.time()
    raw = None
    error_msg = None
    
    try:
        r = requests.post(CFG["ollama_url"], json=payload, timeout=CFG["request_timeout"])
        r.raise_for_status()
        raw = r.json().get("response", "")
    except Exception as e:
        error_msg = str(e)
    finally:
        if DEBUG and t:
            stop_event.set()
            t.join(timeout=1)
            elapsed = time.time() - start
            if error_msg:
                print(f"\r❌ Ошибка: {error_msg} ({elapsed:.1f}с)", flush=True)
            else:
                print(f"\r⏱️ {elapsed:.1f}с  ", flush=True)
                debug_print(f"📥 Сырой ответ: {raw[:300]}...")

    if error_msg:
        return f"[Ollama] {error_msg}"

    # Парсинг @@MEM[...]
    for m in re.finditer(r"@@MEM\[([^\]]+)\]\s*([^@]+?)@@", raw):
        cat = m.group(1).split(":")[0].strip().lower()
        content = m.group(2).strip()
        if len(content) > 3: save_to_db(content, cat, [], conn)
            
    # Фоллбэк извлечение имени
    if CFG.get("auto_extract_facts", True):
        name_match = re.search(r'(?:меня зовут|зовут)\s+([А-ЯЁ][а-яё\- ]{2,})', query, re.IGNORECASE)
        if name_match:
            content = f"Пользователя зовут {name_match.group(1).strip()}"
            c = conn.cursor()
            c.execute("SELECT id FROM memory WHERE content LIKE ? LIMIT 1", (f"%{content}%",))
            if not c.fetchone(): save_to_db(content, "profile", ["name"], conn)
                
    clean = re.sub(r"@@(MEM|READ|EDIT|PATCH)(\[[^\]]*\])?\s*[^@]*@@?\s*", "", raw, flags=re.DOTALL | re.IGNORECASE)
    return clean.strip()

# ======================== CLI ========================
def main():
    conn = init_db()
    print("✓ БД инициализирована")
    
    # Загрузка семантического индекса
    semantic_index = load_semantic_index()
    
    print(f"🚀 Запущено. Модель: {CFG['model']} | DEBUG: {DEBUG}")
    print("Команды: /read <путь>, /dump, /clear, /reindex, /exit")
    
    while True:
        try:
            u = input("\n> ").strip()
            if not u: continue
            if u.lower() in ("exit", "quit", "/exit"): break
            
            if u.startswith("/reindex"):
                print("⏳ Переиндексация...")
                semantic_index = build_semantic_index()
                print("✓ Готово")
                continue
                
            if u.startswith("/read "):
                path = u[6:].strip()
                full = (OBSIDIAN / path).resolve()
                if str(full).startswith(str(OBSIDIAN)) and full.exists():
                    print(full.read_text(encoding="utf-8")[:1000])
                else: print("[Файл не найден]")
                continue
                
            if u.startswith("/dump"):
                c = conn.cursor()
                c.execute("SELECT content, category, tags FROM memory ORDER BY id DESC LIMIT 15")
                print("\n--- Память ---")
                for r in c.fetchall():
                    tags = " ".join(f"#{t.strip()}" for t in r[2].split(",") if t.strip())
                    print(f"[{r[1]}] {tags} {r[0][:80]}")
                continue
                
            if u.startswith("/clear"):
                if input("Очистить память? (yes): ").lower() == "yes":
                    c = conn.cursor()
                    c.execute("DELETE FROM memory")
                    conn.commit()
                    c.execute("INSERT INTO memory_fts(memory_fts) VALUES('rebuild')")
                    conn.commit()
                    print("✓ Память очищена")
                continue
                
            print(chat(u, conn, semantic_index))
            
        except KeyboardInterrupt: break
        except EOFError: break
    conn.close()
    print("✓ Завершено")

if __name__ == "__main__":
    main()
