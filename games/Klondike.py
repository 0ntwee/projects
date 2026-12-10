#!/usr/bin/env python3
"""
КОСЫНКА — пасьянс в терминале (Klondike).
Зависимостей нет: только стандартная библиотека Python 3.

Управление:
  ← ↑ ↓ →    навигация
  Enter      взять / положить
  Space      автоматически положить карту в дом
  A          автораскладка
  U          отмена хода
  N          новая игра
  Esc        отменить удержание
  Q          выход
"""
import curses
import random
import sys
import copy
import locale

locale.setlocale(locale.LC_ALL, "")

SUITS = "♠♥♦♣"


def rank_str(r):
    if r == 1:  return " A"
    if r == 10: return "10"
    if r == 11: return " J"
    if r == 12: return " Q"
    if r == 13: return " K"
    return " " + str(r)


def card_str(card):
    return "[" + rank_str(card[0]) + SUITS[card[1]] + "]"


def is_red(suit):
    return suit in (1, 2)


# ──────────────────────────────────────────────
# ЦВЕТА
# ──────────────────────────────────────────────
def cpair(n):
    return curses.color_pair(n) if curses.has_colors() else curses.A_NORMAL


def init_colors():
    if not curses.has_colors():
        return
    curses.start_color()
    try:
        curses.use_default_colors()
    except curses.error:
        pass
    curses.init_pair(1, curses.COLOR_WHITE,  -1)
    curses.init_pair(2, curses.COLOR_BLUE,   -1)
    curses.init_pair(3, curses.COLOR_RED,    -1)
    curses.init_pair(4, curses.COLOR_WHITE,  -1)
    curses.init_pair(5, curses.COLOR_YELLOW, -1)


def safe_addstr(stdscr, y, x, text, attr=0):
    """Безопасный addstr — не падает в правом нижнем углу."""
    if not text:
        return
    h, w = stdscr.getmaxyx()
    if y < 0 or y >= h or x < 0 or x >= w:
        return
    max_len = w - x
    # на последней строке оставляем правую клетку нетронутой —
    # иначе ncurses отдаёт ERR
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


def safe_hline(stdscr, y, x, ch, n, attr=0):
    h, w = stdscr.getmaxyx()
    if y < 0 or y >= h or x < 0 or x >= w or n <= 0:
        return
    n = min(n, w - x)
    if y == h - 1:
        n -= 1
    if n <= 0:
        return
    try:
        stdscr.hline(y, x, ch, n, attr)
    except curses.error:
        pass


