#!/usr/bin/env python3
"""
МУРАВЕЙНИК — живая колония муравьёв в терминале.

Управление:
  Q        выход
  Space    пауза
  N        новый муравейник
  + / -    скорость
"""
import curses
import random
import sys
import locale
import time
from collections import deque

locale.setlocale(locale.LC_ALL, "")

TICK = 0.08
LOG_ROWS = 3

# клетки
DIRT = 0
TUNNEL = 1
CHAMBER = 2
SURFACE = 3
SKY = 4

# роли
ROLE_WORKER = 'worker'
ROLE_SOLDIER = 'soldier'
ROLE_NURSE = 'nurse'
ROLE_QUEEN = 'queen'

# времена года
SEASONS = ['ВЕСНА', 'ЛЕТО', 'ОСЕНЬ', 'ЗИМА']

# время
TICKS_PER_DAY = 1400
DAYS_PER_SEASON = 3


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


class Ant:
    def __init__(self, x, y, role=ROLE_WORKER):
        self.x = x
        self.y = y
        self.role = role
        self.carrying = False
        self.target = None
        self.age = 0
        self.hp = 2 if role == ROLE_SOLDIER else 1
        self.attack_cd = 0

    @property
    def is_combat(self):
        return self.role == ROLE_SOLDIER


class Enemy:
    def __init__(self, x, y, kind='beetle'):
        self.x = x
        self.y = y
        self.kind = kind
        self.hp = 6
        self.attack_cd = 0
        self.target = None


