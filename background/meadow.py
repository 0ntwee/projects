#!/usr/bin/env python3
"""
ЛУГ — тёплый летний пейзаж в терминале.
Зависимостей нет: только стандартная библиотека Python 3.

Управление:
  Q        выход
  Space    пауза
  N        новый луг
  + / -    скорость
"""
import curses
import random
import sys
import locale
import time
import math

locale.setlocale(locale.LC_ALL, "")

TICK = 0.08
LOG_ROWS = 3
DAY_LENGTH = 2400       # тиков на полный цикл суток при 1x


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
    curses.init_pair(2, curses.COLOR_GREEN,   -1)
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
# ЦВЕТЫ
# ──────────────────────────────────────────────
FLOWER_KINDS = {
    'daisy':  {'color': 1, 'glyphs': ['·', '°', '❀'], 'h': (2, 4), 'weight': 5},
    'corn':   {'color': 7, 'glyphs': ['·', 'o', '✽'], 'h': (2, 4), 'weight': 3},
    'poppy':  {'color': 4, 'glyphs': ['·', 'c', '✿'], 'h': (2, 5), 'weight': 3},
    'dande':  {'color': 3, 'glyphs': ['·', 'o', '❉'], 'h': (1, 2), 'weight': 5},
    'butter': {'color': 3, 'glyphs': ['·', '·', '✾'], 'h': (1, 3), 'weight': 4},
}


class Flower:
    def __init__(self, x, base_y, kind):
        self.x = x
        self.base_y = base_y
        info = FLOWER_KINDS[kind]
        self.kind = kind
        self.color = info['color']
        self.glyphs = info['glyphs']
        self.height = random.randint(*info['h'])
        self.stage = random.choice([0, 1, 2])
        self.stage_timer = random.randint(60, 200)
        self.sway_phase = random.uniform(0, math.tau)
        self.sway_amp = random.uniform(0.05, 0.15)

    def set_day(self, day_ratio):
        """day_ratio: 0..1 — насколько сейчас день."""
        target = 2 if day_ratio > 0.6 else (1 if day_ratio > 0.25 else 0)
        self.stage_timer -= 1
        if self.stage != target and self.stage_timer <= 0:
            self.stage += 1 if target > self.stage else -1
            self.stage_timer = random.randint(80, 250)

    def glyph(self):
        return self.glyphs[self.stage]


# ──────────────────────────────────────────────
# БАБОЧКА
# ──────────────────────────────────────────────
BUTTERFLY_COLORS = [3, 4, 5, 6, 1]


