import os
import sys
import time
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, urlunparse
import networkx as nx
import plotly.graph_objects as go
from collections import deque
from pathlib import Path
import threading
from datetime import datetime

# Попробуем импортировать rich для красивого TUI
try:
    from rich.console import Console
    from rich.progress import (
        Progress, 
        SpinnerColumn, 
        TextColumn, 
        BarColumn, 
        TaskProgressColumn,
        TimeElapsedColumn,
        TimeRemainingColumn
    )
    from rich.panel import Panel
    from rich.table import Table
    from rich.prompt import Prompt, Confirm
    from rich import box
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False
    print("⚠️ Для красивого интерфейса установите rich: pip install rich")
    print("⚠️ Продолжаем в упрощенном режиме...")

class SiteCrawler:
    def __init__(self, source, is_local=False):
        self.source = source
        self.is_local = is_local
        self.visited = set()
        self.queue = deque()
        self.graph = nx.DiGraph()
        self.page_titles = {}
        self.page_metadata = {}
        self.errors = []
        self.total_links = 0
        self.start_time = None
        self.is_running = False
        
        if is_local:
            self.base_path = Path(source).resolve()
            self.domain = self.base_path.name
            # Находим index.html или первый html файл
            index_files = list(self.base_path.glob('index.*')) + list(self.base_path.glob('*.html'))
            if index_files:
                start_file = index_files[0]
                self.start_url = f"file://{start_file.absolute()}"
                self.queue.append(str(start_file.absolute()))
            else:
                # Берем первый html файл
                html_files = list(self.base_path.rglob('*.html'))
                if html_files:
                    self.start_url = f"file://{html_files[0].absolute()}"
                    self.queue.append(str(html_files[0].absolute()))
                else:
                    raise ValueError("Не найдено HTML-файлов в указанной папке")
        else:
            self.domain = urlparse(source).netloc
            self.start_url = source
            self.queue.append(source)
    
    def normalize_url(self, url, base_url):
        """Нормализует URL: убирает якоря, параметры, приводит к единому формату"""
        try:
            parsed = urlparse(url)
            # Убираем якоря и параметры для лучшей нормализации
            clean_url = urlunparse((
                parsed.scheme,
                parsed.netloc,
                parsed.path.rstrip('/'),  # Убираем trailing slash для единообразия
                '',  # params
                '',  # query
                ''   # fragment
            ))
            
            # Если путь пустой, добавляем /
            if not clean_url.endswith('/') and not '.' in clean_url.split('/')[-1]:
                clean_url += '/'
                
            return clean_url
        except:
            return url
    
    def get_links_local(self, filepath):
        """Извлекает ссылки из локального HTML-файла"""
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                content = f.read()
            
            soup = BeautifulSoup(content, 'html.parser')
            
            # Извлекаем заголовок
            title = soup.title.string.strip() if soup.title and soup.title.string else Path(filepath).name
            self.page_titles[filepath] = title[:60]
            
            links = []
            for a_tag in soup.find_all('a', href=True):
                href = a_tag['href']
                
                # Пропускаем пустые ссылки и якоря
                if not href or href.startswith('#') or href.startswith('javascript:'):
                    continue
                
                # Пропускаем внешние ссылки
                if href.startswith(('http://', 'https://')):
                    parsed = urlparse(href)
                    if parsed.netloc != self.domain:
                        continue
                    # Для внешних ссылок оставляем как есть
                    links.append(href)
                    continue
                
                # Преобразуем относительную ссылку в абсолютный путь
                current_dir = Path(filepath).parent
                if href.startswith('/'):
                    # Абсолютный путь на сайте
                    target = self.base_path / href.lstrip('/')
                else:
                    # Относительный путь
                    target = (current_dir / href).resolve()
                
                # Проверяем, что файл существует
                if target.exists() and target.suffix in ['.html', '.htm', '']:
                    # Если это директория, ищем index.html
                    if target.is_dir():
                        index_file = target / 'index.html'
                        if index_file.exists():
                            links.append(str(index_file))
                        else:
                            # Ищем любой html в директории
                            html_files = list(target.glob('*.html'))
                            if html_files:
                                links.append(str(html_files[0]))
                    else:
                        links.append(str(target))
                elif target.exists() and not target.suffix:
                    # Возможно файл без расширения
                    html_candidates = list(target.parent.glob(f"{target.name}.*"))
                    for candidate in html_candidates:
                        if candidate.suffix in ['.html', '.htm']:
                            links.append(str(candidate))
                            break
            
            return list(set(links))
            
        except Exception as e:
            self.errors.append(f"{filepath}: {str(e)}")
            return []
    
    def get_links_online(self, url):
        """Извлекает ссылки из онлайн-страницы"""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
            }
            response = requests.get(url, headers=headers, timeout=10)
            if response.status_code != 200:
                return []
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            title = soup.title.string.strip() if soup.title and soup.title.string else url
            self.page_titles[url] = title[:60]
            
            links = []
            for a_tag in soup.find_all('a', href=True):
                href = a_tag['href']
                if not href or href.startswith('#') or href.startswith('javascript:'):
                    continue
                
                full_url = urljoin(url, href)
                parsed = urlparse(full_url)
                
                # Фильтруем: только http(s), только наш домен
                if parsed.scheme not in ['http', 'https']:
                    continue
                    
                if parsed.netloc != self.domain:
                    continue
                
                # Очищаем URL
                clean_url = self.normalize_url(full_url, url)
                if clean_url:
                    links.append(clean_url)
            
            return list(set(links))
            
        except Exception as e:
            self.errors.append(f"{url}: {str(e)}")
            return []
    
    def get_links(self, url):
        """Универсальный метод получения ссылок"""
        if self.is_local:
            return self.get_links_local(url)
        else:
            return self.get_links_online(url)
    
    def crawl(self, progress_callback=None):
        """Основной метод обхода"""
        self.is_running = True
        self.start_time = datetime.now()
        
        processed = 0
        
        while self.queue and self.is_running:
            current_url = self.queue.popleft()
            
            if current_url in self.visited:
                continue
            
            self.visited.add(current_url)
            processed += 1
            
            # Обновляем прогресс
            if progress_callback:
                progress_callback(processed, len(self.visited), len(self.queue))
            
            # Получаем ссылки
            links = self.get_links(current_url)
            
            # Добавляем ребра в граф
            for link in links:
                self.graph.add_edge(current_url, link)
                self.total_links += 1
                
                if link not in self.visited and link not in self.queue:
                    self.queue.append(link)
            
            # Небольшая задержка для онлайн-краулинга
            if not self.is_local:
                time.sleep(0.3)
        
        self.is_running = False
        return {
            'pages': len(self.visited),
            'links': self.total_links,
            'errors': len(self.errors),
            'time': str(datetime.now() - self.start_time)
        }
    
    def visualize(self, output_file='site_graph.html'):
        """Визуализирует граф"""
        if self.graph.number_of_nodes() == 0:
            print("❌ Граф пуст, нечего визуализировать")
            return
        
        # Используем spring layout
        pos = nx.spring_layout(self.graph, k=2, iterations=50, seed=42)
        
        # Подготовка данных для Plotly
        edge_x, edge_y = [], []
        for edge in self.graph.edges():
            x0, y0 = pos[edge[0]]
            x1, y1 = pos[edge[1]]
            edge_x.extend([x0, x1, None])
            edge_y.extend([y0, y1, None])
        
        edge_trace = go.Scatter(
            x=edge_x, y=edge_y,
            line=dict(width=0.5, color='#888'),
            hoverinfo='none',
            mode='lines'
        )
        
        # Узлы
        node_x, node_y, node_text, node_color = [], [], [], []
        
        for node in self.graph.nodes():
            x, y = pos[node]
            node_x.append(x)
            node_y.append(y)
            
            label = self.page_titles.get(node, os.path.basename(node) if self.is_local else node)
            if len(label) > 50:
                label = label[:47] + '...'
            
            node_text.append(f"<b>{label}</b><br><span style='font-size:11px'>{node}</span>")
            
            # Определяем цвет
            if node == self.start_url:
                node_color.append('red')
            else:
                # По глубине или просто синий
                node_color.append('#1f78b4')
        
        node_trace = go.Scatter(
            x=node_x, y=node_y,
            mode='markers+text',
            text=[self.page_titles.get(n, '')[:20] for n in self.graph.nodes()],
            textposition="top center",
            textfont=dict(size=8),
            hovertext=node_text,
            hoverinfo='text',
            marker=dict(
                size=12,
                color=node_color,
                line=dict(width=1, color='white')
            )
        )
        
        # Фигура
        fig = go.Figure(
            data=[edge_trace, node_trace],
            layout=go.Layout(
                title=f"Структура сайта: {self.domain}",
                titlefont_size=20,
                showlegend=False,
                hovermode='closest',
                margin=dict(b=0, l=0, r=0, t=40),
                annotations=[dict(
                    text=f"Всего страниц: {self.graph.number_of_nodes()}<br>Связей: {self.graph.number_of_edges()}",
                    showarrow=False,
                    xref="paper", yref="paper",
                    x=0.005, y=-0.002,
                    font=dict(size=12)
                )],
                xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
                yaxis=dict(showgrid=False, zeroline=False, showticklabels=False)
            )
        )
        
        fig.write_html(output_file)
        return output_file
    
    def export_edges(self, filename='links.csv'):
        """Экспорт связей в CSV"""
        import csv
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['source', 'target'])
            for src, dst in self.graph.edges():
                writer.writerow([src, dst])
        return filename
    
    def export_gephi(self, filename='graph.gexf'):
        """Экспорт в Gephi формат"""
        nx.write_gexf(self.graph, filename)
        return filename


