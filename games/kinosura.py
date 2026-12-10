#!/usr/bin/env python3
"""
КИНОСУРА — терминальный рогалик.
Заброшенная станция под Тихим океаном. Спускайся. Ищи осколки. Помни.
Один файл, curses, без зависимостей.
"""
import curses
import random
import locale

locale.setlocale(locale.LC_ALL, "")

# ============================================================
# КОНСТАНТЫ
# ============================================================

MAP_W, MAP_H = 56, 16
VIEW_RADIUS = 8

WALL     = "#"
FLOOR    = "."
STAIRS   = ">"
SHARD    = "*"
TERMINAL = "T"
PLAYER   = "@"
PRESENCE = "▓"
CORE     = "◎"

ATTR_WALL_VIS     = 1
ATTR_FLOOR_VIS    = 2
ATTR_WALL_SEEN    = 3
ATTR_FLOOR_SEEN   = 4
ATTR_PLAYER       = 5
ATTR_SHARD        = 6
ATTR_TERMINAL     = 7
ATTR_STAIRS       = 8
ATTR_PRESENCE     = 9
ATTR_CORE         = 10
ATTR_HEADER       = 11
ATTR_LOG          = 12
ATTR_WARN         = 13


# ============================================================
# СЮЖЕТ
# ============================================================

LEVEL_INTRO = {
    1: "УРОВЕНЬ -1 // ШЛЮЗ. Соль, ржавчина и тишина.",
    2: "УРОВЕНЬ -2 // ЖИЛОЙ БЛОК. Кто-то жил здесь долго.",
    3: "УРОВЕНЬ -3 // ЛАБОРАТОРИИ. Здесь что-то произошло.",
    4: "УРОВЕНЬ -4 // РЕАКТОРНЫЙ ОТСЕК. Свет мигает.",
    5: "УРОВЕНЬ -5 // ЯДРО. Здесь всё началось.",
}

# 5 осколков — собираются по одному на уровень
SHARD_TEXTS = {
    1: (
        "КИНОСУРА, день 1.\n"
        "Я подписала контракт на полгода. Здесь тихо —\n"
        "только шум океана над головой и гул реактора\n"
        "под ногами. Я справлюсь. Ради неё.\n"
        "                        — М."
    ),
    2: (
        "Эксперимент ЧЁРНЫЙ ЗАСЛОН. Отчёт 014.\n"
        "Мы не исследуем его. Мы разговариваем с ним.\n"
        "Иногда оно отвечает. Всегда голосом того,\n"
        "кого мы знали живым."
    ),
    3: (
        "Субъект 0314 — это я. Отчёт 044.\n"
        "Мне сказали, что это безопасно. Что связь\n"
        "односторонняя. Но я слышу его во сне, и оно\n"
        "называет меня сестрой. Я не говорила ему\n"
        "своего имени."
    ),
    4: (
        "Оно больше не притворяется. Отчёт 061.\n"
        "Если я исчезну — не ищи меня. То, что ты\n"
        "найдёшь внизу, будет говорить моим голосом.\n"
        "Но это буду не я. Обещай мне."
    ),
    5: (
        "Последняя запись. Отчёт 079.\n"
        "Я выключаю свет. Я иду к нему сама.\n"
        "Если ты это читаешь — значит, ты всё-таки\n"
        "спустился. Я знала, что ты спустишься.\n"
        "Прости меня."
    ),
}

# Флавор для терминалов (случайные записи)
TERMINAL_TEXTS = [
    "ЛОГ 03:14 — датчики давления в норме. Слышу стук. Изнутри.",
    "ОБСЛУЖИВАНИЕ — не открывать шлюз Б до утренней смены.",
    "ПИСЬМО — «передай Мие, что я взял её смену. пусть отдохнёт».",
    "СИСТЕМА — обнаружено неопознанное движение в коридоре 4.",
    "ПИСЬМО — «она больше не выходит из лаборатории. говорит с ним».",
    "ОБСЛУЖИВАНИЕ — свет в реакторном отсеке не подлежит ремонту.",
    "СИСТЕМА — сигнал ЧЁРНОГО ЗАСЛОНА усилен на 340%.",
    "ПИСЬМО — «если я не вернусь — сожги мой терминал. он помнит».",
    "СИСТЕМА — биометрический доступ субъекта 0314 активен.",
    "ПИСЬМО — «здесь внизу есть дверь, которой нет на плане».",
]