class World:
    def __init__(self, W, H):
        self.W = W
        self.H = H
        self.surface_y = max(3, H // 4)

        # рельеф
        self.grid = []
        for y in range(H):
            if y < self.surface_y:
                self.grid.append([SKY]*W)
            elif y == self.surface_y:
                self.grid.append([SURFACE]*W)
            else:
                self.grid.append([DIRT]*W)

        # феромоны
        self.phero = [[0.0]*W for _ in range(H)]

        self.cx = W // 2

        # шахта
        for y in range(self.surface_y + 1, H - 4):
            for dx in (-1, 0, 1):
                x = self.cx + dx
                if 0 <= x < W:
                    self.grid[y][x] = TUNNEL

        # королева
        qy = H - 3
        for y in range(qy - 1, min(H, qy + 2)):
            for x in range(self.cx - 4, self.cx + 5):
                if 0 <= x < W:
                    self.grid[y][x] = CHAMBER
        self.queen_pos = (self.cx, qy)

        # ясли
        ny = self.surface_y + 5
        if ny < H - 4:
            for y in range(ny - 1, ny + 2):
                for x in range(self.cx - 3, self.cx + 4):
                    if 0 <= x < W:
                        self.grid[y][x] = CHAMBER
        self.nursery_pos = (self.cx, ny)

        # кладовая
        sx = self.cx + 9
        sy = qy
        if sx + 3 >= W:
            sx = self.cx - 9
        if sx - 3 < 0:
            sx = self.cx - 6
        for y in range(sy - 1, min(H, sy + 2)):
            for x in range(sx - 2, sx + 3):
                if 0 <= x < W:
                    self.grid[y][x] = CHAMBER
        if sx > self.cx:
            for x in range(self.cx + 4, sx - 1):
                if 0 <= x < W:
                    self.grid[sy][x] = TUNNEL
        else:
            for x in range(sx + 3, self.cx - 3):
                if 0 <= x < W:
                    self.grid[sy][x] = TUNNEL
        self.storage_pos = (sx, sy)

        # муравьи
        self.ants = []
        self.queen = Ant(self.cx, qy, role=ROLE_QUEEN)
        self.ants.append(self.queen)
        for _ in range(5):
            x = self.cx + random.choice([-1, 0, 1])
            y = random.randint(self.surface_y + 2, H - 5)
            if self.grid[y][x] in (TUNNEL, CHAMBER):
                self.ants.append(Ant(x, y, ROLE_WORKER))

        # яйца и личинки
        self.eggs = []
        self.larvae = []
        self.cocoons = []

        # корм на поверхности
        self.food = []
        for _ in range(3):
            self.food.append((random.randint(5, W - 6), self.surface_y))
        self.food_storage = 3

        # враги
        self.enemies = []
        self.enemy_timer = random.randint(800, 1500)

        # время
        self.tick_count = 0
        self.day = 1
        self.season_idx = 0

        # журнал
        self.journal = []
        self.events_count = 0
        self._log("муравейник основан")
        self._log(f"время года: {SEASONS[0]}")

        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.food_spawn_timer = random.randint(80, 200)
        self.egg_timer = random.randint(60, 120)

        self.dist_surface = None
        self.dist_nest = None
        self.dist_enemy = None
        self._recompute_distances()

    def _log(self, text):
        self.journal.append(text)
        if len(self.journal) > 200:
            self.journal = self.journal[-200:]
        self.events_count += 1

    # ---------- время / сезоны ----------
    def season(self):
        return SEASONS[self.season_idx]

    def is_night(self):
        phase = self.tick_count % TICKS_PER_DAY
        return phase < TICKS_PER_DAY * 0.25 or phase > TICKS_PER_DAY * 0.75

    def day_phase(self):
        """0..1 — где сейчас солнце на небе."""
        return (self.tick_count % TICKS_PER_DAY) / TICKS_PER_DAY

    # ---------- BFS ----------
    def _recompute_distances(self):
        starts = [(x, self.surface_y) for x in range(self.W)]
        self.dist_surface = self._bfs_from(starts)
        qx, qy = self.queen_pos
        starts = []
        for dx in range(-3, 4):
            for dy in range(-1, 2):
                starts.append((qx + dx, qy + dy))
        self.dist_nest = self._bfs_from(starts)
        # до врагов
        if self.enemies:
            starts = [(e.x, e.y) for e in self.enemies]
            self.dist_enemy = self._bfs_from_surface(starts)
        else:
            self.dist_enemy = None

    def _bfs_from_surface(self, starts):
        dist = [[-1]*self.W for _ in range(self.H)]
        q = deque()
        for x, y in starts:
            if 0 <= x < self.W and 0 <= y < self.H:
                if dist[y][x] == -1:
                    dist[y][x] = 0
                    q.append((x, y))
        while q:
            x, y = q.popleft()
            d = dist[y][x] + 1
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < self.W and 0 <= ny < self.H:
                    # врагов ищем по всей поверхности
                    if dist[ny][nx] == -1:
                        dist[ny][nx] = d
                        q.append((nx, ny))
        return dist

    def _bfs_from(self, starts):
        dist = [[-1]*self.W for _ in range(self.H)]
        q = deque()
        for x, y in starts:
            if 0 <= x < self.W and 0 <= y < self.H:
                if self.grid[y][x] in (TUNNEL, CHAMBER, SURFACE):
                    if dist[y][x] == -1:
                        dist[y][x] = 0
                        q.append((x, y))
        while q:
            x, y = q.popleft()
            d = dist[y][x] + 1
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < self.W and 0 <= ny < self.H:
                    if dist[ny][nx] == -1 and self.grid[ny][nx] in (TUNNEL, CHAMBER, SURFACE):
                        dist[ny][nx] = d
                        q.append((nx, ny))
        return dist

    def _step_toward(self, ant, dist_field):
        if dist_field is None:
            self._random_walk(ant)
            return
        x, y = ant.x, ant.y
        current = dist_field[y][x]
        if current == -1 or current <= 0:
            self._random_walk(ant)
            return
        best_cells = []
        best_score = current
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < self.W and 0 <= ny < self.H:
                nd = dist_field[ny][nx]
                if nd != -1 and nd < best_score:
                    best_score = nd
                    best_cells = [(nx, ny)]
                elif nd == best_score and nd < current:
                    best_cells.append((nx, ny))
        if best_cells:
            ant.x, ant.y = random.choice(best_cells)
        else:
            self._random_walk(ant)

    def _random_walk(self, ant):
        options = []
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = ant.x + dx, ant.y + dy
            if 0 <= nx < self.W and 0 <= ny < self.H:
                if self.grid[ny][nx] in (TUNNEL, CHAMBER, SURFACE):
                    options.append((nx, ny))
        if options:
            # предпочитаем феромон
            weights = []
            for nx, ny in options:
                weights.append(1.0 + self.phero[ny][nx] * 3.0)
            total = sum(weights)
            r = random.uniform(0, total)
            acc = 0
            for (nx, ny), w in zip(options, weights):
                acc += w
                if r <= acc:
                    ant.x, ant.y = nx, ny
                    return
            ant.x, ant.y = random.choice(options)

    def _try_dig(self, ant):
        if self.season() == 'ЗИМА' and random.random() < 0.7:
            # зимой почти не копают
            self._random_walk(ant)
            return

        candidates = []
        x, y = ant.x, ant.y
        for dx in range(-3, 4):
            for dy in range(-3, 4):
                if abs(dx) + abs(dy) > 4:
                    continue
                nx, ny = x + dx, y + dy
                if not (0 <= nx < self.W and 0 <= ny < self.H):
                    continue
                if self.grid[ny][nx] != DIRT:
                    continue
                adj = False
                for ddx, ddy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ax, ay = nx + ddx, ny + ddy
                    if 0 <= ax < self.W and 0 <= ay < self.H:
                        if self.grid[ay][ax] in (TUNNEL, CHAMBER):
                            adj = True
                            break
                if not adj:
                    continue
                weight = 1.0 + (ny - self.surface_y) * 0.15
                if ny > y:
                    weight *= 1.3
                elif ny < y - 1:
                    weight *= 0.5
                candidates.append((nx, ny, weight))

        if not candidates:
            self._random_walk(ant)
            return

        total = sum(c[2] for c in candidates)
        r = random.uniform(0, total)
        acc = 0
        chosen = candidates[0][:2]
        for c in candidates:
            acc += c[2]
            if r <= acc:
                chosen = (c[0], c[1])
                break

        nx, ny = chosen
        self.grid[ny][nx] = TUNNEL
        if abs(nx - x) + abs(ny - y) == 1:
            ant.x, ant.y = nx, ny
        else:
            step_x = 0 if nx == x else (1 if nx > x else -1)
            step_y = 0 if ny == y else (1 if ny > y else -1)
            for dx, dy in ((step_x, 0), (0, step_y)):
                sx, sy = x + dx, y + dy
                if 0 <= sx < self.W and 0 <= sy < self.H:
                    if self.grid[sy][sx] in (TUNNEL, CHAMBER, SURFACE):
                        ant.x, ant.y = sx, sy
                        break

    # ---------- ход ----------
    def tick(self):
        self.tick_count += 1

        if self.tick_count % 3 == 0:
            self._recompute_distances()

        # день/ночь
        if self.tick_count % TICKS_PER_DAY == 0:
            self.day += 1
            self._log(f"день {self.day}")
            if (self.day - 1) % DAYS_PER_SEASON == 0:
                self.season_idx = (self.season_idx + 1) % 4
                self._log(f"время года: {SEASONS[self.season_idx]}")

        # феромоны испаряются
        evap = 0.998
        for y in range(self.H):
            row = self.phero[y]
            for x in range(self.W):
                if row[x] > 0.001:
                    row[x] *= evap
                elif row[x] > 0:
                    row[x] = 0

        # корм
        season = self.season()
        night = self.is_night()
        self.food_spawn_timer -= 1
        if self.food_spawn_timer <= 0 and len(self.food) < 10:
            rate = {'ВЕСНА': 1.0, 'ЛЕТО': 0.8, 'ОСЕНЬ': 0.6, 'ЗИМА': 0.15}[season]
            if night:
                rate *= 0.4
            if random.random() < rate:
                x = random.randint(2, self.W - 3)
                self.food.append((x, self.surface_y))
                self._log("корм на поверхности")
            self.food_spawn_timer = random.randint(120, 260)

        # королева
        self.egg_timer -= 1
        if self.egg_timer <= 0 and self.food_storage >= 2:
            # зимой не откладывает
            if season != 'ЗИМА':
                self.food_storage -= 2
                ex = self.queen_pos[0] + random.randint(-3, 3)
                ey = self.queen_pos[1]
                self.eggs.append([ex, ey, 0])
                self._log("королева отложила яйцо")
            self.egg_timer = random.randint(150, 300)

        # яйцо → личинка
        nurse_near = self._count_nurses_near_nursery()
        larva_speed = 1 + nurse_near * 0.5
        for egg in self.eggs[:]:
            egg[2] += larva_speed
            if egg[2] > 120:
                self.eggs.remove(egg)
                self.larvae.append([egg[0], egg[1], 0])

        # личинка → куколка
        for larva in self.larvae[:]:
            larva[2] += larva_speed
            if larva[2] > 200:
                self.larvae.remove(larva)
                self.cocoons.append([larva[0], larva[1], 0])

        # куколка → муравей
        for coc in self.cocoons[:]:
            coc[2] += 1
            if coc[2] > 100:
                self.cocoons.remove(coc)
                if len(self.ants) < 60:
                    # определяем роль
                    r = random.random()
                    # если много врагов бывает — делаем солдата
                    if r < 0.15:
                        role = ROLE_SOLDIER
                    elif r < 0.30:
                        role = ROLE_NURSE
                    else:
                        role = ROLE_WORKER
                    self.ants.append(Ant(coc[0], coc[1], role))
                    self._log(f"родился {role}")

        # спавн врагов
        self.enemy_timer -= 1
        if self.enemy_timer <= 0:
            if season != 'ЗИМА' and not night and len(self.enemies) < 3:
                if random.random() < 0.7:
                    x = random.choice([3, self.W - 4])
                    self.enemies.append(Enemy(x, self.surface_y))
                    self._log("на поверхности враг!")
            self.enemy_timer = random.randint(800, 2000)

        # движение врагов
        for e in self.enemies[:]:
            self._tick_enemy(e)

        # муравьи
        for ant in self.ants[:]:
            if ant.role == ROLE_QUEEN:
                if random.random() < 0.01:
                    self._random_walk(ant)
                    self.queen_pos = (ant.x, ant.y)
                continue

            ant.age += 1
            if ant.attack_cd > 0:
                ant.attack_cd -= 1

            # смерть от старости
            if ant.age > 3000 and random.random() < 0.005:
                self.ants.remove(ant)
                self._log(f"{ant.role} погиб от старости")
                continue

            # муравьи оставляют феромон
            self.phero[ant.y][ant.x] = min(1.0, self.phero[ant.y][ant.x] + 0.15)

            # логика роли
            if ant.role == ROLE_NURSE:
                self._tick_nurse(ant)
            elif ant.role == ROLE_SOLDIER:
                self._tick_soldier(ant)
            else:
                self._tick_worker(ant)

    def _count_nurses_near_nursery(self):
        nx, ny = self.nursery_pos
        count = 0
        for a in self.ants:
            if a.role == ROLE_NURSE:
                if abs(a.x - nx) <= 5 and abs(a.y - ny) <= 3:
                    count += 1
        return count

    def _tick_nurse(self, ant):
        nx, ny = self.nursery_pos
        # сидят у яслей
        if random.random() < 0.5:
            # если близко — двигаются в радиусе
            if abs(ant.x - nx) <= 4 and abs(ant.y - ny) <= 2:
                if random.random() < 0.3:
                    self._random_walk(ant)
            else:
                self._step_toward(ant, self._field_to(nx, ny))

    def _field_to(self, tx, ty):
        """BFS от одной точки."""
        dist = [[-1]*self.W for _ in range(self.H)]
        if not (0 <= tx < self.W and 0 <= ty < self.H):
            return dist
        q = deque()
        dist[ty][tx] = 0
        q.append((tx, ty))
        while q:
            x, y = q.popleft()
            d = dist[y][x] + 1
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < self.W and 0 <= ny < self.H:
                    if dist[ny][nx] == -1 and self.grid[ny][nx] in (TUNNEL, CHAMBER, SURFACE):
                        dist[ny][nx] = d
                        q.append((nx, ny))
        return dist

    def _tick_soldier(self, ant):
        # если есть враг — идём к нему
        if self.enemies:
            # ищем ближайшего
            best = min(self.enemies, key=lambda e: abs(e.x - ant.x) + abs(e.y - ant.y))
            if best is not None:
                if abs(ant.x - best.x) <= 1 and abs(ant.y - best.y) <= 1:
                    # атакуем
                    if ant.attack_cd <= 0:
                        best.hp -= 2
                        ant.attack_cd = 3
                        if best.hp <= 0:
                            self.enemies.remove(best)
                            self._log("солдат убил врага")
                            # дроп корма
                            if random.random() < 0.7:
                                self.food.append((best.x, self.surface_y))
                        return
                # идём к нему
                if ant.y > self.surface_y:
                    self._step_toward(ant, self.dist_surface)
                else:
                    if random.random() < 0.7:
                        dx = 1 if best.x > ant.x else (-1 if best.x < ant.x else 0)
                        if dx != 0:
                            nx = ant.x + dx
                            if 0 <= nx < self.W:
                                ant.x = nx
                    else:
                        self._random_walk(ant)
                return
        # нет врагов — патрулируют у поверхности
        if ant.y > self.surface_y + 3:
            self._step_toward(ant, self.dist_surface)
        else:
            if random.random() < 0.3:
                self._random_walk(ant)

    def _tick_worker(self, ant):
        if ant.carrying:
            sx, sy = self.storage_pos
            if abs(ant.x - sx) <= 2 and abs(ant.y - sy) <= 1:
                ant.carrying = False
                self.food_storage += 1
                self._log("корм доставлен")
            else:
                self._step_toward(ant, self.dist_nest)
        elif ant.target is not None:
            fx, fy = ant.target
            if ant.target not in self.food:
                ant.target = None
                return
            if abs(ant.x - fx) <= 1 and abs(ant.y - fy) <= 0:
                self.food.remove(ant.target)
                ant.carrying = True
                ant.target = None
                return
            if ant.y > self.surface_y:
                self._step_toward(ant, self.dist_surface)
            else:
                dx = 1 if fx > ant.x else (-1 if fx < ant.x else 0)
                if dx != 0:
                    nx = ant.x + dx
                    if 0 <= nx < self.W:
                        ant.x = nx
        elif self.food:
            best = None
            best_d = None
            for f in self.food:
                d = abs(f[0] - ant.x) + abs(f[1] - ant.y) * 2
                if best_d is None or d < best_d:
                    best_d = d
                    best = f
            ant.target = best
        else:
            # копаем или бродим
            night = self.is_night()
            dig_chance = 0.55 if not night else 0.25
            if self.season() == 'ЗИМА':
                dig_chance *= 0.3
            if random.random() < dig_chance:
                self._try_dig(ant)
            else:
                self._random_walk(ant)

    def _tick_enemy(self, e):
        if e.attack_cd > 0:
            e.attack_cd -= 1
        # ближайший муравей
        if not self.ants:
            # нет муравьёв — уходит
            if random.random() < 0.3:
                e.x += random.choice([-1, 1])
            return

        candidates = [a for a in self.ants if a.role != ROLE_QUEEN]
        if not candidates:
            return
        target = min(candidates, key=lambda a: abs(a.x - e.x) + abs(a.y - e.y))

        # если рядом — атакует
        if abs(target.x - e.x) <= 1 and abs(target.y - e.y) <= 1:
            if e.attack_cd <= 0:
                target.hp -= 1
                e.attack_cd = 4
                if target.hp <= 0:
                    self.ants.remove(target)
                    self._log("муравей убит")
            return

        # идём к нему
        dx = 1 if target.x > e.x else (-1 if target.x < e.x else 0)
        dy = 1 if target.y > e.y else (-1 if target.y < e.y else 0)
        # на поверхности
        if e.y <= self.surface_y:
            if dx != 0 and random.random() < 0.6:
                nx = e.x + dx
                if 0 <= nx < self.W:
                    e.x = nx
            elif dy != 0 and random.random() < 0.2:
                ny = e.y + dy
                if self.surface_y - 1 <= ny < self.H:
                    e.y = ny
        else:
            # спускается в шахту
            if dy > 0 and random.random() < 0.5:
                # проверим, что там
                ny = e.y + 1
                if 0 <= ny < self.H and self.grid[ny][e.x] in (TUNNEL, CHAMBER):
                    e.y = ny
                else:
                    if dx != 0:
                        nx = e.x + dx
                        if 0 <= nx < self.W and self.grid[e.y][nx] in (TUNNEL, CHAMBER):
                            e.x = nx

    # ---------- рендер ----------
    def draw(self, stdscr, oy, ox, view_w, view_h):
        phase = self.day_phase()
        night = self.is_night()

        # солнце или луна в небе
        sun_x = int(phase * self.W)
        sun_y = 1
        for y in range(min(self.H, view_h)):
            for x in range(min(self.W, view_w)):
                cell = self.grid[y][x]
                if cell == SKY:
                    if x == sun_x and y == sun_y:
                        if night:
                            safe_addstr(stdscr, oy + y, ox + x, '☾',
                                        cpair(1) | curses.A_BOLD)
                        else:
                            season = self.season()
                            if season == 'ВЕСНА':
                                c = 3
                            elif season == 'ЛЕТО':
                                c = 3
                            elif season == 'ОСЕНЬ':
                                c = 4
                            else:
                                c = 1
                            safe_addstr(stdscr, oy + y, ox + x, '☼',
                                        cpair(c) | curses.A_BOLD)
                    elif night and (x * 7 + y * 11) % 89 == 0:
                        safe_addstr(stdscr, oy + y, ox + x, '·',
                                    cpair(1) | curses.A_DIM)
                    else:
                        safe_addstr(stdscr, oy + y, ox + x, ' ', 0)
                elif cell == SURFACE:
                    # цвет травы зависит от сезона
                    season = self.season()
                    if season == 'ВЕСНА':
                        attr = cpair(2) | curses.A_BOLD
                    elif season == 'ЛЕТО':
                        attr = cpair(2)
                    elif season == 'ОСЕНЬ':
                        attr = cpair(3)
                    else:
                        attr = cpair(1) | curses.A_DIM
                    if night:
                        attr |= curses.A_DIM
                    safe_addstr(stdscr, oy + y, ox + x, '═', attr)
                elif cell == DIRT:
                    h = (x * 73856093 ^ y * 19349663) & 0xffff
                    if h % 11 == 0:
                        ch = '░'
                    elif h % 5 == 0:
                        ch = '▒'
                    else:
                        ch = '▓'
                    safe_addstr(stdscr, oy + y, ox + x, ch,
                                cpair(3) | curses.A_DIM)
                elif cell == TUNNEL or cell == CHAMBER:
                    pv = self.phero[y][x]
                    if pv > 0.15:
                        # следы
                        if pv > 0.6:
                            ch = '·'
                            attr = cpair(3) | curses.A_BOLD
                        elif pv > 0.3:
                            ch = '.'
                            attr = cpair(3)
                        else:
                            ch = ','
                            attr = cpair(3) | curses.A_DIM
                        safe_addstr(stdscr, oy + y, ox + x, ch, attr)
                    else:
                        safe_addstr(stdscr, oy + y, ox + x, ' ', 0)

        # кладовая
        sx, sy = self.storage_pos
        n = min(self.food_storage, 12)
        for i in range(n):
            px = sx - 2 + (i % 5)
            py = sy - 1 + (i // 5)
            if 0 <= px < view_w and 0 <= py < view_h:
                safe_addstr(stdscr, oy + py, ox + px, '*',
                            cpair(4) | curses.A_BOLD)

        # корм на поверхности
        for fx, fy in self.food:
            if 0 <= fx < view_w and 0 <= fy < view_h:
                safe_addstr(stdscr, oy + fy, ox + fx, '*',
                            cpair(4) | curses.A_BOLD)

        # яйца
        for ex, ey, age in self.eggs:
            if 0 <= ex < view_w and 0 <= ey < view_h:
                safe_addstr(stdscr, oy + ey, ox + ex, '·',
                            cpair(1) | curses.A_DIM)

        # личинки
        for lx, ly, age in self.larvae:
            if 0 <= lx < view_w and 0 <= ly < view_h:
                safe_addstr(stdscr, oy + ly, ox + lx, 'o', cpair(1))

        # куколки
        for cx_, cy_, age in self.cocoons:
            if 0 <= cx_ < view_w and 0 <= cy_ < view_h:
                safe_addstr(stdscr, oy + cy_, ox + cx_, 'O', cpair(1) | curses.A_BOLD)

        # враги
        for e in self.enemies:
            if 0 <= e.x < view_w and 0 <= e.y < view_h:
                if e.kind == 'beetle':
                    ch = 'B'
                else:
                    ch = 'S'
                safe_addstr(stdscr, oy + e.y, ox + e.x, ch,
                            cpair(4) | curses.A_BOLD)

        # муравьи
        for ant in self.ants:
            if not (0 <= ant.x < view_w and 0 <= ant.y < view_h):
                continue
            if ant.role == ROLE_QUEEN:
                safe_addstr(stdscr, oy + ant.y, ox + ant.x, 'Ω',
                            cpair(6) | curses.A_BOLD)
            elif ant.role == ROLE_SOLDIER:
                safe_addstr(stdscr, oy + ant.y, ox + ant.x, 'a',
                            cpair(4) | curses.A_BOLD)
            elif ant.role == ROLE_NURSE:
                safe_addstr(stdscr, oy + ant.y, ox + ant.x, 'a',
                            cpair(5))
            elif ant.carrying:
                safe_addstr(stdscr, oy + ant.y, ox + ant.x, 'a',
                            cpair(2) | curses.A_BOLD)
            else:
                safe_addstr(stdscr, oy + ant.y, ox + ant.x, 'a', cpair(3))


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

    world = World(W, H)
    last = time.time()

    while True:
        now = time.time()
        dt = now - last
        last = now

        if not world.paused:
            world.acc += dt * world.speed
            while world.acc >= TICK:
                world.tick()
                world.acc -= TICK

        stdscr.erase()

        # посчитаем роли
        workers = sum(1 for a in world.ants if a.role == ROLE_WORKER)
        soldiers = sum(1 for a in world.ants if a.role == ROLE_SOLDIER)
        nurses = sum(1 for a in world.ants if a.role == ROLE_NURSE)

        season = world.season()
        time_of_day = "ночь" if world.is_night() else "день"
        header = (
            f" МУРАВЕЙНИК · {season} · {time_of_day} {world.day} · "
            f"раб: {workers} солд: {soldiers} нянь: {nurses} · "
            f"корм: {world.food_storage} · врагов: {len(world.enemies)} "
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

        world.draw(stdscr, oy=2, ox=2, view_w=W, view_h=H)

        log_y = 3 + H
        for i, line in enumerate(world.journal[-LOG_ROWS:]):
            safe_addstr(stdscr, log_y + i, 2, line[:sw - 4],
                        cpair(7) | curses.A_DIM)

        footer = " Q выход · Space пауза · N новый муравейник · +/− скорость "
        safe_addstr(stdscr, sh - 1, 0, footer.ljust(sw - 1)[:sw - 1],
                    curses.A_REVERSE)

        if world.paused:
            safe_addstr(stdscr, sh - 2, 2, " ПАУЗА ",
                        curses.A_BOLD | curses.A_REVERSE)

        sp = f" {world.speed:.1f}× "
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
            world.paused = not world.paused
        elif key in (ord('n'), ord('N')):
            world = World(W, H)
        elif key in (ord('+'), ord('=')):
            world.speed = min(20.0, world.speed * 1.5)
        elif key in (ord('-'), ord('_')):
            world.speed = max(0.2, world.speed / 1.5)

        time.sleep(0.03)


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
