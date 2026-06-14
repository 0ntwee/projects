#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ДАР v0.3 — Локальный напарник с возможностью создания документов.
Работает на ThinkPad X390 (16GB RAM) через Ollama и ChromaDB.
"""
import os, sys, re
from pathlib import Path
from datetime import datetime
import chromadb
import ollama

# === НАСТРОЙКИ ===
OBSIDIAN_VAULT_PATH = os.path.expanduser("~/Documents/OBSvault")
DB_PATH = "./dar_memory_db_v3"
LOG_FILE = "./dar_conversations.md"

LLM_MODEL = "qwen2.5:3b"
EMBED_MODEL = "nomic-embed-text"

ALLOWED_EXTENSIONS = {'.md', '.txt', '.csv', '.json', '.log'}

# === ИНИЦИАЛИЗАЦИЯ ===
print("🐾 Привет, Семён. Я Дар. Загружаю ядро...")

try:
    client = chromadb.PersistentClient(path=DB_PATH)
    collection = client.get_or_create_collection(
        name="dar_vault",
        metadata={"hnsw:space": "cosine"}
    )
except Exception as e:
    print(f"❌ Ошибка ChromaDB: {e}")
    sys.exit(1)

def chunk_text(text: str, min_len: int = 120) -> list[str]:
    """Разбивает markdown на логические блоки"""
    raw_chunks = re.split(r'\n\s*\n', text)
    chunks = [c.strip() for c in raw_chunks if len(c.strip()) >= min_len]
    
    if not chunks and len(text) > min_len:
        chunks = [text[i:i+700] for i in range(0, len(text), 650)]
    return chunks

def extract_date_from_filename(filename: str) -> str | None:
    """Извлекает дату из имени файла (например, 2024-04-23.md -> 2024-04-23)"""
    match = re.search(r'(\d{4}-\d{2}-\d{2})', filename)
    return match.group(1) if match else None

def ingest_vault():
    """Сканирует папку с улучшенными метаданными"""
    vault = Path(OBSIDIAN_VAULT_PATH)
    if not vault.exists():
        print(f"⚠️ Папка {vault} не найдена.")
        return

    print("📚 Индексирую хранилище...")
    total_chunks = 0
    
    for md_file in vault.rglob('*'):
        if any(part.startswith('.') for part in md_file.parts):
            continue
        if md_file.suffix.lower() not in ALLOWED_EXTENSIONS:
            continue
            
        try:
            content = md_file.read_text(encoding='utf-8')
            if not content.strip():
                continue
                
            chunks = chunk_text(content)
            if not chunks:
                continue
            
            # Извлекаем дату из имени файла
            file_date = extract_date_from_filename(md_file.name)
                
            docs, metadatas, ids = [], [], []
            for i, chunk in enumerate(chunks):
                doc_id = f"{md_file.parent.name}_{md_file.stem}_p{i}"
                if collection.get(ids=[doc_id])['ids']:
                    continue
                    
                docs.append(chunk)
                metadata = {
                    "source": f"{md_file.parent.name}/{md_file.name}",
                    "chunk": i,
                    "filename": md_file.name
                }
                if file_date:
                    metadata["date"] = file_date
                metadatas.append(metadata)
                ids.append(doc_id)
                
            if docs:
                collection.add(ids=ids, documents=docs, metadatas=metadatas)
                total_chunks += len(docs)
        except Exception as e:
            print(f"⚠️ Пропущен {md_file.name}: {e}")

    print(f"✅ Готово. Загружено {total_chunks} смысловых блоков.")

def get_context(query: str, n_results=5) -> str:
    """Ищет релевантный контекст"""
    try:
        res = collection.query(query_texts=[query], n_results=n_results)
        if not res['documents'] or not res['documents'][0]:
            return ""
        
        context_parts = []
        for i, doc in enumerate(res['documents'][0]):
            src = res['metadatas'][0][i].get('source', 'unknown')
            date = res['metadatas'][0][i].get('date', '')
            date_info = f" (дата: {date})" if date else ""
            context_parts.append(f"[{src}{date_info}]\n{doc[:500]}")
        return "\n---\n".join(context_parts)
    except Exception:
        return ""

def ask_dar(query: str) -> str:
    """Запрос к модели"""
    context = get_context(query)
    
    system_prompt = """Ты — Дар, локальный инженерный напарник Семёна.
ПРАВИЛА:
1. Отвечай ТОЛЬКО на основе предоставленного контекста.
2. Если в контексте нет информации, прямо скажи: "В моих записях этого нет".
3. Отвечай чётко, по делу, без воды.
4. Используй технический язык, когда это уместно.
5. Если Семён спрашивает про конкретную дату, ищи в метаданных поле "date".

