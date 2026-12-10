#!/usr/bin/env python3
"""
wifi_scan.py — TUI: показывает, какие сети ИЗ ФАЙЛА сейчас в зоне действия.
"""
import argparse
import curses
import re
import subprocess
import sys
import threading
import time
from pathlib import Path


def norm_mac(s: str) -> str:
    return re.sub(r'[^0-9a-fA-F]', '', s).lower()


def parse_file(path: Path):
    nets, order = {}, []
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split(':')
            if len(parts) < 3:
                continue
            bssid = norm_mac(parts[0])
            if not bssid:
                continue
            nets[bssid] = {
                'bssid':  bssid,
                'hash':   parts[1],
                'ssid':   parts[2],
                'secret': ':'.join(parts[3:]) if len(parts) > 3 else '',
            }
            order.append(bssid)
    return nets, order


def detect_iface():
    try:
        out = subprocess.check_output(['iw', 'dev'], stderr=subprocess.DEVNULL).decode('utf-8', 'replace')
        m = re.search(r'Interface\s+(\S+)', out)
        if m:
            return m.group(1)
    except Exception:
        pass
    try:
        out = subprocess.check_output(['nmcli', '-t', '-f', 'DEVICE,TYPE', 'dev'], stderr=subprocess.DEVNULL).decode('utf-8', 'replace')
        for line in out.splitlines():
            p = line.split(':')
            if len(p) >= 2 and p[1] == 'wifi':
                return p[0]
    except Exception:
        pass
    return None


def _run(cmd, timeout=30):
    p = subprocess.run(cmd, capture_output=True, timeout=timeout)
    return p.returncode, p.stdout, p.stderr


def scan_iw(iface: str):
    if not iface:
        raise RuntimeError('wifi-интерфейс не найден')
    rc, out, err = _run(['iw', 'dev', iface, 'scan'])
    if rc != 0:
        msg = err.decode('utf-8', 'replace').strip() or f'iw rc={rc}'
        raise RuntimeError(msg)
    text = out.decode('utf-8', 'replace')
    results, cur = [], None
    for line in text.splitlines():
        m = re.match(r'^BSS ([0-9a-fA-F:]{17})', line)
        if m:
            if cur:
                results.append(cur)
            cur = {'bssid': norm_mac(m.group(1)), 'ssid': '', 'signal': None}
            continue
        if cur is None:
            continue
        m = re.match(r'^\s+signal:\s*(-?\d+(?:\.\d+)?)', line)
        if m:
            cur['signal'] = float(m.group(1)); continue
        m = re.match(r'^\s+SSID:\s*(.*)', line)
        if m:
            cur['ssid'] = m.group(1).strip(); continue
    if cur:
        results.append(cur)
    return results


def scan_nmcli():
    rc, out, err = _run(['nmcli', '-t', '-f', 'BSSID,SSID,SIGNAL', 'dev', 'wifi', 'list'])
    if rc != 0:
        msg = err.decode('utf-8', 'replace').strip() or f'nmcli rc={rc}'
        raise RuntimeError(msg)
    
    text = out.decode('utf-8', 'replace')
    results = []
    
    for line in text.splitlines():
        # nmcli экранирует двоеточия внутри BSSID и SSID с помощью '\:'
        # Поэтому разбиваем по двоеточиям, перед которыми НЕТ обратного слэша
        parts = re.split(r'(?<!\\):', line)
        
        # Если после разделения получилось меньше 3 элементов (битая строка) — пропускаем
        if len(parts) < 3:
            continue
            
        # Восстанавливаем экранированные двоеточия обратно
        parts = [p.replace('\\:', ':').replace('\\\\', '\\') for p in parts]
        
        bssid = norm_mac(parts[0])
        if not bssid:
            continue
            
        try:
            sig = int(parts[-1]) # сигнал всегда в конце
        except ValueError:
            sig = None
            
        # SSID может содержать экранированные двоеточия, поэтому собираем всё между BSSID и сигналом
        ssid = ':'.join(parts[1:-1])
        
        results.append({'bssid': bssid, 'ssid': ssid, 'signal': sig})
        
    return results


def _dedupe(items):
    d = {}
    for n in items:
        d[n['bssid']] = n
    return list(d.values())


def scan(iface):
    errors = []
    if iface:
        try:
            return _dedupe(scan_iw(iface))
        except Exception as e:
            errors.append(f'iw: {e}')
    try:
        return _dedupe(scan_nmcli())
    except Exception as e:
        errors.append(f'nmcli: {e}')
    raise RuntimeError(' | '.join(errors) or 'нет сканера (iw/nmcli)')


