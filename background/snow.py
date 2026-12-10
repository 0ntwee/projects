#!/usr/bin/env python3
"""
СНЕГОПАД — тихая зимняя заставка.
Зависимостей нет: только стандартная библиотека Python 3.

Управление:
  Q        выход
  Space    пауза
  N        новая ночь
  + / -    скорость
"""
import curses
import random
import sys
import locale
import time
import math

locale.setlocale(locale.LC_ALL, "")

TICK = 0.06
LOG_ROWS = 3
SCENE_DURATION = 4000   # ~4 минуты при 1x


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
# СНЕЖИНКА
# ──────────────────────────────────────────────
class Flake:
    def __init__(self, W, H, layer):
        self.W = W
        self.H = H
        self.layer = layer
        self.x = float(random.uniform(0, W - 1))
        self.y = float(random.uniform(-H, H - 1))
        if layer == 0:
            self.base_vy = random.uniform(0.10, 0.20)
            self.glyphs = ['.', ',']
            self.sway_amp = random.uniform(0.05, 0.15)
        elif layer == 1:
            self.base_vy = random.uniform(0.22, 0.38)
            self.glyphs = ['.', '*', '·']
            self.sway_amp = random.uniform(0.15, 0.35)
        else:
            self.base_vy = random.uniform(0.42, 0.70)
            self.glyphs = ['*', '+', '·']
            self.sway_amp = random.uniform(0.30, 0.60)
        self.vy = self.base_vy
        self.sway_phase = random.uniform(0, math.tau)
        self.sway_speed = random.uniform(0.04, 0.20)
        self.glyph = random.choice(self.glyphs)

    def tick(self, wind, gust):
        self.sway_phase += self.sway_speed
        sway = math.sin(self.sway_phase) * self.sway_amp
        layer_wind = 0.4 + 0.4 * self.layer
        self.x += sway * 0.25 + wind * layer_wind + gust * (0.6 + 0.3 * self.layer)
        self.y += self.vy * (1.0 + abs(wind) * 0.35)
        if self.y >= self.H:
            self.y = -1.0
            self.x = random.uniform(0, self.W - 1)
        if self.x < 0:
            self.x += self.W
        elif self.x > self.W - 1:
            self.x -= self.W


# ──────────────────────────────────────────────
# ДЕРЕВО
# ──────────────────────────────────────────────
class Tree:
    def __init__(self, x_left, width, height):
        self.x_left = x_left
        self.width = width
        self.height = height
        self.snow = 0.0
        self.sparkle_phase = random.uniform(0, math.tau)


# ──────────────────────────────────────────────
# ПУТНИК
# ──────────────────────────────────────────────
class Walker:
    def __init__(self, x, direction):
        self.x = float(x)
        self.direction = direction
        self.alive = True
        self.track_timer = random.randint(4, 8)

    def tick(self):
        self.x += 0.35 * self.direction
        self.track_timer -= 1

    def should_leave_track(self):
        if self.track_timer <= 0:
            self.track_timer = random.randint(4, 8)
            return True
        return False


# ──────────────────────────────────────────────
# СЦЕНА
# ──────────────────────────────────────────────
SCENE_NAMES = {"forest": "лес", "field": "поле", "river": "река"}