# ============ TUI ИНТЕРФЕЙС ============

class CrawlerTUI:
    def __init__(self):
        self.console = Console() if RICH_AVAILABLE else None
        
    def clear_screen(self):
        os.system('cls' if os.name == 'nt' else 'clear')
    
    def print_header(self):
        if self.console:
            self.console.print(Panel(
                "[bold cyan]🌐 Site Structure Crawler[/bold cyan]\n"
                "[dim]Визуализация структуры сайта в формате графа[/dim]",
                box=box.ROUNDED,
                style="bold blue"
            ))
        else:
            print("\n" + "="*60)
            print("🌐 SITE STRUCTURE CRAWLER")
            print("="*60 + "\n")
    
    def get_input(self):
        """Получает от пользователя источник - исправленная версия"""
        if self.console and RICH_AVAILABLE:
            self.console.print("\n[bold yellow]Выберите источник:[/bold yellow]")
            self.console.print("  1. [cyan]Папка со скачанным сайтом[/cyan]")
            self.console.print("  2. [cyan]URL сайта[/cyan]")
            
            # Используем простой input вместо Prompt.choices
            while True:
                choice = input("\nВыберите (1 или 2): ").strip()
                if choice == '1':
                    folder = input("📁 Путь к папке: ").strip()
                    if folder and os.path.exists(folder):
                        return folder, True
                    else:
                        self.console.print("[red]❌ Папка не найдена![/red]")
                elif choice == '2':
                    url = input("🔗 URL сайта: ").strip()
                    if not url:
                        url = "https://example.com"
                    if not url.startswith(('http://', 'https://')):
                        url = 'https://' + url
                    return url, False
                else:
                    self.console.print("[red]❌ Введите 1 или 2[/red]")
        else:
            # Упрощенный режим
            print("\nВыберите источник:")
            print("  1. Папка со скачанным сайтом")
            print("  2. URL сайта")
            
            while True:
                choice = input("\nВыберите (1 или 2): ").strip()
                if choice == '1':
                    folder = input("📁 Путь к папке: ").strip()
                    if folder and os.path.exists(folder):
                        return folder, True
                    else:
                        print("❌ Папка не найдена!")
                elif choice == '2':
                    url = input("🔗 URL сайта: ").strip()
                    if not url:
                        url = "https://example.com"
                    if not url.startswith(('http://', 'https://')):
                        url = 'https://' + url
                    return url, False
                else:
                    print("❌ Введите 1 или 2")
    
    def crawl_with_progress(self, crawler):
        """Запускает краулинг с отображением прогресса"""
        if self.console and RICH_AVAILABLE:
            with Progress(
                SpinnerColumn(),
                TextColumn("[progress.description]{task.description}"),
                BarColumn(),
                TaskProgressColumn(),
                TextColumn("[dim]{task.fields[pages]} страниц[/dim]"),
                TextColumn("[dim]{task.fields[queue]} в очереди[/dim]"),
                TimeElapsedColumn(),
                TimeRemainingColumn(),
                console=self.console
            ) as progress:
                
                task = progress.add_task(
                    "[cyan]Обход сайта...[/cyan]",
                    total=None,
                    pages=0,
                    queue=0
                )
                
                def update_progress(processed, visited, queue_len):
                    progress.update(
                        task,
                        description=f"[cyan]Обход сайта...[/cyan]",
                        pages=visited,
                        queue=queue_len,
                        advance=1
                    )
                
                result = crawler.crawl(update_progress)
                progress.update(task, description="[green]✅ Обход завершен![/green]")
                return result
        else:
            # Упрощенный прогресс
            print("\n🔄 Начинаем обход...")
            print("(Нажмите Ctrl+C для остановки)\n")
            
            def update_progress(processed, visited, queue_len):
                sys.stdout.write(f"\r📄 Обработано: {visited} страниц | В очереди: {queue_len} | Ошибок: {len(crawler.errors)}")
                sys.stdout.flush()
            
            try:
                result = crawler.crawl(update_progress)
                print("\n")
                return result
            except KeyboardInterrupt:
                print("\n\n⚠️ Обход прерван пользователем")
                crawler.is_running = False
                return None
    
    def show_results(self, crawler, result):
        """Показывает результаты"""
        if not result:
            return
        
        if self.console and RICH_AVAILABLE:
            # Таблица с результатами
            table = Table(title="📊 Результаты обхода", box=box.ROUNDED)
            table.add_column("Параметр", style="cyan")
            table.add_column("Значение", style="green")
            
            table.add_row("Обработано страниц", str(result['pages']))
            table.add_row("Найдено ссылок", str(result['links']))
            table.add_row("Ошибок", str(result['errors']))
            table.add_row("Время выполнения", result['time'])
            table.add_row("Домен", crawler.domain)
            
            self.console.print(table)
            
            # Спрашиваем, что делать дальше
            self.console.print("\n[bold yellow]📦 Экспорт результатов:[/bold yellow]")
            
            # Используем Confirm.ask с проверкой
            try:
                if Confirm.ask("Визуализировать граф в HTML?", default=True):
                    html_file = crawler.visualize('site_graph.html')
                    self.console.print(f"[green]✅ Граф сохранен в {html_file}[/green]")
                
                if Confirm.ask("Экспортировать связи в CSV?", default=True):
                    csv_file = crawler.export_edges('links.csv')
                    self.console.print(f"[green]✅ CSV сохранен в {csv_file}[/green]")
                
                if Confirm.ask("Экспортировать в Gephi (GEXF)?", default=False):
                    gexf_file = crawler.export_gephi('graph.gexf')
                    self.console.print(f"[green]✅ GEXF сохранен в {gexf_file}[/green]")
            except:
                # Если Confirm не работает, делаем автоматический экспорт
                self.console.print("[yellow]Автоматический экспорт...[/yellow]")
                crawler.visualize('site_graph.html')
                crawler.export_edges('links.csv')
                self.console.print("[green]✅ Файлы созданы: site_graph.html, links.csv[/green]")
            
            if crawler.errors:
                self.console.print("\n[bold red]⚠️ Ошибки при обходе:[/bold red]")
                for error in crawler.errors[:10]:  # Показываем первые 10
                    self.console.print(f"[dim]  • {error}[/dim]")
                if len(crawler.errors) > 10:
                    self.console.print(f"[dim]  ... и еще {len(crawler.errors)-10} ошибок[/dim]")
            
        else:
            # Упрощенный вывод
            print("\n📊 РЕЗУЛЬТАТЫ:")
            print(f"  Страниц: {result['pages']}")
            print(f"  Ссылок: {result['links']}")
            print(f"  Ошибок: {result['errors']}")
            print(f"  Время: {result['time']}")
            
            print("\nЭкспортируем файлы...")
            crawler.visualize('site_graph.html')
            crawler.export_edges('links.csv')
            print("✅ Готово!")
    
    def run(self):
        """Главный цикл"""
        self.clear_screen()
        self.print_header()
        
        # Получаем источник
        source, is_local = self.get_input()
        
        try:
            # Создаем краулер
            if self.console and RICH_AVAILABLE:
                self.console.print(f"\n[dim]⏳ Инициализация...[/dim]")
            else:
                print("\nИнициализация...")
                
            crawler = SiteCrawler(source, is_local)
            
            if self.console and RICH_AVAILABLE:
                self.console.print(f"[dim]Стартовый URL: {crawler.start_url}[/dim]")
                self.console.print(f"[dim]Домен: {crawler.domain}[/dim]\n")
            else:
                print(f"Стартовый URL: {crawler.start_url}")
                print(f"Домен: {crawler.domain}\n")
            
            # Запускаем краулинг
            result = self.crawl_with_progress(crawler)
            
            if result:
                self.show_results(crawler, result)
                
                # Финальное сообщение
                if self.console and RICH_AVAILABLE:
                    self.console.print("\n[bold green]✅ Готово! Откройте site_graph.html в браузере для просмотра графа.[/bold green]")
                else:
                    print("\n✅ Готово! Откройте site_graph.html в браузере для просмотра графа.")
            
        except KeyboardInterrupt:
            print("\n\n⚠️ Программа прервана пользователем")
        except Exception as e:
            if self.console and RICH_AVAILABLE:
                self.console.print(f"\n[bold red]❌ Ошибка: {str(e)}[/bold red]")
            else:
                print(f"\n❌ Ошибка: {str(e)}")


# ============ ЗАПУСК ============

if __name__ == "__main__":
    # Проверяем наличие rich
    if not RICH_AVAILABLE:
        try:
            import subprocess
            print("📦 Устанавливаем rich для красивого интерфейса...")
            subprocess.check_call([sys.executable, "-m", "pip", "install", "rich"])
            print("✅ Rich установлен! Перезапустите программу.")
            sys.exit(0)
        except:
            print("⚠️ Не удалось установить rich. Используем упрощенный интерфейс.")
    
    app = CrawlerTUI()
    app.run()
