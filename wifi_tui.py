#!/usr/bin/env python3
"""
wifi_tui.py — простой TUI-просмотрщик WiFi-сетей из файла.

Формат файла (одна сеть на строку, поля через ':'):
    bssid:hash:ssid:secret

Управление:
    ↑/k ↓/j      навигация
    PgUp/PgDn    быстрый скролл
    g / G        в начало / в конец
    /            фильтр по SSID / BSSID / hash
    s            сортировка: none → ssid → bssid → none
    p            показать/скрыть секретное поле
    r            перечитать файл
    q / Esc      выход
"""
import argparse
import curses
import sys
from pathlib import Path


# ---------- парсинг файла ----------
def parse_file(path: Path):
    nets = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(":")
            if len(parts) < 4:
                continue
            nets.append({
                "bssid":  parts[0],
                "extra":  parts[1],
                "ssid":   parts[2],
                "secret": ":".join(parts[3:]),
                "line":   lineno,
            })
    return nets


# ---------- фильтрация / сортировка ----------
SORT_CYCLE = {"none": "ssid", "ssid": "bssid", "bssid": "none"}


def view(nets, flt, sort_key):
    out = nets
    if flt:
        f = flt.lower()
        out = [
            n for n in out
            if f in n["ssid"].lower()
            or f in n["bssid"].lower()
            or f in n["extra"].lower()
        ]
    if sort_key == "ssid":
        out = sorted(out, key=lambda n: n["ssid"].lower())
    elif sort_key == "bssid":
        out = sorted(out, key=lambda n: n["bssid"])
    return out


# ---------- вспомогательное ----------
def cpair(n):
    try:
        return curses.color_pair(n)
    except curses.error:
        return 0


def prompt(stdscr, label, w, h):
    curses.curs_set(1)
    curses.echo()
    stdscr.move(h - 1, 0)
    stdscr.clrtoeol()
    try:
        stdscr.addstr(h - 1, 0, label, curses.A_REVERSE)
        _, x = stdscr.getyx()
        raw = stdscr.getstr(h - 1, x, max(1, w - x - 1))
        val = raw.decode("utf-8", "replace")
    except curses.error:
        val = ""
    finally:
        curses.noecho()
        curses.curs_set(0)
    return val.strip()


# ---------- отрисовка ----------
def draw(stdscr, nets, state):
    stdscr.erase()
    h, w = stdscr.getmaxyx()
    if h < 6 or w < 40:
        stdscr.addnstr(0, 0, "Окно слишком маленькое", max(0, w - 1))
        stdscr.refresh()
        return

    title = " WiFi Networks "
    stdscr.addnstr(0, max(0, (w - len(title)) // 2), title,
                   w - 1, curses.A_BOLD | cpair(1))

    status = (f" [{len(nets)}]  filter: {state['filter'] or '-'}"
              f"  sort: {state['sort']}"
              f"  secret: {'shown' if state['show_secret'] else 'hidden'} ")
    stdscr.addnstr(1, 0, status[: w - 1], w - 1, curses.A_DIM)

    header = f"{'#':>4}  {'SSID':<28}  {'BSSID':<14}  {'HASH':<14}  SECRET"
    stdscr.addnstr(2, 0, header[: w - 1], w - 1, curses.A_UNDERLINE)

    visible = view(nets, state["filter"], state["sort"])
    state["visible"] = visible

    if state["sel"] >= len(visible):
        state["sel"] = max(0, len(visible) - 1)

    list_h = h - 5
    offset = state["offset"]
    if state["sel"] < offset:
        offset = state["sel"]
    elif state["sel"] >= offset + list_h:
        offset = state["sel"] - list_h + 1
    state["offset"] = offset

    for i in range(list_h):
        idx = offset + i
        if idx >= len(visible):
            break
        n = visible[idx]
        secret = n["secret"] if state["show_secret"] else "***"
        row = (f"{idx + 1:>4}  {n['ssid'][:28]:<28}  {n['bssid']:<14}  "
               f"{n['extra'][:14]:<14}  {secret}")
        attr = curses.A_REVERSE if idx == state["sel"] else 0
        stdscr.addnstr(3 + i, 0, row[: w - 1], w - 1, attr)

    # строка деталей
    if visible and 0 <= state["sel"] < len(visible):
        n = visible[state["sel"]]
        secret = n["secret"] if state["show_secret"] else "***"
        det = (f" {n['ssid']}  |  bssid={n['bssid']}  |  hash={n['extra']}"
               f"  |  secret={secret}  |  line {n['line']}")
    else:
        det = " (пусто)"
    stdscr.addnstr(h - 2, 0, det[: w - 1], w - 1, curses.A_DIM)

    help_line = (" q:выход  ↑↓/jk:навигация  /:фильтр  s:сортировка"
                 "  p:секрет  r:обновить ")
    stdscr.addnstr(h - 1, 0, help_line[: w - 1], w - 1,
                   curses.A_REVERSE | cpair(1))
    stdscr.refresh()


# ---------- главный цикл ----------
def run(stdscr, path: Path):
    curses.curs_set(0)
    try:
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_CYAN, -1)
    except curses.error:
        pass
    stdscr.keypad(True)

    state = {
        "sel": 0, "offset": 0,
        "filter": "", "sort": "none",
        "show_secret": False, "visible": [],
    }
    nets = parse_file(path)

    while True:
        draw(stdscr, nets, state)
        ch = stdscr.getch()
        vis = state["visible"]

        if ch in (ord("q"), 27):                       # q / Esc
            return
        elif ch in (curses.KEY_DOWN, ord("j")):
            if vis:
                state["sel"] = min(state["sel"] + 1, len(vis) - 1)
        elif ch in (curses.KEY_UP, ord("k")):
            state["sel"] = max(state["sel"] - 1, 0)
        elif ch == curses.KEY_NPAGE:
            if vis:
                state["sel"] = min(state["sel"] + 10, len(vis) - 1)
        elif ch == curses.KEY_PPAGE:
            state["sel"] = max(state["sel"] - 10, 0)
        elif ch in (curses.KEY_HOME, ord("g")):
            state["sel"] = 0
        elif ch in (curses.KEY_END, ord("G")):
            if vis:
                state["sel"] = len(vis) - 1
        elif ch == ord("/"):
            h, w = stdscr.getmaxyx()
            state["filter"] = prompt(stdscr, "Фильтр: ", w, h)
            state["sel"] = state["offset"] = 0
        elif ch == ord("s"):
            state["sort"] = SORT_CYCLE[state["sort"]]
            state["sel"] = state["offset"] = 0
        elif ch == ord("p"):
            state["show_secret"] = not state["show_secret"]
        elif ch == ord("r"):
            try:
                nets = parse_file(path)
            except OSError:
                pass
            if state["sel"] >= len(nets):
                state["sel"] = max(0, len(nets) - 1)


def main():
    ap = argparse.ArgumentParser(description="TUI-просмотрщик WiFi-сетей")
    ap.add_argument("file", nargs="?", default="networks.txt",
                    help="файл со списком сетей (по умолчанию networks.txt)")
    args = ap.parse_args()

    p = Path(args.file)
    if not p.exists():
        sys.exit(f"Файл не найден: {p}")

    try:
        curses.wrapper(run, p)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
