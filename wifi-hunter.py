#!/bin/bash
# wifi-hunter.sh — автоматический захват WPA/WPA2 рукопожатий
# Использование: sudo ./wifi-hunter.sh [интерфейс] [каплет]
# По умолчанию: интерфейс wlp1s0, каплет auto-hunter.cap

set -e

# --- Конфигурация ---
IFACE="${1:-wlp1s0}"
CAPLET="${2:-auto-hunter.cap}"
HANDSHAKE_DIR="/home/ontwe/hs"
# --------------------

# Проверка прав root
if [ "$EUID" -ne 0 ]; then
    echo "[!] Запустите скрипт с sudo: sudo $0"
    exit 1
fi

# Создаём директорию для рукопожатий
mkdir -p "$HANDSHAKE_DIR"

echo "[*] Остановка мешающих процессов (NetworkManager, wpa_supplicant)..."
airmon-ng check kill &>/dev/null

echo "[*] Перевод $IFACE в режим монитора..."
airmon-ng start "$IFACE" &>/dev/null

# Определяем имя интерфейса в режиме монитора
MON_IFACE=$(iw dev | awk '$1=="Interface"{iface=$2} /type monitor/{print iface}')
if [ -z "$MON_IFACE" ]; then
    echo "[!] Не удалось найти интерфейс в режиме монитора. Проверьте вывод 'iw dev'."
    exit 1
fi

echo "[+] Интерфейс монитора: $MON_IFACE"
echo "[*] Запуск bettercap с каплетом $CAPLET..."
echo "[*] Рукопожатия будут сохраняться в $HANDSHAKE_DIR"
echo ""

# Запуск bettercap с каплетом
bettercap -iface "$MON_IFACE" -caplet "$CAPLET"