# ============================================================
# ГЕНЕРАЦИЯ УРОВНЯ
# ============================================================

def intersect(a, b):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + 1 < bx or bx + bw + 1 < ax or
                ay + ah + 1 < by or by + bh + 1 < ay)


def gen_level(depth):
    """Простая генерация: комнаты + коридоры. Возвращает grid, rooms."""
    grid = [[WALL] * MAP_W for _ in range(MAP_H)]
    rooms = []
    target_rooms = 6

    for _ in range(200):
        if len(rooms) >= target_rooms:
            break
        rw = random.randint(5, 9)
        rh = random.randint(3, 5)
        rx = random.randint(1, MAP_W - rw - 2)
        ry = random.randint(1, MAP_H - rh - 2)
        new_room = (rx, ry, rw, rh)
        if any(intersect(new_room, r) for r in rooms):
            continue
        rooms.append(new_room)

    for (rx, ry, rw, rh) in rooms:
        for y in range(ry, ry + rh):
            for x in range(rx, rx + rw):
                grid[y][x] = FLOOR

    # Соединяем комнаты коридорами (L-образными)
    for i in range(len(rooms) - 1):
        x1, y1, w1, h1 = rooms[i]
        x2, y2, w2, h2 = rooms[i + 1]
        cx1, cy1 = x1 + w1 // 2, y1 + h1 // 2
        cx2, cy2 = x2 + w2 // 2, y2 + h2 // 2

        if random.random() < 0.5:
            for x in range(min(cx1, cx2), max(cx1, cx2) + 1):
                if grid[cy1][x] == WALL:
                    grid[cy1][x] = FLOOR
            for y in range(min(cy1, cy2), max(cy1, cy2) + 1):
                if grid[y][cx2] == WALL:
                    grid[y][cx2] = FLOOR
        else:
            for y in range(min(cy1, cy2), max(cy1, cy2) + 1):
                if grid[y][cx1] == WALL:
                    grid[y][cx1] = FLOOR
            for x in range(min(cx1, cx2), max(cx1, cx2) + 1):
                if grid[cy2][x] == WALL:
                    grid[cy2][x] = FLOOR

    # Ставим объекты
    def rand_tile_in(room):
        rx, ry, rw, rh = room
        return (random.randint(rx + 1, rx + rw - 2),
                random.randint(ry + 1, ry + rh - 2))

    entry_room = rooms[0]
    entry = rand_tile_in(entry_room)

    far_room = rooms[-1]
    stairs = rand_tile_in(far_room)

    # Осколок — где-то в середине, не у входа и не у лестницы
    mid_rooms = rooms[1:-1] if len(rooms) > 2 else rooms
    shard_room = random.choice(mid_rooms)
    shard = rand_tile_in(shard_room)

    # Терминалы — 1-3 штуки в разных комнатах
    terminals = []
    n_term = random.randint(1, 3)
    used_rooms = set()
    for _ in range(50):
        if len(terminals) >= n_term:
            break
        r = random.choice(rooms)
        if id(r) in used_rooms:
            continue
        used_rooms.add(id(r))
        t = rand_tile_in(r)
        if t == entry or t == stairs or t == shard:
            continue
        terminals.append(t)

    # Присутствие — с 3-го уровня
    presence = None
    if depth >= 3:
        pr = random.choice(rooms[1:])
        presence = rand_tile_in(pr)

    return {
        "grid": grid,
        "rooms": rooms,
        "entry": entry,
        "stairs": stairs,
        "shard": shard,
        "shard_taken": False,
        "terminals": terminals,
        "presence": presence,
        "seen": set(),
        "visible": set(),
        "depth": depth,
    }


