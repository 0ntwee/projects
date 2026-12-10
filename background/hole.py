#!/usr/bin/env python3
"""
ЧЁРНАЯ ДЫРА — ночная космическая заставка.
Аккреционный диск с вращением, гравитационным линзированием
и доплеровским усилением. Есть ночной режим и журнал.
Зависимостей нет: только стандартная библиотека Python 3.

Управление:
  Q        выход
  Space    пауза
  N        новая дыра
  M        журнал за ночь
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

TICK = 0.07
LOG_ROWS = 4
LOG_PATH = os.path.expanduser("~/.blackhole_log.txt")
DIM_AFTER = 60 * 60 * 2
DIM_MORE_AFTER = 60 * 60 * 4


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
# ПАДАЮЩАЯ ЗВЕЗДА
# ──────────────────────────────────────────────
class InfallingStar:
    def __init__(self, r_start):
        self.r = r_start
        self.angle = random.uniform(0, math.tau)
        self.angular_speed = random.uniform(0.12, 0.28)
        self.radial_speed = random.uniform(0.015, 0.05)
        self.alive = True
        self.flash = 0
        self.trail = []

    def tick(self, r_end):
        if self.flash > 0:
            self.flash -= 1
            if self.flash <= 0:
                self.alive = False
            return
        self.trail.append((self.r, self.angle))
        if len(self.trail) > 12:
            self.trail.pop(0)
        self.angle += self.angular_speed
        self.r -= self.radial_speed * (1.0 + 3.0 / max(0.3, self.r))
        if self.r <= r_end:
            self.r = r_end
            self.flash = 25


# ──────────────────────────────────────────────
# АНОМАЛИЯ
# ──────────────────────────────────────────────
class Anomaly:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.ttl = random.randint(40, 120)
        self.blink = random.uniform(0.2, 0.5)

    def tick(self):
        self.ttl -= 1
        return self.ttl > 0

    def visible(self, t):
        return math.sin(t * self.blink) > 0.2


# ──────────────────────────────────────────────
# ЧЁРНАЯ ДЫРА
# ──────────────────────────────────────────────
class BlackHole:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.t = 0.0
        self.ticks = 0
        self.cx = W / 2.0
        self.cy = H / 2.0 - 0.5

        # геометрия
        self.squash_bottom = 0.32
        self.squash_top = 0.24
        r_by_vert_b = (H * 0.5 - 1) / self.squash_bottom
        r_by_vert_t = (H * 0.5 - 1) / self.squash_top
        r_by_horiz = W * 0.5 - 3
        self.max_r = max(6.0, min(r_by_horiz, r_by_vert_b, r_by_vert_t))
        self.r_out = self.max_r
        self.r_in = self.r_out * 0.20
        self.r_horizon = self.r_out * 0.15
        self.r_photon = self.r_horizon * 1.40
        self.r_arc_inner = self.r_horizon * 1.55
        self.r_arc_outer = self.r_horizon * 2.10
        self.arc_squash = 0.55

        # вращение узора (радианы на тик)
        self.spin_speed = 0.35
        self.doppler = 0.80
        self.brightness_mod = 1.0
        self.glitches = []
        self.infalling = []
        self.anomalies = []
        self.pulses = []
        # медленное «дыхание»
        self.breath_phase = random.uniform(0, math.tau)
        self.breath_speed = random.uniform(0.008, 0.018)

        self.stars = []
        self._gen_stars()

        self.journal = []
        self._load_journal()

        self.next_event_ticks = random.randint(800, 2000)
        self.event_count = 0

        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.dim_level = 0
        self.start_time = time.time()
        self.show_journal = False

        self._log("сессия началась")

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

    # ---------- фон ----------
    def _gen_stars(self):
        n = int(self.W * self.H * 0.010)
        for _ in range(n):
            x = random.randint(0, self.W - 1)
            y = random.randint(0, self.H - 1)
            dx = x - self.cx
            dy = y - self.cy
            # только далеко от диска
            if abs(dx) > self.r_out * 1.15 or abs(dy) > self.r_out * 0.9:
                self.stars.append((x, y, random.choice([1, 2, 7])))

    # ---------- события ----------
    def _spawn_event(self):
        self.event_count += 1
        choice = random.choices(
            ['star', 'glitch', 'pulse', 'anomaly', 'signal'],
            weights=[35, 15, 25, 15, 10],
        )[0]

        if choice == 'star':
            self.infalling.append(InfallingStar(self.r_out * 1.1))
            self._log("падает звезда")

        elif choice == 'glitch':
            mag = random.uniform(0.15, 0.35)
            self.glitches.append([random.randint(60, 200), mag])
            self._log("глитч аккреционного диска")

        elif choice == 'pulse':
            mag = random.uniform(0.1, 0.25)
            self.pulses.append([random.randint(30, 90), mag])
            self._log("импульс яркости")

        elif choice == 'anomaly':
            ang = random.uniform(0, math.tau)
            dist = self.r_out * random.uniform(1.2, 1.8)
            x = int(self.cx + dist * math.cos(ang))
            y = int(self.cy + dist * math.sin(ang) * 0.5)
            if 0 <= x < self.W and 0 <= y < self.H:
                self.anomalies.append(Anomaly(x, y))
                self._log("аномалия вне диска")

        elif choice == 'signal':
            x = random.randint(1, self.W - 2)
            y = random.randint(1, self.H - 2)
            if abs(x - self.cx) > self.r_out or abs(y - self.cy) > self.r_out:
                a = Anomaly(x, y)
                a.ttl = 30
                self.anomalies.append(a)
                self._log("далёкий сигнал")

    # ---------- шаг ----------
    def tick(self):
        self.t += 0.05
        self.ticks += 1

        # дыхание яркости
        self.breath_phase += self.breath_speed
        self.brightness_mod = 1.0 + 0.12 * math.sin(self.breath_phase)

        self.next_event_ticks -= 1
        if self.next_event_ticks <= 0:
            self._spawn_event()
            self.next_event_ticks = random.randint(1000, 2500)

        for g in self.glitches[:]:
            g[0] -= 1
            if g[0] <= 0:
                self.glitches.remove(g)

        for p in self.pulses[:]:
            p[0] -= 1
            if p[0] <= 0:
                self.pulses.remove(p)

        for s in self.infalling[:]:
            s.tick(self.r_photon * 0.7)
            if not s.alive:
                self.infalling.remove(s)
                self._log("звезда поглощена")

        for a in self.anomalies[:]:
            if not a.tick():
                self.anomalies.remove(a)

        elapsed = time.time() - self.start_time
        if elapsed > DIM_MORE_AFTER:
            self.dim_level = 2
        elif elapsed > DIM_AFTER:
            self.dim_level = 1
        else:
            self.dim_level = 0

    # ---------- общий цвет глифа ----------
    def _color_for(self, v, cos_theta):
        """Возвращает (glyph, attr) для яркости v и доплера cos_theta."""
        if v > 1.15:
            g = '█'
        elif v > 0.80:
            g = '▓'
        elif v > 0.50:
            g = '▒'
        elif v > 0.25:
            g = '░'
        elif v > 0.08:
            g = '·'
        else:
            return None, None

        # доплер: к нам — голубее и ярче, от нас — краснее и тусклее
        if cos_theta > 0.55:
            attr = cpair(1) | curses.A_BOLD
        elif cos_theta > 0.20:
            attr = cpair(5) | curses.A_BOLD if v > 0.9 else cpair(5)
        elif cos_theta > -0.20:
            if v > 0.9:
                attr = cpair(1) | curses.A_BOLD
            elif v > 0.5:
                attr = cpair(3)
            else:
                attr = cpair(4)
        elif cos_theta > -0.55:
            attr = cpair(3) if v > 0.7 else cpair(4)
        else:
            attr = cpair(4) | curses.A_DIM
        return g, attr

    def _apply_dim(self, attr):
        if self.dim_level >= 2:
            attr = (attr & ~curses.A_BOLD) | curses.A_DIM
        elif self.dim_level >= 1:
            attr |= curses.A_DIM
        return attr

    # ---------- значение основного диска ----------
    def _disk_value(self, dx, dy):
        # разный squash для верха и низа
        if dy >= 0:
            squash = self.squash_bottom
        else:
            squash = self.squash_top

        dwy = dy / squash
        rd2 = dx * dx + dwy * dwy
        if rd2 < self.r_in * self.r_in or rd2 > self.r_out * self.r_out:
            return None

        rd = math.sqrt(rd2)
        r_norm = (rd - self.r_in) / max(0.01, self.r_out - self.r_in)

        # вращение узора
        theta_rot = -self.t * self.spin_speed
        cos_r = math.cos(theta_rot)
        sin_r = math.sin(theta_rot)
        rdx = dx * cos_r - dwy * sin_r
        rdy = dx * sin_r + dwy * cos_r

        # турбулентность на вращающихся координатах
        turb = (
            math.sin(rdx * 0.55 + self.t * 0.4) * 0.5 +
            math.cos(rdy * 0.42 - self.t * 0.7) * 0.5 +
            math.sin((rdx + rdy) * 0.28 + self.t * 0.5) * 0.4
        )

        # доплер
        cos_theta = -dx / max(0.01, rd)

        temp = 1.0 - r_norm
        doppler_mod = 1.0 + self.doppler * cos_theta
        if doppler_mod < 0.05:
            doppler_mod = 0.05

        v = temp * 0.80 + 0.15
        v *= doppler_mod
        v *= (1.0 + turb * 0.28)

        # мягкие края
        edge = min(1.0, r_norm * 4.0, (1.0 - r_norm) * 4.0)
        v *= (0.35 + 0.65 * edge)

        # глитчи и пульсы
        for g in self.glitches:
            v *= (1.0 + g[1] * math.sin(self.t * 3.0 + dx * 0.2))
        for p in self.pulses:
            progress = 1.0 - p[0] / max(1, p[0] + 1)
            v *= (1.0 + p[1] * math.sin(progress * math.pi))

        v *= self.brightness_mod
        if v < 0.02:
            return None
        return v, cos_theta

    # ---------- значение линзированной дуги ----------
    def _arc_value(self, dx, dy):
        # эллиптическое полукольцо вокруг дыры
        dwy = dy / self.arc_squash
        r = math.sqrt(dx * dx + dwy * dwy)
        if r < self.r_arc_inner or r > self.r_arc_outer:
            return None

        # дуга видна только сверху и по бокам — низ перекрыт диском
        if dy > self.r_horizon * 0.4:
            return None

        r_norm = (r - self.r_arc_inner) / max(0.01, self.r_arc_outer - self.r_arc_inner)

        # вращение узора — та же скорость, что у диска
        theta_rot = -self.t * self.spin_speed
        cos_r = math.cos(theta_rot)
        sin_r = math.sin(theta_rot)
        rdx = dx * cos_r - dwy * sin_r
        rdy = dx * sin_r + dwy * cos_r

        turb = (
            math.sin(rdx * 0.50 + self.t * 0.4) * 0.5 +
            math.cos(rdy * 0.45 - self.t * 0.7) * 0.5
        )

        # доплер
        cos_theta = -dx / max(0.01, r)

        doppler_mod = 1.0 + self.doppler * cos_theta
        if doppler_mod < 0.05:
            doppler_mod = 0.05

        # дуга — свет с дальней стороны диска, искривлённый гравитацией;
        # он слабее основного диска примерно на 30–40 %
        v = 0.55
        v *= doppler_mod
        v *= (1.0 + turb * 0.30)
        # внешняя граница дуги тусклее
        v *= (1.0 - r_norm * 0.45)
        # лёгкое общее ослабление из-за линзирования
        v *= 0.75

        for g in self.glitches:
            v *= (1.0 + g[1] * math.sin(self.t * 3.0 + dx * 0.2))
        for p in self.pulses:
            progress = 1.0 - p[0] / max(1, p[0] + 1)
            v *= (1.0 + p[1] * math.sin(progress * math.pi))

        v *= self.brightness_mod
        if v < 0.03:
            return None
        return v, cos_theta

    # ---------- рендер ----------
    def draw(self, stdscr, oy, ox, view_w, view_h):
        cx = self.cx
        cy = self.cy

        # звёзды с линзированием
        for (x, y, color) in self.stars:
            sx, sy = x, y
            dx = x - cx
            dy = y - cy
            dist = math.hypot(dx, dy)
            # если рядом с дырой — сдвигаем наружу (гравитационная линза)
            if dist < self.r_out * 1.6 and dist > 0.5:
                factor = 1.0 + (self.r_out * 0.55) / (dist + 3.0)
                sx = int(round(cx + dx * factor))
                sy = int(round(cy + dy * factor))

            if 0 <= sx < view_w and 0 <= sy < view_h:
                attr = cpair(color)
                if color == 7:
                    attr |= curses.A_DIM
                attr = self._apply_dim(attr)
                safe_addstr(stdscr, oy + sy, ox + sx, '.', attr)

        # область диска и дуги
        r_outer = self.r_out + 2
        x_min = int(max(0, cx - r_outer))
        x_max = int(min(view_w, cx + r_outer + 1))
        y_min = int(max(0, cy - r_outer))
        y_max = int(min(view_h, cy + r_outer + 1))

        for y in range(y_min, y_max):
            dy = y - cy
            for x in range(x_min, x_max):
                dx = x - cx

                # горизонт событий — пустота
                r_horiz2 = dx * dx + (dy * 1.7) ** 2
                if r_horiz2 < self.r_horizon * self.r_horizon:
                    continue

                # фотонное кольцо — рисуем отдельно, пропускаем здесь
                # (оно перекрывает диск)
                r_phot2 = dx * dx + (dy * 1.7) ** 2
                if r_phot2 < self.r_photon * self.r_photon:
                    continue

                # берём максимум из диска и дуги
                res_disk = self._disk_value(dx, dy)
                res_arc = self._arc_value(dx, dy)

                res = None
                if res_disk and res_arc:
                    res = res_disk if res_disk[0] >= res_arc[0] else res_arc
                elif res_disk:
                    res = res_disk
                elif res_arc:
                    res = res_arc

                if res is None:
                    continue
                v, cos_theta = res

                g, attr = self._color_for(v, cos_theta)
                if g is None:
                    continue
                attr = self._apply_dim(attr)

                safe_addstr(stdscr, oy + y, ox + x, g, attr)

        # фотонное кольцо — тонкий яркий эллипс
        self._draw_photon_ring(stdscr, oy, ox, view_w, view_h)

        # падающие звёзды
        for s in self.infalling:
            self._draw_star(stdscr, oy, ox, s, view_w, view_h)

        # аномалии
        for a in self.anomalies:
            if a.visible(self.t):
                if 0 <= a.x < view_w and 0 <= a.y < view_h:
                    attr = cpair(6) | curses.A_BOLD
                    attr = self._apply_dim(attr)
                    safe_addstr(stdscr, oy + a.y, ox + a.x, '*', attr)

    def _draw_photon_ring(self, stdscr, oy, ox, view_w, view_h):
        n = 220
        r = self.r_photon
        for i in range(n):
            a = 2 * math.pi * i / n
            dx = r * math.cos(a)
            dy = r * math.sin(a) * 0.60
            x = int(round(self.cx + dx))
            y = int(round(self.cy + dy))
            if not (0 <= x < view_w and 0 <= y < view_h):
                continue

            # левая сторона ярче (доплер)
            bright = 0.5 + 0.5 * (-math.cos(a))

            if bright > 0.75:
                attr = cpair(1) | curses.A_BOLD
                ch = '█'
            elif bright > 0.55:
                attr = cpair(1)
                ch = '▓'
            elif bright > 0.35:
                attr = cpair(5) | curses.A_BOLD
                ch = '▒'
            elif bright > 0.18:
                attr = cpair(5) | curses.A_DIM
                ch = '░'
            else:
                attr = cpair(3) | curses.A_DIM
                ch = '·'

            attr = self._apply_dim(attr)
            safe_addstr(stdscr, oy + y, ox + x, ch, attr)

    def _draw_star(self, stdscr, oy, ox, s, view_w, view_h):
        for k, (r, a) in enumerate(s.trail):
            fade = (k + 1) / len(s.trail)
            dx = r * math.cos(a)
            dy = r * math.sin(a) * 0.5
            x = int(round(self.cx + dx))
            y = int(round(self.cy + dy))
            if 0 <= x < view_w and 0 <= y < view_h:
                if fade > 0.7:
                    attr = cpair(3)
                elif fade > 0.4:
                    attr = cpair(3) | curses.A_DIM
                else:
                    attr = cpair(4) | curses.A_DIM
                attr = self._apply_dim(attr)
                safe_addstr(stdscr, oy + y, ox + x, '·', attr)

        if s.flash > 0:
            r = self.r_horizon
            for i in range(40):
                a = 2 * math.pi * i / 40
                dx = r * math.cos(a)
                dy = r * math.sin(a) * 0.5
                x = int(round(self.cx + dx))
                y = int(round(self.cy + dy))
                if 0 <= x < view_w and 0 <= y < view_h:
                    safe_addstr(stdscr, oy + y, ox + x, '█',
                                cpair(1) | curses.A_BOLD)
        else:
            dx = s.r * math.cos(s.angle)
            dy = s.r * math.sin(s.angle) * 0.5
            x = int(round(self.cx + dx))
            y = int(round(self.cy + dy))
            if 0 <= x < view_w and 0 <= y < view_h:
                attr = cpair(1) | curses.A_BOLD
                attr = self._apply_dim(attr)
                safe_addstr(stdscr, oy + y, ox + x, '*', attr)


# ──────────────────────────────────────────────
# ЖУРНАЛ
# ──────────────────────────────────────────────
def draw_journal(stdscr, bh):
    sh, sw = stdscr.getmaxyx()
    stdscr.erase()
    stdscr.box()
    safe_addstr(stdscr, 1, 3, " ЖУРНАЛ НОЧИ ",
                curses.A_BOLD | curses.A_REVERSE)
    safe_addstr(stdscr, 1, sw - 32, " [M] закрыть · [R] очистить ",
                curses.A_DIM)

    lines = bh.journal[-30:] if bh.journal else []
    if not lines:
        safe_addstr(stdscr, 3, 3, "Ты ещё ничего не пропустил.",
                    cpair(4) | curses.A_DIM)
    else:
        y = 3
        for line in lines:
            if y >= sh - 3:
                break
            safe_addstr(stdscr, y, 3, line[:sw - 6], cpair(3))
            y += 1

    safe_addstr(stdscr, sh - 2, 3,
                f"всего записей: {len(bh.journal)} · файл: {LOG_PATH}",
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
    if sh < 16 or sw < 44:
        safe_addstr(stdscr, 0, 0, "Нужен терминал хотя бы 44×16.")
        stdscr.refresh()
        stdscr.getch()
        return

    W = sw - 4
    H = max(8, sh - LOG_ROWS - 5)

    bh = BlackHole(W, H)
    last = time.time()

    while True:
        now = time.time()
        dt = now - last
        last = now

        if bh.show_journal:
            draw_journal(stdscr, bh)
            try:
                key = stdscr.getch()
            except curses.error:
                key = -1
            if key in (ord('m'), ord('M'), 27, ord('q'), ord('Q')):
                bh.show_journal = False
            elif key in (ord('r'), ord('R')):
                bh.clear_journal()
            time.sleep(0.05)
            continue

        if not bh.paused:
            bh.acc += dt * bh.speed
            while bh.acc >= TICK:
                bh.tick()
                bh.acc -= TICK

        stdscr.erase()

        dim_marker = ""
        if bh.dim_level == 1:
            dim_marker = " · приглушено"
        elif bh.dim_level >= 2:
            dim_marker = " · глубокая ночь"
        header = (f" SGR-A · горизонт событий · "
                  f"{bh.event_count} событий{dim_marker} ")
        safe_addstr(stdscr, 0, 0, header.ljust(sw - 1)[:sw - 1],
                    curses.A_BOLD | curses.A_REVERSE)

        try:
            stdscr.hline(1, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
            stdscr.hline(2 + H, 1, curses.ACS_HLINE, sw - 2,
                         cpair(7) | curses.A_DIM)
        except curses.error:
            pass

        bh.draw(stdscr, oy=2, ox=2, view_w=W, view_h=H)

        log_y = 3 + H
        for i, line in enumerate(bh.journal[-LOG_ROWS:]):
            safe_addstr(stdscr, log_y + i, 2, line[:sw - 4],
                        cpair(7) | curses.A_DIM)

        footer = (" Q выход · Space пауза · N новая дыра · M журнал · "
                  "R очистить · +/− скорость ")
        safe_addstr(stdscr, sh - 1, 0, footer.ljust(sw - 1)[:sw - 1],
                    curses.A_REVERSE)

        if bh.paused:
            safe_addstr(stdscr, sh - 2, 2, " ПАУЗА ",
                        curses.A_BOLD | curses.A_REVERSE)

        sp = f" {bh.speed:.1f}× "
        safe_addstr(stdscr, sh - 2, max(2, sw - len(sp) - 2), sp,
                    cpair(3) | curses.A_BOLD)

        stdscr.refresh()

        try:
            key = stdscr.getch()
        except curses.error:
            key = -1

        if key in (ord('q'), ord('Q')):
            bh._log("сессия завершена")
            break
        elif key == ord(' '):
            bh.paused = not bh.paused
        elif key in (ord('n'), ord('N')):
            bh = BlackHole(W, H)
        elif key in (ord('m'), ord('M')):
            bh.show_journal = True
        elif key in (ord('r'), ord('R')):
            bh.clear_journal()
        elif key in (ord('+'), ord('=')):
            bh.speed = min(20.0, bh.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            bh.speed = max(0.2, bh.speed / 1.5)

        time.sleep(0.04)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
