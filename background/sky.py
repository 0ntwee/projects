#!/usr/bin/env python3
"""
НОЧНОЕ НЕБО — живая заставка в терминале.
Зависимостей нет: только стандартная библиотека Python 3.

Управление:
  Q        выход
  Space    пауза
  N        новое небо
  + / -    скорость времени
"""
import curses
import random
import sys
import locale
import time
import math

locale.setlocale(locale.LC_ALL, "")

TICK = 0.10
LOG_ROWS = 3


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
    curses.init_pair(1, curses.COLOR_WHITE,   -1)  # яркая звезда
    curses.init_pair(2, curses.COLOR_BLUE,    -1)  # голубая
    curses.init_pair(3, curses.COLOR_YELLOW,  -1)  # жёлтая / луна
    curses.init_pair(4, curses.COLOR_RED,     -1)  # красноватая
    curses.init_pair(5, curses.COLOR_CYAN,    -1)  # спутник
    curses.init_pair(6, curses.COLOR_MAGENTA, -1)  # туманность
    curses.init_pair(7, curses.COLOR_BLUE,    -1)  # тусклое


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
# ЗВЁЗДЫ
# ──────────────────────────────────────────────
STAR_COLORS = [
    # (цветовой индекс, вес)
    (1, 30),   # белая
    (2, 15),   # голубая
    (3, 25),   # жёлтая
    (4, 8),    # красноватая
    (7, 22),   # очень тусклая / белая-голубая
]


def pick_star_color():
    total = sum(w for _, w in STAR_COLORS)
    r = random.uniform(0, total)
    acc = 0
    for color, w in STAR_COLORS:
        acc += w
        if r <= acc:
            return color
    return 1


class Star:
    def __init__(self, x, y, layer):
        self.x = float(x)
        self.y = float(y)
        self.layer = layer  # 0 дальний, 1 средний, 2 ближний
        # скорость дрейфа — дальние медленнее
        base_speed = [0.003, 0.010, 0.022][layer]
        self.vx = -base_speed * random.uniform(0.7, 1.3)
        # базовая яркость
        if layer == 0:
            self.base = random.uniform(0.15, 0.35)
            self.glyphs = ['·', '.', ',']
        elif layer == 1:
            self.base = random.uniform(0.35, 0.65)
            self.glyphs = ['*', '·', '+', '.']
        else:
            self.base = random.uniform(0.65, 1.0)
            self.glyphs = ['*', '+', '✦', '·']
        self.phase = random.uniform(0, math.tau)
        # скорость мерцания
        self.flicker = random.uniform(0.02, 0.14)
        # медленное «дыхание» — долгопериодическое изменение
        self.breath_phase = random.uniform(0, math.tau)
        self.breath_speed = random.uniform(0.003, 0.012)
        self.color = pick_star_color()

    def alpha(self, t):
        # мерцание (быстрое) + дыхание (медленное)
        f = 0.5 + 0.5 * math.sin(self.phase + t * self.flicker)
        b = 0.5 + 0.5 * math.sin(self.breath_phase + t * self.breath_speed)
        return self.base * (0.55 + 0.35 * f + 0.10 * b)

    def tick(self, W):
        self.x += self.vx
        if self.x < 0:
            self.x += W


# ──────────────────────────────────────────────
# МЕТЕОР
# ──────────────────────────────────────────────
class Meteor:
    def __init__(self, x, y, vx, vy):
        self.x = float(x)
        self.y = float(y)
        self.vx = vx
        self.vy = vy
        self.life = random.randint(20, 35)
        self.trail = []

    def tick(self):
        self.trail.append((self.x, self.y))
        if len(self.trail) > 8:
            self.trail.pop(0)
        self.x += self.vx
        self.y += self.vy
        self.life -= 1
        return self.life > 0


# ──────────────────────────────────────────────
# СПУТНИК
# ──────────────────────────────────────────────
class Satellite:
    def __init__(self, x, y, vx, vy):
        self.x = float(x)
        self.y = float(y)
        self.vx = vx
        self.vy = vy
        self.life = random.randint(100, 250)
        self.trail = []

    def tick(self):
        self.trail.append((self.x, self.y))
        if len(self.trail) > 6:
            self.trail.pop(0)
        self.x += self.vx
        self.y += self.vy
        self.life -= 1
        return self.life > 0


