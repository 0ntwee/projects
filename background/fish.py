#!/usr/bin/env python3
"""
АКВАРИУМ — живой пейзаж в терминале.
Зависимостей нет: только стандартная библиотека Python 3.

Управление:
  Q        выход
  Space    пауза
  N        новый аквариум
  F        бросить корм
  + / -    скорость
"""
import curses
import random
import sys
import locale
import time
import math

locale.setlocale(locale.LC_ALL, "")

TICK = 0.12               # секунд на тик
HOURS_PER_TICK = 0.08
LOG_ROWS = 4

PLANT_KINDS = ['kelp', 'grass', 'bush', 'weed']

FISH_KINDS = {
    'guppy':  {'sizes': [1],    'color': 3, 'weight': 6},
    'neon':   {'sizes': [1],    'color': 5, 'weight': 5},
    'danio':  {'sizes': [1, 2], 'color': 6, 'weight': 4},
    'clown':  {'sizes': [2],    'color': 4, 'weight': 3},
    'angel':  {'sizes': [2, 3], 'color': 1, 'weight': 2},
    'gourami':{'sizes': [2],    'color': 2, 'weight': 2},
    'koi':    {'sizes': [3],    'color': 3, 'weight': 1},
}


# ──────────────────────────────────────────────
# ЦВЕТА
# ──────────────────────────────────────────────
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


# ──────────────────────────────────────────────
# СУЩНОСТИ
# ──────────────────────────────────────────────
class Fish:
    def __init__(self, x, y, kind, W, H):
        self.x = float(x)
        self.y = float(y)
        self.W, self.H = W, H
        self.kind = kind
        info = FISH_KINDS[kind]
        self.size = random.choice(info['sizes'])
        self.color = info['color']
        self.dir = random.choice([-1, 1])
        self.speed = random.uniform(0.6, 1.4) / self.size
        self.phase = random.uniform(0, 6.28)
        self.vdrift = random.uniform(-0.1, 0.1)
        self.energy = random.randint(300, 900)
        self.target_y = self.y

    def glyph_parts(self):
        s = self.size
        d = self.dir
        if d > 0:
            body = ">" * s
            head = ">"
        else:
            body = "<" * s
            head = "<"
        # хвост
        if d > 0:
            return "<" + body
        else:
            return body + ">"


class Plant:
    def __init__(self, x, base_y, kind, H):
        self.x = x
        self.base_y = base_y   # координата дна
        self.kind = kind
        self.max_h = random.randint(4, max(4, H - 4))
        self.height = random.randint(1, self.max_h)
        self.growth = random.uniform(0.02, 0.08)
        self.phase = random.uniform(0, 6.28)
        self.age = 0

    def tick(self):
        self.age += 1
        if self.height < self.max_h and random.random() < self.growth:
            self.height += 1

    def glyph_at(self, i, sway):
        """i — снизу вверх. sway — -1/0/1"""
        if self.kind == 'kelp':
            if i % 3 == 0:
                return '¥'
            return '│' if i % 2 == 0 else '|'
        if self.kind == 'grass':
            if sway > 0:
                return ')' if i % 2 == 0 else '/'
            if sway < 0:
                return '(' if i % 2 == 0 else '\\'
            return '|'
        if self.kind == 'bush':
            if i % 2 == 0:
                return '^' if i % 3 else '~'
            return '~'
        # weed
        if sway > 0:
            return '/' if i % 2 == 0 else ')'
        if sway < 0:
            return '\\' if i % 2 == 0 else '('
        return '|' if i % 2 == 0 else ':'