# ──────────────────────────────────────────────
# ИГРА
# ──────────────────────────────────────────────
class Game:
    def __init__(self):
        deck = [[r, s, False] for r in range(1, 14) for s in range(4)]
        random.shuffle(deck)

        self.tableau = [[] for _ in range(7)]
        for row in range(7):
            for col in range(row, 7):
                card = deck.pop()
                card[2] = (row == col)
                self.tableau[col].append(card)

        self.stock = deck
        self.waste = []
        self.foundations = [[], [], [], []]

        self.cur_pile = 6
        self.cur_row = 0
        self.held = None
        self.held_src = None
        self.msg = "Стрелки — навигация, Enter — взять."
        self.moves = 0
        self.won = False
        self.history = []
        self.adjust_row()

    def pile(self, idx):
        if idx == 0: return self.stock
        if idx == 1: return self.waste
        if 2 <= idx <= 5: return self.foundations[idx - 2]
        return self.tableau[idx - 6]

    def snapshot(self):
        return (
            copy.deepcopy(self.tableau),
            copy.deepcopy(self.stock),
            copy.deepcopy(self.waste),
            copy.deepcopy(self.foundations),
            self.moves,
        )

    def restore(self, snap):
        self.tableau, self.stock, self.waste, self.foundations, self.moves = snap

    def push_undo(self):
        self.history.append(self.snapshot())
        if len(self.history) > 60:
            self.history.pop(0)

    def undo(self):
        if not self.history:
            self.msg = "Нечего отменять."
            return
        self.restore(self.history.pop())
        self.held = None
        self.held_src = None
        self.won = False
        self.adjust_row()
        self.msg = "Ход отменён."

    def adjust_row(self):
        p = self.pile(self.cur_pile)
        if self.cur_pile >= 6 and p:
            first = None
            for i, c in enumerate(p):
                if c[2]:
                    first = i
                    break
            if first is None:
                first = len(p) - 1
            self.cur_row = max(first, min(len(p) - 1, self.cur_row))
        else:
            self.cur_row = 0

    def move_cursor(self, dx, dy):
        if dx:
            self.cur_pile = max(0, min(12, self.cur_pile + dx))
            self.cur_row = 0
            self.adjust_row()
        if dy and self.cur_pile >= 6:
            p = self.tableau[self.cur_pile - 6]
            if not p:
                self.cur_row = 0
                return
            first = None
            for i, c in enumerate(p):
                if c[2]:
                    first = i
                    break
            if first is None:
                first = len(p) - 1
            self.cur_row = max(first, min(len(p) - 1, self.cur_row + dy))

    def pick_or_drop(self):
        if self.held:
            self.try_drop()
        else:
            self.try_pick()

    def try_pick(self):
        idx = self.cur_pile

        if idx == 0:
            if not self.stock:
                if not self.waste:
                    self.msg = "Сток и сброс пусты."
                    return
                self.push_undo()
                self.stock = list(reversed(self.waste))
                for c in self.stock:
                    c[2] = False
                self.waste = []
                self.moves += 1
                self.msg = "Сброс перевёрнут в сток."
                return
            self.push_undo()
            c = self.stock.pop()
            c[2] = True
            self.waste.append(c)
            self.moves += 1
            self.msg = "Открыта " + card_str(c)
            return

        if idx == 1:
            if not self.waste:
                self.msg = "Сброс пуст."
                return
            self.push_undo()
            self.held = [self.waste.pop()]
            self.held_src = ("waste",)
            self.msg = "Взято: " + card_str(self.held[0])
            return

        if 2 <= idx <= 5:
            f = self.foundations[idx - 2]
            if not f:
                self.msg = "Дом пуст."
                return
            self.push_undo()
            self.held = [f.pop()]
            self.held_src = ("foundation", idx - 2)
            self.msg = "Взято: " + card_str(self.held[0])
            return

        col = self.tableau[idx - 6]
        if not col:
            self.msg = "Колонка пуста."
            return
        if not col[self.cur_row][2]:
            self.msg = "Карта закрыта."
            return
        for i in range(self.cur_row, len(col) - 1):
            c1 = col[i]
            c2 = col[i + 1]
            if c2[0] != c1[0] - 1 or is_red(c1[1]) == is_red(c2[1]):
                self.msg = "Эту группу нельзя взять."
                return
        self.push_undo()
        self.held = col[self.cur_row:]
        self.tableau[idx - 6] = col[:self.cur_row]
        self.held_src = ("tableau", idx - 6)
        self.msg = "Взято: " + card_str(self.held[0])

        col = self.tableau[idx - 6]
        if col and not col[-1][2]:
            col[-1][2] = True
        self.adjust_row()

    def try_drop(self):
        idx = self.cur_pile
        cards = self.held
        if not cards:
            return
        top = cards[0]

        if idx in (0, 1):
            self.msg = "Сюда нельзя."
            return

        if 2 <= idx <= 5:
            f_idx = idx - 2
            if len(cards) != 1:
                self.msg = "В дом — по одной карте."
                return
            if top[1] != f_idx:
                self.msg = "Не та масть."
                return
            f = self.foundations[f_idx]
            expect = len(f) + 1
            if top[0] != expect:
                self.msg = f"Нужно {rank_str(expect).strip()}{SUITS[f_idx]}"
                return
            f.append(top)
            self.held = None
            self.held_src = None
            self.moves += 1
            self.msg = "В дом: " + card_str(top)
            self.check_win()
            return

        col = self.tableau[idx - 6]
        if col:
            bottom = col[-1]
            if not bottom[2]:
                self.msg = "Карта закрыта."
                return
            if bottom[0] != top[0] + 1 or is_red(bottom[1]) == is_red(top[1]):
                self.msg = "Не по правилам."
                return
        else:
            if top[0] != 13:
                self.msg = "На пустую колонку — только король."
                return

        for c in cards:
            col.append(c)
        self.held = None
        self.held_src = None
        self.moves += 1
        self.msg = "Ход сделан."

    def cancel_held(self):
        if self.held:
            self.undo()

    def auto_foundation(self):
        if self.held:
            return
        idx = self.cur_pile
        if idx == 1 and self.waste:
            self._try_auto(self.waste[-1], source="waste")
        elif 6 <= idx <= 12 and self.tableau[idx - 6]:
            card = self.tableau[idx - 6][-1]
            if card[2]:
                self._try_auto(card, source="tableau")

    def _try_auto(self, card, source):
        f_idx = card[1]
        f = self.foundations[f_idx]
        expect = len(f) + 1
        if card[0] != expect:
            self.msg = "В дом пока нельзя."
            return
        self.push_undo()
        if source == "waste":
            self.waste.pop()
        elif source == "tableau":
            col = self.tableau[self.cur_pile - 6]
            col.pop()
            if col and not col[-1][2]:
                col[-1][2] = True
        f.append(card)
        self.moves += 1
        self.msg = "В дом: " + card_str(card)
        self.check_win()

    def auto_all(self):
        for _ in range(40):
            moved = False

            if self.waste:
                c = self.waste[-1]
                f = self.foundations[c[1]]
                if c[0] == len(f) + 1:
                    self.push_undo()
                    self.waste.pop()
                    f.append(c)
                    self.moves += 1
                    moved = True
                    continue

            for i in range(7):
                col = self.tableau[i]
                if not col:
                    continue
                c = col[-1]
                if not c[2]:
                    continue
                f = self.foundations[c[1]]
                if c[0] == len(f) + 1:
                    self.push_undo()
                    col.pop()
                    f.append(c)
                    self.moves += 1
                    if col and not col[-1][2]:
                        col[-1][2] = True
                    moved = True
                    break

            if not moved:
                break

        self.check_win()
        self.msg = "Автораскладка выполнена."

    def check_win(self):
        if all(len(f) == 13 for f in self.foundations):
            self.won = True
            self.msg = "★ ПОБЕДА! ★"

    # ---------- рендер ----------
    def draw_card(self, stdscr, y, x, card, highlight=False):
        if not card[2]:
            text = "[▓▓▓]"
            attr = curses.A_DIM | cpair(2)
        else:
            text = card_str(card)
            color = 3 if is_red(card[1]) else 4
            attr = cpair(color) | curses.A_BOLD
        if highlight:
            attr |= curses.A_REVERSE
        safe_addstr(stdscr, y, x, text, attr)

    def draw(self, stdscr):
        stdscr.erase()
        h, w = stdscr.getmaxyx()

        title = f" КОСЫНКА  ·  ходы: {self.moves:3d} "
        safe_addstr(stdscr, 0, 2, title, curses.A_BOLD | curses.A_REVERSE)

        y = 2

        # сток
        safe_addstr(stdscr, y, 2, "СТОК", curses.A_DIM)
        if self.stock:
            self.draw_card(stdscr, y, 7, self.stock[-1],
                           highlight=(self.cur_pile == 0))
            safe_addstr(stdscr, y, 13, f"({len(self.stock)})", curses.A_DIM)
        else:
            attr = curses.A_DIM | cpair(2)
            if self.cur_pile == 0:
                attr = curses.A_REVERSE | cpair(5)
            safe_addstr(stdscr, y, 7, "[   ]", attr)
            if self.waste:
                safe_addstr(stdscr, y, 13, "⟲", cpair(5) | curses.A_BOLD)

        # сброс
        safe_addstr(stdscr, y, 17, "СБРОС", curses.A_DIM)
        if self.waste:
            self.draw_card(stdscr, y, 23, self.waste[-1],
                           highlight=(self.cur_pile == 1))
            if len(self.waste) > 1:
                safe_addstr(stdscr, y, 29, f"({len(self.waste)})", curses.A_DIM)
        else:
            attr = curses.A_DIM | cpair(2)
            if self.cur_pile == 1:
                attr = curses.A_REVERSE | cpair(5)
            safe_addstr(stdscr, y, 23, "[   ]", attr)

        # дома
        safe_addstr(stdscr, y, 33, "ДОМА", curses.A_DIM)
        for i in range(4):
            fx = 39 + i * 6
            f = self.foundations[i]
            if f:
                self.draw_card(stdscr, y, fx, f[-1],
                               highlight=(self.cur_pile == 2 + i))
            else:
                glyph = "[ " + SUITS[i] + " ]"
                attr = curses.A_DIM | cpair(2)
                if self.cur_pile == 2 + i:
                    attr = curses.A_REVERSE | cpair(5)
                safe_addstr(stdscr, y, fx, glyph, attr)

        # разделитель
        safe_hline(stdscr, 3, 1, curses.ACS_HLINE, w - 2, curses.A_DIM)

        # табло
        tab_y = 4
        for i in range(7):
            col = self.tableau[i]
            x = 2 + i * 6
            if not col:
                attr = curses.A_DIM | cpair(2)
                if self.cur_pile == 6 + i:
                    attr = curses.A_REVERSE | cpair(5)
                safe_addstr(stdscr, tab_y, x, "[   ]", attr)
                continue
            for j, card in enumerate(col):
                yy = tab_y + j
                if yy >= h - 4:
                    safe_addstr(stdscr, yy - 1, x,
                                f"…+{len(col) - j}",
                                curses.A_DIM)
                    break
                hl = (self.cur_pile == 6 + i and self.cur_row == j)
                self.draw_card(stdscr, yy, x, card, highlight=hl)

        # удержанные карты
        if self.held:
            hy = h - 4
            safe_addstr(stdscr, hy, 2, "В РУКЕ:", curses.A_BOLD | cpair(5))
            hx = 11
            for c in self.held:
                if hx + 6 > w - 2:
                    break
                col = 3 if is_red(c[1]) else 4
                safe_addstr(stdscr, hy, hx, card_str(c),
                            cpair(col) | curses.A_BOLD)
                hx += 6
            safe_addstr(stdscr, hy, hx + 1, "[Esc] отменить", curses.A_DIM)

        # сообщение
        safe_addstr(stdscr, h - 3, 2, self.msg[:w - 4], cpair(5))

        # подсказка
        hint = (" ←↑↓→ навигация · Enter взять/положить · "
                "Space в дом · A авто · U отмена · N новая · Q выход ")
        safe_addstr(stdscr, h - 1, 0, hint, curses.A_REVERSE)

        # победа
        if self.won:
            pw, ph = 44, 5
            py = (h - ph) // 2
            px = (w - pw) // 2
            for dy in range(ph):
                safe_addstr(stdscr, py + dy, px, " " * pw,
                            curses.A_BOLD | curses.A_REVERSE | cpair(5))
            safe_addstr(stdscr, py + 1, px + 4, "★ ПОБЕДА! ★",
                        curses.A_BOLD | curses.A_REVERSE | cpair(5))
            safe_addstr(stdscr, py + 3, px + 4,
                        "N — новая игра, Q — выход",
                        curses.A_REVERSE | cpair(5))

        stdscr.refresh()


