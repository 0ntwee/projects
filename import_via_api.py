import requests
import re
import time

# НАСТРОЙКИ
MONBOORU_URL = "http://192.168.1.187:30065" # Твой IP и порт
API_KEY = "56ecb6b4a87ea0b8a245ca34d149a458"
SQL_FILE = "/home/ontwe/projects/face_tags.sql" # Путь к файлу на ThinkPad

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json"
}

def get_image_id_by_filename(filename):
    """Ищет ID картинки по имени файла через API поиска"""
    # Экранируем спецсимволы для поискового запроса Monbooru
    safe_name = filename.replace("'", "\\'")
    query = f"filename:{safe_name}"
    
    url = f"{MONBOORU_URL}/api/v1/posts"
    params = {"tags": query, "limit": 1}
    
    try:
        resp = requests.get(url, headers=HEADERS, params=params)
        if resp.status_code == 200:
            data = resp.json()
            if data and len(data) > 0:
                return data[0]['id']
    except Exception as e:
        print(f"Error searching for {filename}: {e}")
    return None

def add_tag_to_post(post_id, tag_name):
    """Добавляет тег к посту через API"""
    url = f"{MONBOORU_URL}/api/v1/posts/{post_id}"
    
    # В Monbooru API обновление тегов обычно делается через PUT/PATCH с полным списком тегов
    # Или через специальный эндпоинт добавления. 
    # В версии 1.8.3 чаще всего нужно получить текущие теги, добавить новый и отправить обратно.
    
    # 1. Получаем текущие данные поста
    resp = requests.get(url, headers=HEADERS)
    if resp.status_code != 200:
        return False
        
    post_data = resp.json()
    current_tags = post_data.get('tags', [])
    
    # Проверяем, нет ли уже такого тега
    if tag_name in current_tags:
        return True
        
    # Добавляем новый тег
    current_tags.append(tag_name)
    
    # 2. Отправляем обновленный список
    payload = {
        "tags": current_tags
    }
    
    resp = requests.put(url, headers=HEADERS, json=payload)
    return resp.status_code in [200, 204]

def main():
    print("🚀 Starting API Import...")
    
    # Читаем SQL файл и извлекаем связи
    # Формат в файле: INSERT ... SELECT ... WHERE i.canonical_path LIKE '%filename%';
    # Нам нужно вытащить filename и tag_name
    
    with open(SQL_FILE, 'r', encoding='utf-8') as f:
        content = f.read()
        
    # Регулярное выражение для парсинга наших специфических INSERTов
    # Ищем конструкции вида: ... VALUES ('person:xxxx', 8); ... LIKE '%filename.jpg'
    # Это сложно сделать одним regex для всего файла, проще пойти построчно или использовать другой подход.
    
    # Давай упростим: пересгенерируем данные на ThinkPad в формате CSV, это надежнее.
    # Но раз файл уже есть, попробуем найти все пары "tag_name" и "filename"
    
    # Внимание: Парсинг SQL регулярками — это грязно, но для одноразовой задачи сойдет.
    # В твоем файле строки выглядят так:
    # INSERT OR IGNORE INTO tags (name, category_id) VALUES ('person:86a44f42', 8);
    # INSERT OR IGNORE INTO image_tags ... WHERE i.canonical_path LIKE '%IMG_0129.JPG';
    
    # Мы будем идти по файлу и запоминать последний созданный тег, затем применять его к следующему найденному файлу.
    lines = content.split('\n')
    current_tag = None
    tasks = []
    
    for line in lines:
        if "INSERT OR IGNORE INTO tags" in line:
            # Извлекаем имя тега: VALUES ('name', ...)
            match = re.search(r"VALUES \('([^']+)'", line)
            if match:
                current_tag = match.group(1)
                
        elif "INSERT OR IGNORE INTO image_tags" in line and current_tag:
            # Извлекаем имя файла: LIKE '%filename'
            match = re.search(r"LIKE '%([^']+)'", line)
            if match:
                filename = match.group(1)
                tasks.append((filename, current_tag))
                
    print(f"Found {len(tasks)} tagging tasks.")
    
    success_count = 0
    fail_count = 0
    
    for i, (filename, tag_name) in enumerate(tasks):
        print(f"[{i+1}/{len(tasks)}] Processing {filename} -> {tag_name}")
        
        # 1. Находим ID фото
        post_id = get_image_id_by_filename(filename)
        
        if not post_id:
            print(f"   ⚠️ Image not found: {filename}")
            fail_count += 1
            continue
            
        # 2. Добавляем тег
        if add_tag_to_post(post_id, tag_name):
            print(f"   ✅ Tag added")
            success_count += 1
        else:
            print(f"   ❌ Failed to add tag")
            fail_count += 1
            
        # Небольшая пауза, чтобы не DDOSить сервер
        time.sleep(0.1)
        
    print(f"\n✅ Done! Success: {success_count}, Failed: {fail_count}")

if __name__ == "__main__":
    main()
