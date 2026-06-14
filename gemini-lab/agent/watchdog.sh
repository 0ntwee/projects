#!/bin/sh
# Следит, чтобы Арлекин всегда был жив

LOG="/workspace/watchdog.log"
log() { echo "[$(date '+%H:%M:%S')] [WATCHDOG] $1" >> "$LOG"; }

log "Started"

while true; do
    if ! pgrep -f "probe.sh" >/dev/null; then
        log "⚠️  probe.sh died! Restarting..."
        /workspace/probe.sh &
        log "✅ Restarted"
    fi
    sleep 10
done