# ──────────────────────────────────────────────
# ГЛАВНЫЙ ЦИКЛ
# ──────────────────────────────────────────────
def main(stdscr):
    curses.curs_set(0)
    stdscr.keypad(True)
    init_colors()

    game = Game()

    while True:
        h, w = stdscr.getmaxyx()
        if h < 22 or w < 66:
            stdscr.erase()
            safe_addstr(stdscr, 0, 0, "Нужен терминал хотя бы 66×22.")
            stdscr.refresh()
            stdscr.getch()
            continue

        game.draw(stdscr)
        key = stdscr.getch()

        if key in (ord("q"), ord("Q")):
            break

        if game.won:
            if key in (ord("n"), ord("N")):
                game = Game()
            continue

        if key in (ord("n"), ord("N")):
            game = Game()
            continue

        if key in (ord("u"), ord("U")):
            game.undo()
            continue

        if key == 27:
            game.cancel_held()
            continue

        if key in (ord("a"), ord("A")):
            game.auto_all()
            continue

        if key == curses.KEY_LEFT:
            game.move_cursor(-1, 0)
        elif key == curses.KEY_RIGHT:
            game.move_cursor(1, 0)
        elif key == curses.KEY_UP:
            game.move_cursor(0, -1)
        elif key == curses.KEY_DOWN:
            game.move_cursor(0, 1)
        elif key in (10, 13, curses.KEY_ENTER):
            game.pick_or_drop()
        elif key == ord(" "):
            game.auto_foundation()


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        sys.exit(0)
