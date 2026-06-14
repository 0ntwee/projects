import os, re, json, requests, sys

MEMORY_DIR = "memory"
FILES = ["profile.md", "facts.md", "tasks.md", "notes.md"]
MAX_LINES_PER_FILE = 80  # защита от раздувания контекста
MODEL = "qwen2.5:3b-instruct-q4_K_M"  # или любая 3-7B модель, которая поместится в 16 ГБ
OLLAMA_URL = "http://localhost:11434/api/generate"

def load_memory():
    parts = []
    for f in FILES:
        path = os.path.join(MEMORY_DIR, f)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                lines = fh.readlines()
                if len(lines) > MAX_LINES_PER_FILE:
                    lines = lines[-MAX_LINES_PER_FILE:]
                parts.append(f"## {f.replace('.md','')}\n" + "".join(lines))
    return "\n\n".join(parts).strip()

def save_memory(category: str, text: str):
    cat = category.lower()
    fname = f"{cat}.md" if f"{cat}.md" in FILES else "notes.md"
    path = os.path.join(MEMORY_DIR, fname)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(f"- {text.strip()}\n")

def clean_response(raw: str):
    # удаляем теги из вывода, оставляем только текст ответа
    return re.sub(r"@@MEM\[(\w+)\].*?@@\s*", "", raw).strip()

def extract_memory(raw: str):
    for m in re.finditer(r"@@MEM\[(\w+)\]\s*(.*?)@@", raw, re.DOTALL):
        save_memory(m.group(1), m.group(2))

SYSTEM_BASE = """Ты локальный ассистент. В начале диалога тебе передаётся выжимка памяти из .md файлов.
Если в ходе разговора появляется новая устойчивая информация (факты о пользователе, задачи, технические заметки, контекст проектов),
добавь в конец ответа строго один тег на каждую новую запись в формате:
@@MEM[category] краткое содержание@@
Категории: profile, facts, tasks, notes. Не дублируй уже записанное. Не объясняй теги. Отвечай быстро и по делу."""

def chat(user_input: str) -> str:
    memory = load_memory()
    system_prompt = f"{SYSTEM_BASE}\n\n--- Текущая память ---\n{memory}" if memory else SYSTEM_BASE

    payload = {
        "model": MODEL,
        "prompt": user_input,
        "system": system_prompt,
        "stream": False,
        "options": {"temperature": 0.3, "num_ctx": 4096}
    }

    try:
        r = requests.post(OLLAMA_URL, json=payload, timeout=60)
        r.raise_for_status()
        raw = r.json().get("response", "")
    except Exception as e:
        return f"[Ошибка Ollama] {e}"

    extract_memory(raw)
    return clean_response(raw)

def init():
    os.makedirs(MEMORY_DIR, exist_ok=True)
    for f in FILES:
        open(os.path.join(MEMORY_DIR, f), "a").close()

if __name__ == "__main__":
    init()
    print(f"Локальный чат с памятью. Модель: {MODEL} | Выход: exit")
    while True:
        try:
            u = input("\n> ").strip()
            if not u: continue
            if u.lower() in ("exit", "quit"): break
            print(chat(u))
        except KeyboardInterrupt:
            break