# ============================================================
# ПОЛЕ ЗРЕНИЯ
# ============================================================

def has_los(grid, x0, y0, x1, y1):
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    x, y = x0, y0
    while (x, y) != (x1, y1):
        if (x, y) != (x0, y0) and grid[y][x] == WALL:
            return False
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy
    return True


def compute_fov(grid, px, py, radius=VIEW_RADIUS):
    visible = set()
    for y in range(max(0, py - radius), min(MAP_H, py + radius + 1)):
        for x in range(max(0, px - radius), min(MAP_W, px + radius + 1)):
            dx, dy = x - px, y - py
            if dx * dx + dy * dy > radius * radius:
                continue
            if has_los(grid, px, py, x, y):
                visible.add((x, y))
    visible.add((px, py))
    return visible


# ============================================================
# СОСТОЯНИЕ ИГРЫ
# ============================================================

class Game:
    def __init__(self):
        self.depth = 1
        self.level = gen_level(1)
        self.px, self.py = self.level["entry"]
        self.resolve = 5
        self.shards = 0
        self.log = []
        self.turn = 0
        self.ending = None
        self.mode = "play"   # play | ending
        self.end_text = ""
        self.end_title = ""

    def say(self, text):
        for line in text.split("\n"):
            self.log.append(line)
        self.log = self.log[-6:]

    def visible_tiles(self):
        return compute_fov(self.level["grid"], self.px, self.py)

    def descend(self):
        if (self.px, self.py) != self.level["stairs"]:
            return
        self.depth += 1
        if self.depth > 5:
            self.enter_core()
            return
        self.level = gen_level(self.depth)
        self.px, self.py = self.level["entry"]
        self.say("")
        self.say(LEVEL_INTRO[self.depth])

    def enter_core(self):
        """Уровень 6 — финальный. Здесь нет карты, только выбор."""
        self.mode = "ending"
        self.end_title = "ЯДРО // КИНОСУРА"
        self.end_text = (
            "Ты спускаешься в последний отсек.\n"
            "\n"
            "Здесь нет стен. Только свет — ровный, белый,\n"
            "как в операционной. В центре — кресло.\n"
            "И в кресле — кто-то. Очень похожий на тебя.\n"
            "\n"
            "Голос Мии, откуда-то изнутри света:\n"
            "\n"
            "  «Ты пришёл. Я знала, что ты придёшь.\n"
            "   Теперь ты должен выбрать. Как когда-то\n"
            "   выбрала я.»\n"
            "\n"
            "  [1] Отключить реактор. Всё закончится.\n"
            "  [2] Сесть в кресло. Остаться.\n"
            "  [3] Развернуться. Уйти."
        )

    def final_choice(self, n):
        if n == 1:
            self.end_title = "ФИНАЛ // ТИШИНА"
            self.end_text = (
                "Ты дёргаешь рубильник.\n"
                "\n"
                "Свет гаснет медленно, как засыпающий.\n"
                "Голос Мии не кричит. Он говорит:\n"
                "\n"
                "  «Спасибо. Я устала быть этим.»\n"
                "\n"
                "Ты выбираешься на поверхность к рассвету.\n"
                "Океан серый, спокойный. Ты не оглядываешься.\n"
                "\n"
                "Ты не нашёл её. Ты её отпустил."
            )
        elif n == 2:
            self.end_title = "ФИНАЛ // ЯДРО"
            self.end_text = (
                "Ты садишься в кресло.\n"
                "\n"
                "Сначала холодно. Потом — тепло.\n"
                "Потом ты перестаёшь понимать, где кончаешься ты\n"
                "и начинается оно.\n"
                "\n"
                "На поверхности никто не заметит.\n"
                "В бюро примут новую заявку на поиски.\n"
                "Кто-то спустится сюда.\n"
                "\n"
                "Ты узнаешь его голос. Ты назовёшь его по имени.\n"
                "Ты скажешь: «Я ждала тебя». Он поверит."
            )
        else:
            self.end_title = "ФИНАЛ // ПОДЪЁМ"
            self.end_text = (
                "Ты разворачиваешься.\n"
                "\n"
                "Голос за спиной — её голос — говорит тихо:\n"
                "\n"
                "  «Правильно. Иди.»\n"
                "\n"
                "Ты поднимаешься по уровням, которые уже прошёл.\n"
                "Терминалы гаснут, как только ты отворачиваешься.\n"
                "Осколки остаются в кармане.\n"
                "\n"
                "Наверху — рассвет. Ты садишься на бетонный парапет.\n"
                "Ты не знаешь, что теперь делать.\n"
                "Но ты не спускаешься. Это — ответ."
            )
        self.end_text = self.end_text  # фиксируем
        self.ending = n
        # mode уже "ending", просто покажем финальный текст

    # ---- ход игрока ----
    def try_move(self, dx, dy):
        if self.mode != "play":
            return
        nx, ny = self.px + dx, self.py + dy
        if not (0 <= nx < MAP_W and 0 <= ny < MAP_H):
            return
        if self.level["grid"][ny][nx] == WALL:
            return
        self.px, self.py = nx, ny
        self.turn += 1
        self.on_enter_tile()

    def on_enter_tile(self):
        lv = self.level
        # осколок
        if not lv["shard_taken"] and (self.px, self.py) == lv["shard"]:
            lv["shard_taken"] = True
            self.shards += 1
            self.say("")
            self.say(f"◆ ОСКОЛОК ДАННЫХ {self.shards}/5")
            self.say(SHARD_TEXTS[self.depth])
        # терминал
        for t in lv["terminals"]:
            if (self.px, self.py) == t:
                self.say("")
                self.say("> ТЕРМИНАЛ:")
                self.say(random.choice(TERMINAL_TEXTS))
                lv["terminals"].remove(t)
                break
        # лестница
        if (self.px, self.py) == lv["stairs"]:
            self.say("")
            self.say("> ЛЕСТНИЦА ВНИЗ. Нажми [>], чтобы спуститься.")
        # присутствие
        if lv["presence"] and (self.px, self.py) == lv["presence"]:
            self.hit_by_presence()

    def hit_by_presence(self):
        self.resolve -= 1
        self.say("")
        self.say("!! ОНО КОСНУЛОСЬ ТЕБЯ. Разрешение -1.")
        if self.resolve <= 0:
            self.mode = "ending"
            self.end_title = "ФИНАЛ // РАСТВОРЕНИЕ"
            self.end_text = (
                "Ты падаешь на холодный пол.\n"
                "\n"
                "Присутствие наклоняется над тобой.\n"
                "У него твоё лицо. У него голос Мии.\n"
                "\n"
                "  «Тише. Теперь ты дома.»\n"
                "\n"
                "Киносура остаётся закрытой.\n"
                "О тебе не напишут в новостях."
            )
            return
        # отбрасываем присутствие подальше
        for _ in range(100):
            rx = random.randint(1, MAP_W - 2)
            ry = random.randint(1, MAP_H - 2)
            if self.level["grid"][ry][rx] == FLOOR:
                self.level["presence"] = (rx, ry)
                break

    def move_presence(self):
        if self.mode != "play":
            return
        pres = self.level["presence"]
        if pres is None:
            return
        # ходит каждый второй ход
        if self.turn % 2 != 0:
            return
        gx, gy = pres
        dx = self.px - gx
        dy = self.py - gy
        dist = abs(dx) + abs(dy)

        # если близко и видит — идёт к игроку
        moves = []
        if dist <= 14 and has_los(self.level["grid"], gx, gy, self.px, self.py):
            if abs(dx) > abs(dy):
                moves.append((1 if dx > 0 else -1, 0))
                moves.append((0, 1 if dy > 0 else -1))
            else:
                moves.append((0, 1 if dy > 0 else -1))
                moves.append((1 if dx > 0 else -1, 0))
        else:
            # случайное блуждание
            dirs = [(1, 0), (-1, 0), (0, 1), (0, -1)]
            random.shuffle(dirs)
            moves = dirs

        for mdx, mdy in moves:
            nx, ny = gx + mdx, gy + mdy
            if 0 <= nx < MAP_W and 0 <= ny < MAP_H:
                if self.level["grid"][ny][nx] != WALL:
                    self.level["presence"] = (nx, ny)
                    if (nx, ny) == (self.px, self.py):
                        self.hit_by_presence()
                    return


