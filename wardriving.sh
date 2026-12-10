#!/usr/bin/env bash
# wardriving.sh — запускает angryoxide, блокируя засыпание при закрытии крышки.
# Использование: sudo ./wardriving.sh [аргументы angryoxide...]

set -euo pipefail

# 1. Проверяем, что мы root (angryoxide почти всегда требует прав root)
if [[ $EUID -ne 0 ]]; then
    echo "[-] Запустите скрипт через sudo." >&2
    exit 1
fi

# 2. Проверяем наличие angryoxide
if ! command -v angryoxide >/dev/null 2>&1; then
    echo "[-] angryoxide не найден в PATH. Установите его или укажите полный путь." >&2
    exit 1
fi

# 3. Запускаем под systemd-inhibit.
#    --what=handle-lid-switch  — блокируем именно закрытие крышки.
#    --mode=block             — жесткая блокировка (по умолчанию и так block, но явно надёжнее).
#    --who / --why            — чтобы в `systemd-inhibit --list` было понятно, кто держит блокировку.
echo "[*] Запуск angryoxide с блокировкой закрытия крышки..."
echo "[*] Чтобы вернуть обычное поведение, просто завершите angryoxide (Ctrl+C)."

exec systemd-inhibit \
    --what=handle-lid-switch \
    --mode=block \
    --who="AngryOxide Wardriving" \
    --why="Защита от засыпания при закрытой крышке во время вардрайвинга" \
    angryoxide "$@"
