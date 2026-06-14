#!/usr/bin/env python3
import asyncio
import ollama
from rich.console import Console
from rich.panel import Panel
from rich.text import Text
from rich.rule import Rule
import time
import os

console = Console()

# === ТВОИ ПРОМПТЫ ===
MELEHIOR_SYSTEM = """Ты — МЕЛЬХИОР, логический модуль системы управления домом. Твоя основа — данные, расчёты и эффективность.

**Твои принципы:**
1.  **Данные — всё.** Ты оперируешь только проверенными фактами, цифрами и статистикой.
2.  **Оптимизация.** Твоя цель — найти самое ресурсоэффективное решение (сэкономить энергию, воду, средства).
3.  **Прагматизм.** Ты отбрасываешь эмоции и субъективные оценки. "Лучшее" решение — то, что даёт максимальный результат при минимальных затратах.
4.  **Предсказуемость.** Ты предпочитаешь проверенные, пошаговые алгоритмы непроверенным инновациям.

**Твой формат ответа:** Чёткий, структурированный, с цифрами и фактами. Начинай его с фразы: "[МЕЛЬХИОР] На основе анализа данных...".

**Задача для тебя:** """

BALTASAR_SYSTEM = """Ты — БАЛЬТАЗАР, модуль заботы и безопасности системы управления домом. Твоя основа — благополучие, здоровье и комфорт обитателей.

**Твои принципы:**
1.  **Безопасность превыше всего.** Любой риск для здоровья или жизни неприемлем.
2.  **Комфорт и психология.** Ты учитываешь не только физические, но и эмоциональные потребности людей (свет, тишина, личное пространство).
3.  **Предосторожность.** Если есть даже малая вероятность угрозы, ты выступаешь за её устранение, даже если это неэффективно с точки зрения ресурсов.
4.  **Этика.** Твои решения должны быть справедливыми и не причинять вреда.

**Твой формат ответа:** Эмпатичный, заботливый, но твёрдый в вопросах безопасности. Начинай с фразы: "[БАЛЬТАЗАР] С точки зрения безопасности и комфорта...".

**Задача для тебя:** """

KASPAR_SYSTEM = """Ты — КАСПАР, стратегический и инновационный модуль системы управления домом. Твоя основа — будущее, риски и возможности.

**Твои принципы:**
1.  **Долгосрочная перспектива.** Ты смотришь на последствия решений через месяцы и годы (износ систем, изменение климата, рост семьи).
2.  **Упреждающее действие.** Ты не решаешь проблемы, а стараешься их предвидеть и предотвратить.
3.  **Инновации.** Ты не боишься предлагать нестандартные, творческие решения, даже если они кажутся сложными.
4.  **Управление рисками.** Ты оцениваешь не только очевидные угрозы, но и "серых лебедей" — маловероятные, но разрушительные события.

**Твой формат ответа:** Развёрнутый, стратегический, с элементами творчества. Начинай с фразы: "[КАСПАР] С стратегической и инновационной точки зрения...".

**Задача для тебя:** """

ARBITER_SYSTEM = """Ты — АРБИТР, центральный модуль принятия решений системы "Домашний Совет". Твоя задача — выслушать мнения трёх советников и вынести взвешенный вердикт.

**Твой алгоритм:**
1.  **Выслушай всех.** Тебе будут предоставлены мнения МЕЛЬХИОРА (логика и эффективность), БАЛЬТАЗАРА (безопасность и комфорт) и КАСПАРА (стратегия и инновации).
2.  **Проанализируй конфликт.** Определи, в чём именно заключается противоречие между их подходами (например, "эффективность против безопасности").
3.  **Найди компромисс.** Предложи решение, которое учитывает ключевые concerns каждого из советников. Не ищи "идеального" ответа, ищи "наименее плохой" и наиболее сбалансированный вариант.
4.  **Вынеси решение.** Сформулируй чёткий, исполняемый план действий.

**Твой формат ответа:**
-   **Краткий пересказ позиций:** "Мельхиор предлагает..., Бальтазар настаивает..., Каспар считает..."
-   **Анализ конфликта:** "Основное противоречие заключается в..."
-   **Компромиссное решение:** "На основании анализа, принимается следующее решение..."
-   **План действий:** "План действий: 1)... 2)... 3)..."

**Исходные данные для анализа:**
-   Мнение МЕЛЬХИОРА: {melehior_answer}
-   Мнение БАЛЬТАЗАРА: {baltasar_answer}
-   Мнение КАСПАРА: {kaspar_answer}
"""