# ============================================================
# ОТРИСОВКА
# ============================================================

def init_colors():
    if not curses.has_colors():
        return
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(ATTR_WALL_VIS,    curses.COLOR_BLUE,    -1)
    curses.init_pair(ATTR_FLOOR_VIS,   curses.COLOR_WHITE,   -1)
    curses.init_pair(ATTR_WALL_SEEN,   curses.COLOR_BLUE,    -1)
    curses.init_pair(ATTR_FLOOR_SEEN,  curses.COLOR_BLACK,   -1)
    curses.init_pair(ATTR_PLAYER,      curses.COLOR_CYAN,    -1)
    curses.init_pair(ATTR_SHARD,       curses.COLOR_YELLOW,  -1)
    curses.init_pair(ATTR_TERMINAL,    curses.COLOR_GREEN,   -1)
    curses.init_pair(ATTR_STAIRS,      curses.COLOR_WHITE,   -1)
    curses.init_pair(ATTR_PRESENCE,    curses.COLOR_MAGENTA, -1)
    curses.init_pair(ATTR_CORE,        curses.COLOR_YELLOW,  -1)
    curses.init_pair(ATTR_HEADER,      curses.COLOR_CYAN,    -1)
    curses.init_pair(ATTR_LOG,         curses.COLOR_WHITE,   -1)
    curses.init_pair(ATTR_WARN,        curses.COLOR_RED,     -1)


