#!/bin/sh
# bridge/f2b-to-arlequin.sh
# Слушает fail2ban и добавляет забаненные IP в список наблюдения Арлекина

WATCHLIST="/workspace/watchlist.txt"
BRIDGE_LOG="/workspace/bridge.log"

log() { echo "[$(date '+%H:%M:%S')] [BRIDGE] $1" | tee -a "$BRIDGE_LOG"; }

# Создаём файл, если нет
touch "$WATCHLIST"

log "Listening for fail2ban alerts..."

# tail -F следит за файлом даже при ротации логов
tail -F /var/log/fail2ban.log 2>/dev/null | grep --line-buffered "gemini-panic" | while read -r line; do
    # Извлекаем IP из строки вида "Ban 192.168.1.100"
    IP=$(echo "$line" | grep -oE 'Ban [0-9]+\.[0-9]+\.[0-9]+\.[0-9]+' | awk '{print $2}')
    
    if [ -n "$IP" ]; then
        log "🎯 Alert: $IP banned by fail2ban"
        
        # Добавляем в watchlist, если ещё нет
        if ! grep -q "^$IP$" "$WATCHLIST" 2>/dev/null; then
            echo "$IP" >> "$WATCHLIST"
            log "➕ Added $IP to Arlekin's watchlist"
        else
            log "ℹ️  $IP already watched"
        fi
    fi
done
