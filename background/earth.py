#!/usr/bin/env python3
"""
ЗЕМЛЯ ИЗ ИЛЛЮМИНАТОРА — орбитальная заставка.
Реальные параметры МКС: 400 км, 92 мин, наклонение 51.6°.
Зависимостей нет: только стандартная библиотека Python 3.

Управление:
  Q        выход
  Space    пауза
  N        новая орбита
  M        журнал
  R        очистить журнал
  + / -    скорость
"""
import curses
import random
import sys
import locale
import time
import math
import os
from datetime import datetime

locale.setlocale(locale.LC_ALL, "")

TICK = 0.06
LOG_ROWS = 4
LOG_PATH = os.path.expanduser("~/.earth_view_log.txt")
DIM_AFTER = 60 * 60 * 2
DIM_MORE_AFTER = 60 * 60 * 4
ORBIT_PERIOD_SEC = 92 * 60
ORBIT_HEIGHT_KM = 400
ORBITAL_SPEED_KM_S = 7.66
ORBIT_INCLINATION = 51.6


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
# ГОРОД
# ──────────────────────────────────────────────
class City:
    def __init__(self, world_x, size, color=3):
        self.world_x = world_x    # позиция в "мировых" координатах
        self.size = size          # 1 / 2 / 3
        self.color = color
        self.awake = 0.0          # 0=спит, 1=горит
        self.flicker = random.uniform(0, math.tau)


# ──────────────────────────────────────────────
# ОБЛАКО
# ──────────────────────────────────────────────
class Cloud:
    def __init__(self, world_x, y_offset, w):
        self.world_x = world_x
        self.y_offset = y_offset
        self.w = w
        self.opacity = random.uniform(0.4, 0.9)