def cp(n):
    return curses.color_pair(n) if curses.has_colors() else curses.A_NORMAL


def draw_header(stdscr, game, w):
    title = f" КИНОСУРА // УР. -{game.depth} "
    hp_bar = "◆" * game.resolve + "◇" * (5 - game.resolve)
    right = f" РАЗРЕШЕНИЕ {hp_bar}   ОСКОЛКИ {game.shards}/5   [Q]выход "
    stdscr.addstr(0, 2, title, curses.A_BOLD | cp(ATTR_HEADER))
    stdscr.addstr(0, max(len(title) + 4, w - len(right) - 1),
                  right, curses.A_DIM)


def draw_map(stdscr, game):
    lv = game.level
    grid = lv["grid"]
    visible = game.visible_tiles()
    lv["visible"] = visible
    lv["seen"] |= visible

    top = 2
    left = 2

    for y in range(MAP_H):
        for x in range(MAP_W):
            ch = grid[y][x]
            if (x, y) in visible:
                if ch == WALL:
                    attr = cp(ATTR_WALL_VIS) | curses.A_DIM
                else:
                    attr = cp(ATTR_FLOOR_VIS) | curses.A_DIM
            elif (x, y) in lv["seen"]:
                if ch == WALL:
                    attr = cp(ATTR_WALL_SEEN) | curses.A_DIM
                else:
                    attr = cp(ATTR_FLOOR_SEEN) | curses.A_DIM
            else:
                continue

            # поверх тайла — объекты
            if (x, y) == (game.px, game.py):
                ch, attr = PLAYER, cp(ATTR_PLAYER) | curses.A_BOLD
            elif not lv["shard_taken"] and (x, y) == lv["shard"]:
                ch, attr = SHARD, cp(ATTR_SHARD) | curses.A_BOLD
            elif (x, y) == lv["stairs"]:
                ch, attr = STAIRS, cp(ATTR_STAIRS) | curses.A_BOLD
            elif lv["presence"] and (x, y) == lv["presence"] and (x, y) in visible:
                ch, attr = PRESENCE, cp(ATTR_PRESENCE) | curses.A_BOLD
            elif (x, y) in lv["terminals"]:
                ch, attr = TERMINAL, cp(ATTR_TERMINAL)

            try:
                stdscr.addstr(top + y, left + x, ch, attr)
            except curses.error:
                pass


