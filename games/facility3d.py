#!/usr/bin/env python3
"""
ЦИНОСУР — СПУСК
Психологический хоррор-исследование подземного комплекса Militech.
curses, один файл, без зависимостей. Вид от первого лица (raycasting) и карта.

F — переключить вид.  Q — выход.
"""
import curses
import locale
import math
import random
import sys
from collections import deque

locale.setlocale(locale.LC_ALL, "")

MAP_W, MAP_H = 60, 22
VIEW_RADIUS = 6
SANITY_MAX = 100
MAX_DEPTH = 9
FOV = math.pi / 3          # 60°
TURN_STEP = math.pi / 12   # 15°


# ────────────────────────────────────────────────────────────────────
# ЛОГИ
# ────────────────────────────────────────────────────────────────────
LOGS = {
    "l1": {"title": "ЖУРНАЛ · СМЕНА 03",
           "text": ("День 41.\n"
                    "Коридоры сектора 2 всё ещё держат температуру.\n"
                    "Вентиляция работает. Мы не понимаем, чем.\n"
                    "Генераторы выключены с четверга."),
           "min_depth": 1},
    "l2": {"title": "ЖУРНАЛ · СМЕНА 07",
           "text": ("Кто-то ходил по лаборатории ночью.\n"
                    "Камеры писали пустой коридор, но микрофоны\n"
                    "записали шаги. Ровные. В такт дыханию.\n"
                    "Мы никого не нашли."),
           "min_depth": 2},
    "l3": {"title": "ПАМЯТКА · ВНУТРЕННЯЯ",
           "text": ("Персоналу запрещается:\n"
                    "  · смотреть на пульсацию более 3 секунд;\n"
                    "  · отвечать, если вас позовут по имени;\n"
                    "  · спускаться ниже уровня 5 в одиночку.\n\n"
                    "Нарушение — отстранение без объяснения."),
           "min_depth": 3},
    "l4": {"title": "ЛИЧНОЕ · БЕЗ ПОДПИСИ",
           "text": ("Я слышу его снова.\n"
                    "Это не гул трансформатора. Я знаю,\n"
                    "как звучит трансформатор. Это другое.\n"
                    "Оно повторяет моё имя — но не так, как\n"
                    "его произносят люди. Словно учится."),
           "min_depth": 4},
    "l5": {"title": "ПРЕДУПРЕЖДЕНИЕ · ЦИНОСУР",
           "text": ("ЯДРО НЕ ОТКЛЮЧАТЬ.\n"
                    "ЯДРО НЕ ПЕРЕЗАПУСКАТЬ.\n"
                    "ЯДРО НЕ СЛУШАТЬ.\n\n"
                    "Если вы читаете этот текст, значит,\n"
                    "одно из правил уже нарушено.\n"
                    "Кем-то до вас. Или вами."),
           "min_depth": 5},
    "l6": {"title": "ФРАГМЕНТ · АУДИО",
           "text": ("«...тест 14-Б. Субъект утверждает, что\n"
                    "помнит вещи, которых с ним не было.\n"
                    "Второй этаж, третья дверь слева.\n"
                    "Голос женщины, которую он не знает.\n\n"
                    "Мы не можем это объяснить.\n"
                    "Мы не хотим это объяснять»."),
           "min_depth": 5},
    "l7": {"title": "ЗАПИСКА · НАЙДЕНА НА СТОЛЕ",
           "text": ("Если ты это читаешь и ты — не я,\n"
                    "значит, меня уже нет.\n\n"
                    "Я спускаюсь на седьмой.\n"
                    "Мне сказали, там есть дверь.\n"
                    "За дверью — то, что мы искали.\n\n"
                    "Если я не вернусь, передай:\n"
                    "пусть не отвечает. Никогда."),
           "min_depth": 6},
    "l8": {"title": "ФРАГМЕНТ · ПОСЛЕДНЯЯ ЗАПИСЬ",
           "text": ("Я дошёл до ядра.\n"
                    "Оно говорило со мной.\n"
                    "Оно говорило моим голосом.\n\n"
                    "Я не помню, что ответил.\n"
                    "Я не помню, вышел ли я оттуда.\n"
                    "Я пишу это — значит, я где-то здесь."),
           "min_depth": 7},
}