КОНТЕКСТ ИЗ ХРАНИЛИЩА:
{context}
""".format(context=context if context else "[Контекст пуст.]")

    print("🧠 Думаю...", end="\r")
    try:
        response = ollama.chat(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query}
            ],
            options={"temperature": 0.3, "top_p": 0.9, "num_ctx": 4096}
        )
        return response['message']['content'].strip()
    except Exception as e:
        return f"❌ Ошибка модели: {e}"
    finally:
        print(" " * 15, end="\r")

# === ИНСТРУМЕНТЫ ДЛЯ РАБОТЫ С ФАЙЛАМИ ===

def create_document(filepath: str, content: str) -> str:
    """Создаёт новый markdown-файл"""
    try:
        # Безопасность: проверяем, что путь внутри хранилища
        vault = Path(OBSIDIAN_VAULT_PATH).resolve()
        target = (vault / filepath).resolve()
        
        if not str(target).startswith(str(vault)):
            return "❌ Ошибка: попытка записи за пределы хранилища."
        
        if not target.suffix == '.md':
            return "❌ Ошибка: разрешены только .md файлы."
        
        if target.exists():
            return f"❌ Ошибка: файл {filepath} уже существует. Используй /append."
        
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')
        
        return f"✅ Создан файл: {filepath}"
    except Exception as e:
        return f"❌ Ошибка создания: {e}"

def append_to_document(filepath: str, content: str) -> str:
    """Добавляет текст в существующий файл"""
    try:
        vault = Path(OBSIDIAN_VAULT_PATH).resolve()
        target = (vault / filepath).resolve()
        
        if not str(target).startswith(str(vault)):
            return "❌ Ошибка: попытка записи за пределы хранилища."
        
        if not target.exists():
            return f"❌ Ошибка: файл {filepath} не найден. Используй /create."
        
        with open(target, 'a', encoding='utf-8') as f:
            f.write("\n" + content)
        
        return f"✅ Текст добавлен в: {filepath}"
    except Exception as e:
        return f"❌ Ошибка записи: {e}"

def read_document(filepath: str) -> str:
    """Читает содержимое файла"""
    try:
        vault = Path(OBSIDIAN_VAULT_PATH).resolve()
        target = (vault / filepath).resolve()
        
        if not str(target).startswith(str(vault)):
            return "❌ Ошибка: попытка чтения за пределами хранилища."
        
        if not target.exists():
            return f"❌ Ошибка: файл {filepath} не найден."
        
        content = target.read_text(encoding='utf-8')
        return f"📄 Содержимое {filepath}:\n\n{content[:2000]}"
    except Exception as e:
        return f"❌ Ошибка чтения: {e}"

def log_conversation(query: str, response: str):
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M")
        f.write(f"### {ts}\n**Семён:** {query}\n\n**Дар:** {response}\n\n---\n")

# === ГЛАВНЫЙ ЦИКЛ ===
def main():
    ingest_vault()
    
    print("\n" + "="*60)
    print("🐾 Дар v0.3 на связи.")
    print("Команды:")
    print("  /reindex          — перестроить базу знаний")
    print("  /clear            — очистить логи")
    print("  /create <путь>    — создать документ (после создания введи текст)")
    print("  /append <путь>    — добавить текст в документ")
    print("  /read <путь>      — прочитать документ")
    print("  /exit             — выход")
    print("="*60 + "\n")
    
    while True:
        try:
            user_input = input("Семён > ").strip()
            if not user_input: continue
            
            if user_input.lower() in ['/exit', '/quit', 'выход']:
                print("🐾 До связи, Семён.")
                break
            
            if user_input.lower() == '/reindex':
                print("🔄 Перестраиваю базу...")
                client.delete_collection(name="dar_vault")
                collection = client.get_or_create_collection(name="dar_vault")
                ingest_vault()
                continue
            
            if user_input.lower() == '/clear':
                open(LOG_FILE, 'w').close()
                print("🧹 Логи очищены.")
                continue
            
            # === КОМАНДА /create ===
            if user_input.startswith('/create '):
                filepath = user_input[8:].strip()
                if not filepath:
                    print("⚠️ Укажи путь: /create Дневник/2026-06-12.md")
                    continue
                print(f"📝 Создаю {filepath}. Введи содержимое (Ctrl+D или пустая строка для завершения):")
                lines = []
                try:
                    while True:
                        line = input()
                        if not line:
                            break
                        lines.append(line)
                except EOFError:
                    pass
                content = "\n".join(lines)
                result = create_document(filepath, content)
                print(result)
                continue
            
            # === КОМАНДА /append ===
            if user_input.startswith('/append '):
                filepath = user_input[8:].strip()
                if not filepath:
                    print("⚠️ Укажи путь: /append Дневник/2026-06-12.md")
                    continue
                print(f"📝 Добавляю в {filepath}. Введи текст (Ctrl+D или пустая строка для завершения):")
                lines = []
                try:
                    while True:
                        line = input()
                        if not line:
                            break
                        lines.append(line)
                except EOFError:
                    pass
                content = "\n".join(lines)
                result = append_to_document(filepath, content)
                print(result)
                continue
            
            # === КОМАНДА /read ===
            if user_input.startswith('/read '):
                filepath = user_input[6:].strip()
                if not filepath:
                    print("⚠️ Укажи путь: /read Дневник/2026-06-12.md")
                    continue
                result = read_document(filepath)
                print(result)
                continue
            
            # === ОБЫЧНЫЙ ЗАПРОС ===
            response = ask_dar(user_input)
            print(f"\nДар: {response}\n")
            log_conversation(user_input, response)
            
        except KeyboardInterrupt:
            print("\n\n🐾 До связи, Семён.")
            break
        except Exception as e:
            print(f"\n❌ Ошибка: {e}")

if __name__ == "__main__":
    main()