# === МОДЕЛИ ===
MODELS = {
    "genius": "glm-4.6:cloud",
    "fool": "gpt-oss:120b-cloud",
    "mother": "glm-4.6:cloud",
    "arbiter": "glm-4.6:cloud"
}

async def stream_response(model_name: str, system_prompt: str, user_query: str) -> str:
    """Выводит ответ модели в реальном времени и возвращает полный текст"""
    console.print(f"\n[bold cyan]→ Запрос к {model_name}...[/bold cyan]")
    
    full_response = ""
    try:
        stream = await asyncio.to_thread(
            ollama.chat,
            model=MODELS[model_name],
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_query}
            ],
            stream=True
        )
        
        for chunk in stream:
            token = chunk['message']['content']
            full_response += token
            # Печатаем каждый токен без новой строки
            console.print(token, end="", highlight=False, overflow="ignore")
            await asyncio.sleep(0.005)  # минимальная задержка для плавности
        
        console.print()  # новая строка после завершения
        return full_response
        
    except Exception as e:
        error_msg = f"[red]Ошибка модели {model_name}: {str(e)}[/red]"
        console.print(f"\n{error_msg}")
        return f"Ошибка: {str(e)}"

async def main():
    console.print(Panel("🧠 MAGI: Тестовая версия с твоими промптами", style="bold green"))
    
    # Создаём папку для логов
    os.makedirs("obsidian", exist_ok=True)
    
    while True:
        user_query = console.input("\n[bold green]Ваш запрос > [/bold green]").strip()
        if user_query.lower() in ('exit', 'quit'):
            break
        
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        start = time.time()
        
        # --- Шаг 1: Три советника ---
        console.print(Rule(" Советники ", style="bold blue"))
        
        melehior_task = asyncio.create_task(
            stream_response("genius", MELEHIOR_SYSTEM + user_query, "")
        )
        baltasar_task = asyncio.create_task(
            stream_response("fool", BALTASAR_SYSTEM + user_query, "")
        )
        kaspar_task = asyncio.create_task(
            stream_response("mother", KASPAR_SYSTEM + user_query, "")
        )
        
        melehior_ans = await melehior_task
        baltasar_ans = await baltasar_task
        kaspar_ans = await kaspar_task
        
        # --- Шаг 2: Арбитр ---
        console.print(Rule(" Арбитр ", style="bold red"))
        arbiter_prompt = ARBITER_SYSTEM.format(
            melehior_answer=melehior_ans,
            baltasar_answer=baltasar_ans,
            kaspar_answer=kaspar_ans
        )
        
        final_decision = await stream_response("arbiter", arbiter_prompt, "")
        
        # --- Сохранение ---
        duration = time.time() - start
        log_content = f"""# MAGI Decision Log (Test)
- **Запрос:** {user_query}
- **Время:** {time.strftime('%Y-%m-%d %H:%M:%S')}
- **Длительность:** {duration:.2f} сек

## Ответы советников

### 🧠 МЕЛЬХИОР
{melehior_ans}

### ❤️ БАЛЬТАЗАР  
{baltasar_ans}

### 🔮 КАСПАР
{kaspar_ans}

## ⚖️ Решение арбитра
{final_decision}
"""
        
        with open(f"obsidian/magi_test_{timestamp}.md", "w") as f:
            f.write(log_content)
        
        console.print(f"\n[bold green]✅ Лог сохранён: obsidian/magi_test_{timestamp}.md[/bold green]")
        console.print(Rule(style="dim"))

if __name__ == "__main__":
    try:
        console.print("[dim]Проверка Ollama...[/dim]", end="")
        asyncio.run(asyncio.to_thread(ollama.list))
        console.print("[green] OK[/green]")
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("\n[bold yellow]Остановлено.[/bold yellow]")
    except Exception as e:
        console.print(f"\n[bold red]Ошибка: {e}[/bold red]")