class SnowScene:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.t = 0.0
        self.ticks = 0
        self.flakes = []
        self.stars = []
        self.trees = []
        self.tracks = []
        self.walker = None
        self.window = None
        self.window_on = True
        self.window_timer = random.randint(100, 400)
        self.moon_x = None
        self.moon_y = None
        self.moon_phase = random.uniform(0.3, 0.9)
        self.log = []
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        # ветер
        self.wind = 0.0
        self.wind_phase = random.uniform(0, math.tau)
        self.wind_speed = random.uniform(0.008, 0.020)
        self.wind_amp = random.uniform(0.0, 0.30)
        self.gust = 0.0
        self.gust_timer = random.randint(200, 600)
        # сцены
        self.scene_type = "forest"
        self.scene_ticks = 0
        self.scene_duration = SCENE_DURATION

        self._gen_stars()
        self._gen_flakes()
        self._regen_scene(first=True)
        self._gen_moon()
        self.add_log("пошёл снег")

    def add_log(self, text):
        self.log.append(text)
        if len(self.log) > 200:
            self.log = self.log[-200:]

    # ---------- генерация ----------
    def _gen_stars(self):
        n = int(self.W * self.H * 0.008)
        for _ in range(n):
            x = random.randint(0, self.W - 1)
            y = random.randint(1, max(1, self.H - 6))
            self.stars.append((x, y))

    def _gen_flakes(self):
        total = int(self.W * 1.6)
        for _ in range(total):
            layer = random.choices([0, 1, 2], weights=[5, 3, 1])[0]
            self.flakes.append(Flake(self.W, self.H, layer))

    def _regen_scene(self, first=False, new_type=None):
        old = self.scene_type
        if new_type is None:
            if first:
                self.scene_type = "forest"
            else:
                options = [o for o in ["forest", "field", "river"] if o != old]
                self.scene_type = random.choice(options)
        else:
            self.scene_type = new_type

        self._gen_trees()
        self._gen_window()
        self.tracks = []
        self.scene_ticks = 0

        if not first:
            self.add_log(f"впереди {SCENE_NAMES[self.scene_type]}")

    def _gen_trees(self):
        self.trees = []
        if self.scene_type == "forest":
            min_h, max_h = 2, 6
            gap_chance = 0.10
            gap_len = (1, 3)
            tree_w = (2, 4)
        elif self.scene_type == "field":
            min_h, max_h = 1, 3
            gap_chance = 0.55
            gap_len = (2, 6)
            tree_w = (1, 2)
        else:
            min_h, max_h = 1, 3
            gap_chance = 0.60
            gap_len = (2, 5)
            tree_w = (1, 2)

        max_h = max(min_h, min(max_h, self.H - 4))
        x = 0
        while x < self.W:
            if random.random() < gap_chance:
                x += random.randint(*gap_len)
                continue
            w = random.randint(*tree_w)
            if x + w > self.W:
                w = self.W - x
            if w < 1:
                break
            h = random.randint(min_h, max_h)
            self.trees.append(Tree(x, w, h))
            x += w

    def _gen_window(self):
        self.window = None
        occupied = set()
        for t in self.trees:
            for col in range(t.width):
                occupied.add(t.x_left + col)
        free = [x for x in range(3, max(4, self.W - 3)) if x not in occupied]
        if free and random.random() < 0.55:
            self.window = random.choice(free)

    def _gen_moon(self):
        if random.random() < 0.6:
            self.moon_x = random.randint(3, max(3, self.W - 4))
            self.moon_y = random.randint(1, max(2, self.H // 4))

    # ---------- шаг ----------
    def tick(self):
        self.t += 1
        self.ticks += 1
        self.scene_ticks += 1

        if self.scene_ticks >= self.scene_duration:
            self._regen_scene()

        # ветер
        self.wind_phase += self.wind_speed
        self.wind = math.sin(self.wind_phase) * self.wind_amp

        # порыв
        if self.gust > 0:
            self.gust *= 0.94
            if abs(self.gust) < 0.02:
                self.gust = 0.0
        else:
            self.gust_timer -= 1
            if self.gust_timer <= 0:
                self.gust = random.choice([-1, 1]) * random.uniform(0.6, 1.4)
                self.gust_timer = random.randint(200, 700)
                self.add_log("порыв ветра")
                for t in self.trees:
                    if t.snow > 0.15:
                        shake = random.uniform(0.15, 0.45) * abs(self.gust)
                        t.snow = max(0.0, t.snow - shake)

        # накопление снега
        for t in self.trees:
            t.snow += (1.0 - t.snow) * 0.003
            t.sparkle_phase += 0.05

        # walker
        if self.walker is None and random.random() < 0.0008:
            direction = random.choice([-1, 1])
            x = 0 if direction > 0 else self.W - 1
            self.walker = Walker(x, direction)
            self.add_log("кто-то идёт по снегу")

        if self.walker is not None:
            self.walker.tick()
            if self.walker.should_leave_track():
                tx = int(round(self.walker.x))
                if 0 <= tx < self.W:
                    self.tracks.append([tx, self.H - 1, 0])
            if not (-1 <= self.walker.x <= self.W):
                self.walker.alive = False
            if not self.walker.alive:
                self.walker = None

        # треки стареют
        for tr in self.tracks[:]:
            tr[2] += 1
            if tr[2] > 500:
                self.tracks.remove(tr)

        # окно мигает
        if self.window is not None:
            self.window_timer -= 1
            if self.window_timer <= 0:
                self.window_on = not self.window_on
                if self.window_on:
                    self.window_timer = random.randint(80, 300)
                else:
                    self.window_timer = random.randint(20, 100)

        # снежинки
        for f in self.flakes:
            f.tick(self.wind, self.gust)

        if random.random() < 0.006:
            self._ambient()

    def _ambient(self):
        pool = [
            "снежинки кружатся в воздухе",
            "тихая ночь",
            "воздух холодный и ясный",
            "ветки прогнулись под снегом",
            "всё стихло",
            "мороз крепчает",
            "слышно только своё дыхание",
            "снег ложится ровно",
            "где-то далеко — одинокий свет",
        ]
        self.add_log(random.choice(pool))

    # ---------- рендер ----------
    def _ground_y(self):
        if self.scene_type == "river":
            return self.H - 2
        return self.H - 1

    def draw(self, stdscr, oy, ox):
        gy = self._ground_y()

        # звёзды
        for (x, y) in self.stars:
            if x >= self.W or y >= self.H:
                continue
            if y >= gy - 4:
                continue
            safe_addstr(stdscr, oy + y, ox + x, '.',
                        cpair(7) | curses.A_DIM)

        # луна
        if self.moon_x is not None:
            mx, my = self.moon_x, self.moon_y
            glyph = '●' if self.moon_phase > 0.5 else '☾'
            safe_addstr(stdscr, oy + my, ox + mx, glyph,
                        cpair(3) | curses.A_BOLD)
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                xx, yy = mx + dx, my + dy
                if 0 <= xx < self.W and 0 < yy < self.H:
                    safe_addstr(stdscr, oy + yy, ox + xx, '·',
                                cpair(3) | curses.A_DIM)

        # деревья
        for t in self.trees:
            self._draw_tree(stdscr, oy, ox, t, gy)

        # земля / вода
        if self.scene_type == "river":
            # река — полоса воды внизу
            wave_chars = "~-~-~"
            offset = (self.ticks // 2) % 5
            for x in range(self.W):
                ch = wave_chars[(x + offset) % 5]
                attr = cpair(2) | curses.A_DIM
                safe_addstr(stdscr, oy + self.H - 1, ox + x, ch, attr)
            # подстилка реки — темнее
        # земля на gy
        for x in range(self.W):
            safe_addstr(stdscr, oy + gy, ox + x, '▁',
                        cpair(2) | curses.A_DIM)

        # окно
        if self.window is not None:
            x = self.window
            if self.window_on:
                attr = cpair(3) | curses.A_BOLD
                ch = '▪'
            else:
                attr = cpair(3) | curses.A_DIM
                ch = '·'
            safe_addstr(stdscr, oy + gy - 1, ox + x, ch, attr)

        # треки
        for tr in self.tracks:
            x, y, age = tr
            fade = max(0.0, 1.0 - age / 500.0)
            if fade > 0.7:
                attr = cpair(1)
            elif fade > 0.4:
                attr = cpair(5)
            else:
                attr = cpair(7) | curses.A_DIM
            ty = min(y, gy)
            safe_addstr(stdscr, oy + ty, ox + x, '·', attr)

        # walker
        if self.walker is not None:
            x = int(round(self.walker.x))
            if 0 <= x < self.W:
                safe_addstr(stdscr, oy + gy - 1, ox + x, '▪',
                            cpair(1) | curses.A_BOLD)

        # снежинки
        for f in self.flakes:
            x = int(round(f.x))
            y = int(round(f.y))
            if not (0 <= x < self.W and 0 <= y < self.H):
                continue
            if f.layer == 0:
                attr = cpair(2) | curses.A_DIM
            elif f.layer == 1:
                attr = cpair(5)
            else:
                attr = cpair(1) | curses.A_BOLD
            safe_addstr(stdscr, oy + y, ox + x, f.glyph, attr)

    def _draw_tree(self, stdscr, oy, ox, tree, base_y):
        center = (tree.width - 1) / 2.0
        snow = tree.snow

        for col in range(tree.width):
            x = tree.x_left + col
            if not (0 <= x < self.W):
                continue
            dist = abs(col - center)
            col_h = tree.height - int(dist * 2)
            if col_h <= 0:
                continue

            for i in range(col_h):
                y = base_y - i
                if y < 0:
                    continue
                top = col_h - 1

                if i == top:
                    glyph = '▲'
                    color = 1 if snow > 0.4 else 2
                    bold = True
                elif i >= top - 1:
                    glyph = '▓'
                    color = 1 if snow > 0.6 else 2
                    bold = False
                else:
                    glyph = '▒'
                    color = 1 if snow > 0.85 else 2
                    bold = False

                attr = cpair(color)
                if bold:
                    attr |= curses.A_BOLD

                # искры на очень снежных деревьях
                if snow > 0.9 and i == top and random.random() < 0.015:
                    glyph = '*'
                    attr = cpair(1) | curses.A_BOLD

                safe_addstr(stdscr, oy + y, ox + x, glyph, attr)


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

    scene = SnowScene(W, H)
    last = time.time()

    while True:
        now = time.time()
        dt = now - last
        last = now

        if not scene.paused:
            scene.acc += dt * scene.speed
            while scene.acc >= TICK:
                scene.tick()
                scene.acc -= TICK

        stdscr.erase()

        scene_name = SCENE_NAMES[scene.scene_type]
        to_change = max(0, scene.scene_duration - scene.scene_ticks)
        mins = to_change * TICK / 60.0
        header = (f" СНЕГОПАД · {scene_name} · "
                  f"смена через {mins:.1f} мин · снежинок: {len(scene.flakes)} ")
        safe_addstr(stdscr, 0, 0, header.ljust(sw - 1)[:sw - 1],
                    curses.A_BOLD | curses.A_REVERSE)

        try:
            stdscr.hline(1, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
            stdscr.hline(2 + H, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
        except curses.error:
            pass

        scene.draw(stdscr, oy=2, ox=2)

        log_y = 3 + H
        for i, text in enumerate(scene.log[-LOG_ROWS:]):
            line = "  " + text
            safe_addstr(stdscr, log_y + i, 2, line[:sw - 4],
                        cpair(7) | curses.A_DIM)

        footer = " Q выход · Space пауза · N новая ночь · +/− скорость "
        safe_addstr(stdscr, sh - 1, 0, footer.ljust(sw - 1)[:sw - 1],
                    curses.A_REVERSE)

        if scene.paused:
            safe_addstr(stdscr, sh - 2, 2, " ПАУЗА ",
                        curses.A_BOLD | curses.A_REVERSE)

        sp = f" {scene.speed:.1f}× "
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
            scene.paused = not scene.paused
        elif key in (ord('n'), ord('N')):
            scene = SnowScene(W, H)
        elif key in (ord('+'), ord('=')):
            scene.speed = min(10.0, scene.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            scene.speed = max(0.2, scene.speed / 1.5)

        time.sleep(0.04)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
