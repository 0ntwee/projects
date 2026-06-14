import asyncio
import ollama
from rich.console import Console
from rich.panel import Panel
from rich.live import Live
from rich.text import Text
from rich.layout import Layout
from rich.rule import Rule
import yaml
import time
import os

console = Console()

# === Загрузка конфигурации ===
try:
    with open('config.yaml') as f:
        config = yaml.safe_load(f)
except FileNotFoundError:
    console.print("[bold red]Файл config.yaml не найден. Создаю базовый.[/bold red]")
    config = {
        'arbitrator_model': 'glm-4.6:cloud',
        'arbitrator_rules': """
        1. Prioritize solutions that protect human life over efficiency
        2. Consider long-term consequences
        3. Value transparency - if uncertain, say so
        4. Serve families, not corporations
        5. Preserve autonomy
        """
    }
    with open('config.yaml', 'w') as f:
        yaml.dump(config, f)

MODELS = {
    "genius": "gpt-oss:120b-cloud",    # Облачная модель
    "fool": "gpt-oss:120b-cloud", # Облачная модель
    "mother": "gpt-oss:120b-cloud"     # Облачная модель
}

class PanelContent:
    """Контейнер для содержимого панели с потокобезопасным обновлением"""
    def __init__(self, initial_text="[dim]Ожидание запроса...[/dim]"):
        self.text = Text(initial_text)
        self.lock = asyncio.Lock()
    
    async def update(self, new_text):
        async with self.lock:
            self.text = Text(new_text)
    
    def get_text(self):
        return self.text

# === Асинхронный вывод модели с live-обновлением ===
async def stream_response(model_name, prompt, panel_content):
    """Обновляет содержимое панели в реальном времени"""
    try:
        await panel_content.update(f"[yellow][{model_name}] Thinking...[/yellow]")
        
        # Используем асинхронный запрос к Ollama
        stream = await asyncio.to_thread(
            ollama.chat,
            model=model_name,
            messages=[{'role': 'user', 'content': prompt}],
            stream=True
        )
        
        full_response = ""
        for chunk in stream:
            content = chunk['message']['content']
            full_response += content
            await panel_content.update(full_response)
            await asyncio.sleep(0.01)  # маленькая задержка для плавности
        
        return full_response
        
    except Exception as e:
        error_msg = f"[red]Ошибка в {model_name}: {str(e)}[/red]"
        await panel_content.update(error_msg)
        return f"Ошибка: {str(e)}"

# === Арбитр с live-выводом ===
async def arbitrate(answers, user_query, panel_content):
    try:
        await panel_content.update("[magenta]Арбитр анализирует...[/magenta]")
        
        arbit_prompt = f"""
Контекст: три эксперта дали ответы. Обобщи лучшее решение, следуя правилам:
{config['arbitrator_rules']}

Вопрос: {user_query}

Ответы:
1. [Genius] {answers[0]}
2. [Fool]   {answers[1]}
3. [Mother] {answers[2]}

Синтезируй финальное решение. Объясни логику.
        """.strip()
        
        stream = await asyncio.to_thread(
            ollama.chat,
            model=config['arbitrator_model'],
            messages=[{'role': 'user', 'content': arbit_prompt}],
            stream=True
        )
        
        full_response = ""
        for chunk in stream:
            content = chunk['message']['content']
            full_response += content
            await panel_content.update(full_response)
            await asyncio.sleep(0.02)
        
        return full_response
        
    except Exception as e:
        error_msg = f"[red bold]Ошибка арбитра: {str(e)}[/red bold]"
        await panel_content.update(error_msg)
        return f"Ошибка арбитра: {str(e)}"

