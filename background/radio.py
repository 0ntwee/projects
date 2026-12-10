#!/usr/bin/env python3
"""
РАДИОЭФИР — монитор частот в терминале.
Зависимостей нет: только стандартная библиотека Python 3.

Управление:
  Q        выход
  Space    пауза
  N        перестроить приёмник
  + / -    скорость
"""
import curses
import random
import sys
import locale
import time
import math

locale.setlocale(locale.LC_ALL, "")

TICK = 0.07
LOG_ROWS = 4
WF_ROWS = 8
FREQ_MIN = 88.0
FREQ_MAX = 108.0
BAND_NAME = "FM"


def cpair(n):
    if not curses.has_colors():
        return curses.A_NORMAL
    return curses.color_pair(n)


def init_colors():
    if not curses.has_colors():
        return
    curses.start_color()
    try:
        curses.use_default_colors()
    except curses.error:
        pass
    curses.init_pair(1, curses.COLOR_WHITE,   -1)
    curses.init_pair(2, curses.COLOR_BLUE,    -1)
    curses.init_pair(3, curses.COLOR_YELLOW,  -1)
    curses.init_pair(4, curses.COLOR_RED,     -1)
    curses.init_pair(5, curses.COLOR_CYAN,    -1)
    curses.init_pair(6, curses.COLOR_MAGENTA, -1)
    curses.init_pair(7, curses.COLOR_BLUE,    -1)


def safe_addstr(stdscr, y, x, text, attr=0):
    if not text:
        return
    h, w = stdscr.getmaxyx()
    if y < 0 or y >= h or x < 0 or x >= w:
        return
    max_len = w - x
    if y == h - 1:
        max_len -= 1
    if max_len <= 0:
        return
    text = text[:max_len]
    if not text:
        return
    try:
        stdscr.addstr(y, x, text, attr)
    except curses.error:
        pass


# ──────────────────────────────────────────────
# СИГНАЛЫ
# ──────────────────────────────────────────────
SIGNAL_TYPES = {
    'carrier': {'color': 3, 'amp': 0.75, 'name': 'несущая'},
    'voice':   {'color': 5, 'amp': 0.65, 'name': 'голос'},
    'music':   {'color': 3, 'amp': 0.70, 'name': 'музыка'},
    'morse':   {'color': 3, 'amp': 0.55, 'name': 'морзе'},
    'digital': {'color': 6, 'amp': 0.55, 'name': 'цифровой поток'},
    'ghost':   {'color': 4, 'amp': 0.60, 'name': 'неизвестный сигнал'},
}


class Signal:
    def __init__(self, freq, kind):
        self.freq = freq
        self.kind = kind
        info = SIGNAL_TYPES[kind]
        self.base_amp = info['amp'] * random.uniform(0.7, 1.3)
        self.width = random.uniform(0.008, 0.025)
        self.phase = random.uniform(0, math.tau)
        self.mod_rate = random.uniform(0.15, 0.7)
        self.life = random.randint(80, 500)
        self.age = 0
        self.fading = False

    def tick(self):
        self.age += 1
        self.phase += self.mod_rate
        if self.age > self.life:
            self.fading = True
        return self.age < self.life + 60

    def amp_at(self, f):
        d = (f - self.freq) / self.width
        if abs(d) > 2.5:
            return 0.0
        shape = math.exp(-d * d * 1.8)

        mod = 1.0
        if self.kind == 'voice':
            mod = 0.35 + 0.65 * abs(math.sin(self.phase * 2.3))
        elif self.kind == 'music':
            mod = 0.75 + 0.25 * math.sin(self.phase * 1.2)
        elif self.kind == 'carrier':
            mod = 0.9 + 0.1 * math.sin(self.phase)
        elif self.kind == 'morse':
            t = self.phase * 3.5
            mod = 1.0 if math.sin(t) > 0 else 0.15
        elif self.kind == 'digital':
            mod = 1.0 if random.random() > 0.35 else 0.15
        elif self.kind == 'ghost':
            mod = 0.4 + 0.6 * (0.5 + 0.5 * math.sin(self.phase * 0.6))

        fade = 1.0
        if self.fading:
            progress = (self.age - self.life) / 60.0
            fade = max(0.0, 1.0 - progress)

        return shape * self.base_amp * mod * fade