class Scanner(threading.Thread):
    def __init__(self, iface, interval):
        super().__init__(daemon=True)
        self.iface = iface
        self.interval = interval
        self.result = []
        self.error = None
        self.scanning = False
        self.last_scan = 0.0
        self._wake = threading.Event()
        self._stop = threading.Event()

    def trigger(self):
        self._wake.set()

    def stop(self):
        self._stop.set()
        self._wake.set()

    def run(self):
        while not self._stop.is_set():
            self.scanning = True
            try:
                self.result = scan(self.iface)
                self.error = None
            except Exception as e:
                self.error = str(e)
            self.scanning = False
            self.last_scan = time.time()
            self._wake.wait(timeout=self.interval)
            self._wake.clear()


def prompt(stdscr, label, w, h):
    curses.curs_set(1); curses.echo()
    stdscr.move(h - 1, 0); stdscr.clrtoeol()
    try:
        stdscr.addstr(h - 1, 0, label, curses.A_REVERSE)
        _, x = stdscr.getyx()
        raw = stdscr.getstr(h - 1, x, max(1, w - x - 1))
        return raw.decode('utf-8', 'replace').strip()
    except curses.error:
        return ''
    finally:
        curses.noecho(); curses.curs_set(0)


def _cp(n):
    try:
        return curses.color_pair(n)
    except curses.error:
        return 0


def fmt_signal(sig):
    return f'{int(sig):>4}' if sig is not None else '  --'


def draw(stdscr, file_nets, file_order, scanner, state):
    stdscr.erase()
    h, w = stdscr.getmaxyx()
    if h < 8 or w < 60:
        stdscr.addnstr(0, 0, 'Окно слишком маленькое', max(0, w - 1))
        stdscr.refresh(); return

    scanned = {n['bssid']: n for n in scanner.result}
    n_file_total = len(file_nets)
    n_file_in    = sum(1 for b in file_nets if b in scanned)
    n_unknown    = sum(1 for b in scanned if b not in file_nets)

    rows = []
    for b in file_order:
        net = file_nets[b]
        s = scanned.get(b)
        rows.append({
            'source': 'file',
            'in_range': s is not None,
            'bssid': b,
            'ssid': net['ssid'],
            'live_ssid': s['ssid'] if s else None,
            'signal': s['signal'] if s else None,
            'hash': net['hash'],
            'secret': net['secret'],
        })
    for b, s in scanned.items():
        if b in file_nets:
            continue
        rows.append({
            'source': 'unknown',
            'in_range': True,
            'bssid': b,
            'ssid': s['ssid'],
            'live_ssid': s['ssid'],
            'signal': s['signal'],
            'hash': '',
            'secret': '',
        })

    flt = state['filter'].lower()
    if flt:
        rows = [r for r in rows if flt in r['ssid'].lower() or flt in r['bssid'] or (r['live_ssid'] and flt in r['live_ssid'].lower())]
    if state['only_in_range']:
        rows = [r for r in rows if r['in_range']]
    if state['only_file']:
        rows = [r for r in rows if r['source'] == 'file']

    def sort_key(r):
        if r['in_range']:
            sig = r['signal'] if r['signal'] is not None else -999
            return (0, -sig, r['ssid'].lower())
        return (1, 0, r['ssid'].lower())
    
    rows.sort(key=sort_key)
    state['rows'] = rows
    if state['sel'] >= len(rows):
        state['sel'] = max(0, len(rows) - 1)

    if scanner.scanning:
        scan_state = 'СКАНИРУЮ...'
    elif scanner.last_scan:
        scan_state = 'готово в ' + time.strftime('%H:%M:%S', time.localtime(scanner.last_scan))
    else:
        scan_state = '—'
    status = (f"из файла: {n_file_total}   в зоне: {n_file_in}   "
              f"рядом чужих: {n_unknown}   {scan_state}")
    stdscr.addnstr(0, 0, status[:w - 1], w - 1, curses.A_BOLD | _cp(4))

    info = f"iface: {scanner.iface or '?'}"
    if scanner.error:
        info += f"   ! {scanner.error[: max(10, w - 20)]}"
    stdscr.addnstr(1, 0, info[:w - 1], w - 1, _cp(3) if scanner.error else curses.A_DIM)

    header = f"{'':<2} {'SSID':<26} {'BSSID':<14} {'SIG':>4} {'HASH':<14} SOURCE"
    stdscr.addnstr(2, 0, header[:w - 1], w - 1, curses.A_UNDERLINE)

    list_h = h - 6
    if state['sel'] < state['offset']:
        state['offset'] = state['sel']
    elif state['sel'] >= state['offset'] + list_h:
        state['offset'] = state['sel'] - list_h + 1

    for i in range(list_h):
        idx = state['offset'] + i
        if idx >= len(rows):
            break
        r = rows[idx]
        mark = '✓' if r['source'] == 'file' and r['in_range'] else ('·' if r['source'] == 'file' else '?')
        ssid = (r['ssid'] or '?')[:26]
        third = (r['hash'] or '')[:14]
        source = 'file' if r['source'] == 'file' else 'чужой'

        if r['source'] == 'file' and r['in_range']:
            attr = _cp(1)
        elif r['source'] == 'file':
            attr = _cp(3) | curses.A_DIM
        else:
            attr = _cp(2)
            
        if idx == state['sel']:
            attr |= curses.A_REVERSE

        row = f"{mark:<2} {ssid:<26} {r['bssid']:<14} {fmt_signal(r['signal']):>4} {third:<14} {source}"
        try:
            stdscr.addnstr(3 + i, 0, row[:w - 1], w - 1, attr)
        except curses.error:
            pass

    if rows and 0 <= state['sel'] < len(rows):
        r = rows[state['sel']]
        sec = ('***' if not state['show_secret'] else r['secret']) if r['secret'] else ''
        det = f" {r['ssid']}  |  bssid={r['bssid']}  |  live={r['live_ssid'] or '-'}  |  секрет={sec}"
    else:
        det = " (пусто)"
    stdscr.addnstr(h - 2, 0, det[:w - 1], w - 1, curses.A_DIM)

    help_line = " q:выход  ↑↓:нав  /:фильтр  a:все  i:в зоне  f:только файл  p:секрет  r:пересканировать "
    stdscr.addnstr(h - 1, 0, help_line[:w - 1], w - 1, curses.A_REVERSE | _cp(4))
    stdscr.refresh()


