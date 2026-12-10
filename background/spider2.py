#!/usr/bin/env python3
"""
ПАУТИНА — медитативная заставка: паук плетёт паутину.
Зависимостей нет: только стандартная библиотека Python 3.

Управление:
  Q        выход
  Space    пауза
  N        новая паутина
  + / -    скорость
"""
import curses
import random
import math
import sys
import locale
import time

locale.setlocale(locale.LC_ALL, "")

TICK = 0.35        # базовый шаг чуть быстрее для лучшей динамики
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


def bresenham(x0, y0, x1, y1):
    """Все клетки на отрезке от (x0,y0) до (x1,y1)."""
    points = []
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    while True:
        points.append((x0, y0))
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy
    return points


def angle_glyph(angle):
    """Глиф для радиальной нити по углу от центра."""
    a = angle % math.pi
    if a < math.pi / 8 or a > 7 * math.pi / 8:
        return '-'
    elif a < 3 * math.pi / 8:
        return '\\'
    elif a < 5 * math.pi / 8:
        return '|'
    else:
        return '/'


class WebScene:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.ticks = 0
        self.cx = W // 2
        self.cy = H // 2

        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.journal = []

        # анкеры на краях экрана
        n = random.randint(9, 13)
        self.anchors = self._gen_anchors(n)
        self.anchors.sort(key=lambda a: a[2])

        # шёлк: (x,y) -> ('r'|'s', glyph)
        self.silk = {}
        self.vibrations = {}  # (x, y) -> оставшиеся тики вибрации

        # паук
        self.spider_x = None
        self.spider_y = None
        self.path = []
        self.task = None
        self.resting = 0
        self.hesitate = 0       # таймер микро-остановки при движении
        self.twitch_timer = 0   # таймер подёргивания лапками в покое

        # очередь работ
        self.queue = []
        self._build_queue()
        self._next_task()

        self._log("паук начал плести")

    # ---------- журнал ----------
    def _log(self, text):
        self.journal.append(text)
        if len(self.journal) > 100:
            self.journal = self.journal[-100:]

    # ---------- анкеры ----------
    def _gen_anchors(self, n):
        anchors = []
        for i in range(n):
            angle = 2 * math.pi * i / n + random.uniform(-0.12, 0.12)
            cos_a = math.cos(angle)
            sin_a = math.sin(angle)
            rx = (self.W / 2 - 2) / max(0.01, abs(cos_a))
            ry = (self.H / 2 - 2) / max(0.01, abs(sin_a))
            r = min(rx, ry) * random.uniform(0.90, 1.0)
            x = int(self.cx + r * cos_a)
            y = int(self.cy + r * sin_a)
            x = max(1, min(self.W - 2, x))
            y = max(1, min(self.H - 2, y))
            anchors.append((x, y, angle))
        return anchors

    # ---------- план работ ----------
    def _build_queue(self):
        a0 = self.anchors[0]
        self.spider_x = a0[0]
        self.spider_y = a0[1]

        # 1. Первая радиальная нить: от анкера 0 до центра
        self.queue.append(("walk", [(self.cx, self.cy)], "radial"))
        self.queue.append(("rest", random.randint(4, 8)))

        # 2. Все остальные радиалы: центр → анкер → центр
        for i in range(1, len(self.anchors)):
            ax, ay, _ = self.anchors[i]
            self.queue.append(("walk", [(ax, ay)], "radial"))
            self.queue.append(("rest", random.randint(5, 12)))
            self.queue.append(("walk", [(self.cx, self.cy)], "none"))
            self.queue.append(("rest", random.randint(3, 8)))

        # 3. Спирали: кольца между соседними радиалами
        n = len(self.anchors)
        n_rings = random.randint(5, 8)
        r_min = 2.5
        r_max = min(self.W, self.H) * 0.44
        for ring in range(n_rings):
            t = (ring + 1) / (n_rings + 0.5)
            r = r_min + (r_max - r_min) * t
            path = []
            for i in range(n):
                _, _, angle_i = self.anchors[i]
                j = (i + 1) % n
                _, _, angle_j = self.anchors[j]
                diff = (angle_j - angle_i) % (2 * math.pi)
                if diff > math.pi:
                    diff -= 2 * math.pi
                steps = max(3, int(abs(diff) * max(r, 4) * 1.1))
                for k in range(steps + 1):
                    tt = k / steps
                    ang = angle_i + diff * tt
                    # нить чуть провисает внутрь между радиалами
                    sag = math.sin(tt * math.pi) * r * 0.07
                    rr = r - sag
                    x = int(round(self.cx + rr * math.cos(ang)))
                    y = int(round(self.cy + rr * math.sin(ang)))
                    if 0 <= x < self.W and 0 <= y < self.H:
                        path.append((x, y))
            if path:
                self.queue.append(("walk", path, "spiral"))
                self.queue.append(("rest", random.randint(3, 8)))

        # 4. Долгий отдых после завершения
        self.queue.append(("rest", 600))

    def _next_task(self):
        while self.queue:
            task = self.queue.pop(0)
            if task[0] == "walk":
                _, points, kind = task
                path = []
                cx, cy = self.spider_x, self.spider_y
                for px, py in points:
                    seg = bresenham(cx, cy, px, py)
                    path.extend(seg[1:])
                    cx, cy = px, py
                self.path = path
                self.task = ("draw", kind)
                return
            elif task[0] == "rest":
                self.resting = task[1]
                self.task = ("rest", None)
                return
        self.task = ("done", None)
        self._log("паутина готова, паук ждёт добычу")

    # ---------- шаг ----------
    def tick(self):
        self.ticks += 1

        # Обновление вибраций паутины (затухание)
        vib_to_remove = []
        for (x, y), t in self.vibrations.items():
            self.vibrations[(x, y)] = t - 1
            if self.vibrations[(x, y)] <= 0:
                vib_to_remove.append((x, y))
        for k in vib_to_remove:
            del self.vibrations[k]

        if self.task is None:
            self._next_task()
            return

        action, kind = self.task

        if action == "draw":
            if self.hesitate > 0:
                self.hesitate -= 1
            elif self.path:
                # Небольшая вероятность замереть на мгновение (паук оценивает путь)
                if random.random() < 0.08:
                    self.hesitate = random.randint(1, 3)
                else:
                    nx, ny = self.path.pop(0)
                    self.spider_x, self.spider_y = nx, ny
                    
                    # Вибрация паутины при движении по ней
                    if (nx, ny) in self.silk:
                        self.vibrations[(nx, ny)] = 6
                        
                    if kind == "radial":
                        dx = nx - self.cx
                        dy = ny - self.cy
                        if not (dx == 0 and dy == 0):
                            ang = math.atan2(dy, dx)
                            self.silk[(nx, ny)] = ('r', angle_glyph(ang))
                    elif kind == "spiral":
                        self.silk[(nx, ny)] = ('s', '~')
                        
                    if not self.path:
                        self._next_task()
            else:
                self._next_task()

        elif action == "rest":
            self.resting -= 1
            # Во время отдыха паук иногда подёргивает лапками
            if self.resting > 0 and random.random() < 0.05:
                self.twitch_timer = 3
                if random.random() < 0.3:
                    self._log(random.choice(["паук чистит лапки", "паук прислушивается", "паук ждёт"]))
            if self.resting <= 0:
                self._next_task()

        elif action == "done":
            # Умное поведение в режиме ожидания
            if self.ticks % 20 == 0:
                if random.random() < 0.3:
                    # Поправить ближайшую нить
                    nearby = [(sx, sy) for (sx, sy) in self.silk.keys() 
                              if abs(sx - self.spider_x) <= 2 and abs(sy - self.spider_y) <= 2]
                    if nearby:
                        target = random.choice(nearby)
                        self.spider_x, self.spider_y = target
                        self.vibrations[(self.spider_x, self.spider_y)] = 5
                        if random.random() < 0.4:
                            self._log("паук поправил нить")
                else:
                    if random.random() < 0.15:
                        self._log(random.choice(["паук замер в ожидании", "паук чистит хелицеры", "тишина..."]))

    # ---------- рендер ----------
    def draw(self, stdscr, oy, ox, view_w, view_h):
        # шёлк
        for (x, y), (kind, glyph) in self.silk.items():
            if not (0 <= x < view_w and 0 <= y < view_h):
                continue
            
            is_vibrating = self.vibrations.get((x, y), 0) > 0
            
            if kind == 'r':
                if is_vibrating:
                    attr = cpair(5) | curses.A_BOLD  # Яркая вспышка при вибрации
                elif random.random() < 0.015:
                    attr = cpair(5) | curses.A_BOLD  # росинка/блик
                else:
                    attr = cpair(1)
                safe_addstr(stdscr, oy + y, ox + x, glyph, attr)
            else:
                if is_vibrating:
                    attr = cpair(5) | curses.A_BOLD
                elif random.random() < 0.012:
                    attr = cpair(5)
                else:
                    attr = cpair(7) | curses.A_DIM
                safe_addstr(stdscr, oy + y, ox + x, glyph, attr)

        # центр
        safe_addstr(stdscr, oy + self.cy, ox + self.cx, '+',
                    cpair(5) | curses.A_BOLD)

        # паук
        if self.spider_x is not None:
            sx, sy = self.spider_x, self.spider_y
            if 0 <= sx < view_w and 0 <= sy < view_h:
                # Анимация паука
                if self.twitch_timer > 0:
                    self.twitch_timer -= 1
                    glyph = random.choice(['*', '·', 'x'])
                    attr = cpair(3) | curses.A_BOLD
                else:
                    glyph = '🕷'
                    # Пульсация: в покое паук чуть меняет оттенок, имитируя дыхание/движение
                    if (self.ticks // 15) % 2 == 0:
                        attr = cpair(3) | curses.A_BOLD
                    else:
                        attr = cpair(4) | curses.A_BOLD
                
                safe_addstr(stdscr, oy + sy, ox + sx, glyph, attr)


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
    H = max(10, sh - LOG_ROWS - 5)

    scene = WebScene(W, H)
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

        header = (f" ПАУТИНА · нитей: {len(scene.silk)} · "
                  f"задач в очереди: {len(scene.queue)} ")
        safe_addstr(stdscr, 0, 0, header.ljust(sw - 1)[:sw - 1],
                    curses.A_BOLD | curses.A_REVERSE)

        try:
            stdscr.hline(1, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
            stdscr.hline(2 + H, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
        except curses.error:
            pass

        scene.draw(stdscr, oy=2, ox=2, view_w=W, view_h=H)

        log_y = 3 + H
        for i, line in enumerate(scene.journal[-LOG_ROWS:]):
            safe_addstr(stdscr, log_y + i, 2, line[:sw - 4],
                        cpair(7) | curses.A_DIM)

        footer = " Q выход · Space пауза · N новая паутина · +/− скорость "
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
            scene = WebScene(W, H)
        elif key in (ord('+'), ord('=')):
            scene.speed = min(20.0, scene.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            scene.speed = max(0.2, scene.speed / 1.5)

        time.sleep(0.04)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
