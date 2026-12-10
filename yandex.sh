#!/bin/bash

# Цвета для вывода
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# MAC-адрес Яндекс Станции Лайт
STATION_MAC="b8:87:6e:ea:1f:7e"

# IP точки доступа ноутбука
HOTSPOT_IP="10.42.0.1"

echo -e "${BLUE}=== Yandex Station Lite Root Exploit ===${NC}"
echo ""

# Шаг 1: Проверяем/поднимаем точку доступа
echo -e "${YELLOW}[1/6] Проверяем точку доступа...${NC}"
if ! nmcli device status | grep -q "wlp1s0.*connected"; then
    echo "Поднимаем точку доступа..."
    sudo nmcli device wifi hotspot ssid "YandexHack" password "12345678"
    sleep 2
fi
echo -e "${GREEN}✓ Точка доступа активна (IP: $HOTSPOT_IP)${NC}"
echo ""

# Шаг 2: Освобождаем порты 80 и 443
echo -e "${YELLOW}[2/6] Освобождаем порты 80 и 443...${NC}"
sudo fuser -k 80/tcp 443/tcp 2>/dev/null
sleep 1
echo -e "${GREEN}✓ Порты свободны${NC}"
echo ""

# Шаг 3: Запускаем lite-kit в фоне
echo -e "${YELLOW}[3/6] Запускаем lite-kit...${NC}"
cd ~/lite-kit
sudo ./start.sh &
LITE_KIT_PID=$!
sleep 3
echo -e "${GREEN}✓ lite-kit запущен (PID: $LITE_KIT_PID)${NC}"
echo ""

# Шаг 4: Запускаем tcpdump для логирования
echo -e "${YELLOW}[4/6] Запускаем мониторинг трафика...${NC}"
LOG_FILE="/tmp/yandex-hack-$(date +%Y%m%d-%H%M%S).log"
echo "Лог сохраняется в: $LOG_FILE"
echo ""

sudo tcpdump -i wlp1s0 -n -e host $STATION_MAC or port 53 or port 80 or port 443 > "$LOG_FILE" 2>&1 &
TCPDUMP_PID=$!
echo -e "${GREEN}✓ Мониторинг активен (PID: $TCPDUMP_PID)${NC}"
echo ""

# Шаг 5: Мониторим ARP-таблицу для обнаружения Станции
echo -e "${YELLOW}[5/6] Ожидаем подключение Станции...${NC}"
echo -e "${BLUE}Подключи Станцию к Wi-Fi сети 'YandexHack' (пароль: 12345678)${NC}"
echo -e "${BLUE}После подключения она начнёт процесс активации...${NC}"
echo ""

STATION_IP=""
for i in {1..120}; do
    # Проверяем ARP-таблицу
    ARP_ENTRY=$(ip neigh show | grep "$STATION_MAC" | grep -v "FAILED")
    if [ -n "$ARP_ENTRY" ]; then
        STATION_IP=$(echo "$ARP_ENTRY" | awk '{print $1}')
        echo -e "${GREEN}✓ Станция обнаружена! IP: $STATION_IP${NC}"
        break
    fi
    echo -n "."
    sleep 2
done
echo ""

if [ -z "$STATION_IP" ]; then
    echo -e "${RED}✗ Станция не обнаружена за 4 минуты${NC}"
    echo "Проверь:"
    echo "  - Подключена ли Станция к Wi-Fi 'YandexHack'"
    echo "  - Горит ли оранжевый индикатор на Станции"
    echo ""
    echo "Посмотри лог: $LOG_FILE"
    kill $LITE_KIT_PID $TCPDUMP_PID 2>/dev/null
    exit 1
fi

# Шаг 6: Ждём активации ADB
echo -e "${YELLOW}[6/6] Ожидаем активацию ADB (30-60 секунд)...${NC}"
sleep 30

# Проверяем, доступен ли ADB
echo "Проверяем ADB..."
adb connect $STATION_IP:5555 2>/dev/null
sleep 2

ADB_STATUS=$(adb devices | grep "$STATION_IP:5555")
if [ -n "$ADB_STATUS" ]; then
    echo -e "${GREEN}=== УСПЕХ! ===${NC}"
    echo ""
    echo -e "${GREEN}IP Станции для ADB: $STATION_IP${NC}"
    echo ""
    echo "Команды для подключения:"
    echo "  adb connect $STATION_IP:5555"
    echo "  adb shell"
    echo ""
    echo "Лог всех запросов Станции: $LOG_FILE"
    echo ""
    echo -e "${YELLOW}Важно: Не закрывай этот терминал, пока не завершишь настройку!${NC}"
else
    echo -e "${YELLOW}ADB ещё не активен. Пробуем через 30 секунд...${NC}"
    sleep 30
    adb connect $STATION_IP:5555 2>/dev/null
    sleep 2
    
    ADB_STATUS=$(adb devices | grep "$STATION_IP:5555")
    if [ -n "$ADB_STATUS" ]; then
        echo -e "${GREEN}=== УСПЕХ! ===${NC}"
        echo ""
        echo -e "${GREEN}IP Станции для ADB: $STATION_IP${NC}"
        echo ""
        echo "Команды для подключения:"
        echo "  adb connect $STATION_IP:5555"
        echo "  adb shell"
        echo ""
        echo "Лог всех запросов Станции: $LOG_FILE"
    else
        echo -e "${RED}ADB не активировался${NC}"
        echo ""
        echo "Возможные причины:"
        echo "  - Станция не получила правильный DNS-ответ"
        echo "  - lite-kit не запустился корректно"
        echo ""
        echo "Посмотри лог: $LOG_FILE"
        echo "Посмотри вывод lite-kit в другом терминале"
    fi
fi

echo ""
echo -e "${BLUE}=== Скрипт завершён ===${NC}"
echo "Для остановки мониторинга нажми Ctrl+C или выполни:"
echo "  kill $TCPDUMP_PID $LITE_KIT_PID"