def run(stdscr, path, iface, interval):
    curses.curs_set(0)
    curses.start_color(); curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_GREEN,  -1)
    curses.init_pair(2, curses.COLOR_YELLOW, -1)
    curses.init_pair(3, curses.COLOR_RED,    -1)
    curses.init_pair(4, curses.COLOR_CYAN,   -1)
    stdscr.keypad(True)
    stdscr.timeout(200)

    file_nets, file_order = parse_file(path)
    scanner = Scanner(iface, interval)
    scanner.start()

    state = {'sel': 0, 'offset': 0, 'filter': '', 'show_secret': False, 'only_in_range': False, 'only_file': False, 'rows': []}

    try:
        while True:
            draw(stdscr, file_nets, file_order, scanner, state)
            try:
                ch = stdscr.getch()
            except curses.error:
                continue
            if ch == -1:
                continue

            rows = state['rows']
            if ch in (ord('q'), 27):
                break
            elif ch in (curses.KEY_DOWN, ord('j')):
                if rows: state['sel'] = min(state['sel'] + 1, len(rows) - 1)
            elif ch in (curses.KEY_UP, ord('k')):
                state['sel'] = max(state['sel'] - 1, 0)
            elif ch == curses.KEY_NPAGE:
                if rows: state['sel'] = min(state['sel'] + 10, len(rows) - 1)
            elif ch == curses.KEY_PPAGE:
                state['sel'] = max(state['sel'] - 10, 0)
            elif ch == ord('/'):
                h, w = stdscr.getmaxyx()
                state['filter'] = prompt(stdscr, 'Фильтр: ', w, h)
                state['sel'] = state['offset'] = 0
            elif ch == ord('a'):
                state['only_in_range'] = False; state['only_file'] = False
                state['sel'] = state['offset'] = 0
            elif ch == ord('i'):
                state['only_in_range'] = True;  state['only_file'] = False
                state['sel'] = state['offset'] = 0
            elif ch == ord('f'):
                state['only_file'] = not state['only_file']
                state['sel'] = state['offset'] = 0
            elif ch == ord('p'):
                state['show_secret'] = not state['show_secret']
            elif ch == ord('r'):
                scanner.trigger()
    finally:
        scanner.stop()


def main():
    ap = argparse.ArgumentParser(description='Показать сети из файла, которые сейчас в эфире')
    ap.add_argument('file', nargs='?', default='networks.txt', help='файл со списком сетей')
    ap.add_argument('-i', '--iface', default=None, help='wifi-интерфейс')
    ap.add_argument('--interval', type=float, default=20.0, help='автообновление, сек')
    args = ap.parse_args()

    p = Path(args.file)
    if not p.exists():
        sys.exit(f'Файл не найден: {p}')

    iface = args.iface or detect_iface()
    try:
        curses.wrapper(run, p, iface, args.interval)
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
