import os
import face_recognition
import numpy as np
import hashlib
import logging
import sys

# НАСТРОЙКИ
# Путь к папке с фото на твоем ноутбуке/диске
# ВАЖНО: Укажи здесь реальный путь! Например: "/media/semion/MyDisk/Photos"
IMAGE_DIR = "/path/to/your/photos" 
OUTPUT_SQL = "face_tags.sql"

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

def get_face_tag(encoding):
    """Генерирует уникальный тег для лица на основе хеша вектора"""
    face_hash = hashlib.md5(np.array(encoding).tobytes()).hexdigest()[:8]
    return f"person:{face_hash}"

def process_folder():
    sql_commands = []
    total_files = 0
    processed_faces = 0
    no_face_count = 0
    
    # Сначала считаем общее количество файлов для прогресса (это может занять время на больших дисках)
    logger.info("🔍 Подсчет файлов... (это может занять минуту)")
    for root, dirs, files in os.walk(IMAGE_DIR):
        for filename in files:
            if filename.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                total_files += 1
                
    logger.info(f"📂 Найдено всего файлов: {total_files}. Начинаю обработку...")

    current_file_num = 0
    
    for root, dirs, files in os.walk(IMAGE_DIR):
        for filename in files:
            if not filename.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
                continue
            
            current_file_num += 1
            filepath = os.path.join(root, filename)
            
            # Выводим статус каждые 10 файлов или если это последний файл
            if current_file_num % 10 == 0 or current_file_num == total_files:
                print(f"\r🔄 Обработка: [{current_file_num}/{total_files}] {filename}...", end="", flush=True)
                
            try:
                # Загружаем изображение
                image = face_recognition.load_image_file(filepath)
                
                # Ищем лица (model="small" быстрее, "large" точнее)
                encodings = face_recognition.face_encodings(image, model="small")
                
                if encodings:
                    # Берем первое лицо для простоты
                    encoding = encodings[0]
                    tag_name = get_face_tag(encoding)
                    
                    # Экранируем имя файла для SQL (заменяем одинарные кавычки)
                    safe_filename = filename.replace("'", "''")
                    
                    # 1. Команда создания тега
                    sql_commands.append(f"INSERT OR IGNORE INTO tags (name, category_id) VALUES ('{tag_name}', 8);")
                    
                    # 2. Команда привязки тега к фото
                    # Ищем фото в базе Monbooru по имени файла в пути canonical_path
                    sql_commands.append(f"""
                    INSERT OR IGNORE INTO image_tags (image_id, tag_id, is_auto, tagger_name)
                    SELECT i.id, t.id, 1, 'local_import'
                    FROM images i
                    JOIN tags t ON t.name = '{tag_name}'
                    WHERE i.canonical_path LIKE '%{safe_filename}';
                    """)
                    
                    processed_faces += 1
                else:
                    no_face_count += 1

            except Exception as e:
                # Если ошибка, пишем её, но не прерываем работу
                print(f"\n❌ Ошибка в файле {filename}: {e}")

    # Финальный отчет
    print("\n\n✅ Обработка завершена!")
    print(f"📊 Всего файлов проверено: {current_file_num}")
    print(f"👤 Лиц найдено и обработано: {processed_faces}")
    print(f"🖼️  Фото без лиц (или с ошибкой): {no_face_count}")

    # Записываем SQL файл
    if sql_commands:
        with open(OUTPUT_SQL, "w", encoding="utf-8") as f:
            f.write("BEGIN TRANSACTION;\n")
            for cmd in sql_commands:
                f.write(cmd + "\n")
            f.write("COMMIT;\n")
        print(f"💾 SQL-файл сохранен: {OUTPUT_SQL} (Размер: {os.path.getsize(OUTPUT_SQL) / 1024:.2f} KB)")
        print(f"🚀 Перенеси этот файл на сервер и выполни: sudo sqlite3 /mnt/main/monboru/data/default/monbooru.db < {OUTPUT_SQL}")
    else:
        print("⚠️ Лица не найдены ни в одном файле. Проверь путь IMAGE_DIR и наличие фото.")

if __name__ == "__main__":
    # Проверка существования папки
    if not os.path.exists(IMAGE_DIR):
        logger.error(f"❌ Папка '{IMAGE_DIR}' не найдена! Пожалуйста, исправь путь в скрипте.")
        sys.exit(1)
    
    print("🚀 Запуск локального сканера лиц на ThinkPad...")
    process_folder()
