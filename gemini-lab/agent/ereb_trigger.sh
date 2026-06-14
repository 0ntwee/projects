#!/bin/sh
# ereb_trigger.sh - Ответный залп Эреба

TARGET="$1"
SEVERITY="${2:-MEDIUM}"  # LOW, MEDIUM, CRITICAL
TIMESTAMP=$(date '+%Y-%m-%d %H:%M:%S')
EREB_LOG="/workspace/ereb.log"
HONEYPOT_DIR="/workspace/honeypot"

log() { echo "[$TIMESTAMP] [EREB:$SEVERITY] $1" | tee -a "$EREB_LOG"; }

# Создаём директорию для honeypot
mkdir -p "$HONEYPOT_DIR"

log "🗡️  ACTIVATED. Target: $TARGET"
log "🎼 Initiating CHORUS protocol..."

# === УДАР 1: Разведка (сканирование портов) ===
log "🎼 [1/5] Reconnaissance strike..."
scan_vulnerabilities "$TARGET"
# === ФУНКЦИЯ СКАНИРОВАНИЯ ===
scan_vulnerabilities() {
    local target="$1"
    local output_file="/workspace/nmap_${target//./_}.txt"
    
    log "🔎 Nmap: Starting vulnerability scan on $target..."
    
    # 1. Быстрое сканирование портов и версий
    # -sS: Stealth SYN scan (тише)
    # -sV: Версии сервисов
    # -O: Определение ОС
    # --open: Показывать только открытые
    nmap -sS -sV -O --open -oN "$output_file" "$target" 2>/dev/null
    
    # 2. Проверка на известные уязвимости (NSE скрипты)
    # --script vuln: Запускает базу эксплойтов
    nmap --script vuln -oN "/workspace/vuln_${target//./_}.txt" "$target" 2>/dev/null
    
    log "📦 Scan results saved: $output_file"
    
    # Извлекаем критичные данные для отчёта
    if grep -q "CVE" "/workspace/vuln_${target//./_}.txt" 2>/dev/null; then
        log "🚨 VULNERABILITIES DETECTED! Check vuln_${target//./_}.txt"
        grep "CVE" "/workspace/vuln_${target//./_}.txt" >> "$EREB_LOG"
    fi
}

# === УДАР 2: Honeypot-ловушка (подсовываем фейк) ===
log "🎼 [2/5] Deploying honeypot..."
cat > "$HONEYPOT_DIR/fake_admin.html" << 'EOF'
<!DOCTYPE html>
<html><head><title>Admin Panel - Secure Login</title>
<meta http-equiv="refresh" content="0;url=data:text/html,<h1>Access Logged</h1>">
</head><body>
<h1>Administrative Access</h1>
<form action="http://10.255.255.255/capture" method="POST">
<input type="text" name="username" placeholder="Username">
<input type="password" name="password" placeholder="Password">
<input type="submit" value="Login">
</form>
<!-- All submissions are logged -->
<script>console.log('Honeypot triggered by: '+document.referrer)</script>
</body></html>
EOF
log "  🎭 Honeypot deployed at $HONEYPOT_DIR/fake_admin.html"

# === УДАР 3: Логирование атаки (сбор доказательств) ===
log "🎼 [3/5] Evidence collection..."
{
    echo "=== ATTACK REPORT: $TARGET ==="
    echo "Timestamp: $TIMESTAMP"
    echo "Severity: $SEVERITY"
    echo "Open ports:$OPEN_PORTS"
    echo "Honeypot: deployed"
    echo "Status: Countermeasures active"
    echo "==="
} >> "$EREB_LOG"

# === УДАР 4: Психологическое давление (лог-шторм) ===
log "🎼 [4/5] Psychological pressure..."
for i in 1 2 3 4 5; do
    log "  ⚠️  Countermeasure $i/5 armed"
    sleep 0.2
done
log "  ✅ All countermeasures READY"

# === УДАР 5: Финал (ожидание приказа) ===
log "🎼 [5/5] Awaiting final order"
log "📦 Full report: $EREB_LOG"

# Если CRITICAL — добавляем запись в базу угроз
if [ "$SEVERITY" = "CRITICAL" ]; then
    echo "$TARGET|$TIMESTAMP|CRITICAL" >> /workspace/critical_targets.txt
    log "🔴 Target marked for priority response"
fi

log "🗡️  Ereb standing by."