# ──────────────────────────────────────────────
# ПРИЁМНИК
# ──────────────────────────────────────────────
class Receiver:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.t = 0.0
        self.ticks = 0
        self.signals = []
        self.noise = [random.uniform(0.03, 0.12) for _ in range(W)]
        self.noise_target = [random.uniform(0.03, 0.12) for _ in range(W)]
        self.waterfall = []
        self.log = []
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.hour = 3
        self.minute = 14
        self.sweep_pos = 0
        self.sweep_dir = 1
        self.last_peak = 0.0
        self.add_log("приёмник включён")
        self.add_log("диапазон 88–108 МГц, FM")
        for _ in range(3):
            self._spawn_signal(silent=True)

    def add_log(self, text):
        hh = int(self.hour)
        mm = self.minute
        self.log.append(f"{hh:02d}:{mm:02d}  {text}")
        if len(self.log) > 200:
            self.log = self.log[-200:]

    def _tick_clock(self):
        self.minute += 1
        if self.minute >= 60:
            self.minute = 0
            self.hour = (int(self.hour) + 1) % 24

    def _spawn_signal(self, silent=False):
        if len(self.signals) >= 7:
            return
        # ближе к "свободной" частоте
        for _ in range(20):
            f = random.uniform(0.05, 0.95)
            if all(abs(s.freq - f) > 0.05 for s in self.signals):
                break
        kind = random.choices(
            list(SIGNAL_TYPES.keys()),
            weights=[4, 4, 3, 2, 2, 1],
        )[0]
        self.signals.append(Signal(f, kind))
        if not silent:
            info = SIGNAL_TYPES[kind]
            freq_mhz = FREQ_MIN + f * (FREQ_MAX - FREQ_MIN)
            self.add_log(f"{info['name']}: {freq_mhz:.2f} МГц")

    def _remove_signal(self, s):
        info = SIGNAL_TYPES[s.kind]
        freq_mhz = FREQ_MIN + s.freq * (FREQ_MAX - FREQ_MIN)
        self.add_log(f"потеря сигнала: {freq_mhz:.2f} МГц")

    def spectrum(self):
        arr = []
        for x in range(self.W):
            f = x / (self.W - 1)
            base = self.noise[x]
            for s in self.signals:
                base += s.amp_at(f)
            if base > 1.0:
                base = 1.0
            arr.append(base)
        return arr

    def tick(self):
        self.ticks += 1
        self.t += 0.1

        for s in self.signals[:]:
            if not s.tick():
                self._remove_signal(s)
                self.signals.remove(s)

        if random.random() < 0.025:
            self._spawn_signal()

        # шум плавает
        for i in range(self.W):
            if random.random() < 0.03:
                self.noise_target[i] = random.uniform(0.03, 0.14)
            self.noise[i] += (self.noise_target[i] - self.noise[i]) * 0.2

        # часы
        if self.ticks % 150 == 0:
            self._tick_clock()

        # водопад
        spec = self.spectrum()
        row = ""
        for v in spec:
            if v < 0.18:
                row += " "
            elif v < 0.32:
                row += "·"
            elif v < 0.50:
                row += "░"
            elif v < 0.68:
                row += "▒"
            elif v < 0.85:
                row += "▓"
            else:
                row += "█"
        self.waterfall.insert(0, row)
        if len(self.waterfall) > WF_ROWS:
            self.waterfall = self.waterfall[:WF_ROWS]

        # sweep
        self.sweep_pos += self.sweep_dir
        if self.sweep_pos >= self.W - 1:
            self.sweep_pos = self.W - 1
            self.sweep_dir = -1
        elif self.sweep_pos <= 0:
            self.sweep_pos = 0
            self.sweep_dir = 1

        # ambient
        if random.random() < 0.012:
            self._ambient()

    def _ambient(self):
        pool = [
            "атмосферные помехи",
            "фон 50 Гц",
            "тишина в эфире",
            "шум эфира",
            "слабый сигнал на краю диапазона",
            "помеха от грозового фронта",
            "несущая плывёт",
            "лёгкое замирание",
            "всплеск на дальнем конце",
            "антенна ловит отражение",
        ]
        self.add_log(random.choice(pool))

    # ---------- рендер ----------
    def draw(self, stdscr):
        stdscr.erase()
        sh, sw = stdscr.getmaxyx()

        inner_w = sw - 4
        spec_h = max(6, sh - LOG_ROWS - WF_ROWS - 8)

        # хедер
        spec = self.spectrum()
        peak = max(spec) if spec else 0
        bars = int(peak * 10)
        meter = "█" * bars + "░" * (10 - bars)
        header = (f" RECEIVER-7  ·  {FREQ_MIN:.0f}–{FREQ_MAX:.0f} МГц  ·  "
                  f"{BAND_NAME}  ·  {self.hour:02d}:{self.minute:02d}  ·  "
                  f"[{meter}] {int(peak*100):3d}%  ·  сигналов: {len(self.signals)} ")
        safe_addstr(stdscr, 0, 0, header.ljust(sw - 1)[:sw - 1],
                    curses.A_BOLD | curses.A_REVERSE)

        oy = 1
        ox = 2

        # рамка спектра
        for y in range(spec_h + 2):
            safe_addstr(stdscr, oy + y, ox - 1, "│", cpair(7) | curses.A_DIM)
            safe_addstr(stdscr, oy + y, ox + inner_w,
                        "│", cpair(7) | curses.A_DIM)
        try:
            stdscr.hline(oy - 1, ox - 1, curses.ACS_HLINE, inner_w + 2,
                         cpair(7) | curses.A_DIM)
            stdscr.hline(oy + spec_h + 1, ox - 1, curses.ACS_HLINE,
                         inner_w + 2, cpair(7) | curses.A_DIM)
        except curses.error:
            pass

        # спектр — вертикальные бары снизу вверх
        for x in range(min(inner_w, len(spec))):
            v = spec[x]
            filled = int(v * spec_h)
            if v > 0.02 and filled == 0:
                filled = 1
            for row in range(filled):
                y = oy + spec_h - 1 - row
                frac = row / max(1, spec_h - 1)
                # цвет по высоте
                if row < 2:
                    color = 2
                    ch = "▒"
                elif row < filled - 2:
                    color = 5
                    ch = "▒"
                elif row >= filled - 2:
                    color = 1 if v > 0.85 else 3
                    ch = "█" if v > 0.7 else "▓"
                else:
                    color = 3
                    ch = "▓"
                attr = cpair(color)
                if v > 0.9:
                    attr |= curses.A_BOLD
                safe_addstr(stdscr, y, ox + x, ch, attr)

        # sweep-линия
        if 0 <= self.sweep_pos < inner_w:
            for row in range(spec_h):
                y = oy + row
                safe_addstr(stdscr, y, ox + self.sweep_pos, "│",
                            cpair(1) | curses.A_DIM)

        # частотные подписи
        fy = oy + spec_h + 1
        labels = [(0.0, "88"), (0.2, "92"), (0.4, "96"),
                  (0.6, "100"), (0.8, "104"), (1.0, "108")]
        for frac, text in labels:
            x = ox + int(frac * (inner_w - 3))
            safe_addstr(stdscr, fy, x, text, cpair(3) | curses.A_DIM)
        safe_addstr(stdscr, fy, ox + inner_w - 3, "МГц",
                    cpair(3) | curses.A_DIM)

        # водопад
        wf_oy = fy + 1
        safe_addstr(stdscr, wf_oy, ox - 1, "│", cpair(7) | curses.A_DIM)
        safe_addstr(stdscr, wf_oy, ox + inner_w, "│", cpair(7) | curses.A_DIM)
        for i, row in enumerate(self.waterfall):
            y = wf_oy + i
            # чем выше строка — тем тусклее
            bright = 1.0 - i / max(1, WF_ROWS)
            if bright > 0.7:
                attr = cpair(1) | curses.A_BOLD
            elif bright > 0.4:
                attr = cpair(5)
            else:
                attr = cpair(2) | curses.A_DIM
            safe_addstr(stdscr, y, ox, row[:inner_w], attr)
            safe_addstr(stdscr, y, ox - 1, "│", cpair(7) | curses.A_DIM)
            safe_addstr(stdscr, y, ox + inner_w, "│", cpair(7) | curses.A_DIM)

        # подвал водопада
        try:
            stdscr.hline(wf_oy + WF_ROWS, ox - 1, curses.ACS_HLINE,
                         inner_w + 2, cpair(7) | curses.A_DIM)
        except curses.error:
            pass

        # лог
        log_oy = wf_oy + WF_ROWS + 1
        for i, line in enumerate(self.log[-LOG_ROWS:]):
            text = line if len(line) < sw - 4 else line[:sw - 5] + "…"
            attr = cpair(3) if i == LOG_ROWS - 1 else cpair(7) | curses.A_DIM
            safe_addstr(stdscr, log_oy + i, 2, text, attr)

        # футер
        footer = " Q выход · Space пауза · N перестроить · +/− скорость "
        safe_addstr(stdscr, sh - 1, 0, footer.ljust(sw - 1)[:sw - 1],
                    curses.A_REVERSE)

        if self.paused:
            safe_addstr(stdscr, sh - 2, 2, " ПАУЗА ",
                        curses.A_BOLD | curses.A_REVERSE)

        sp = f" {self.speed:.1f}× "
        safe_addstr(stdscr, sh - 2, max(2, sw - len(sp) - 2), sp,
                    cpair(3) | curses.A_BOLD)

        stdscr.refresh()