# === Основная система ===
async def main_system():
    console.print(Panel("🧠 MAGI SYSTEM v1.0 — Три голоса. Один арбитр.", style="bold cyan"))
    
    # Создаём изменяемые контейнеры для содержимого панелей
    genius_content = PanelContent()
    fool_content = PanelContent()
    mother_content = PanelContent()
    arbitrator_content = PanelContent()
    
    while True:
        user_query = console.input("\n[bold green]Ваш запрос > [/bold green]").strip()
        if user_query.lower() in ['exit', 'quit']:
            break
        
        start_time = time.time()
        console.print(f"[dim]Начало обработки: {time.strftime('%H:%M:%S')}[/dim]")
        
        # === Этап 1: Три модели работают параллельно ===
        # Создаем отдельные задачи для каждой модели
        genius_task = asyncio.create_task(
            stream_response(MODELS["genius"], user_query, genius_content)
        )
        fool_task = asyncio.create_task(
            stream_response(MODELS["fool"], user_query, fool_content)
        )
        mother_task = asyncio.create_task(
            stream_response(MODELS["mother"], user_query, mother_content)
        )
        
        # Обновляем интерфейс в реальном времени
        with Live(refresh_per_second=4, console=console) as live:
            while not all([
                genius_task.done(),
                fool_task.done(),
                mother_task.done()
            ]):
                # Создаем layout с текущим состоянием
                layout = Layout()
                layout.split_row(
                    Layout(Panel(genius_content.get_text(), title="💡 Genius", border_style="blue")),
                    Layout(Panel(fool_content.get_text(), title="🎭 Fool", border_style="magenta")),
                    Layout(Panel(mother_content.get_text(), title="❤️ Mother", border_style="green"))
                )
                live.update(layout)
                await asyncio.sleep(0.3)
        
        # Получаем результаты задач
        model_answers = [
            await genius_task,
            await fool_task,
            await mother_task
        ]
        
        # === Этап 2: Арбитр синтезирует решение ===
        console.print("\n" + "="*80)
        
        # Создаем задачу для арбитра
        arbitrator_task = asyncio.create_task(
            arbitrate(model_answers, user_query, arbitrator_content)
        )
        
        # Обновляем интерфейс для арбитра
        with Live(refresh_per_second=4, console=console) as live:
            while not arbitrator_task.done():
                panel = Panel(arbitrator_content.get_text(), title="⚖️ Арбитр", border_style="red")
                live.update(panel)
                await asyncio.sleep(0.3)
        
        # Получаем результат арбитра
        final_decision = await arbitrator_task
        
        # === Сохранение в Obsidian ===
        os.makedirs("obsidian", exist_ok=True)
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        with open(f"obsidian/magi_{timestamp}.md", "w") as f:
            f.write(f"# MAGI Decision Log\n\n")
            f.write(f"## Запрос\n{user_query}\n\n")
            f.write(f"## Ответы\n")
            f.write(f"### 💡 Genius\n{model_answers[0]}\n\n")
            f.write(f"### 🎭 Fool\n{model_answers[1]}\n\n")
            f.write(f"### ❤️ Mother\n{model_answers[2]}\n\n")
            f.write(f"## ⚖️ Финальное решение\n{final_decision}\n\n")
            f.write(f"## Время\n{time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        
        # === Итоговая статистика ===
        console.print(Rule(title="📊 Статистика", style="bold cyan"))
        console.print(f"[bold]Время обработки:[/bold] {time.time() - start_time:.2f} сек")
        console.print(f"[bold]Лог сохранён:[/bold] obsidian/magi_{timestamp}.md")
        console.print(Rule(style="dim"))

# === Запуск ===
if __name__ == "__main__":
    try:
        # Проверка Ollama
        console.print("[dim]Проверка Ollama...[/dim]", end="")
        models = asyncio.run(asyncio.to_thread(ollama.list))
        
        # Исправленный способ получения списка моделей
        available_models = []
        for model in models['models']:
            try:
                # Пробуем разные способы получить имя модели
                if hasattr(model, 'name'):
                    available_models.append(model.name)
                elif hasattr(model, 'model'):
                    available_models.append(model.model)
                elif isinstance(model, dict):
                    if 'name' in model:
                        available_models.append(model['name'])
                    elif 'model' in model:
                        available_models.append(model['model'])
                else:
                    available_models.append(str(model))
            except Exception as e:
                available_models.append(f"error: {str(e)}")
        
        console.print(f"[green] ✓ OK[/green] (Доступные модели: {', '.join(available_models[:3])}...)")
        
        # Проверяем, есть ли нужные модели
        for model_key, model_name in MODELS.items():
            if not any(model_name in str(available_model) for available_model in available_models):
                console.print(f"[yellow]Внимание: модель '{model_name}' не доступна. Скачайте её:[/yellow]")
                console.print(f"[cyan]ollama pull {model_name}[/cyan]")
        
        asyncio.run(main_system())
        
    except KeyboardInterrupt:
        console.print("\n[bold yellow]Остановлено пользователем[/bold yellow]")
    except ConnectionError:
        console.print("[bold red]Ollama не запущен. Запустите: ollama serve[/bold red]")
    except Exception as e:
        console.print(f"[bold red]Ошибка: {e}[/bold red]")
        import traceback
        console.print(traceback.format_exc())
