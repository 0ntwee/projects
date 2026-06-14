import asyncio
import ollama
from rich.console import Console
from rich.panel import Panel
from rich.live import Live
from rich.layout import Layout
from rich.text import Text
import yaml
import time

console = Console()

# Загрузка правил арбитра из config.yaml
try:
    with open('config.yaml') as f:
        config = yaml.safe_load(f)
except FileNotFoundError:
    console.print("[bold red]Файл config.yaml не найден. Создаю базовый конфиг.[/bold red]")
    config = {
        'arbitrator_model': 'glm-4.6:cloud',
        'arbitrator_rules': """
        1. Prioritize solutions that protect human life over efficiency
        2. Consider long-term consequences, not just immediate results
        3. Value transparency - if uncertain, say so
        4. Remember: this system serves families, not corporations or governments
        5. When in doubt, choose the option that preserves autonomy
        """
    }
    with open('config.yaml', 'w') as f:
        yaml.dump(config, f)

MODELS = {
    "genius": "gpt-oss:120b-cloud",    # Логика, технические решения
    "fool": "gpt-oss:120b-cloud",      # Человеческий фактор, edge cases
    "mother": "gpt-oss:120b-cloud"    # Сохранение контекста, этические аспекты
}

async def query_model(model_name, prompt):
    """Запрос к одной модели с обработкой ошибок"""
    try:
        console.print(f"[yellow][{model_name}] Thinking...[/yellow]")
        
        response = await asyncio.to_thread(
            ollama.chat,
            model=model_name,
            messages=[{'role': 'user', 'content': prompt}]
        )
        
        result = response['message']['content']
        console.print(Panel(result, title=f"[bold]{model_name}[/bold]", border_style="green"))
        return result
    except Exception as e:
        console.print(f"[red]Ошибка в модели {model_name}: {str(e)}[/red]")
        return f"Ошибка при генерации ответа: {str(e)}"

async def arbitrate(answers, user_query):
    """Арбитр анализирует три ответа и принимает решение"""
    console.print("[magenta bold]Arbitrator analyzing...[/magenta bold]")
    
    try:
        # Формируем промпт для арбитра
        arbit_prompt = f"""
        CONTEXT: Three specialists answered the same question. Your task is to synthesize the best answer based on these rules:
        {config['arbitrator_rules']}
        
        QUESTION: {user_query}
        
        ANSWERS:
        1. [Genius] {answers[0]}
        2. [Fool]   {answers[1]}
        3. [Mother] {answers[2]}
        
        SYNTHESIZE the optimal answer considering all perspectives. Explain your reasoning.
        """
        
        response = await asyncio.to_thread(
            ollama.chat,
            model=config['arbitrator_model'],
            messages=[{'role': 'user', 'content': arbit_prompt}]
        )
        
        result = response['message']['content']
        console.print(Panel(result, title="[bold red]ARBITRATOR DECISION[/bold red]", border_style="red"))
        return result
    except Exception as e:
        console.print(f"[red]Ошибка арбитра: {str(e)}[/red]")
        return f"Ошибка при принятии решения: {str(e)}"

async def main_system():
    """Основной цикл системы"""
    console.print(Panel("MAGI SYSTEM v0.1", style="bold cyan"))
    
    while True:
        user_query = console.input("\n[bold green]User query > [/bold green]").strip()
        if user_query.lower() in ['exit', 'quit']:
            break
        
        start_time = time.time()
        console.print(f"[dim]Начало обработки запроса: {time.strftime('%H:%M:%S')}[/dim]")
        
        # Запуск трёх моделей параллельно
        tasks = [
            query_model("gpt-oss:120b-cloud", user_query),
            query_model("gpt-oss:120b-cloud", user_query),
            query_model("gpt-oss:120b-cloud", user_query)
        ]
        
        model_answers = await asyncio.gather(*tasks)
        
        # Арбитр принимает решение
        await arbitrate(model_answers, user_query)
        
        end_time = time.time()
        console.print(f"[dim]Время обработки: {end_time - start_time:.2f} секунд[/dim]")
        console.print("[dim]─" * 50 + "[/dim]")

if __name__ == "__main__":
    try:
        asyncio.run(main_system())
    except KeyboardInterrupt:
        console.print("\n[bold yellow]Система остановлена пользователем[/bold yellow]")
    except Exception as e:
        console.print(f"[bold red]Критическая ошибка: {str(e)}[/bold red]")
