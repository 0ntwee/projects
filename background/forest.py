#!/usr/bin/env python3
"""
ASCII-ЛЕС — живой пейзаж в терминале.
Зависимостей нет: только стандартная библиотека Python 3.

Ты просто смотришь. Лес живёт сам.

Управление:
  Q        выход
  Space    пауза
  N        новый лес
  + / -    скорость времени
"""
import curses
import random
import sys
import locale
import time

locale.setlocale(locale.LC_ALL, "")

TICK = 0.15            # секунд реального времени на один тик
HOURS_PER_TICK = 0.1   # 10 тиков = 1 игровой час
SEASON_DAYS = 3        # сколько игровых дней длится сезон
LOG_ROWS = 5           # сколько строк занимает лента событий

SEASONS = ["ВЕСНА", "ЛЕТО", "ОСЕНЬ", "ЗИМА"]

ANIMALS = {
    'fox':  {'glyph': 'f', 'color': 4, 'name': 'лиса',  'nocturnal': True},
    'hare': {'glyph': 'h', 'color': 1, 'name': 'заяц',  'nocturnal': False},
    'deer': {'glyph': 'd', 'color': 3, 'name': 'олень', 'nocturnal': False},
    'bird': {'glyph': 'v', 'color': 5, 'name': 'птица', 'nocturnal': False},
    'owl':  {'glyph': 'o', 'color': 3, 'name': 'сова',  'nocturnal': True},
    'wolf': {'glyph': 'w', 'color': 1, 'name': 'волк',  'nocturnal': True},
    'boar': {'glyph': 'b', 'color': 6, 'name': 'кабан', 'nocturnal': False},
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
class Tree:
    def __init__(self, x, y, kind, stage):
        self.x, self.y = x, y
        self.kind = kind    # 'conifer' | 'deciduous'
        self.stage = stage  # 0..4
        self.age = 0

    def glyph(self, season):
        if self.kind == 'conifer':
            return ['·', '↑', '▲', '♠', '†'][self.stage]
        if season == "ЗИМА" and self.stage >= 2:
            return ['·', '↑', 'Y', 'Y', '†'][self.stage]
        return ['·', '↑', '♣', '♦', '†'][self.stage]

    def color(self, season):
        if self.stage >= 4:
            return 1
        if self.kind == 'conifer':
            return 2
        if season == "ОСЕНЬ":
            return 3
        if season == "ЗИМА":
            return 1
        return 2


class Animal:
    def __init__(self, x, y, species):
        self.x, self.y = x, y
        self.species = species
        self.direction = random.choice([(0, 1), (0, -1), (1, 0), (-1, 0)])
        self.timer = random.randint(3, 10)
        self.energy = random.randint(150, 400)


# ──────────────────────────────────────────────
# ЛЕС
# ──────────────────────────────────────────────
class Forest:
    def __init__(self, w, h):
        self.W, self.H = w, h
        self.floor = self._gen_floor()
        self.trees = self._gen_trees()
        self.animals = []
        self.hour = 6.0
        self.day = 1
        self.weather = 'ясно'
        self.weather_timer = random.randint(40, 100)
        self.log = []
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        for _ in range(random.randint(3, 6)):
            self._spawn_animal(silent=True)

    # ---------- генерация ----------
    def season_idx(self):
        return ((self.day - 1) // SEASON_DAYS) % 4

    def season(self):
        return SEASONS[self.season_idx()]

    def _gen_floor(self):
        f = [['.' for _ in range(self.W)] for _ in range(self.H)]
        for _ in range(15):
            cx = random.randint(0, self.W - 1)
            cy = random.randint(0, self.H - 1)
            r = random.randint(2, 6)
            ch = random.choice([',', '"', '.'])
            for y in range(self.H):
                for x in range(self.W):
                    if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
                        f[y][x] = ch
        for _ in range(random.randint(0, 2)):
            cx = random.randint(6, max(7, self.W - 7))
            cy = random.randint(1, max(2, self.H - 2))
            r = random.randint(2, 4)
            for y in range(self.H):
                for x in range(self.W):
                    if (x - cx) ** 2 + (y - cy) ** 2 < r * r:
                        f[y][x] = '~'
        return f

    def _gen_trees(self):
        trees = []
        target = (self.W * self.H) // 35
        placed = 0
        attempts = 0
        while placed < target and attempts < target * 10:
            attempts += 1
            x = random.randint(0, self.W - 1)
            y = random.randint(0, self.H - 1)
            if self.floor[y][x] == '~':
                continue
            if any(t.x == x and t.y == y for t in trees):
                continue
            kind = random.choice(['conifer', 'deciduous'])
            stage = random.choices([1, 2, 3, 4], weights=[2, 5, 3, 1])[0]
            trees.append(Tree(x, y, kind, stage))
            placed += 1
        return trees

    def _spawn_animal(self, silent=False):
        s = self.season_idx()
        if s == 3 and random.random() < 0.5:
            return
        night = self.hour < 6 or self.hour >= 22
        pool = [k for k, v in ANIMALS.items() if v['nocturnal'] == night]
        if not pool:
            pool = list(ANIMALS.keys())
        species = random.choice(pool)
        x = random.choice([0, self.W - 1])
        y = random.randint(1, max(1, self.H - 2))
        self.animals.append(Animal(x, y, species))
        if not silent:
            self.add_log(f"{ANIMALS[species]['name']} вошёл в лес")

    # ---------- утилиты ----------
    def tree_at(self, x, y):
        for t in self.trees:
            if t.x == x and t.y == y:
                return t
        return None

    def blocked(self, x, y):
        if not (0 <= x < self.W and 0 <= y < self.H):
            return True
        t = self.tree_at(x, y)
        if t and t.stage >= 2:
            return True
        return False

    def add_log(self, text):
        hh = int(self.hour)
        mm = int((self.hour - hh) * 60)
        self.log.append((hh, mm, text))
        if len(self.log) > 400:
            self.log = self.log[-400:]

    # ---------- шаг симуляции ----------
    def tick(self):
        self.hour += HOURS_PER_TICK
        while self.hour >= 24:
            self.hour -= 24
            self.day += 1
            self.add_log(f"— наступил день {self.day} —")

        self.weather_timer -= 1
        if self.weather_timer <= 0:
            self._change_weather()

        if self.trees and random.random() < 0.03:
            t = random.choice(self.trees)
            if t.stage < 4:
                t.age += 1
                if t.age > random.randint(30, 80):
                    t.stage += 1
                    t.age = 0

        if random.random() < 0.005:
            self._try_sapling()

        for a in self.animals[:]:
            self._move_animal(a)
            a.energy -= 1
            if a.energy <= 0:
                self.add_log(f"{ANIMALS[a.species]['name']} ушёл вглубь леса")
                self.animals.remove(a)

        if random.random() < 0.01 and len(self.animals) < 8:
            self._spawn_animal()

        if random.random() < 0.04:
            self._ambient_event()

    def _change_weather(self):
        s = self.season()
        if s == "ЗИМА":
            options = ['ясно', 'облачно', 'снег', 'снег', 'туман']
        elif s in ("ВЕСНА", "ОСЕНЬ"):
            options = ['ясно', 'облачно', 'дождь', 'туман', 'облачно']
        else:
            options = ['ясно', 'ясно', 'облачно', 'дождь', 'гроза']
        new = random.choice(options)
        if new != self.weather:
            self.weather = new
            self.add_log(f"погода: {new}")
        self.weather_timer = random.randint(60, 180)

    def _try_sapling(self):
        for _ in range(10):
            x = random.randint(0, self.W - 1)
            y = random.randint(0, self.H - 1)
            if self.floor[y][x] == '~':
                continue
            if self.tree_at(x, y):
                continue
            near = sum(1 for t in self.trees
                       if abs(t.x - x) <= 2 and abs(t.y - y) <= 2)
            if near > 2:
                continue
            kind = random.choice(['conifer', 'deciduous'])
            self.trees.append(Tree(x, y, kind, 0))
            return

    def _move_animal(self, a):
        a.timer -= 1
        if a.timer <= 0:
            a.direction = random.choice(
                [(0, 1), (0, -1), (1, 0), (-1, 0), (0, 0)]
            )
            a.timer = random.randint(3, 12)
        dx, dy = a.direction
        nx, ny = a.x + dx, a.y + dy
        if 0 <= nx < self.W and 0 <= ny < self.H and not self.blocked(nx, ny):
            a.x, a.y = nx, ny

    def _ambient_event(self):
        s = self.season()
        events = {
            "ВЕСНА": ["птицы поют в кронах",
                      "где-то капает талая вода",
                      "ветер несёт запах земли",
                      "пролетела первая бабочка"],
            "ЛЕТО":  ["кузнечики стрекочут",
                      "воздух дрожит от жара",
                      "пчёлы гудят над поляной",
                      "листва шелестит"],
            "ОСЕНЬ": ["листья падают на землю",
                      "туман поднимается между стволами",
                      "пахнет грибами и сыростью",
                      "ветер гонит листву"],
            "ЗИМА":  ["снег скрипит под лапами",
                      "тишина, только ветер",
                      "иней лежит на ветках",
                      "где-то ухнула сова"],
        }
        pool = list(events[s])
        w = self.weather
        if w == 'дождь':
            pool += ["дождь стучит по листьям",
                     "капли скатываются с веток"]
        elif w == 'туман':
            pool += ["туман скрывает дальние деревья"]
        elif w == 'снег':
            pool += ["снежинки кружатся в воздухе"]
        self.add_log(random.choice(pool))

    # ---------- рендер ----------
    def draw(self, stdscr):
        stdscr.erase()
        sh, sw = stdscr.getmaxyx()

        hour = self.hour
        if 6 <= hour < 10:    time_name, dim = "утро", False
        elif 10 <= hour < 18: time_name, dim = "день", False
        elif 18 <= hour < 22: time_name, dim = "вечер", False
        else:                 time_name, dim = "ночь", True

        hh = int(hour)
        mm = int((hour - hh) * 60)
        header = (f" ЛЕС · день {self.day} · {hh:02d}:{mm:02d} · "
                  f"{self.season()} · {self.weather} · {time_name} ")
        try:
            stdscr.addstr(0, 0, header[:sw - 1].ljust(sw - 1),
                          curses.A_BOLD | curses.A_REVERSE)
        except curses.error:
            pass

        buf = [[('.', 2) for _ in range(self.W)] for _ in range(self.H)]
        winter = self.season() == "ЗИМА"

        for y in range(self.H):
            for x in range(self.W):
                ch = self.floor[y][x]
                if ch == '~':
                    buf[y][x] = ('~', 7)
                elif ch in '."':
                    buf[y][x] = (ch, 1 if winter else 2)
                elif ch == ',':
                    buf[y][x] = (ch, 1 if winter else 2)
                else:
                    buf[y][x] = (ch, 2)

        for t in self.trees:
            if 0 <= t.x < self.W and 0 <= t.y < self.H:
                buf[t.y][t.x] = (t.glyph(self.season()),
                                 t.color(self.season()))

        for a in self.animals:
            if 0 <= a.x < self.W and 0 <= a.y < self.H:
                info = ANIMALS[a.species]
                buf[a.y][a.x] = (info['glyph'], info['color'])

        oy = 1
        ox = max(1, (sw - self.W) // 2)
        for y in range(self.H):
            for x in range(self.W):
                ch, col = buf[y][x]
                attr = cpair(col)
                if dim:
                    attr |= curses.A_DIM
                try:
                    stdscr.addstr(oy + y, ox + x, ch, attr)
                except curses.error:
                    pass

        sep_y = oy + self.H
        try:
            stdscr.hline(sep_y, 0, curses.ACS_HLINE, sw - 1, curses.A_DIM)
        except curses.error:
            pass

        log_y = sep_y + 1
        visible = self.log[-LOG_ROWS:]
        for i, (lh, lm, text) in enumerate(visible):
            line = f"  {lh:02d}:{lm:02d}  {text}"
            try:
                stdscr.addstr(log_y + i, 2, line[:sw - 3], curses.A_DIM)
            except curses.error:
                pass

        footer = " Q выход · Space пауза · N новый лес · +/− скорость "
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

        speed = f" {self.speed:.1f}× "
        try:
            stdscr.addstr(sh - 2, max(1, sw - len(speed) - 1), speed,
                          curses.A_DIM)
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
    if sh < 16 or sw < 30:
        try:
            stdscr.addstr(0, 0, "Нужен терминал хотя бы 30×16.")
        except curses.error:
            pass
        stdscr.refresh()
        stdscr.getch()
        return

    W = min(sw - 4, 90)
    H = max(5, sh - LOG_ROWS - 4)

    forest = Forest(W, H)
    last = time.time()

    while True:
        now = time.time()
        dt = now - last
        last = now

        if not forest.paused:
            forest.acc += dt * forest.speed
            while forest.acc >= TICK:
                forest.tick()
                forest.acc -= TICK

        forest.draw(stdscr)

        try:
            key = stdscr.getch()
        except curses.error:
            key = -1

        if key in (ord('q'), ord('Q')):
            break
        elif key == ord(' '):
            forest.paused = not forest.paused
        elif key in (ord('n'), ord('N')):
            forest = Forest(W, H)
        elif key in (ord('+'), ord('=')):
            forest.speed = min(10.0, forest.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            forest.speed = max(0.1, forest.speed / 1.5)

        time.sleep(0.05)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