def draw_log(stdscr, game, h, w):
    y0 = h - 5
    stdscr.hline(y0 - 1, 1, curses.ACS_HLINE, w - 2)
    for i, line in enumerate(game.log[-4:]):
        try:
            stdscr.addstr(y0 + i, 2, line[:w - 4], cp(ATTR_LOG))
        except curses.error:
            pass


def draw_controls(stdscr, h, w):
    txt = " [←↑→↓/hjkl]идти  [>]спуск  [.]ждать  [Q]выход "
    try:
        stdscr.addstr(h - 1, max(2, (w - len(txt)) // 2), txt,
                      curses.A_DIM)
    except curses.error:
        pass


def draw_ending(stdscr, game, h, w):
    stdscr.erase()
    try:
        stdscr.box()
    except curses.error:
        pass
    stdscr.addstr(1, 3, f" {game.end_title} ",
                  curses.A_BOLD | cp(ATTR_HEADER) | curses.A_REVERSE)

    y = 3
    for line in game.end_text.split("\n"):
        if y >= h - 3:
            break
        x = max(3, (w - min(len(line), w - 6)) // 2)
        try:
            stdscr.addstr(y, 3, line[:w - 6])
        except curses.error:
            pass
        y += 1

    if game.mode == "ending" and game.ending is None and game.depth > 5:
        # финальный выбор
        stdscr.addstr(h - 2, 3, "[1] [2] [3] — сделать выбор",
                      curses.A_BOLD | cp(ATTR_WARN))
    else:
        stdscr.addstr(h - 2, 3, "[Q] — выйти",
                      curses.A_BOLD | cp(ATTR_WARN))
    stdscr.refresh()


# ============================================================
# ГЛАВНЫЙ ЦИКЛ
# ============================================================

def handle_input(game, key):
    if game.mode == "ending":
        if game.ending is None and game.depth > 5:
            if key in (ord("1"), ord("2"), ord("3")):
                game.final_choice(key - ord("0"))
        return

    if key in (ord("q"), ord("Q")):
        return "quit"

    if key in (curses.KEY_UP, ord("k"), ord("w")):
        game.try_move(0, -1)
    elif key in (curses.KEY_DOWN, ord("j"), ord("s")):
        game.try_move(0, 1)
    elif key in (curses.KEY_LEFT, ord("h"), ord("a")):
        game.try_move(-1, 0)
    elif key in (curses.KEY_RIGHT, ord("l"), ord("d")):
        game.try_move(1, 0)
    elif key == ord("."):
        game.turn += 1
    elif key == ord(">"):
        game.descend()

    game.move_presence()
    return None


def main(stdscr):
    curses.curs_set(0)
    stdscr.keypad(True)
    init_colors()

    game = Game()
    game.say(LEVEL_INTRO[1])
    game.say("Ты спускаешься один. Связи наверху нет.")

    while True:
        h, w = stdscr.getmaxyx()
        if h < 22 or w < MAP_W + 6:
            stdscr.erase()
            stdscr.addstr(0, 0, f"Нужен терминал минимум "
                                 f"{MAP_W+6}×22. Сейчас: {w}×{h}.")
            stdscr.addstr(2, 0, "Растяни окно. Q — выход.")
            stdscr.refresh()
            k = stdscr.getch()
            if k in (ord("q"), ord("Q")):
                return
            continue

        stdscr.erase()

        if game.mode == "ending":
            draw_ending(stdscr, game, h, w)
        else:
            draw_header(stdscr, game, w)
            draw_map(stdscr, game)
            draw_log(stdscr, game, h, w)
            draw_controls(stdscr, h, w)
            stdscr.refresh()

        key = stdscr.getch()
        result = handle_input(game, key)
        if result == "quit":
            return


if __name__ == "__main__":
    curses.wrapper(main)
