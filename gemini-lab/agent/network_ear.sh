#!/bin/sh
# =============================================================================
# 🎭 GEMINI SYSTEM: NETWORK EAR (Passive Intrusion Detection)
# =============================================================================
# Слушает весь трафик в сегменте и ищет аномалии.
# Интегрируется с Arlequin (watchlist) и Ereb (alerts).
# =============================================================================

# === КОНФИГУРАЦИЯ ===
INTERFACE="${1:-eth0}"       # Сетевой интерфейс
WATCHLIST="/workspace/watchlist.txt"
EAR_LOG="/workspace/network_ear.log"
ALERT_LOG="/workspace/intrusion_alerts.log"

# Пороги срабатывания (настраивай под свою сеть)
SCAN_THRESHOLD=10            # SYN-пакетов для триггера сканирования
BRUTE_THRESHOLD=5            # Попыток подключений к одному порту
ARP_THRESHOLD=3              # Ответов ARP для триггера спуфинга

# Тайминги
WINDOW_SIZE=60               # Окно анализа в секундах

# === ИНИЦИАЛИЗАЦИЯ ===
mkdir -p /workspace
touch "$WATCHLIST" "$EAR_LOG" "$ALERT_LOG"

log() { 
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] [EAR] $1"
    echo "$msg" | tee -a "$EAR_LOG"
}

alert() {
    local severity="$1"
    local msg="$2"
    local ip="$3"
    
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] [$severity] $msg (IP: $ip)" | tee -a "$ALERT_LOG"
    
    # Добавляем в watchlist для Арлекина
    if [ -n "$ip" ]; then
        echo "$ip" >> "$WATCHLIST"
        log "📚 Added $ip to watchlist (total: $(wc -l < "$WATCHLIST"))"
    fi
    
    # Если критично — можно триггерить Эреба напрямую
    if [ "$severity" = "CRITICAL" ]; then
        log "🚨 CRITICAL ALERT! Waking Ereb..."
        # /workspace/ereb_trigger.sh "$ip" "CRITICAL"
    fi
}

log "👂 Network Ear started on $INTERFACE"
log "🛡️  Promiscuous mode: enabling..."

# Включаем promiscuous mode
ip link set "$INTERFACE" promisc on 2>/dev/null || log "⚠️  Could not enable promisc mode (may need CAP_NET_ADMIN)"

# Временные файлы для счётчиков
TMP_DIR="/tmp/gemini_ear"
mkdir -p "$TMP_DIR"

# === ФУНКЦИЯ: Очистка старых счётчиков ===
cleanup_counters() {
    find "$TMP_DIR" -mmin +2 -delete 2>/dev/null
}

# === ФУНКЦИЯ: Детектор сканирования портов ===
detect_port_scan() {
    local src_ip="$1"
    local count_file="$TMP_DIR/scan_$src_ip"
    
    if [ -f "$count_file" ]; then
        count=$(cat "$count_file")
        count=$((count + 1))
        echo "$count" > "$count_file"
        
        if [ "$count" -ge "$SCAN_THRESHOLD" ]; then
            alert "HIGH" "Port scan detected" "$src_ip"
            echo "0" > "$count_file"  # Сброс после алерта
        fi
    else
        echo "1" > "$count_file"
    fi
}

# === ФУНКЦИЯ: Детектор брутфорса ===
detect_bruteforce() {
    local src_ip="$1"
    local dst_port="$2"
    local count_file="$TMP_DIR/brute_${src_ip}_${dst_port}"
    
    if [ -f "$count_file" ]; then
        count=$(cat "$count_file")
        count=$((count + 1))
        echo "$count" > "$count_file"
        
        if [ "$count" -ge "$BRUTE_THRESHOLD" ]; then
            alert "CRITICAL" "Brute-force attack on port $dst_port" "$src_ip"
        fi
    else
        echo "1" > "$count_file"
    fi
}

