#!/bin/sh
# /workspace/dashboard.sh - TUI мониторинг Gemini

LOG_ARLEQUIN="/workspace/arlequin.log"
LOG_EREB="/workspace/ereb.log"
DB_THREAT="/workspace/threat_memory.db"
WATCHLIST="/workspace/watchlist.txt"

# === Создаём файлы, если их нет ===
mkdir -p /workspace
touch "$WATCHLIST" 2>/dev/null
touch "$DB_THREAT" 2>/dev/null
touch "$LOG_ARLEQUIN" 2>/dev/null
touch "$LOG_EREB" 2>/dev/null

# Инициализируем базу заголовком
if [ ! -s "$DB_THREAT" ]; then
    echo "IP|FIRST_SEEN|LAST_SEEN|COUNT|SEVERITY" > "$DB_THREAT"
fi

draw_header() {
    clear
    echo "╔══════════════════════════════════════════════════════════╗"
    echo "║              🎭 GEMINI SYSTEM DASHBOARD                  ║"
    echo "╠══════════════════════════════════════════════════════════╣"
    echo "║ Timestamp: $(date '+%Y-%m-%d %H:%M:%S')$(printf '%32s' '')║"
    echo "╚══════════════════════════════════════════════════════════╝"
}

draw_status() {
    if pgrep -f "probe.sh" >/dev/null 2>&1; then
        ARLEQUIN_STATUS="✅ Active"
    else
        ARLEQUIN_STATUS="❌ Dead"
    fi
    
    F2B_STATUS=$(systemctl is-active fail2ban 2>/dev/null || echo "unknown")
    
    TARGET_COUNT=$(wc -l < "$WATCHLIST" 2>/dev/null | tr -d ' ' || echo "0")
    [ -z "$TARGET_COUNT" ] && TARGET_COUNT=0
    
    THREAT_COUNT=$(tail -n +2 "$DB_THREAT" 2>/dev/null | wc -l | tr -d ' ' || echo "0")
    [ -z "$THREAT_COUNT" ] && THREAT_COUNT=0
    
    echo "╔══════════════════════════════════════════════════════════╗"
    echo "║ COMPONENT STATUS                                         ║"
    echo "╠──────────────────────────────────────────────────────────╣"
    printf "║ Arlequin:   %-48s║\n" "$ARLEQUIN_STATUS"
    printf "║ Fail2ban:   %-48s║\n" "$F2B_STATUS"
    printf "║ Watchlist:  %-48s║\n" "$TARGET_COUNT targets"
    printf "║ Threat DB:  %-48s║\n" "$THREAT_COUNT entries"
    echo "╚══════════════════════════════════════════════════════════╝"
}

draw_logs() {
    echo "╔══════════════════════════════════════════════════════════╗"
    echo "║ LAST 5 ARLEQUIN EVENTS                                   ║"
    echo "╠──────────────────────────────────────────────────────────╣"
    tail -5 "$LOG_ARLEQUIN" 2>/dev/null | while read line; do
        printf "║ %-59s║\n" "${line:0:59}"
    done
    echo "╚══════════════════════════════════════════════════════════╝"
    
    echo "╔══════════════════════════════════════════════════════════╗"
    echo "║ LAST EREB ACTIVATION                                     ║"
    echo "╠──────────────────────────────────────────────────────────╣"
    tail -5 "$LOG_EREB" 2>/dev/null | while read line; do
        printf "║ %-59s║\n" "${line:0:59}"
    done
    echo "╚══════════════════════════════════════════════════════════╝"
}

log "🖥️  Dashboard started. Press Ctrl+C to exit."

while true; do
    draw_header
    draw_status
    draw_logs
    echo ""
    echo "Press Ctrl+C to exit..."
    sleep 2
done