# ──────────────────────────────────────────────
# ГЛАВНЫЙ ЦИКЛ
# ──────────────────────────────────────────────
def main(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.keypad(True)
    init_colors()

    sh, sw = stdscr.getmaxyx()
    if sh < 22 or sw < 50:
        safe_addstr(stdscr, 0, 0, "Нужен терминал хотя бы 50×22.")
        stdscr.refresh()
        stdscr.getch()
        return

    W = sw - 4
    H = max(6, sh - LOG_ROWS - WF_ROWS - 8)

    rx = Receiver(W, H)
    last = time.time()

    while True:
        now = time.time()
        dt = now - last
        last = now

        if not rx.paused:
            rx.acc += dt * rx.speed
            while rx.acc >= TICK:
                rx.tick()
                rx.acc -= TICK

        rx.draw(stdscr)

        try:
            key = stdscr.getch()
        except curses.error:
            key = -1

        if key in (ord('q'), ord('Q')):
            break
        elif key == ord(' '):
            rx.paused = not rx.paused
        elif key in (ord('n'), ord('N')):
            rx = Receiver(W, H)
        elif key in (ord('+'), ord('=')):
            rx.speed = min(10.0, rx.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            rx.speed = max(0.2, rx.speed / 1.5)

        time.sleep(0.04)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
