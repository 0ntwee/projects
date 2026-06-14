#!/usr/bin/env python3
import requests
import time
import logging
import sys

# Настройка логов — Арлекин должен всё записывать
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('/workspace/arlequin.log'),
        logging.StreamHandler(sys.stdout)
    ]
)

TARGET_IP = "172.18.0.2"  # IP target-dummy
CHECK_INTERVAL = 5        # Секунды между проверками

def probe_target():
    """Арлекин стучится в дверь"""
    try:
        start = time.time()
        # Пытаемся получить заголовки (быстро и тихо)
        response = requests.head(f"http://{TARGET_IP}", timeout=2)
        latency = (time.time() - start) * 1000
        
        logging.info(f"Target alive. Status: {response.status_code}, Latency: {latency:.2f}ms")
        return True, response.status_code
        
    except requests.exceptions.ConnectionError:
        logging.warning("Target unreachable (Connection Refused)")
        return False, None
    except requests.exceptions.Timeout:
        logging.error("Target timeout. Possible overload or filtering?")
        return False, "TIMEOUT"
    except Exception as e:
        logging.exception(f"Unexpected error: {e}")
        return False, "ERROR"

def main():
    logging.info(f"🎭 Arlequin started. Watching {TARGET_IP}...")
    
    consecutive_failures = 0
    
    while True:
        alive, status = probe_target()
        
        if alive:
            consecutive_failures = 0
            # Тут могла быть логика сбора данных (fingerprinting)
        else:
            consecutive_failures += 1
            # Если цель пропала 3 раза подряд — возможно, это атака или сбой?
            if consecutive_failures >= 3:
                logging.critical("⚠️ Target lost 3 times in a row. Alerting Ereb?")
                # Здесь мог быть триггер для Эреба:
                # trigger_ereb(TARGET_IP)
        
        time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