# ──────────────────────────────────────────────
# ЗЕМЛЯ ИЗ ИЛЛЮМИНАТОРА
# ──────────────────────────────────────────────
class EarthView:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.t = 0.0
        self.ticks = 0

        # ─── горизонт ───
        # базовая линия горизонта — примерно 42% высоты экрана
        self.horizon_base = int(H * 0.42)
        # на сколько рядов горизонт проседает на краях экрана
        self.horizon_curve = max(2, H // 18)
        # атмосфера — 3 ряда над горизонтом
        self.atmo_thickness = 3

        # ─── терминатор (граница дня и ночи) ───
        # позиция меняется медленно, осциллируя
        self.term_phase = random.uniform(0, math.tau)
        self.term_speed = 0.0008

        # ─── дрейф поверхности (как будто летим) ───
        self.ground_offset = 0.0
        self.ground_speed = 0.09   # пикселей в тик

        # ─── орбитальные параметры ───
        self.theta = random.uniform(0, math.tau)
        self.theta_speed = 2 * math.pi * TICK / ORBIT_PERIOD_SEC
        self.ground_lat = random.uniform(-ORBIT_INCLINATION, ORBIT_INCLINATION)
        self.ground_lon = random.uniform(-180, 180)
        self.local_time = random.uniform(0, 1)
        self.orbit_count = 0

        # ─── элементы сцены ───
        self.cities = self._gen_cities()
        self.clouds = self._gen_clouds()
        self.stars = self._gen_stars()
        self.terminator_glow = 0  # вспышка при пересечении

        # ─── журнал ───
        self.journal = []
        self._load_journal()

        # ─── состояние ───
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.dim_level = 0
        self.start_time = time.time()
        self.show_journal = False
        self.next_event_ticks = random.randint(3000, 7000)
        self.event_count = 0

        self._log("станция на орбите · h=400 км · i=51.6°")

    # ---------- генерация ----------
    def _gen_cities(self):
        cities = []
        # 6 кластеров вдоль всей «мировой ленты»
        world_width = self.W * 4
        for _ in range(6):
            cluster_x = random.uniform(0, world_width)
            spread = random.uniform(self.W * 0.3, self.W * 0.9)
            n = random.randint(6, 14)
            for _ in range(n):
                x = cluster_x + random.gauss(0, spread / 3)
                r = random.random()
                if r < 0.6:
                    size = 1
                elif r < 0.9:
                    size = 2
                else:
                    size = 3
                cities.append(City(x, size))
        return cities

    def _gen_clouds(self):
        clouds = []
        world_width = self.W * 4
        for _ in range(14):
            x = random.uniform(0, world_width)
            # смещение по вертикали вниз от горизонта
            y_off = random.randint(1, max(1, self.H - self.horizon_base - 3))
            w = random.randint(3, 8)
            clouds.append(Cloud(x, y_off, w))
        return clouds

    def _gen_stars(self):
        stars = []
        # сколько звёзд — по площади неба
        n = int(self.W * (self.horizon_base - 1) * 0.05)
        for _ in range(n):
            x = random.randint(0, self.W - 1)
            y = random.randint(0, max(0, self.horizon_base - 1))
            stars.append((x, y, random.choice([1, 1, 1, 2, 7])))
        return stars

    # ---------- журнал ----------
    def _load_journal(self):
        try:
            if os.path.exists(LOG_PATH):
                with open(LOG_PATH, "r", encoding="utf-8") as f:
                    self.journal = f.read().splitlines()
                    if len(self.journal) > 500:
                        self.journal = self.journal[-500:]
        except OSError:
            self.journal = []

    def _log(self, text):
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"{ts}  {text}"
        self.journal.append(line)
        if len(self.journal) > 500:
            self.journal = self.journal[-500:]
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass

    def clear_journal(self):
        self.journal = []
        try:
            with open(LOG_PATH, "w", encoding="utf-8") as f:
                f.write("")
        except OSError:
            pass
        self._log("журнал очищен")

    # ---------- геометрия ----------
    def horizon_y(self, x):
        """Y-координата горизонта на данном столбце. Дуга: центр выше краёв."""
        cx = self.W / 2.0
        t = (x - cx) / cx  # -1 .. 1
        return self.horizon_base - int(self.horizon_curve * (1.0 - t * t))

    def terminator_x(self):
        """X-координата границы дня и ночи."""
        cx = self.W / 2.0
        amp = self.W * 0.35
        return cx + math.sin(self.term_phase) * amp

    # ---------- шаг ----------
    def tick(self):
        self.t += 0.05
        self.ticks += 1

        # орбитальное движение (для хедера)
        self.theta += self.theta_speed
        if self.theta >= 2 * math.pi:
            self.theta -= 2 * math.pi
            self.orbit_count += 1
            self._log(f"виток {self.orbit_count} завершён")
        self.ground_lat = ORBIT_INCLINATION * math.sin(self.theta)
        self.ground_lon += math.degrees(self.theta_speed) - 360 / 16
        if self.ground_lon > 180:
            self.ground_lon -= 360
        elif self.ground_lon < -180:
            self.ground_lon += 360
        self.local_time = (self.local_time + 1.0 / (ORBIT_PERIOD_SEC / TICK)) % 1.0

        # терминатор
        self.term_phase += self.term_speed
        if self.term_phase > math.tau:
            self.term_phase -= math.tau

        # дрейф поверхности
        self.ground_offset += self.ground_speed
        world_width = self.W * 4
        if self.ground_offset > world_width:
            self.ground_offset -= world_width

        # города просыпаются/засыпают
        tx = self.terminator_x()
        for c in self.cities:
            # экранная позиция города в текущий момент
            sx = (c.world_x - self.ground_offset) % (self.W * 4)
            screen_x = sx - self.W  # чтобы большинство было в кадре
            # если город слева от терминатора — ночь
            is_night = screen_x < tx
            if is_night:
                c.awake = min(1.0, c.awake + 0.012)
            else:
                c.awake = max(0.0, c.awake - 0.015)
            c.flicker += 0.07

        # события
        self.next_event_ticks -= 1
        if self.next_event_ticks <= 0:
            self._spawn_event()
            self.next_event_ticks = random.randint(4000, 12000)

        # ночной режим
        elapsed = time.time() - self.start_time
        if elapsed > DIM_MORE_AFTER:
            self.dim_level = 2
        elif elapsed > DIM_AFTER:
            self.dim_level = 1
        else:
            self.dim_level = 0

    def _spawn_event(self):
        self.event_count += 1
        events = [
            "пересечён терминатор",
            "пролёт над океаном",
            "грозовой фронт внизу",
            "пролёт над полярным кругом",
            "сеанс связи с ЦУП",
            "магнитное поле спокойно",
        ]
        self._log(random.choice(events))

    # ---------- рендер ----------
    def draw(self, stdscr, oy, ox, view_w, view_h):
        tx = self.terminator_x()

        # ─── звёзды над горизонтом ───
        for (sx, sy, color) in self.stars:
            if not (0 <= sx < view_w and 0 <= sy < view_h):
                continue
            hy = self.horizon_y(sx)
            # звёзды только заметно выше атмосферы
            if sy >= hy - self.atmo_thickness - 1:
                continue
            attr = cpair(color)
            if color == 7:
                attr |= curses.A_DIM
            if self.dim_level >= 1:
                attr |= curses.A_DIM
            safe_addstr(stdscr, oy + sy, ox + sx, '.', attr)

        # ─── горизонт, атмосфера, поверхность ───
        for x in range(view_w):
            hy = self.horizon_y(x)
            is_night_col = x < tx  # вся колонка ночная

            # атмосфера — три ряда над горизонтом
            for dy in range(self.atmo_thickness):
                y = hy - 1 - dy
                if not (0 <= y < view_h):
                    continue
                if dy == 0:
                    # верхний ряд — самый яркий, тонкая линия
                    ch = '═'
                    attr = cpair(5) | curses.A_BOLD
                elif dy == 1:
                    ch = '─'
                    attr = cpair(5)
                else:
                    ch = '·'
                    attr = cpair(2) | curses.A_DIM
                if self.dim_level >= 1:
                    attr |= curses.A_DIM
                safe_addstr(stdscr, oy + y, ox + x, ch, attr)

            # сам горизонт — яркая дуга
            y = hy
            if 0 <= y < view_h:
                ch = '█'
                attr = cpair(5) | curses.A_BOLD
                if self.dim_level >= 1:
                    attr |= curses.A_DIM
                safe_addstr(stdscr, oy + y, ox + x, ch, attr)

            # поверхность — под горизонтом
            for y in range(hy + 1, view_h):
                depth = y - hy
                # шум по мировой координате, чтобы поверхность «плыла»
                world_x = x + self.ground_offset
                n = (math.sin(world_x * 0.08 + y * 0.12) +
                     math.cos(world_x * 0.05 - y * 0.09) +
                     math.sin((world_x + y) * 0.03))
                is_land = n > 0.15

                if is_night_col:
                    # ночная сторона — очень тёмная
                    if is_land:
                        ch = '`'
                        attr = cpair(7) | curses.A_DIM
                    else:
                        ch = ' '
                        attr = cpair(2) | curses.A_DIM
                else:
                    # день
                    if is_land:
                        ch = ','
                        attr = cpair(3)
                    else:
                        ch = '~'
                        attr = cpair(5)

                if self.dim_level >= 2:
                    attr |= curses.A_DIM
                safe_addstr(stdscr, oy + y, ox + x, ch, attr)

        # ─── терминатор — тонкая оранжевая линия ───
        tx_int = int(round(tx))
        if 0 <= tx_int < view_w:
            for y in range(view_h):
                hy = self.horizon_y(tx_int)
                if y < hy - self.atmo_thickness - 1:
                    continue
                if y == hy - self.atmo_thickness - 1:
                    continue
                # подсветка на границе
                ch = '│'
                attr = cpair(4) | curses.A_BOLD
                if self.dim_level >= 1:
                    attr |= curses.A_DIM
                safe_addstr(stdscr, oy + y, ox + tx_int, ch, attr)

        # ─── облака ───
        for c in self.clouds:
            sx = (c.world_x - self.ground_offset) % (self.W * 4) - self.W
            if not (-c.w <= sx < view_w):
                continue
            hy = self.horizon_y(int(sx)) if 0 <= sx < view_w else self.horizon_base
            cy = hy + 1 + c.y_offset
            if cy >= view_h:
                continue
            is_night_col = (sx < tx)
            # облака видны в основном днём
            visibility = 0.3 if is_night_col else 1.0
            for k in range(c.w):
                x = int(sx) + k
                if not (0 <= x < view_w):
                    continue
                if random.random() > c.opacity * visibility:
                    continue
                y = cy + (0 if k % 2 else 1)  # чуть «рваные»
                if not (0 <= y < view_h):
                    continue
                if is_night_col:
                    attr = cpair(1) | curses.A_DIM
                    ch = '·'
                else:
                    attr = cpair(1)
                    ch = 'o' if k == c.w // 2 else '.'
                if self.dim_level >= 1:
                    attr |= curses.A_DIM
                safe_addstr(stdscr, oy + y, ox + x, ch, attr)

        # ─── города (только на ночной стороне) ───
        for c in self.cities:
            if c.awake < 0.12:
                continue
            sx = (c.world_x - self.ground_offset) % (self.W * 4) - self.W
            if not (0 <= sx < view_w):
                continue
            if sx >= tx:
                continue  # днём огни не видны
            hy = self.horizon_y(int(sx))
            # города чуть в глубине, но не слишком
            cy = hy + 2 + (c.size - 1)
            if cy >= view_h:
                continue

            # мерцание
            flick = 0.85 + 0.15 * math.sin(c.flicker)
            b = c.awake * flick

            for dy in range(-(c.size - 1), c.size):
                for dx in range(-c.size, c.size + 1):
                    x = int(sx) + dx
                    y = cy + dy
                    if not (0 <= x < view_w and 0 <= y < view_h):
                        continue
                    d2 = dx * dx + dy * dy
                    if d2 > c.size * c.size:
                        continue
                    local = b * (1.0 - d2 / (c.size * c.size + 1))

                    if local > 0.75:
                        ch = '*'
                        attr = cpair(c.color) | curses.A_BOLD
                    elif local > 0.45:
                        ch = '+'
                        attr = cpair(c.color)
                    elif local > 0.18:
                        ch = '·'
                        attr = cpair(c.color) | curses.A_DIM
                    else:
                        continue

                    if self.dim_level >= 2:
                        attr |= curses.A_DIM
                    elif self.dim_level >= 1:
                        attr |= curses.A_DIM
                    safe_addstr(stdscr, oy + y, ox + x, ch, attr)


# ──────────────────────────────────────────────
# ЖУРНАЛ
# ──────────────────────────────────────────────
def draw_journal(stdscr, ev):
    sh, sw = stdscr.getmaxyx()
    stdscr.erase()
    stdscr.box()
    safe_addstr(stdscr, 1, 3, " ЖУРНАЛ ОРБИТЫ ",
                curses.A_BOLD | curses.A_REVERSE)
    safe_addstr(stdscr, 1, sw - 32, " [M] закрыть · [R] очистить ",
                curses.A_DIM)

    lines = ev.journal[-30:] if ev.journal else []
    if not lines:
        safe_addstr(stdscr, 3, 3, "Орбита только началась.",
                    cpair(4) | curses.A_DIM)
    else:
        y = 3
        for line in lines:
            if y >= sh - 3:
                break
            safe_addstr(stdscr, y, 3, line[:sw - 6], cpair(3))
            y += 1

    safe_addstr(stdscr, sh - 2, 3,
                f"всего записей: {len(ev.journal)} · файл: {LOG_PATH}",
                curses.A_DIM)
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
    if sh < 20 or sw < 50:
        safe_addstr(stdscr, 0, 0, "Нужен терминал хотя бы 50×20.")
        stdscr.refresh()
        stdscr.getch()
        return

    W = sw - 4
    H = max(12, sh - LOG_ROWS - 5)

    ev = EarthView(W, H)
    last = time.time()

    while True:
        now = time.time()
        dt = now - last
        last = now

        if ev.show_journal:
            draw_journal(stdscr, ev)
            try:
                key = stdscr.getch()
            except curses.error:
                key = -1
            if key in (ord('m'), ord('M'), 27, ord('q'), ord('Q')):
                ev.show_journal = False
            elif key in (ord('r'), ord('R')):
                ev.clear_journal()
            time.sleep(0.05)
            continue

        if not ev.paused:
            ev.acc += dt * ev.speed
            while ev.acc >= TICK:
                ev.tick()
                ev.acc -= TICK

        stdscr.erase()

        dim_marker = ""
        if ev.dim_level == 1:
            dim_marker = " · приглушено"
        elif ev.dim_level >= 2:
            dim_marker = " · глубокая ночь"

        lat_ns = "N" if ev.ground_lat >= 0 else "S"
        lon_ew = "E" if ev.ground_lon >= 0 else "W"
        header = (
            f" ИЛЛЮМИНАТОР · виток {ev.orbit_count} · "
            f"{abs(ev.ground_lat):4.1f}°{lat_ns} "
            f"{abs(ev.ground_lon):5.1f}°{lon_ew} · "
            f"h=400 км · v=7.66 км/с{dim_marker} "
        )
        safe_addstr(stdscr, 0, 0, header.ljust(sw - 1)[:sw - 1],
                    curses.A_BOLD | curses.A_REVERSE)

        try:
            stdscr.hline(1, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
            stdscr.hline(2 + H, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
        except curses.error:
            pass

        ev.draw(stdscr, oy=2, ox=2, view_w=W, view_h=H)

        log_y = 3 + H
        for i, line in enumerate(ev.journal[-LOG_ROWS:]):
            safe_addstr(stdscr, log_y + i, 2, line[:sw - 4],
                        cpair(7) | curses.A_DIM)

        footer = (" Q выход · Space пауза · N новая орбита · M журнал · "
                  "R очистить · +/− скорость ")
        safe_addstr(stdscr, sh - 1, 0, footer.ljust(sw - 1)[:sw - 1],
                    curses.A_REVERSE)

        if ev.paused:
            safe_addstr(stdscr, sh - 2, 2, " ПАУЗА ",
                        curses.A_BOLD | curses.A_REVERSE)

        sp = f" {ev.speed:.1f}× "
        safe_addstr(stdscr, sh - 2, max(2, sw - len(sp) - 2), sp,
                    cpair(3) | curses.A_BOLD)

        hh = int(ev.local_time * 24)
        mm = int((ev.local_time * 24 - hh) * 60)
        safe_addstr(stdscr, sh - 2, max(2, sw // 2 - 8),
                    f"   борт: {hh:02d}:{mm:02d}   ",
                    cpair(5) | curses.A_BOLD)

        stdscr.refresh()

        try:
            key = stdscr.getch()
        except curses.error:
            key = -1

        if key in (ord('q'), ord('Q')):
            ev._log("сессия завершена")
            break
        elif key == ord(' '):
            ev.paused = not ev.paused
        elif key in (ord('n'), ord('N')):
            ev = EarthView(W, H)
        elif key in (ord('m'), ord('M')):
            ev.show_journal = True
        elif key in (ord('r'), ord('R')):
            ev.clear_journal()
        elif key in (ord('+'), ord('=')):
            ev.speed = min(20.0, ev.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            ev.speed = max(0.2, ev.speed / 1.5)

        time.sleep(0.04)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