# === ФУНКЦИЯ: Детектор ARP-спуфинга ===
detect_arp_spoof() {
    local sender_ip="$1"
    local sender_mac="$2"
    local mac_file="$TMP_DIR/arp_$sender_ip"
    
    if [ -f "$mac_file" ]; then
        old_mac=$(cat "$mac_file")
        if [ "$old_mac" != "$sender_mac" ]; then
            alert "CRITICAL" "ARP spoofing detected! IP $sender_ip changed MAC from $old_mac to $sender_mac" "$sender_ip"
        fi
        echo "$sender_mac" > "$mac_file"
    else
        echo "$sender_mac" > "$mac_file"
    fi
}

# === ФУНКЦИЯ: Детектор WiFi Deauthentication ===
detect_wifi_deauth() {
    # Пакеты деаутентификации имеют тип 0x00C0
    # Формат tcpdump: "Deauthentication (?)"
    log "📶 WiFi Deauth monitor active (requires monitor mode)"
}

# === ОСНОВНОЙ ЦИКЛ ===
log "🔍 Starting packet analysis..."

# Запускаем tcpdump и обрабатываем каждую строку
# -l: line buffered output
# -n: no DNS resolution
# -e: link-layer header (для MAC адресов)
# -tttt: full timestamp

tcpdump -i "$INTERFACE" -l -n -e -tttt 2>/dev/null | while read -r line; do
    # Очистка раз в минуту
    cleanup_counters
    
    # Извлекаем данные из строки tcpdump
    # Пример: 16:30:00.123456 aa:bb:cc:dd:ee:ff > 11:22:33:44:55:66, ethertype IPv4 (0x0800), length 60: 192.168.1.100.54321 > 192.168.1.50.22: Flags [S]...
    
    SRC_MAC=$(echo "$line" | grep -oE '([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}' | head -1)
    DST_MAC=$(echo "$line" | grep -oE '([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}' | tail -1)
    SRC_IP=$(echo "$line" | grep -oE 'IP [0-9]+\.[0-9]+\.[0-9]+\.[0-9]+' | awk '{print $2}')
    DST_INFO=$(echo "$line" | grep -oE '>[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+' | tr -d '>')
    DST_IP=$(echo "$DST_INFO" | cut -d'.' -f1-4)
    DST_PORT=$(echo "$DST_INFO" | cut -d'.' -f5)
    
    # === ДЕТЕКТОР 1: SYN Scan ===
    if echo "$line" | grep -q "Flags \[S\]"; then
        if [ -n "$SRC_IP" ]; then
            detect_port_scan "$SRC_IP"
        fi
    fi
    
    # === ДЕТЕКТОР 2: Brute Force (много коннектов к одному порту) ===
    if [ -n "$SRC_IP" ] && [ -n "$DST_PORT" ]; then
        # Порты, которые часто атакуют
        case "$DST_PORT" in
            22|23|3389|5900|3306|5432)
                detect_bruteforce "$SRC_IP" "$DST_PORT"
                ;;
        esac
    fi
    
    # === ДЕТЕКТОР 3: ARP Spoofing ===
    if echo "$line" | grep -q "ARP.*Reply"; then
        ARP_SENDER_IP=$(echo "$line" | grep -oE 'is-at [0-9a-fA-F:]+' | head -1)
        ARP_SENDER_MAC=$(echo "$line" | grep -oE '[0-9a-fA-F:]{17}' | head -1)
        # Упрощённая логика - в реальности нужно парсить ARP пакет детальнее
        if [ -n "$ARP_SENDER_MAC" ]; then
            # detect_arp_spoof "$ARP_SENDER_IP" "$ARP_SENDER_MAC"
            pass
        fi
    fi
    
    # === ДЕТЕКТОР 4: WiFi Deauthentication ===
    if echo "$line" | grep -qi "deauth\|0x00c0"; then
        alert "HIGH" "WiFi Deauthentication attack detected" "$SRC_MAC"
    fi
    
    # === ДЕТЕКТОР 5: Nmap/Сканер сигнатуры ===
    if echo "$line" | grep -qi "nmap\|masscan\|zmap"; then
        alert "CRITICAL" "Known scanner signature detected" "$SRC_IP"
    fi
done