# ──────────────────────────────────────────────
# ЛУНА
# ──────────────────────────────────────────────
# 0=новолуние, 0.5=полнолуние, 1=снова новолуние
MOON_PHASES = [
    (0.00, "·", 7, "новолуние"),
    (0.15, "☽", 1, "молодой месяц"),
    (0.30, "◐", 1, "первая четверть"),
    (0.45, "◉", 3, "почти полная"),
    (0.55, "●", 3, "полнолуние"),
    (0.70, "◑", 1, "последняя четверть"),
    (0.85, "☾", 1, "старый месяц"),
    (0.95, "·", 7, "новолуние"),
]


def moon_glyph(phase):
    for p, glyph, color, _ in reversed(MOON_PHASES):
        if phase >= p:
            return glyph, color
    return MOON_PHASES[0][1], MOON_PHASES[0][2]


def moon_name(phase):
    for p, _, _, name in reversed(MOON_PHASES):
        if phase >= p:
            return name
    return MOON_PHASES[0][3]


class Moon:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.x = float(random.randint(0, W - 1))
        self.y = float(random.randint(1, max(2, H // 4)))
        self.vx = random.uniform(0.02, 0.05) * random.choice([-1, 1])
        self.vy = 0
        self.phase = random.uniform(0, 1)
        self.phase_speed = random.uniform(0.0008, 0.002)
        self.rise_angle = random.uniform(0, math.tau)
        self.glyph, self.color = moon_glyph(self.phase)

    def tick(self):
        self.x += self.vx
        self.y += self.vy
        self.phase = (self.phase + self.phase_speed) % 1.0
        self.glyph, self.color = moon_glyph(self.phase)
        if self.x < 0:
            self.x += self.W
        elif self.x > self.W - 1:
            self.x -= self.W


# ──────────────────────────────────────────────
# НЕБО
# ──────────────────────────────────────────────
class Sky:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.t = 0.0
        self.stars = []
        self._gen_sky()
        self.moon = Moon(W, H)
        self.meteors = []
        self.satellites = []
        self.log = []
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.tick_count = 0
        self.meteor_count = 0
        self.moon_last_phase_name = moon_name(self.moon.phase)
        self.add_log("небо открылось")

    def add_log(self, text):
        self.log.append(text)
        if len(self.log) > 200:
            self.log = self.log[-200:]

    # ---------- генерация ----------
    def _gen_sky(self):
        # обычные звёзды
        for _ in range(140):
            self.stars.append(Star(
                random.uniform(0, self.W),
                random.uniform(1, self.H),
                layer=random.choices([0, 1, 2], weights=[5, 3, 1])[0],
            ))

        # млечный путь — диагональная плотная полоса
        self._gen_milky_way()

        # туманность — несколько скоплений
        for _ in range(2):
            self._gen_nebula()

    def _gen_milky_way(self):
        # полоса под углом примерно 30°
        cx = self.W * 0.5
        cy = self.H * 0.5
        angle = random.uniform(-0.6, 0.6)
        length = max(self.W, self.H) * 1.4
        width = random.uniform(2.5, 4.5)
        n = int(self.W * self.H * 0.08)
        for _ in range(n):
            u = random.uniform(-length / 2, length / 2)
            v = random.gauss(0, width)
            x = cx + u * math.cos(angle) - v * math.sin(angle)
            y = cy + u * math.sin(angle) + v * math.cos(angle)
            if 1 <= y <= self.H and 0 <= x < self.W:
                s = Star(x, y, layer=0)
                s.base = random.uniform(0.10, 0.28)
                s.color = random.choice([7, 7, 1, 2])
                s.vx *= 0.4
                self.stars.append(s)

    def _gen_nebula(self):
        cx = random.uniform(0, self.W)
        cy = random.uniform(1, self.H)
        r = random.uniform(4, 9)
        n = int(r * r * 1.5)
        for _ in range(n):
            x = random.gauss(cx, r * 0.55)
            y = random.gauss(cy, r * 0.45)
            if 1 <= y <= self.H and 0 <= x < self.W:
                s = Star(x, y, layer=0)
                s.base = random.uniform(0.12, 0.32)
                s.color = random.choice([6, 6, 6, 7, 4])
                s.flicker *= 0.4
                self.stars.append(s)

    # ---------- шаг ----------
    def tick(self):
        self.t += 1
        self.tick_count += 1

        for s in self.stars:
            s.tick(self.W)

        self.moon.tick()
        name = moon_name(self.moon.phase)
        if name != self.moon_last_phase_name:
            self.moon_last_phase_name = name
            self.add_log(f"луна: {name}")

        # метеоры
        for m in self.meteors[:]:
            if not m.tick():
                self.meteors.remove(m)
            elif m.y >= self.H or m.x < 0 or m.x > self.W - 1:
                self.meteors.remove(m)
        if random.random() < 0.003:
            self._spawn_meteor()

        # спутники
        for s in self.satellites[:]:
            if not s.tick():
                self.satellites.remove(s)
            elif s.x < -5 or s.x > self.W + 5 or s.y < 0 or s.y > self.H:
                self.satellites.remove(s)
        if random.random() < 0.0008:
            self._spawn_satellite()

        # ambient
        if random.random() < 0.02:
            self._ambient()

    def _spawn_meteor(self):
        self.meteor_count += 1
        side = random.choice(['top', 'left', 'right'])
        if side == 'top':
            x = random.uniform(0, self.W - 1)
            y = 1.0
        elif side == 'left':
            x = 0.0
            y = random.uniform(1, self.H * 0.6)
        else:
            x = self.W - 1.0
            y = random.uniform(1, self.H * 0.6)

        # летит по диагонали вниз
        ang = random.uniform(math.pi * 0.6, math.pi * 0.9)
        speed = random.uniform(0.9, 1.8)
        vx = math.cos(ang) * speed
        vy = -math.sin(ang) * speed * 0.5 + 0.3
        if side == 'top':
            vy = abs(vy)
        self.meteors.append(Meteor(x, y, vx, vy))
        self.add_log("падающая звезда")

    def _spawn_satellite(self):
        y = random.uniform(1, self.H * 0.4)
        if random.random() < 0.5:
            x = -3.0
            vx = random.uniform(0.4, 0.9)
        else:
            x = self.W + 3.0
            vx = -random.uniform(0.4, 0.9)
        vy = random.uniform(-0.05, 0.05)
        self.satellites.append(Satellite(x, y, vx, vy))
        self.add_log("спутник над горизонтом")

    def _ambient(self):
        events = [
            "тишина между звёздами",
            "прохладный воздух",
            "где-то далеко — огни города",
            "небо вращается медленно",
            "млечный путь чуть ярче обычного",
            "ни облачка",
            "высоко-высоко — самолёт",
            "метеорный поток продолжается",
            "серебристая пыль в воздухе",
        ]
        self.add_log(random.choice(events))

    # ---------- рендер ----------
    def draw(self, stdscr, oy, ox):
        # буфер
        buf = [[(' ', 0) for _ in range(self.W)] for _ in range(self.H)]

        for s in self.stars:
            x = int(round(s.x))
            y = int(round(s.y))
            if not (0 <= x < self.W and 0 <= y < self.H):
                continue
            a = s.alpha(self.t)
            if a < 0.12:
                continue

            # выбираем глиф
            if a > 0.85:
                g = s.glyphs[-1] if len(s.glyphs) > 1 else s.glyphs[0]
                bright = True
            elif a > 0.55:
                g = s.glyphs[0]
                bright = True
            elif a > 0.30:
                g = s.glyphs[1] if len(s.glyphs) > 1 else s.glyphs[0]
                bright = False
            else:
                g = s.glyphs[-1]
                bright = False

            buf[y][x] = (g, (s.color, bright))

        # луна
        mx = int(round(self.moon.x))
        my = int(round(self.moon.y))
        if 0 <= mx < self.W and 0 <= my < self.H:
            buf[my][mx] = (self.moon.glyph, ('moon', True))

        # спутники
        for s in self.satellites:
            for k, (tx, ty) in enumerate(s.trail):
                x = int(round(tx))
                y = int(round(ty))
                if 0 <= x < self.W and 0 <= y < self.H:
                    if buf[y][x][0] == ' ':
                        buf[y][x] = ('·', (5, False))
            x = int(round(s.x))
            y = int(round(s.y))
            if 0 <= x < self.W and 0 <= y < self.H:
                buf[y][x] = ('+', (5, True))

        # метеоры
        for m in self.meteors:
            for k, (tx, ty) in enumerate(m.trail):
                x = int(round(tx))
                y = int(round(ty))
                if 0 <= x < self.W and 0 <= y < self.H:
                    life_ratio = 1 - k / max(1, len(m.trail))
                    buf[y][x] = (
                        '·' if k < len(m.trail) - 1 else '*',
                        (1 if life_ratio > 0.5 else 3, True),
                    )
            x = int(round(m.x))
            y = int(round(m.y))
            if 0 <= x < self.W and 0 <= y < self.H:
                buf[y][x] = ('✦', (1, True))

        # рисуем
        for y in range(self.H):
            row = buf[y]
            for x in range(self.W):
                ch, info = row[x]
                if ch == ' ':
                    continue
                if isinstance(info, tuple) and len(info) == 2:
                    if info[0] == 'moon':
                        attr = cpair(3) | curses.A_BOLD
                    else:
                        color, bright = info
                        attr = cpair(color)
                        if bright:
                            attr |= curses.A_BOLD
                        if color == 7:
                            attr |= curses.A_DIM
                else:
                    attr = 0
                safe_addstr(stdscr, oy + y, ox + x, ch, attr)


# ──────────────────────────────────────────────
# ГЛАВНЫЙ ЦИКЛ
# ──────────────────────────────────────────────
def main(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.keypad(True)
    init_colors()

    sh, sw = stdscr.getmaxyx()
    if sh < 14 or sw < 40:
        safe_addstr(stdscr, 0, 0, "Нужен терминал хотя бы 40×14.")
        stdscr.refresh()
        stdscr.getch()
        return

    W = sw - 4
    H = max(6, sh - LOG_ROWS - 5)

    sky = Sky(W, H)
    last = time.time()

    while True:
        now = time.time()
        dt = now - last
        last = now

        if not sky.paused:
            sky.acc += dt * sky.speed
            while sky.acc >= TICK:
                sky.tick()
                sky.acc -= TICK

        stdscr.erase()

        # хедер
        phase_name = moon_name(sky.moon.phase)
        header = (f" НОЧНОЕ НЕБО · {phase_name} · "
                  f"метеоров: {sky.meteor_count} · t {sky.t:6.0f} ")
        safe_addstr(stdscr, 0, 0, header.ljust(sw - 1)[:sw - 1],
                    curses.A_BOLD | curses.A_REVERSE)

        # само небо
        sky.draw(stdscr, oy=2, ox=2)

        # рамка вокруг неба
        try:
            stdscr.hline(1, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
            stdscr.hline(2 + H, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
        except curses.error:
            pass

        # лента
        log_y = 3 + H
        for i, text in enumerate(sky.log[-LOG_ROWS:]):
            line = "  " + text
            safe_addstr(stdscr, log_y + i, 2, line[:sw - 4],
                        cpair(7) | curses.A_DIM)

        # футер
        footer = " Q выход · Space пауза · N новое небо · +/− скорость "
        safe_addstr(stdscr, sh - 1, 0, footer.ljust(sw - 1)[:sw - 1],
                    curses.A_REVERSE)

        if sky.paused:
            safe_addstr(stdscr, sh - 2, 2, " ПАУЗА ",
                        curses.A_BOLD | curses.A_REVERSE)

        sp = f" {sky.speed:.1f}× "
        safe_addstr(stdscr, sh - 2, max(2, sw - len(sp) - 2), sp,
                    cpair(3) | curses.A_BOLD)

        stdscr.refresh()

        try:
            key = stdscr.getch()
        except curses.error:
            key = -1

        if key in (ord('q'), ord('Q')):
            break
        elif key == ord(' '):
            sky.paused = not sky.paused
        elif key in (ord('n'), ord('N')):
            sky = Sky(W, H)
        elif key in (ord('+'), ord('=')):
            sky.speed = min(20.0, sky.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            sky.speed = max(0.2, sky.speed / 1.5)

        time.sleep(0.04)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
