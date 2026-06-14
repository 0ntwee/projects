#!/usr/bin/env python3
# Модификация одного байта в бинарнике для теста CRC32
import os
import sys

script_dir = os.path.dirname(os.path.abspath(__file__))
binary_path = os.path.join(script_dir, '..', 'protector_final')
output_path = os.path.join(script_dir, '..', 'protector_final_modified')

print(f"[*] Ищем бинарник: {binary_path}")

with open(binary_path, 'rb') as f:
    data = bytearray(f.read())

# Ищем оригинальный код: mov eax, 42 (0xB8 0x2A 0x00 0x00 0x00) + ret (0xC3)
target = bytes([0xB8, 0x2A, 0x00, 0x00, 0x00, 0xC3])
pos = data.find(target)

if pos != -1:
    print(f"[*] Найден оригинальный код на позиции {hex(pos)}")
    original = data[pos]
    data[pos] = (data[pos] + 1) % 256
    print(f"[*] Модификация: 0x{original:02X} -> 0x{data[pos]:02X}")
    
    with open(output_path, 'wb') as f:
        f.write(data)
    print(f"[+] Сохранено как {output_path}")
    print(f"[*] Теперь запустите: {output_path}")
    
    # Проверка: убедимся, что модификация прошла
    with open(output_path, 'rb') as f:
        modified = f.read()
    if modified[pos] == data[pos]:
        print("[+] Модификация подтверждена")
    else:
        print("[-] Ошибка при записи")
        sys.exit(1)
else:
    print("[-] Оригинальный код не найден в бинарнике")
    print("[*] Попробуем найти любой подходящий паттерн...")
    
    # Альтернативный поиск: ищем любую последовательность из 6 ненулевых байт
    for i in range(len(data) - 6):
        chunk = data[i:i+6]
        if all(b != 0 for b in chunk[:2]) and chunk[2:5] == b'\x00\x00\x00':
            print(f"[*] Нашли альтернативный паттерн на {hex(i)}: {chunk.hex()}")
            data[i] = (data[i] + 1) % 256
            with open(output_path, 'wb') as f:
                f.write(data)
            print(f"[+] Сохранено как {output_path}")
            sys.exit(0)
    
    print("[-] Не удалось найти подходящий блок для модификации")
    sys.exit(1)
