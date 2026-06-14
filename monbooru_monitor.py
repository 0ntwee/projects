#!/usr/bin/env python3
"""
Мониторинг Monbooru с детекцией файла, на котором произошла остановка
"""
import requests
import re
import time
import subprocess
from datetime import datetime, timedelta


class MonbooruWatcher:
    def __init__(self, base_url: str, container_name: str = "monbooru"):
        self.base_url = base_url.rstrip('/')
        self.container_name = container_name
        self.processed = 0
        self.total = 0
        self.start_time = None
        self.last_processed = 0
        self.last_log_position = 0
        self.last_file = None

    def get_container_logs_since(self, since_seconds: int = 10):
        """Получить свежие логи контейнера (последние N секунд)"""
        try:
            result = subprocess.run(
                ["docker", "logs", "--since", f"{since_seconds}s", self.container_name],
                capture_output=True, text=True, timeout=10
            )
            return result.stdout + result.stderr
        except Exception as e:
            return ""

    def extract_last_file_from_logs(self, log_text: str) -> str:
        """Извлечь имя файла из строки лога (только реальные пути из /images/)"""
        patterns = [
            r'thumbnail generation failed for "(/images/[^"]+\.(?:jpg|jpeg|png|gif|webp|heic|mp4))"',
            r'tagger:.*?"(/images/[^"]+\.(?:jpg|jpeg|png|gif|webp|mp4))"',
            r'Processing:\s*(/images/[^\s]+)',
            r'open\s+(/images/[^:]+):',
        ]
        lines = log_text.split('\n')
        for line in reversed(lines):
            # Пропускаем служебные пути и временные файлы
            if '//./' in line or '.syncthing' in line or '.tmp' in line:
                continue
            for pattern in patterns:
                match = re.search(pattern, line, re.IGNORECASE)
                if match:
                    path = match.group(1)
                    if path.startswith('/images/') and not path.startswith('/images/.'):
                        return path
        return None

    def get_job_status(self):
        try:
            resp = requests.get(f"{self.base_url}/internal/job/status", timeout=5)
            if resp.status_code == 200:
                html = resp.text
                job_type_match = re.search(r'data-job-type="([^"]+)"', html)
                processed_match = re.search(r'data-processed="([^"]+)"', html)
                progress_match = re.search(r'>(\d+)/(\d+)<', html)
                running = 'job-running' in html
                return {
                    'success': True,
                    'running': running,
                    'job_type': job_type_match.group(1) if job_type_match else None,
                    'processed': int(progress_match.group(1)) if progress_match else (int(processed_match.group(1)) if processed_match else 0),
                    'total': int(progress_match.group(2)) if progress_match else 0,
                }
        except Exception as e:
            return {'success': False, 'error': str(e)[:100]}
        return {'success': False, 'error': 'Unknown'}

    def run(self, interval=3.0):
        print("🔍 Мониторинг Monbooru с детекцией файлов")
        print(f"   URL: {self.base_url}")
        print(f"   Контейнер: {self.container_name}")
        print("   Нажмите Ctrl+C для выхода\n")
        consecutive_errors = 0
        last_processed_known = 0
        stuck_counter = 0
        while True:
            # Получаем свежие логи (за последние 5 секунд) и ищем файлы
            fresh_logs = self.get_container_logs_since(5)
            if fresh_logs:
                last_file = self.extract_last_file_from_logs(fresh_logs)
                if last_file:
                    self.last_file = last_file

            # Получаем статус задачи
            status = self.get_job_status()
            if status.get('success'):
                consecutive_errors = 0
                current = status.get('processed', 0)
                total = status.get('total', 0)
                running = status.get('running', False)

                # Обновляем прогресс
                if current != last_processed_known:
                    if current > last_processed_known and last_processed_known == 0:
                        self.start_time = time.time()
                    last_processed_known = current
                    self.processed = current
                    self.total = total
                    stuck_counter = 0
                else:
                    stuck_counter += 1

                # Вывод статуса
                if total > 0:
                    bar_len = 30
                    filled = int(bar_len * current / total) if total else 0
                    bar = '█' * filled + '░' * (bar_len - filled)
                    percent = (current / total) * 100
                    if self.start_time and current > 0:
                        elapsed = time.time() - self.start_time
                        speed = current / elapsed if elapsed > 0 else 0
                        eta_seconds = (total - current) / speed if speed > 0 else 0
                        eta_str = f"{int(eta_seconds/60)} мин {int(eta_seconds%60)} сек" if eta_seconds < 3600 else f"{eta_seconds/3600:.1f} ч"
                        print(f"\r[{bar}] {current}/{total} ({percent:.1f}%) | ⚡ {speed:.2f} ф/сек | ⏱️ ETA: {eta_str}    ", end='')
                    else:
                        print(f"\r[{bar}] {current}/{total} ({percent:.1f}%)    ", end='')
                elif running:
                    print(f"\r⏳ {status.get('job_type', 'task')} запущен...", end='')
                else:
                    print(f"\r💤 Ожидание задач", end='')

                # Если задача не двигается более 30 секунд И задача действительно запущена
                if stuck_counter > 10 and current < total and running:
                    print("\n" + "=" * 70)
                    print("⚠️ ЗАДАЧА ОСТАНОВИЛАСЬ! Возможная причина:")
                    if self.last_file:
                        print(f"📁 ПОДОЗРИТЕЛЬНЫЙ ФАЙЛ: {self.last_file}")
                        print("\n💡 Рекомендация: временно переместите этот файл из папки с фото")
                        print(f"   Например: mv '{self.last_file}' /tmp/")
                    else:
                        print("📁 Не удалось определить файл из логов. Проверьте контейнер вручную:")
                        print("   sudo docker logs monbooru --tail 30")
                    print("=" * 70)
                    stuck_counter = 0
            else:
                consecutive_errors += 1
                if consecutive_errors > 3:
                    print("\n⚠️ API Monbooru не отвечает. Проверьте контейнер: docker ps")
                    consecutive_errors = 0
            time.sleep(interval)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://192.168.1.187:30065", help="URL Monbooru")
    parser.add_argument("--container", default="monbooru", help="Имя Docker контейнера")
    args = parser.parse_args()
    watcher = MonbooruWatcher(base_url=args.url, container_name=args.container)
    watcher.run()