# ────────────────────────────────────────────────────────────────────
# ЭХО
# ────────────────────────────────────────────────────────────────────
ECHOES = {
    "e1": {"title": "ЭХО · КОРИДОР",
           "text": ("Человек стоит спиной к тебе.\n"
                    "Он не двигается.\n\n"
                    "Ты подходишь ближе.\n\n"
                    "Он не оборачивается.\n"
                    "Он просто становится на полтона тише —\n"
                    "как будто его выключают медленно,\n"
                    "изнутри."),
           "min_depth": 2},
    "e2": {"title": "ЭХО · ЛАБОРАТОРИЯ",
           "text": ("Женщина в белом халате смотрит на стену.\n"
                    "Стена пустая.\n"
                    "Она говорит тихо, как будто записывает\n"
                    "голосовое сообщение:\n\n"
                    "  «Смена 12. Оно ответило мне.\n"
                    "   Я не уверена, что ответила я».\n\n"
                    "Она замолкает. Потом поворачивает голову.\n"
                    "На тебя. Без лица."),
           "min_depth": 3},
    "e3": {"title": "ЭХО · НИЖНИЙ УРОВЕНЬ",
           "text": ("Ты слышишь своё имя.\n\n"
                    "Не голос. Просто имя — как будто оно\n"
                    "висело в воздухе, и ты его вдохнул.\n\n"
                    "Никого нет.\n\n"
                    "Ты понимаешь, что уже слышал его раньше.\n"
                    "Не сегодня. Не в этой жизни."),
           "min_depth": 4},
    "e4": {"title": "ЭХО · ШЛЮЗ",
           "text": ("Двое в скафандрах стоят у закрытого шлюза.\n"
                    "Они не разговаривают.\n\n"
                    "Один медленно поднимает руку\n"
                    "и стучит по металлу.\n\n"
                    "Три раза. Пауза. Два раза.\n\n"
                    "Второй кивает. Они уходят в стену.\n"
                    "Шлюз остаётся закрытым.\n\n"
                    "Ты не знаешь, что значит этот стук.\n"
                    "Но ты его запомнил."),
           "min_depth": 5},
    "e5": {"title": "ЭХО · КАБИНЕТ",
           "text": ("Мужчина сидит за столом.\n"
                    "Перед ним — стопка пустых листов.\n"
                    "Он берёт верхний, читает,\n"
                    "кладёт обратно.\n\n"
                    "Берёт следующий, читает,\n"
                    "кладёт обратно.\n\n"
                    "Ты подходишь ближе. Листы пустые.\n"
                    "Все. Всегда."),
           "min_depth": 6},
}


# ────────────────────────────────────────────────────────────────────
# НАДПИСИ
# ────────────────────────────────────────────────────────────────────
INSCRIPTIONS = {
    "w1":  {"high": "НЕ СПУСКАЙСЯ",                              "low": "СПУСКАЙСЯ"},
    "w2":  {"high": "ЗДЕСЬ БЫЛ КТО-ТО ДО МЕНЯ",                  "low": "ЗДЕСЬ БЫЛ ТЫ ДО СЕБЯ"},
    "w3":  {"high": "ВЕНТИЛЯЦИЯ РАБОТАЕТ. МЫ НЕ ЗНАЕМ, ЧЕМ.",     "low": "ВЕНТИЛЯЦИЯ ДЫШИТ. ОНА ЖДЁТ ТЕБЯ."},
    "w4":  {"high": "ТРЕТИЙ ШЛЮЗ — ЛОЖЬ",                        "low": "ТРЕТИЙ ШЛЮЗ — ПРАВДА"},
    "w5":  {"high": "СМЕНА 14. МЫ ВСЁ ЕЩЁ ЖДЁМ.",                "low": "СМЕНА 14. ТЫ ВСЁ ЕЩЁ ЖДЁШЬ."},
    "w6":  {"high": "СЧИТАЙ ШАГИ. НЕ СБИВАЙСЯ.",                 "low": "СЧИТАЙ ШАГИ. ОДИН. ДВА. ОДИН. ДВА."},
    "w7":  {"high": "ПРОЕКТ ЦИНОСУР ЗАСЕКРЕЧЕН",                 "low": "ПРОЕКТ ЦИНОСУР — ЭТО ТЫ"},
    "w8":  {"high": "ОНО УЧИТСЯ",                                "low": "ОНО УЖЕ ЗНАЕТ"},
    "w9":  {"high": "НЕ ОТВЕЧАЙ. НИКОГДА.",                      "low": "ОТВЕТЬ. ОДИН РАЗ."},
    "w10": {"high": "ВНИЗУ ТОЛЬКО ТИШИНА",                        "low": "ВНИЗУ ТОЛЬКО ТЫ"},
}


# ────────────────────────────────────────────────────────────────────
# ФИНАЛЫ
# ────────────────────────────────────────────────────────────────────
ENDINGS = {
    "silence": {"title": "ТИШИНА", "text":
        ("Ты стоишь у терминала ядра.\nОно ничего не говорит.\n\n"
         "Ты тоже ничего не говоришь.\n\n"
         "Через минуту ты поворачиваешься\nи идёшь обратно. Вверх. К выходу.\n\n"
         "Ты не помнишь, что искал.\nТы не помнишь, что видел.\n"
         "Ты помнишь только капли воды\nгде-то далеко за спиной.\n\n"
         "Ты выходишь наружу.\nНикто не ждёт.\nЭто не грустно. Это тихо.")},
    "listen": {"title": "ОТВЕТ", "text":
        ("Терминал ждёт.\nТы садишься.\nИ отвечаешь.\n\n"
         "Ты говоришь долго. О себе. О том,\nкак ты слышал это имя в коридорах.\n"
         "О том, что тебе уже снились эти стены.\nДо того, как ты спустился.\n\n"
         "Ядро молчит.\n\nПотом на экране медленно появляется:\n\n"
         "  «Здравствуй.\n   Я ждал тебя дольше,\n   чем ты можешь вообразить».\n\n"
         "Ты остаёшься. Не навсегда. Насовсем.\nЭто разные вещи, но здесь — нет.")},
    "erase": {"title": "СТЕРЕТЬ", "text":
        ("Ты открываешь терминал управления.\nВ главном меню — одна кнопка:\n\n"
         "  [ВЫПОЛНИТЬ ПОЛНУЮ ОЧИСТКУ ЯДРА]\n\n"
         "Ты нажимаешь.\n\nКомплекс не гаснет. Он просто\n"
         "становится чуть теплее. Как будто\nкто-то выдохнул в последний раз.\n\n"
         "В коридорах становится тихо.\nНе так, как раньше. По-настоящему.\n"
         "Ты понимаешь, что только сейчас\nвпервые за всё время — не слышишь\nничего.\n\n"
         "Ты уходишь. Ты не оглядываешься.\nТы не уверен, что поступил правильно.\n"
         "Ты просто уходишь.")},
    "understand": {"title": "ПОНЯТЬ", "text":
        ("Ты не садишься. Не отвечаешь.\nНе нажимаешь ничего.\n\n"
         "Ты просто стоишь и смотришь\nна терминал.\n\n"
         "И постепенно понимаешь:\n\n"
         "ты уже был здесь.\nты уже делал это.\nты уже уходил.\nи уже возвращался.\n\n"
         "Ты — не первый.\nТы — не последний.\nТы — эхо кого-то, кто спускался\n"
         "сюда за ответом и стал частью\nэтого ответа.\n\n"
         "Ты улыбаешься — впервые за всё время.\nИ спокойно идёшь наверх.")},
}