# ──────────────────────────────────────────────
# АКВАРИУМ
# ──────────────────────────────────────────────
class Aquarium:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.sand_rows = 2
        self.floor_y = H - self.sand_rows
        self.sand = self._gen_sand()
        self.plants = self._gen_plants()
        self.fish = self._gen_fish()
        self.bubbles = []
        self.food = []
        self.particles = []      # мелкая взвесь в воде
        self.hour = 12.0
        self.day = 1
        self.current = 0.0
        self.tick_count = 0
        self.log = []
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self._seed_particles(30)

    # ---------- генерация ----------
    def _gen_sand(self):
        rows = []
        for r in range(self.sand_rows):
            row = []
            for x in range(self.W):
                p = random.random()
                if p < 0.55:
                    row.append('.')
                elif p < 0.80:
                    row.append(',')
                elif p < 0.93:
                    row.append('`')
                else:
                    row.append('o')
            rows.append(row)
        return rows

    def _gen_plants(self):
        plants = []
        n = random.randint(4, 8)
        used_x = set()
        for _ in range(n):
            for _try in range(20):
                x = random.randint(0, self.W - 1)
                if all(abs(x - ux) >= 2 for ux in used_x):
                    break
            used_x.add(x)
            kind = random.choice(PLANT_KINDS)
            plants.append(Plant(x, self.floor_y - 1, kind, self.H))
        return plants

    def _gen_fish(self):
        fish = []
        n = random.randint(5, 9)
        kinds = list(FISH_KINDS.keys())
        weights = [FISH_KINDS[k]['weight'] for k in kinds]
        for _ in range(n):
            kind = random.choices(kinds, weights=weights)[0]
            x = random.randint(0, self.W - 1)
            y = random.randint(1, self.floor_y - 2)
            fish.append(Fish(x, y, kind, self.W, self.H))
        return fish

    def _seed_particles(self, n):
        for _ in range(n):
            self.particles.append([
                random.uniform(0, self.W - 1),
                random.uniform(1, self.floor_y - 1),
                random.uniform(-0.02, 0.02),
                random.uniform(-0.02, 0.02),
            ])

    # ---------- утилиты ----------
    def add_log(self, text):
        hh = int(self.hour)
        mm = int((self.hour - hh) * 60)
        self.log.append((hh, mm, text))
        if len(self.log) > 300:
            self.log = self.log[-300:]

    def is_night(self):
        return self.hour < 6 or self.hour >= 20

    # ---------- шаги симуляции ----------
    def tick(self):
        self.tick_count += 1

        # время
        self.hour += HOURS_PER_TICK
        while self.hour >= 24:
            self.hour -= 24
            self.day += 1
            self.add_log(f"— день {self.day} —")

        # течение: медленная синусоида
        self.current = math.sin(self.tick_count * 0.03)

        # растения
        for p in self.plants:
            p.tick()

        # пузыри
        self._tick_bubbles()

        # корм
        self._tick_food()

        # частицы взвеси
        for part in self.particles:
            part[0] += part[2] + self.current * 0.02
            part[1] += part[3]
            if part[0] < 0 or part[0] >= self.W:
                part[2] *= -1
                part[0] = max(0.1, min(self.W - 0.1, part[0]))
            if part[1] < 1 or part[1] >= self.floor_y - 1:
                part[3] *= -1
                part[1] = max(1, min(self.floor_y - 2, part[1]))

        # рыбы
        for f in self.fish[:]:
            self._tick_fish(f)
            f.energy -= 1
            if f.energy <= 0:
                self.add_log(f"{f.kind} уплыл в глубину")
                self.fish.remove(f)

        if random.random() < 0.008 and len(self.fish) < 12:
            self._spawn_fish()

        # случайные пузыри от дна
        if random.random() < 0.35:
            self._spawn_bubble()

        # ambient
        if random.random() < 0.04:
            self._ambient()

    def _tick_fish(self, f):
        # движение по x
        f.x += f.speed * f.dir * 0.5

        # лёгкий вертикальный дрейф
        f.y += f.vdrift * 0.3

        # иногда меняем вертикальный дрейф
        if random.random() < 0.02:
            f.vdrift = random.uniform(-0.15, 0.15)

        # иногда разворот
        if random.random() < 0.005:
            f.dir *= -1

        # иногда рыба поворачивает вверх/вниз (разворот по горизонтали)
        if random.random() < 0.003:
            f.dir *= -1

        # края
        if f.x < 0:
            f.x = 0
            f.dir = 1
        elif f.x > self.W - 1:
            f.x = self.W - 1
            f.dir = -1

        if f.y < 1:
            f.y = 1
            f.vdrift = abs(f.vdrift)
        elif f.y > self.floor_y - 1:
            f.y = self.floor_y - 2
            f.vdrift = -abs(f.vdrift)

        # корм?
        for food in self.food[:]:
            fx, fy = int(food[0]), int(food[1])
            if abs(fx - int(f.x)) <= 1 and abs(fy - int(f.y)) <= 1:
                self.food.remove(food)
                f.energy += 200
                self.add_log(f"{f.kind} съел корм")

    def _spawn_fish(self):
        kind = random.choice(list(FISH_KINDS.keys()))
        side = random.choice([0, self.W - 1])
        y = random.randint(1, self.floor_y - 2)
        f = Fish(side, y, kind, self.W, self.H)
        if side == 0:
            f.dir = 1
        else:
            f.dir = -1
        self.fish.append(f)
        self.add_log(f"в воду выпущен {kind}")

    def _spawn_bubble(self):
        x = random.randint(0, self.W - 1)
        y = self.floor_y - 1
        # иногда из-под растения
        for p in self.plants:
            if p.x == x:
                y = max(1, self.floor_y - 1 - p.height)
                break
        self.bubbles.append({
            'x': float(x),
            'y': float(y),
            'speed': random.uniform(0.25, 0.7),
            'size': random.choices(['o', '°', '.', '·'], weights=[2, 3, 5, 5])[0],
            'wobble': random.uniform(0, 6.28),
        })

    def _tick_bubbles(self):
        for b in self.bubbles[:]:
            b['y'] -= b['speed'] * 0.5
            b['wobble'] += 0.25
            b['x'] += math.sin(b['wobble']) * 0.15
            if b['y'] <= 0:
                self.bubbles.remove(b)
            if b['x'] < 0 or b['x'] >= self.W:
                b['x'] = max(0, min(self.W - 1, b['x']))

    def _tick_food(self):
        for food in self.food[:]:
            food[1] += 0.15
            food[0] += self.current * 0.05
            if food[1] >= self.floor_y:
                self.food.remove(food)

    def drop_food(self):
        for _ in range(random.randint(3, 6)):
            x = random.randint(2, self.W - 3)
            self.food.append([float(x), 1.0])
        self.add_log("брошен корм")

    def _ambient(self):
        night = self.is_night()
        if night:
            pool = [
                "тусклый свет на дне",
                "тени колышутся у камней",
                "слышно тихое гудение фильтра",
                "пузырьки идут ровной ниткой",
            ]
        else:
            pool = [
                "солнечные блики на песке",
                "вода чуть тёплая на ощупь",
                "растения тянутся вверх",
                "стайка мальков прошла вдоль стекла",
                "на стекле — капля конденсата",
            ]
        self.add_log(random.choice(pool))

    # ---------- рендер ----------
    def draw(self, stdscr):
        stdscr.erase()
        sh, sw = stdscr.getmaxyx()

        # координаты области аквариума
        ax = max(1, (sw - self.W) // 2)
        ay = 1
        night = self.is_night()
        dim = night

        # вода — фоновый символ "·" очень редко
        # лучше просто оставить пустоту, чтобы рыбы смотрелись чище
        # отрисуем только лёгкую "воду" на дне

        # свечение поверхности
        surface_chars = "~≈~≈~≈~≈"
        for x in range(self.W):
            ch = surface_chars[(x + self.tick_count // 3) % len(surface_chars)]
            attr = cpair(5) | curses.A_DIM
            try:
                stdscr.addstr(ay - 1 + 1, ax + x, ch, attr)
            except curses.error:
                pass

        # взвесь
        for part in self.particles:
            x = int(round(part[0]))
            y = int(round(part[1]))
            if 0 <= x < self.W and 1 <= y < self.floor_y:
                try:
                    stdscr.addstr(ay + y, ax + x, '·',
                                  cpair(7) | curses.A_DIM)
                except curses.error:
                    pass

        # растения (снизу вверх)
        for p in self.plants:
            for i in range(p.height):
                y = p.base_y - i
                if y < 1:
                    break
                sway = 0
                if i > p.height // 2:
                    if self.current > 0.3:
                        sway = 1
                    elif self.current < -0.3:
                        sway = -1
                g = p.glyph_at(i, sway)
                attr = cpair(2)
                if dim:
                    attr |= curses.A_DIM
                # цвет верхушки чуть ярче
                if i == p.height - 1:
                    attr |= curses.A_BOLD
                try:
                    stdscr.addstr(ay + y, ax + p.x, g, attr)
                except curses.error:
                    pass

        # песок
        for r in range(self.sand_rows):
            y = self.floor_y + r
            for x in range(self.W):
                ch = self.sand[r][x]
                if ch == '.':
                    attr = cpair(3) | curses.A_DIM
                elif ch == ',':
                    attr = cpair(3)
                elif ch == '`':
                    attr = cpair(3) | curses.A_DIM
                else:
                    attr = cpair(3) | curses.A_BOLD
                if dim:
                    attr |= curses.A_DIM
                try:
                    stdscr.addstr(ay + y, ax + x, ch, attr)
                except curses.error:
                    pass

        # корм
        for food in self.food:
            x = int(round(food[0]))
            y = int(round(food[1]))
            if 0 <= x < self.W and 0 <= y < self.H:
                try:
                    stdscr.addstr(ay + y, ax + x, '*',
                                  cpair(3) | curses.A_BOLD)
                except curses.error:
                    pass

        # пузыри
        for b in self.bubbles:
            x = int(round(b['x']))
            y = int(round(b['y']))
            if 0 <= x < self.W and 0 <= y < self.H:
                attr = cpair(5)
                if b['size'] in ('o', '°'):
                    attr |= curses.A_BOLD
                if dim:
                    attr |= curses.A_DIM
                try:
                    stdscr.addstr(ay + y, ax + x, b['size'], attr)
                except curses.error:
                    pass

        # рыбы
        for f in self.fish:
            parts = f.glyph_parts()
            base_x = int(round(f.x))
            base_y = int(round(f.y))
            for k, ch in enumerate(parts):
                x = base_x - k if f.dir > 0 else base_x + k
                if 0 <= x < self.W and 0 <= base_y < self.H:
                    attr = cpair(f.color) | curses.A_BOLD
                    if dim:
                        attr |= curses.A_DIM
                    try:
                        stdscr.addstr(ay + base_y, ax + x, ch, attr)
                    except curses.error:
                        pass

        # хедер
        hh = int(self.hour)
        mm = int((self.hour - hh) * 60)
        tod = "ночь" if night else ("утро" if self.hour < 12 else "день")
        header = (f" АКВАРИУМ · день {self.day} · {hh:02d}:{mm:02d} · "
                  f"{tod} · рыб: {len(self.fish)} ")
        try:
            stdscr.addstr(0, 0, header[:sw - 1].ljust(sw - 1),
                          curses.A_BOLD | curses.A_REVERSE)
        except curses.error:
            pass

        # разделитель
        sep_y = ay + self.H
        try:
            stdscr.hline(sep_y, 0, curses.ACS_HLINE, sw - 1, curses.A_DIM)
        except curses.error:
            pass

        # лента
        log_y = sep_y + 1
        visible = self.log[-LOG_ROWS:]
        for i, (lh, lm, text) in enumerate(visible):
            line = f"  {lh:02d}:{lm:02d}  {text}"
            try:
                stdscr.addstr(log_y + i, 2, line[:sw - 3], curses.A_DIM)
            except curses.error:
                pass

        # футер
        footer = " Q выход · Space пауза · N заново · F корм · +/− скорость "
        try:
            stdscr.addstr(sh - 1, 0, footer.ljust(sw - 1)[:sw - 1],
                          curses.A_REVERSE)
        except curses.error:
            pass

        if self.paused:
            try:
                stdscr.addstr(sh - 2, 1, " ПАУЗА ",
                              curses.A_BOLD | curses.A_REVERSE)
            except curses.error:
                pass

        sp = f" {self.speed:.1f}× "
        try:
            stdscr.addstr(sh - 2, max(1, sw - len(sp) - 1), sp, curses.A_DIM)
        except curses.error:
            pass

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
    if sh < 16 or sw < 40:
        try:
            stdscr.addstr(0, 0, "Нужен терминал хотя бы 40×16.")
        except curses.error:
            pass
        stdscr.refresh()
        stdscr.getch()
        return

    W = min(sw - 4, 100)
    H = max(8, sh - LOG_ROWS - 5)

    tank = Aquarium(W, H)
    last = time.time()

    while True:
        now = time.time()
        dt = now - last
        last = now

        if not tank.paused:
            tank.acc += dt * tank.speed
            while tank.acc >= TICK:
                tank.tick()
                tank.acc -= TICK

        tank.draw(stdscr)

        try:
            key = stdscr.getch()
        except curses.error:
            key = -1

        if key in (ord('q'), ord('Q')):
            break
        elif key == ord(' '):
            tank.paused = not tank.paused
        elif key in (ord('n'), ord('N')):
            tank = Aquarium(W, H)
        elif key in (ord('f'), ord('F')):
            tank.drop_food()
        elif key in (ord('+'), ord('=')):
            tank.speed = min(10.0, tank.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            tank.speed = max(0.1, tank.speed / 1.5)

        time.sleep(0.05)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