class Butterfly:
    def __init__(self, W, H):
        self.W, self.H = W, H
        self.x = random.uniform(0, W - 1)
        self.y = random.uniform(H * 0.2, H * 0.7)
        self.color = random.choice(BUTTERFLY_COLORS)
        self.phase = random.uniform(0, math.tau)
        self.phase_speed = random.uniform(0.15, 0.35)
        self.dx = random.uniform(-0.5, 0.5)
        self.dy = random.uniform(-0.15, 0.15)
        self.life = random.randint(400, 1400)
        self.wing_tick = 0

    def tick(self):
        self.phase += self.phase_speed
        self.wing_tick += 1
        self.x += self.dx + math.sin(self.phase * 3.1) * 0.15
        self.y += self.dy + math.cos(self.phase * 1.7) * 0.12
        self.life -= 1

        if random.random() < 0.03:
            self.dx = random.uniform(-0.5, 0.5)
            self.dy = random.uniform(-0.15, 0.15)

        if self.x < 0 or self.x > self.W - 1:
            self.dx *= -1
            self.x = max(0.5, min(self.W - 1.5, self.x))
        if self.y < 1 or self.y > self.H - 3:
            self.dy *= -1
            self.y = max(1.5, min(self.H - 3.5, self.y))

        return self.life > 0

    def glyph(self):
        # чередуем крылья
        return '*' if (self.wing_tick // 6) % 2 == 0 else '+'


# ──────────────────────────────────────────────
# ПЧЕЛА
# ──────────────────────────────────────────────
class Bee:
    def __init__(self, W, H, target_x, target_y):
        self.W, self.H = W, H
        self.x = random.uniform(0, W - 1)
        self.y = random.uniform(1, H - 4)
        self.target_x = target_x
        self.target_y = target_y
        self.phase = random.uniform(0, math.tau)
        self.life = random.randint(80, 220)
        self.zigzag = 0

    def tick(self):
        self.phase += 0.7
        self.life -= 1

        dx = self.target_x - self.x
        dy = self.target_y - self.y
        d = math.hypot(dx, dy) + 0.01
        step = 0.35
        self.x += dx / d * step + math.sin(self.phase) * 0.25
        self.y += dy / d * step + math.cos(self.phase * 1.3) * 0.20

        return self.life > 0

    def glyph(self):
        return '.' if (self.life // 3) % 2 == 0 else '·'


# ──────────────────────────────────────────────
# ОБЛАКО
# ──────────────────────────────────────────────
class Cloud:
    def __init__(self, x, y, W):
        self.x = float(x)
        self.y = y
        self.W = W
        self.w = random.randint(4, 10)
        self.speed = random.uniform(0.015, 0.05)
        self.pattern = self._make_pattern()

    def _make_pattern(self):
        w = self.w
        chars = []
        for i in range(w):
            if i == 0 or i == w - 1:
                chars.append('.')
            elif i == 1 or i == w - 2:
                chars.append('o')
            else:
                chars.append('O')
        return ''.join(chars)

    def tick(self):
        self.x += self.speed
        if self.x > self.W:
            self.x = -self.w - 1


# ──────────────────────────────────────────────
# ДОЖДЬ
# ──────────────────────────────────────────────
class RainDrop:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.vy = random.uniform(0.4, 0.9)
        self.vx = random.uniform(-0.1, 0.1)
        self.glyph = random.choice(['|', "'", ','])

    def tick(self):
        self.x += self.vx
        self.y += self.vy
        return self.y < 100


# ──────────────────────────────────────────────
# ЛУГ
# ──────────────────────────────────────────────
class Meadow:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.t = 0.0
        self.ticks = 0
        self.day_tick = random.randint(0, DAY_LENGTH // 3)

        self.sky_h = max(3, H // 3)
        self.ground_y = H - 1

        self.grass = self._gen_grass()
        self.flowers = self._gen_flowers()
        self.clouds = self._gen_clouds()
        self.butterflies = self._gen_butterflies()
        self.bees = []
        self.rain = []
        self.rain_timer = random.randint(1200, 3000)
        self.raining = False
        self.rain_duration = 0
        self.rainbow = 0
        self.birds = []
        self.bird_timer = random.randint(200, 500)

        # ветер
        self.wind = 0.0
        self.wind_phase = random.uniform(0, math.tau)
        self.wind_speed = random.uniform(0.010, 0.025)
        self.wind_amp = random.uniform(0.15, 0.40)

        self.log = []
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.add_log("утро на лугу")

    def add_log(self, text):
        self.log.append(text)
        if len(self.log) > 200:
            self.log = self.log[-200:]

    # ---------- генерация ----------
    def _gen_grass(self):
        grass = []
        for x in range(self.W):
            n = random.randint(1, 3)
            for _ in range(n):
                h = random.randint(1, max(1, self.sky_h - 1))
                phase = random.uniform(0, math.tau)
                amp = random.uniform(0.05, 0.20)
                color = random.choice([2, 2, 2, 2, 3])  # зелёный, иногда жёлтый
                grass.append([x, h, phase, amp, color])
        return grass

    def _gen_flowers(self):
        flowers = []
        kinds = list(FLOWER_KINDS.keys())
        weights = [FLOWER_KINDS[k]['weight'] for k in kinds]
        n = max(6, self.W // 6)
        used = set()
        for _ in range(n):
            for _try in range(10):
                x = random.randint(0, self.W - 1)
                if x not in used:
                    break
            used.add(x)
            kind = random.choices(kinds, weights=weights)[0]
            flowers.append(Flower(x, self.ground_y - 1, kind))
        return flowers

    def _gen_clouds(self):
        n = random.randint(2, 5)
        clouds = []
        for _ in range(n):
            x = random.uniform(0, self.W)
            y = random.randint(0, max(0, self.sky_h - 2))
            clouds.append(Cloud(x, y, self.W))
        return clouds

    def _gen_butterflies(self):
        n = random.randint(2, 5)
        return [Butterfly(self.W, self.H) for _ in range(n)]

    # ---------- день / ночь ----------
    def day_ratio(self):
        """0=ночь, 1=полдень."""
        x = (self.day_tick / DAY_LENGTH) * math.tau - math.pi / 2
        # с 6:00 до 22:00 — день
        r = math.sin(x)
        return max(0.0, r)

    # ---------- шаг ----------
    def tick(self):
        self.t += 1
        self.ticks += 1
        self.day_tick = (self.day_tick + 1) % DAY_LENGTH

        # ветер
        self.wind_phase += self.wind_speed
        self.wind = math.sin(self.wind_phase) * self.wind_amp

        # цветы
        day = self.day_ratio()
        for f in self.flowers:
            f.set_day(day)

        # облака
        for c in self.clouds:
            c.tick()

        # бабочки
        for b in self.butterflies[:]:
            if not b.tick():
                self.butterflies.remove(b)
        if random.random() < 0.002 and len(self.butterflies) < 8:
            self.butterflies.append(Butterfly(self.W, self.H))

        # пчёлы (только днём)
        if day > 0.4:
            if random.random() < 0.008 and len(self.bees) < 6 and self.flowers:
                f = random.choice(self.flowers)
                bee = Bee(self.W, self.H, f.x, f.base_y - f.height)
                self.bees.append(bee)
        for b in self.bees[:]:
            if not b.tick():
                self.bees.remove(b)

        # дождь
        if self.raining:
            self.rain_duration -= 1
            if random.random() < 0.5:
                self.rain.append(RainDrop(
                    random.uniform(0, self.W),
                    random.uniform(0, self.sky_h),
                ))
            for r in self.rain[:]:
                if not r.tick():
                    self.rain.remove(r)
            if self.rain_duration <= 0 and not self.rain:
                self.raining = False
                self.rainbow = random.randint(200, 500)
                self.add_log("дождь закончился")
                if random.random() < 0.7:
                    self.add_log("в небе появилась радуга")
        else:
            self.rain_timer -= 1
            if self.rain_timer <= 0 and day > 0.3:
                self.raining = True
                self.rain_duration = random.randint(150, 400)
                self.rain_timer = random.randint(1500, 4000)
                self.add_log("начался тёплый дождь")

        if self.rainbow > 0:
            self.rainbow -= 1

        # птицы
        self.bird_timer -= 1
        if self.bird_timer <= 0:
            self.bird_timer = random.randint(300, 900)
            self._spawn_bird()
        for bird in self.birds[:]:
            bird[0] += bird[2]
            bird[1] += bird[3]
            bird[4] -= 1
            if bird[4] <= 0 or bird[0] < -3 or bird[0] > self.W + 3:
                self.birds.remove(bird)

        # ambient
        if random.random() < 0.008:
            self._ambient()

    def _spawn_bird(self):
        if random.random() < 0.5:
            x = -2
            vx = random.uniform(0.4, 0.7)
        else:
            x = self.W + 2
            vx = -random.uniform(0.4, 0.7)
        y = random.randint(0, max(1, self.sky_h - 1))
        vy = random.uniform(-0.02, 0.02)
        life = random.randint(60, 150)
        self.birds.append([x, y, vx, vy, life])
        self.add_log("пролетают птицы")

    def _ambient(self):
        if self.raining:
            pool = [
                "капли стучат по траве",
                "пахнет мокрой землёй",
                "по лужам идут круги",
            ]
        elif self.rainbow > 0:
            pool = [
                "радуга висит над горизонтом",
                "трава блестит после дождя",
                "воздух чистый и тёплый",
            ]
        elif self.day_ratio() < 0.25:
            pool = [
                "сумерки опускаются",
                "стрекот кузнечиков стихает",
                "пахнет вечерней травой",
                "первая звезда над горизонтом",
            ]
        else:
            pool = [
                "кузнечики стрекочут",
                "пчёлы гудят над цветами",
                "ветер гонит волны по траве",
                "тёплый воздух дрожит",
                "пахнет ромашкой и медом",
                "бабочка села на цветок",
                "солнце припекает",
                "где-то в траве шуршит кто-то",
            ]
        self.add_log(random.choice(pool))

    # ---------- рендер ----------
    def _sun_pos(self):
        """Возвращает (x, y) или None, если солнце за горизонтом."""
        day = self.day_ratio()
        if day <= 0.0:
            return None
        # день = 0.5 от цикла. Пусть day_tick идёт от 6:00 до 22:00
        # day_tick циклится от 0 до DAY_LENGTH
        phase = (self.day_tick / DAY_LENGTH) * math.tau - math.pi / 2
        # от -pi/2 до 3pi/2
        # Солнце восходит примерно на четверти, садится на трёх четвертях
        t = (math.sin(phase) + 1) / 2  # 0..1
        x = int(t * (self.W - 1))
        # y: парабола, максимально высоко в полдень
        sky_h = self.sky_h
        y = sky_h - int(math.sin(phase) * sky_h * 0.8) - 1
        if y < 0:
            y = 0
        return x, y

    def draw(self, stdscr, oy, ox):
        day = self.day_ratio()
        night_dim = day < 0.25

        # солнце
        sun = self._sun_pos()
        if sun is not None and not self.raining:
            sx, sy = sun
            if 0 <= sx < self.W and 0 <= sy < self.sky_h:
                attr = cpair(3) | curses.A_BOLD
                safe_addstr(stdscr, oy + sy, ox + sx, '☼', attr)
                # лучики
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    xx, yy = sx + dx, sy + dy
                    if 0 <= xx < self.W and 0 <= yy < self.sky_h:
                        safe_addstr(stdscr, oy + yy, ox + xx, '·',
                                    cpair(3) | curses.A_DIM)
        elif day < 0.25:
            # луна
            mx = int((1 - self.day_tick / DAY_LENGTH) * self.W)
            my = 1
            if 0 <= mx < self.W:
                safe_addstr(stdscr, oy + my, ox + mx, '☾',
                            cpair(1) | curses.A_BOLD)

        # звёзды ночью
        if day < 0.15:
            for _ in range(3):
                sx = random.randint(0, self.W - 1)
                sy = random.randint(0, max(0, self.sky_h - 2))
                safe_addstr(stdscr, oy + sy, ox + sx, '.',
                            cpair(1) | curses.A_DIM)

        # облака
        for c in self.clouds:
            cx = int(round(c.x))
            for i, ch in enumerate(c.pattern):
                x = cx + i
                if 0 <= x < self.W and 0 <= c.y < self.sky_h:
                    attr = cpair(1) | curses.A_DIM
                    if night_dim:
                        attr |= curses.A_DIM
                    safe_addstr(stdscr, oy + c.y, ox + x, ch, attr)

        # птицы
        for bird in self.birds:
            x, y, _, _, _ = bird
            bx = int(round(x))
            by = int(round(y))
            if 0 <= bx < self.W and 0 <= by < self.sky_h:
                ch = '^' if (self.ticks // 8) % 2 else 'v'
                safe_addstr(stdscr, oy + by, ox + bx, ch,
                            cpair(1) | curses.A_DIM)

        # радуга
        if self.rainbow > 0 and not self.raining:
            alpha = min(1.0, self.rainbow / 100.0)
            rainbow_y = max(1, self.sky_h - 2)
            colors = [4, 3, 2, 5, 7]
            for i, col in enumerate(colors):
                yy = rainbow_y - i
                if yy < 0:
                    continue
                for x in range(0, self.W):
                    if random.random() < 0.3:
                        safe_addstr(stdscr, oy + yy, ox + x, '~',
                                    cpair(col) | curses.A_DIM)

        # фон земли / травы
        # нижние sky_h строк — трава
        grass_row = self.ground_y

        # качающаяся трава
        for g in self.grass:
            x, h, phase, amp, col = g
            phase += self.ticks * 0.05
            sway = math.sin(phase) * amp + self.wind * 0.4
            for i in range(h):
                yy = grass_row - i
                if yy < 0 or yy >= self.H:
                    continue
                # верхушка отклоняется в сторону
                offset = int(sway * (i + 1) * 0.5)
                xx = x + offset
                if not (0 <= xx < self.W):
                    continue
                if i == h - 1:
                    ch = "'" if sway >= 0 else '`'
                elif i > 0:
                    ch = '/'
                else:
                    ch = '|'
                attr = cpair(col)
                if night_dim:
                    attr |= curses.A_DIM
                # не перекрываем цветы
                safe_addstr(stdscr, oy + yy, ox + xx, ch, attr)

        # цветы
        for f in self.flowers:
            # стебель
            for i in range(f.height):
                yy = f.base_y - i
                if yy < 0:
                    continue
                sway = math.sin(f.sway_phase + self.ticks * 0.05) * f.sway_amp
                offset = int(sway * (i + 1) * 1.0)
                xx = f.x + offset
                if not (0 <= xx < self.W):
                    continue
                if i == f.height - 1:
                    ch = f.glyph()
                    attr = cpair(f.color) | curses.A_BOLD
                else:
                    ch = '|'
                    attr = cpair(2)
                if night_dim and i == f.height - 1 and f.stage == 0:
                    attr |= curses.A_DIM
                safe_addstr(stdscr, oy + yy, ox + xx, ch, attr)

        # пчёлы
        for b in self.bees:
            bx = int(round(b.x))
            by = int(round(b.y))
            if 0 <= bx < self.W and 0 <= by < self.H:
                safe_addstr(stdscr, oy + by, ox + bx, b.glyph(),
                            cpair(3) | curses.A_BOLD)

        # бабочки
        for b in self.butterflies:
            bx = int(round(b.x))
            by = int(round(b.y))
            if 0 <= bx < self.W and 0 <= by < self.H:
                safe_addstr(stdscr, oy + by, ox + bx, b.glyph(),
                            cpair(b.color) | curses.A_BOLD)

        # дождь
        for r in self.rain:
            rx = int(round(r.x))
            ry = int(round(r.y))
            if 0 <= rx < self.W and 0 <= ry < self.H:
                safe_addstr(stdscr, oy + ry, ox + rx, r.glyph,
                            cpair(5) | curses.A_DIM)


# ──────────────────────────────────────────────
# ГЛАВНЫЙ ЦИКЛ
# ──────────────────────────────────────────────
def main(stdscr):
    curses.curs_set(0)
    stdscr.nodelay(True)
    stdscr.keypad(True)
    init_colors()

    sh, sw = stdscr.getmaxyx()
    if sh < 16 or sw < 40:
        safe_addstr(stdscr, 0, 0, "Нужен терминал хотя бы 40×16.")
        stdscr.refresh()
        stdscr.getch()
        return

    W = sw - 4
    H = max(8, sh - LOG_ROWS - 5)

    meadow = Meadow(W, H)
    last = time.time()

    while True:
        now = time.time()
        dt = now - last
        last = now

        if not meadow.paused:
            meadow.acc += dt * meadow.speed
            while meadow.acc >= TICK:
                meadow.tick()
                meadow.acc -= TICK

        stdscr.erase()

        day = meadow.day_ratio()
        if day > 0.6:
            time_name = "день"
        elif day > 0.25:
            time_name = "утро" if meadow.day_tick < DAY_LENGTH // 2 else "вечер"
        else:
            time_name = "ночь"

        weather = "дождь" if meadow.raining else (
            "радуга" if meadow.rainbow > 0 else "ясно")
        header = (f" ЛУГ · {time_name} · {weather} · "
                  f"цветов: {len(meadow.flowers)} · "
                  f"бабочек: {len(meadow.butterflies)} ")
        safe_addstr(stdscr, 0, 0, header.ljust(sw - 1)[:sw - 1],
                    curses.A_BOLD | curses.A_REVERSE)

        try:
            stdscr.hline(1, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
            stdscr.hline(2 + H, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
        except curses.error:
            pass

        meadow.draw(stdscr, oy=2, ox=2)

        log_y = 3 + H
        for i, text in enumerate(meadow.log[-LOG_ROWS:]):
            line = "  " + text
            safe_addstr(stdscr, log_y + i, 2, line[:sw - 4],
                        cpair(7) | curses.A_DIM)

        footer = " Q выход · Space пауза · N новый луг · +/− скорость "
        safe_addstr(stdscr, sh - 1, 0, footer.ljust(sw - 1)[:sw - 1],
                    curses.A_REVERSE)

        if meadow.paused:
            safe_addstr(stdscr, sh - 2, 2, " ПАУЗА ",
                        curses.A_BOLD | curses.A_REVERSE)

        sp = f" {meadow.speed:.1f}× "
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
            meadow.paused = not meadow.paused
        elif key in (ord('n'), ord('N')):
            meadow = Meadow(W, H)
        elif key in (ord('+'), ord('=')):
            meadow.speed = min(10.0, meadow.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            meadow.speed = max(0.2, meadow.speed / 1.5)

        time.sleep(0.04)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