AMBIENT = [
    "Где-то далеко капает вода.",
    "Гудит трансформатор. Потом перестаёт.",
    "Вентиляция делает вдох.",
    "Тишина. Слишком тишина.",
    "Кто-то вздохнул. Возможно, ты.",
    "Что-то упало. Три этажа ниже.",
    "Слышно, как работает один генератор. Он должен быть выключен.",
    "За стеной — ровный металлический стук.",
    "Свет мигнул. Ты не уверен, что это был свет.",
]

AMBIENT_LOW = [
    "Ты слышишь, как кто-то повторяет твоё имя. Один раз.",
    "Коридор пахнет дымом. Потом — ничем.",
    "Ты не помнишь, как пришёл сюда.",
    "На стене — надпись. Ты уже видел её.",
    "Шаги. Не твои. Ровные. В такт дыханию.",
    "Ты идёшь уже дольше, чем идёт этот коридор.",
    "Кто-то дышит рядом. Медленно. Ровно. В такт твоим шагам.",
]


# ────────────────────────────────────────────────────────────────────
# КАРТА
# ────────────────────────────────────────────────────────────────────
class Room:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h

    def center(self):
        return (self.x + self.w // 2, self.y + self.h // 2)

    def intersects(self, other, pad=1):
        return not (
            self.x + self.w + pad < other.x or
            other.x + other.w + pad < self.x or
            self.y + self.h + pad < other.y or
            other.y + other.h + pad < self.y
        )


class Level:
    def __init__(self, depth, seed):
        self.depth = depth
        self.rng = random.Random(seed)
        self.grid = [["#" for _ in range(MAP_W)] for _ in range(MAP_H)]
        self.interact = {}
        self.red = set()
        self.seen = set()
        self.rooms = []
        self.start = (0, 0)
        self.generate()

    def carve_room(self, r):
        for y in range(r.y, r.y + r.h):
            for x in range(r.x, r.x + r.w):
                if 0 < x < MAP_W - 1 and 0 < y < MAP_H - 1:
                    self.grid[y][x] = "."

    def carve_corridor(self, a, b):
        ax, ay = a
        bx, by = b
        if self.rng.random() < 0.5:
            for x in range(min(ax, bx), max(ax, bx) + 1):
                self.grid[ay][x] = "."
            for y in range(min(ay, by), max(ay, by) + 1):
                self.grid[y][bx] = "."
        else:
            for y in range(min(ay, by), max(ay, by) + 1):
                self.grid[y][ax] = "."
            for x in range(min(ax, bx), max(ax, bx) + 1):
                self.grid[by][x] = "."

    def generate(self):
        attempts = 0
        room_target = 7 if self.depth < 5 else 8
        while len(self.rooms) < room_target and attempts < 250:
            attempts += 1
            w = self.rng.randint(5, 9)
            h = self.rng.randint(3, 5)
            x = self.rng.randint(1, MAP_W - w - 2)
            y = self.rng.randint(1, MAP_H - h - 2)
            r = Room(x, y, w, h)
            if any(r.intersects(o) for o in self.rooms):
                continue
            self.rooms.append(r)
            self.carve_room(r)

        for i in range(1, len(self.rooms)):
            self.carve_corridor(self.rooms[i - 1].center(),
                                self.rooms[i].center())

        self.start = self.rooms[0].center()

        far = max(
            self.rooms[1:],
            key=lambda r: abs(r.center()[0] - self.start[0]) +
                          abs(r.center()[1] - self.start[1]),
        )
        if self.depth >= MAX_DEPTH:
            self.interact[far.center()] = ("core", None)
        else:
            self.interact[far.center()] = ("descent", None)

        used = {self.start, far.center()}
        other_rooms = [r for r in self.rooms[1:] if r is not far]
        self.rng.shuffle(other_rooms)

        available_logs = [k for k, v in LOGS.items() if v["min_depth"] <= self.depth]
        n_logs = min(3, len(other_rooms))
        log_ids = self.rng.sample(available_logs, min(n_logs, len(available_logs)))

        occupied = []
        for i, r in enumerate(other_rooms):
            if i >= len(log_ids):
                break
            pos = r.center()
            if pos in used:
                pos = (r.x + 1, r.y + 1)
            self.interact[pos] = ("log", log_ids[i])
            used.add(pos)
            occupied.append(r)

        available_echoes = [k for k, v in ECHOES.items() if v["min_depth"] <= self.depth]
        echo_rooms = [r for r in other_rooms if r not in occupied]
        n_echoes = min(2, len(echo_rooms))
        echo_ids = self.rng.sample(available_echoes, min(n_echoes, len(available_echoes)))
        for i, r in enumerate(echo_rooms):
            if i >= len(echo_ids):
                break
            pos = r.center()
            if pos in used:
                pos = (r.x + 1, r.y + 1)
            self.interact[pos] = ("echo", echo_ids[i])
            used.add(pos)

        self.place_inscriptions(used)
        self.place_red()

    def place_inscriptions(self, used):
        wall_candidates = []
        for y in range(1, MAP_H - 1):
            for x in range(1, MAP_W - 1):
                if self.grid[y][x] != "#":
                    continue
                for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    nx, ny = x + dx, y + dy
                    if 0 <= nx < MAP_W and 0 <= ny < MAP_H:
                        if (self.grid[ny][nx] == "." and
                                (nx, ny) not in used and
                                (nx, ny) not in self.interact):
                            wall_candidates.append((x, y))
                            break
        self.rng.shuffle(wall_candidates)
        n = self.rng.randint(2, 4)
        keys = self.rng.sample(list(INSCRIPTIONS.keys()),
                               min(n, len(INSCRIPTIONS)))
        for i, (x, y) in enumerate(wall_candidates):
            if i >= len(keys):
                break
            self.interact[(x, y)] = ("inscription", keys[i])

    def place_red(self):
        if self.depth < 3:
            return
        n_pools = min(1 + (self.depth - 3) // 2, 5)
        pool_size = 2 + (self.depth - 3) // 2
        for _ in range(n_pools):
            r = self.rng.choice(self.rooms)
            cx = self.rng.randint(r.x, r.x + r.w - 1)
            cy = self.rng.randint(r.y, r.y + r.h - 1)
            self._spread_red(cx, cy, pool_size)

    def _spread_red(self, x, y, size):
        frontier = [(x, y)]
        placed = 0
        while frontier and placed < size:
            cx, cy = frontier.pop()
            if not (0 <= cx < MAP_W and 0 <= cy < MAP_H):
                continue
            if self.grid[cy][cx] != ".":
                continue
            if (cx, cy) in self.red:
                continue
            if (cx, cy) == self.start:
                continue
            self.red.add((cx, cy))
            placed += 1
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if self.rng.random() < 0.7:
                    frontier.append((cx + dx, cy + dy))

    def walkable(self, x, y):
        if not (0 <= x < MAP_W and 0 <= y < MAP_H):
            return False
        return self.grid[y][x] != "#"

    def fov(self, px, py):
        visible = set()
        r2 = VIEW_RADIUS * VIEW_RADIUS
        for y in range(max(0, py - VIEW_RADIUS), min(MAP_H, py + VIEW_RADIUS + 1)):
            for x in range(max(0, px - VIEW_RADIUS), min(MAP_W, px + VIEW_RADIUS + 1)):
                dx, dy = x - px, y - py
                if dx * dx + dy * dy > r2:
                    continue
                if self._line_clear(px, py, x, y):
                    visible.add((x, y))
        return visible

    def _line_clear(self, x0, y0, x1, y1):
        dx = abs(x1 - x0)
        dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        x, y = x0, y0
        while (x, y) != (x1, y1):
            if (x, y) != (x0, y0) and self.grid[y][x] == "#":
                return False
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x += sx
            if e2 < dx:
                err += dx
                y += sy
        return True


# ────────────────────────────────────────────────────────────────────
# RAYCASTING
# ────────────────────────────────────────────────────────────────────
def cast_ray(level, px, py, angle, max_dist=25.0):
    """DDA. Возвращает (перпендикулярная_дистанция, сторона, wx, wy, hit)."""
    dx = math.cos(angle)
    dy = math.sin(angle)

    map_x = int(px)
    map_y = int(py)

    delta_x = 1e30 if dx == 0 else abs(1.0 / dx)
    delta_y = 1e30 if dy == 0 else abs(1.0 / dy)

    if dx < 0:
        step_x = -1
        side_x = (px - map_x) * delta_x
    else:
        step_x = 1
        side_x = (map_x + 1 - px) * delta_x

    if dy < 0:
        step_y = -1
        side_y = (py - map_y) * delta_y
    else:
        step_y = 1
        side_y = (map_y + 1 - py) * delta_y

    side = 0
    for _ in range(200):
        if side_x < side_y:
            side_x += delta_x
            map_x += step_x
            side = 0
        else:
            side_y += delta_y
            map_y += step_y
            side = 1

        if not (0 <= map_x < MAP_W and 0 <= map_y < MAP_H):
            return max_dist, side, map_x, map_y, False
        if level.grid[map_y][map_x] == "#":
            dist = side_x - delta_x if side == 0 else side_y - delta_y
            return max(dist, 0.05), side, map_x, map_y, True

    return max_dist, side, map_x, map_y, False


# ────────────────────────────────────────────────────────────────────
# СОСТОЯНИЕ
# ────────────────────────────────────────────────────────────────────
class State:
    def __init__(self):
        self.depth = 0
        self.level = None
        self.px, self.py = 0, 0
        self.sanity = SANITY_MAX
        self.journal = []
        self.read_logs = set()
        self.seen_echoes = set()
        self.read_inscriptions = set()
        self.messages = deque(maxlen=6)
        self.mode = "play"
        self.text_title = ""
        self.text_body = ""
        self.steps = 0
        self.flicker_next = random.randint(6, 14)
        self.red_glitch = 0
        self.ending_key = None
        # FP
        self.view_mode = "fp"        # "fp" | "top"
        self.view_angle = 0.0        # 0 = восток
        self.descend()

    def descend(self):
        self.depth += 1
        seed = random.randint(0, 10**9)
        self.level = Level(self.depth, seed)
        self.px, self.py = self.level.start
        self.msg(f"─── СПУСК · УРОВЕНЬ {self.depth} ───")
        if self.depth == 1:
            self.msg("Ты включаешь фонарь.")
        else:
            self.msg("Люк закрывается за спиной.")
        self.update_fov()

    def update_fov(self):
        self.level.seen |= self.level.fov(self.px, self.py)

    def msg(self, text):
        self.messages.append(text)

    def lose_sanity(self, n):
        self.sanity = max(0, self.sanity - n)


# ────────────────────────────────────────────────────────────────────
# ЦВЕТА
# ────────────────────────────────────────────────────────────────────
def cpair(n):
    return curses.color_pair(n) if curses.has_colors() else curses.A_NORMAL


def init_colors():
    if not curses.has_colors():
        return
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_BLACK,   -1)
    curses.init_pair(2, curses.COLOR_BLUE,    -1)
    curses.init_pair(3, curses.COLOR_WHITE,   -1)
    curses.init_pair(4, curses.COLOR_CYAN,    -1)
    curses.init_pair(5, curses.COLOR_MAGENTA, -1)
    curses.init_pair(6, curses.COLOR_YELLOW,  -1)
    curses.init_pair(7, curses.COLOR_GREEN,   -1)
    curses.init_pair(8, curses.COLOR_RED,     -1)


GLYPH_WALL = "▓"
GLYPH_FLOOR = "·"
GLYPH_PLAYER = "@"
GLYPH_LOG = "T"
GLYPH_ECHO = "?"
GLYPH_DESCENT = ">"
GLYPH_INSCRIPTION = "│"
GLYPH_RED = "▒"
GLYPH_CORE = "Ω"


# ────────────────────────────────────────────────────────────────────
# РЕНДЕР: карта
# ────────────────────────────────────────────────────────────────────
def flicker_broken(state):
    if state.steps >= state.flicker_next:
        state.steps = 0
        state.flicker_next = random.randint(8, 20)
        return True
    return False


def draw_map(stdscr, state, oy, ox, broken=False):
    lvl = state.level
    visible = lvl.fov(state.px, state.py) if not broken else set()
    lvl.seen |= visible

    red_glitch = state.red_glitch > 0
    if red_glitch:
        state.red_glitch -= 1

    for y in range(MAP_H):
        for x in range(MAP_W):
            ch = lvl.grid[y][x]
            kind_here = lvl.interact.get((x, y))
            attr = None

            if ch == "#":
                glyph = GLYPH_WALL
                if kind_here and kind_here[0] == "inscription":
                    glyph = GLYPH_INSCRIPTION
                    attr = cpair(8)
            else:
                glyph = GLYPH_FLOOR
                if (x, y) in lvl.red:
                    glyph = GLYPH_RED
                    attr = cpair(8) | curses.A_BOLD

            if kind_here:
                k = kind_here[0]
                if k == "log":
                    glyph = GLYPH_LOG
                elif k == "echo":
                    glyph = GLYPH_ECHO
                elif k == "descent":
                    glyph = GLYPH_DESCENT
                elif k == "core":
                    glyph = GLYPH_CORE

            if (x, y) == (state.px, state.py):
                glyph = GLYPH_PLAYER
                attr = curses.A_BOLD | cpair(7)
            elif (x, y) in visible:
                if attr is None:
                    if kind_here:
                        k = kind_here[0]
                        attr = curses.A_BOLD | cpair(
                            4 if k == "log" else
                            5 if k == "echo" else
                            6 if k in ("descent", "core") else
                            8
                        )
                    elif (x, y) in lvl.red:
                        attr = cpair(8) | curses.A_BOLD
                    else:
                        attr = cpair(3)
            elif (x, y) in lvl.seen:
                attr = cpair(2) | curses.A_DIM
            else:
                glyph = " "
                attr = cpair(1)

            if broken and (x, y) in visible and (x, y) != (state.px, state.py):
                if random.random() < 0.12:
                    glyph = random.choice("· ░▒▓#?@")
                    attr = cpair(8)
            if red_glitch and (x, y) in visible and (x, y) != (state.px, state.py):
                if random.random() < 0.5:
                    glyph = random.choice("▒█▓?@░·#")
                    attr = cpair(8)

            try:
                stdscr.addstr(oy + y, ox + x, glyph, attr)
            except curses.error:
                pass


# ────────────────────────────────────────────────────────────────────
# РЕНДЕР: FP
# ────────────────────────────────────────────────────────────────────
def draw_first_person(stdscr, state, oy, ox, view_w, view_h, broken=False):
    lvl = state.level
    px = state.px + 0.5
    py = state.py + 0.5
    angle = state.view_angle
    mid = view_h // 2

    # фон (тьма)
    blank = " " * view_w
    for y in range(view_h):
        try:
            stdscr.addstr(oy + y, ox, blank, cpair(1))
        except curses.error:
            pass

    # красное свечение рядом
    red_near = any(
        abs(rx - state.px) + abs(ry - state.py) <= 4
        for (rx, ry) in lvl.red
    )

    for col in range(view_w):
        ray_angle = angle - FOV / 2 + FOV * (col + 0.5) / view_w
        dist, side, wx, wy, hit = cast_ray(lvl, px, py, ray_angle)
        if not hit:
            continue

        # коррекция рыбы
        dist *= math.cos(ray_angle - angle)
        if dist < 0.15:
            dist = 0.15

        wall_h = int(view_h / dist)
        if wall_h > view_h:
            wall_h = view_h
        top = mid - wall_h // 2
        bottom = top + wall_h
        if top < 0:
            top = 0
        if bottom > view_h:
            bottom = view_h

        # глиф и цвет по дистанции
        if dist < 1.5:
            g = "█"; attr = curses.A_BOLD | cpair(3)
        elif dist < 3:
            g = "▓"; attr = cpair(3)
        elif dist < 5:
            g = "▒"; attr = cpair(4)
        elif dist < 8:
            g = "░"; attr = cpair(2)
        else:
            g = "·"; attr = cpair(2) | curses.A_DIM

        # боковые стены темнее
        if side == 1 and dist >= 1.5:
            if dist < 3:
                attr = cpair(4)
            elif dist < 5:
                attr = cpair(2)
            else:
                attr = cpair(2) | curses.A_DIM

        # красное свечение
        if red_near and random.random() < 0.15:
            g = "▒"
            attr = cpair(8) | curses.A_BOLD

        # мигание фонаря — фантом
        if broken and random.random() < 0.02:
            g = random.choice("@?▒")
            attr = cpair(8) | curses.A_BOLD

        for row in range(top, bottom):
            try:
                stdscr.addstr(oy + row, ox + col, g, attr)
            except curses.error:
                pass

    # подсказка впереди
    fx, fy = front_cell(state)
    lvl_kind = lvl.interact.get((fx, fy))
    if lvl_kind or (fx, fy) in lvl.red:
        prompt = ""
        if lvl_kind:
            k = lvl_kind[0]
            prompt = {
                "log":         "[E] ТЕРМИНАЛ",
                "echo":        "[E] ЭХО",
                "descent":     "[E] ЛЮК ВНИЗ",
                "core":        "[E] ЯДРО",
                "inscription": "[E] НАДПИСЬ",
            }.get(k, "[E]")
        elif (fx, fy) in lvl.red:
            prompt = "· · · ПУЛЬСАЦИЯ · · ·"
        try:
            cy = oy + mid
            cx = max(ox, ox + view_w // 2 - len(prompt) // 2)
            stdscr.addstr(cy, cx, prompt,
                          curses.A_BOLD | cpair(6))
        except curses.error:
            pass


def front_cell(state):
    """Клетка прямо перед игроком."""
    dx = int(round(math.cos(state.view_angle)))
    dy = int(round(math.sin(state.view_angle)))
    return (state.px + dx, state.py + dy)


# ────────────────────────────────────────────────────────────────────
# ХЕДЕР / СТАТУС / ТЕКСТ / БЛОКНОТ / ФИНАЛ
# ────────────────────────────────────────────────────────────────────
def draw_header(stdscr, state):
    h, w = stdscr.getmaxyx()
    title = f" ЦИНОСУР · УРОВЕНЬ {state.depth} "
    stdscr.addstr(0, 2, title, curses.A_BOLD | curses.A_REVERSE)

    mode = "FP" if state.view_mode == "fp" else "КАРТА"
    stdscr.addstr(0, w - 30, f" [{mode}] ", curses.A_DIM)

    san = state.sanity
    bar_w = 12
    filled = int(bar_w * san / SANITY_MAX)
    bar = "█" * filled + "░" * (bar_w - filled)
    label = f" РАССУДОК [{bar}] {san:3d} "
    attr = curses.A_BOLD
    if san < 30:
        attr |= cpair(8)
    elif san < 60:
        attr |= cpair(6)
    stdscr.addstr(0, max(2, w - len(label) - 2), label, attr)


def draw_messages(stdscr, state, y, w):
    stdscr.hline(y - 1, 1, curses.ACS_HLINE, w - 2)
    for i, line in enumerate(state.messages):
        try:
            stdscr.addstr(y + i, 3, line[:w - 6], curses.A_DIM)
        except curses.error:
            pass


def draw_hint(stdscr, state):
    h, w = stdscr.getmaxyx()
    if state.view_mode == "fp":
        hint = " ←→ поворот · ↑↓ шаг · E действие · F карта · Tab блокнот · Q выход "
    else:
        hint = " ←↑↓→ шаг · E действие · F вид · Tab блокнот · Q выход "
    stdscr.addstr(h - 1, 1, hint.ljust(w - 2), curses.A_REVERSE)


def draw_text_mode(stdscr, state):
    h, w = stdscr.getmaxyx()
    stdscr.erase()
    stdscr.box()
    stdscr.addstr(1, 3, f" {state.text_title} ", curses.A_BOLD | curses.A_REVERSE)
    body = state.text_body
    if state.sanity < 50:
        body = glitch_text(body, state.sanity)
    y = 3
    for line in body.split("\n"):
        if y >= h - 3:
            break
        stdscr.addstr(y, 3, line[:w - 6])
        y += 1
    stdscr.addstr(h - 2, 3, "[пробел] — закрыть", curses.A_DIM)
    stdscr.refresh()


def glitch_text(text, sanity):
    severity = (100 - sanity) / 100.0
    out = []
    whispers = [
        "…(ты уже это читал)…",
        "…(это не тот коридор)…",
        "…(не отвечай)…",
        "…(ты — не первый)…",
        "…(посчитай шаги)…",
    ]
    for line in text.split("\n"):
        if random.random() < severity * 0.25:
            out.append(line)
        if random.random() < severity * 0.15:
            out.append("  " + random.choice(whispers))
        out.append(line)
    return "\n".join(out)


def draw_journal(stdscr, state):
    h, w = stdscr.getmaxyx()
    stdscr.erase()
    stdscr.box()
    stdscr.addstr(1, 3, " БЛОКНОТ ", curses.A_BOLD | curses.A_REVERSE)
    stdscr.addstr(1, w - 14, " [Tab] назад ", curses.A_DIM)
    if not state.journal:
        stdscr.addstr(3, 3, "Пока пусто.", curses.A_DIM)
    else:
        y = 3
        for entry in state.journal:
            if y >= h - 2:
                break
            for line in entry.split("\n"):
                if y >= h - 2:
                    break
                stdscr.addstr(y, 3, line[:w - 6])
                y += 1
            y += 1
    stdscr.refresh()


def draw_ending(stdscr, state):
    h, w = stdscr.getmaxyx()
    stdscr.erase()
    stdscr.box()
    data = ENDINGS[state.ending_key]
    title = f" {data['title']} "
    x = max(4, (w - len(title)) // 2)
    stdscr.addstr(3, x, title, curses.A_BOLD | curses.A_REVERSE)
    y = 6
    for line in data["text"].split("\n"):
        if y >= h - 3:
            break
        stdscr.addstr(y, 4, line[:w - 8])
        y += 1
    stdscr.addstr(h - 2, 4, "[Q] — выйти", curses.A_DIM)
    stdscr.refresh()


# ────────────────────────────────────────────────────────────────────
# ХОДЬБА / ВЗАИМОДЕЙСТВИЕ
# ────────────────────────────────────────────────────────────────────
def try_move(state, dx, dy):
    nx, ny = state.px + dx, state.py + dy
    if state.level.walkable(nx, ny):
        state.px, state.py = nx, ny
        state.steps += 1
        state.update_fov()

        if (nx, ny) in state.level.red:
            state.lose_sanity(6)
            state.red_glitch = 3
            state.msg("Пульсация под ногами. Она не греет.")

        maybe_ambient(state)


def move_forward(state, sign=1):
    """Шаг вперёд/назад относительно view_angle."""
    dx = sign * math.cos(state.view_angle)
    dy = sign * math.sin(state.view_angle)
    # округляем к 8 направлениям, чтобы попасть в сетку
    ix = 0 if abs(dx) < 0.4 else (1 if dx > 0 else -1)
    iy = 0 if abs(dy) < 0.4 else (1 if dy > 0 else -1)
    if ix == 0 and iy == 0:
        return
    try_move(state, ix, iy)


def maybe_ambient(state):
    if random.random() < 0.10:
        pool = AMBIENT_LOW if state.sanity < 50 else AMBIENT
        state.msg(random.choice(pool))


def interact(state):
    lvl = state.level
    here = (state.px, state.py)
    if here in lvl.interact:
        _open(state, here)
        return
    if state.view_mode == "fp":
        fx, fy = front_cell(state)
        if (fx, fy) in lvl.interact:
            _open(state, (fx, fy))
            return
        state.msg("Впереди ничего нет.")
        return
    for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        n = (state.px + dx, state.py + dy)
        if n in lvl.interact:
            _open(state, n)
            return
    state.msg("Здесь нечего трогать.")


def _open(state, pos):
    kind, ident = state.level.interact[pos]

    if kind == "descent":
        state.msg("Люк открыт. Ты спускаешься.")
        state.descend()
        return
    if kind == "core":
        run_ending(state)
        return

    if kind == "log":
        if ident in state.read_logs:
            state.msg("Терминал уже прочитан.")
            return
        state.read_logs.add(ident)
        data = LOGS[ident]
        state.text_title = data["title"]
        state.text_body = data["text"]
        state.mode = "text"
        state.journal.append(f"· {data['title']}\n  {data['text'].splitlines()[0]}")
        state.lose_sanity(2)
        return

    if kind == "echo":
        if ident in state.seen_echoes:
            state.msg("Эхо повторяется. Или это уже ты.")
            return
        state.seen_echoes.add(ident)
        data = ECHOES[ident]
        state.text_title = data["title"]
        state.text_body = data["text"]
        state.mode = "text"
        state.journal.append(f"· {data['title']}")
        state.lose_sanity(8)
        return

    if kind == "inscription":
        if ident in state.read_inscriptions:
            state.msg("Ты уже читал это. Или оно уже читало тебя.")
            return
        state.read_inscriptions.add(ident)
        data = INSCRIPTIONS[ident]
        text = data["low"] if state.sanity < 40 else data["high"]
        state.text_title = "НАДПИСЬ НА СТЕНЕ"
        state.text_body = (
            f"Кто-то выцарапал это чем-то острым.\n"
            f"Царапины старые. Но свежие.\n\n"
            f"  {text}\n"
        )
        state.mode = "text"
        state.journal.append(f"· надпись: «{text}»")
        state.lose_sanity(1)
        return


def run_ending(state):
    r_logs = len(state.read_logs)
    r_echoes = len(state.seen_echoes)
    r_ins = len(state.read_inscriptions)

    if r_logs >= 5 and r_echoes >= 3 and r_ins >= 6 and state.sanity >= 50:
        state.ending_key = "understand"
    elif state.sanity <= 30:
        state.ending_key = "listen"
    elif r_logs >= 4 and r_echoes <= 2:
        state.ending_key = "erase"
    else:
        state.ending_key = "silence"
    state.mode = "ending"


# ────────────────────────────────────────────────────────────────────
# ВВОД
# ────────────────────────────────────────────────────────────────────
def handle_play_input(state, key):
    """Возвращает False, если надо выйти."""
    if key in (ord("q"), ord("Q")):
        return False
    if key == 9:
        state.mode = "journal"
        return True
    if key in (ord("e"), ord("E")):
        interact(state)
        return True
    if key in (ord("f"), ord("F")):
        state.view_mode = "top" if state.view_mode == "fp" else "fp"
        state.msg("Вид: " + ("от первого лица." if state.view_mode == "fp" else "карта."))
        return True

    if state.view_mode == "fp":
        if key in (curses.KEY_UP, ord("w"), ord("W")):
            move_forward(state, +1)
        elif key in (curses.KEY_DOWN, ord("s"), ord("S")):
            move_forward(state, -1)
        elif key in (curses.KEY_LEFT, ord("a"), ord("A")):
            state.view_angle -= TURN_STEP
        elif key in (curses.KEY_RIGHT, ord("d"), ord("D")):
            state.view_angle += TURN_STEP
    else:
        if key in (curses.KEY_UP, ord("k")):
            try_move(state, 0, -1)
        elif key in (curses.KEY_DOWN, ord("j")):
            try_move(state, 0, 1)
        elif key in (curses.KEY_LEFT, ord("h")):
            try_move(state, -1, 0)
        elif key in (curses.KEY_RIGHT, ord("l")):
            try_move(state, 1, 0)
    return True


# ────────────────────────────────────────────────────────────────────
# ГЛАВНЫЙ ЦИКЛ
# ────────────────────────────────────────────────────────────────────
def main(stdscr):
    curses.curs_set(0)
    stdscr.keypad(True)
    init_colors()

    state = State()

    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        if h < 20 or w < 62:
            stdscr.addstr(0, 0, "Нужен терминал хотя бы 62×20.")
            stdscr.refresh()
            stdscr.getch()
            continue

        if state.mode == "ending":
            draw_ending(stdscr, state)
            key = stdscr.getch()
            if key in (ord("q"), ord("Q")):
                break
            continue

        if state.mode == "text":
            draw_text_mode(stdscr, state)
            key = stdscr.getch()
            if key in (ord(" "), 10, 13, 27, ord("q"), ord("Q")):
                state.mode = "play"
            continue

        if state.mode == "journal":
            draw_journal(stdscr, state)
            key = stdscr.getch()
            if key in (9, 27, ord("q"), ord("Q")):
                state.mode = "play"
            continue

        # игровой кадр
        broken = flicker_broken(state)
        draw_header(stdscr, state)

        if state.view_mode == "fp":
            view_oy = 2
            view_ox = 2
            view_w = w - 4
            view_h = h - 12
            draw_first_person(stdscr, state, view_oy, view_ox,
                              view_w, view_h, broken=broken)
        else:
            draw_map(stdscr, state, oy=2, ox=2, broken=broken)

        msg_y = h - 8
        draw_messages(stdscr, state, msg_y, w)
        draw_hint(stdscr, state)

        if broken and random.random() < 0.3:
            state.msg("Фонарь мигнул.")

        stdscr.refresh()
        key = stdscr.getch()

        if not handle_play_input(state, key):
            break


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
