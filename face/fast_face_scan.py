import os
import face_recognition
import numpy as np
import hashlib
import logging
from concurrent.futures import ProcessPoolExecutor, as_completed
import sys
import multiprocessing

# НАСТРОЙКИ
IMAGE_DIR = "/media/ontwe/567F-94B3/123123" # <-- ЗАМЕНИ ЭТОТ ПУТЬ
OUTPUT_SQL = "face_tags.sql"
# Для ProcessPoolExecutor лучше ставить кол-во ядер минус 1, чтобы система не висла
MAX_WORKERS = min(multiprocessing.cpu_count(), 6) 

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

def process_single_file(filepath):
    """Обрабатывает один файл. Запускается в отдельном процессе."""
    filename = os.path.basename(filepath)
    try:
        # Загружаем изображение
        image = face_recognition.load_image_file(filepath)
        
        # Ищем лица. model="small", num_jitters=0 для скорости
        encodings = face_recognition.face_encodings(image, model="small", num_jitters=0)
        
        if not encodings:
            return None
            
        # Берем первое лицо
        encoding = encodings[0]
        face_hash = hashlib.md5(np.array(encoding).tobytes()).hexdigest()[:8]
        tag_name = f"person:{face_hash}"
        
        safe_filename = filename.replace("'", "''")
        
        sql_tag = f"INSERT OR IGNORE INTO tags (name, category_id) VALUES ('{tag_name}', 8);"
        sql_link = f"""
        INSERT OR IGNORE INTO image_tags (image_id, tag_id, is_auto, tagger_name)
        SELECT i.id, t.id, 1, 'local_import'
        FROM images i
        JOIN tags t ON t.name = '{tag_name}'
        WHERE i.canonical_path LIKE '%{safe_filename}';
        """
        
        return (sql_tag, sql_link)

    except Exception as e:
        # Возвращаем ошибку, чтобы не крашить весь процесс
        return f"ERROR:{filename}:{str(e)}"

def main():
    if not os.path.exists(IMAGE_DIR):
        logger.error(f"❌ Папка '{IMAGE_DIR}' не найдена!")
        sys.exit(1)

    # 1. Сбор списка всех файлов
    logger.info("🔍 Сканирование файловой системы...")
    image_files = []
    for root, dirs, files in os.walk(IMAGE_DIR):
        for f in files:
            if f.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                image_files.append(os.path.join(root, f))
    
    total = len(image_files)
    logger.info(f"📂 Найдено {total} изображений. Запуск {MAX_WORKERS} процессов...")

    all_sql_commands = []
    processed_count = 0
    faces_found = 0
    errors = 0

    # 2. Многопроцессорная обработка
    # max_workers ограничиваем, чтобы не съесть всю RAM
    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
        future_to_file = {executor.submit(process_single_file, filepath): filepath for filepath in image_files}
        
        for future in as_completed(future_to_file):
            result = future.result()
            processed_count += 1
            
            # Прогресс-бар
            if processed_count % 50 == 0 or processed_count == total:
                percent = (processed_count / total) * 100
                print(f"\r⏳ Progress: [{processed_count}/{total}] ({percent:.1f}%) | Faces: {faces_found}", end="", flush=True)
            
            if result and isinstance(result, tuple):
                all_sql_commands.extend(result)
                faces_found += 1
            elif result and isinstance(result, str) and result.startswith("ERROR"):
                errors += 1
                # Можно раскомментировать для отладки конкретных файлов
                # print(f"\nError: {result}")

    print("\n\n✅ Обработка завершена!")
    print(f"👤 Лиц найдено: {faces_found}")
    print(f"❌ Ошибок обработки: {errors}")
    
    # 3. Запись в файл
    if all_sql_commands:
        with open(OUTPUT_SQL, "w", encoding="utf-8") as f:
            f.write("BEGIN TRANSACTION;\n")
            # Удаляем дубликаты тегов
            unique_tags = set()
            unique_links = []
            
            for cmd in all_sql_commands:
                if "INSERT OR IGNORE INTO tags" in cmd:
                    unique_tags.add(cmd)
                else:
                    unique_links.append(cmd)
            
            for tag in unique_tags:
                f.write(tag + "\n")
            for link in unique_links:
                f.write(link + "\n")
                
            f.write("COMMIT;\n")
            
        size_kb = os.path.getsize(OUTPUT_SQL) / 1024
        print(f"💾 SQL-файл сохранен: {OUTPUT_SQL} ({size_kb:.2f} KB)")
        print(f"🚀 Команда для сервера: sudo sqlite3 /mnt/main/monboru/data/default/monbooru.db < {OUTPUT_SQL}")
    else:
        print("⚠️ Лица не найдены или произошли ошибки.")

if __name__ == "__main__":
    # Важно для multiprocessing на некоторых системах
    multiprocessing.set_start_method('spawn', force=True)
    main()
