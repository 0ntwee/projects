#!/bin/sh
# probe.sh - Arlequin: Multi-target observer with Ereb trigger

INTERVAL="5"
MAX_FAILURES="3"
WATCHLIST="/workspace/watchlist.txt"
DB_FILE="/workspace/threat_memory.db"

# === ФУНКЦИИ (в начале файла!) ===

log() { echo "[$(date '+%H:%M:%S')] $1" | tee -a /workspace/arlequin.log; }

record_threat() {
    local ip="$1"
    local timestamp=$(date '+%Y-%m-%d %H:%M:%S')
    
    [ -f "$DB_FILE" ] || echo "IP|FIRST_SEEN|LAST_SEEN|COUNT|SEVERITY" > "$DB_FILE"
    
    if grep -q "^$ip|" "$DB_FILE" 2>/dev/null; then
        old_count=$(grep "^$ip|" "$DB_FILE" | cut -d'|' -f4)
        new_count=$((old_count + 1))
        sed -i "s/^$ip|.*/$ip|$timestamp|$timestamp|$new_count|KNOWN/" "$DB_FILE"
        log "📚 Threat $ip updated (count: $new_count)"
    else
        echo "$ip|$timestamp|$timestamp|1|NEW" >> "$DB_FILE"
        log "📚 New threat recorded: $ip"
    fi
}

get_targets() {
    echo "172.18.0.2"  # Дефолтная цель для тестов
    if [ -f "$WATCHLIST" ]; then
        grep -v "^$" "$WATCHLIST" 2>/dev/null
    fi
}

# === ИНИЦИАЛИЗАЦИЯ ===

log "🎭 Arlequin started. Multi-target mode."
log "🧠 Loading threat memory..."

[ -f "$DB_FILE" ] || echo "IP|FIRST_SEEN|LAST_SEEN|COUNT|SEVERITY" > "$DB_FILE"
[ -f "$WATCHLIST" ] || touch "$WATCHLIST"

known_count=$(tail -n +2 "$DB_FILE" 2>/dev/null | wc -l)
log "📚 Loaded $known_count known threats"

# === ОСНОВНОЙ ЦИКЛ ===

observe_target() {
    TARGET="$1"
    failures=0
    
    log "👁️  Watching $TARGET"
    
    # Проверка истории угроз при старте
    if grep -q "^$TARGET|" "$DB_FILE" 2>/dev/null; then
        count=$(grep "^$TARGET|" "$DB_FILE" | cut -d'|' -f4)
        if [ "$count" -gt 5 ]; then
            log "🚨 CRITICAL HISTORY: Immediate Ereb activation for $TARGET!"
            /workspace/ereb_trigger.sh "$TARGET" "CRITICAL"
        fi
    fi
    
    while true; do
        if ping -c1 -W1 "$TARGET" >/dev/null 2>&1; then
            if [ $failures -gt 0 ]; then
                log "🟡 $TARGET restored. Deep fingerprinting..."
                {
                    echo ""
                    echo "=== FINGERPRINT: $(date '+%Y-%m-%d %H:%M:%S') ==="
                    echo "TARGET: $TARGET"
                    echo -e "\n[HTTP HEADERS]"
                    wget -S -O /dev/null "http://$TARGET" 2>&1 | grep "^  " | head -10
                    echo -e "\n[TTL GUESS]"
                    TTL=$(ping -c1 "$TARGET" 2>/dev/null | grep -oE 'ttl=[0-9]+' | cut -d= -f2)
                    [ -n "$TTL" ] && echo "TTL=$TTL" || echo "(unreachable)"
                    echo "=== END ==="
                } >> /workspace/fingerprint.log 2>/dev/null
                failures=0
            fi
        else
            failures=$((failures + 1))
            log "❌ $TARGET lost ($failures/$MAX_FAILURES)"
            
            if [ $failures -ge $MAX_FAILURES ]; then
                log "🚨 CRITICAL: $TARGET unreachable! Alerting Ereb..."
                record_threat "$TARGET"
                /workspace/ereb_trigger.sh "$TARGET" "CRITICAL"
                failures=0
            fi
        fi
        sleep "$INTERVAL"
    done
}

# Запуск наблюдения за каждой целью
for target in $(get_targets | sort -u); do
    observe_target "$target" &
done

wait
