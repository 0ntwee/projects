#!/usr/bin/env python3
import random
import curses
import sys
import time

def is_valid(board, r, c, num):
    if num in board[r]: return False
    if num in [board[i][c] for i in range(9)]: return False
    br, bc = 3 * (r // 3), 3 * (c // 3)
    for i in range(br, br + 3):
        for j in range(bc, bc + 3):
            if board[i][j] == num: return False
    return True

def find_empty(board):
    for r in range(9):
        for c in range(9):
            if board[r][c] == 0:
                return (r, c)
    return None

def count_solutions(board, limit=2):
    empty = find_empty(board)
    if not empty:
        return 1
    r, c = empty
    count = 0
    for num in range(1, 10):
        if is_valid(board, r, c, num):
            board[r][c] = num
            count += count_solutions(board, limit - count)
            board[r][c] = 0
            if count >= limit:
                return count
    return count

def generate_solved():
    board = [[0]*9 for _ in range(9)]
    def fill(idx):
        if idx == 81:
            return True
        r, c = divmod(idx, 9)
        if board[r][c] != 0:
            return fill(idx + 1)
        nums = list(range(1, 10))
        random.shuffle(nums)
        for n in nums:
            if is_valid(board, r, c, n):
                board[r][c] = n
                if fill(idx + 1):
                    return True
                board[r][c] = 0
        return False
    fill(0)
    return board

def generate_puzzle(difficulty):
    """Генерация пазла с гарантированной уникальностью.
    Не печатает ничего (мы под curses). Возвращает лучший результат из попыток."""
    targets = {"easy": 35, "medium": 45, "hard": 55}
    to_remove = targets.get(difficulty, 45)
    max_attempts = 10

    best_puzzle = None
    best_solved = None
    best_removed = -1

    for _ in range(max_attempts):
        solved = generate_solved()
        puzzle = [row[:] for row in solved]
        positions = [(r, c) for r in range(9) for c in range(9)]
        random.shuffle(positions)

        removed = 0
        for r, c in positions:
            if removed >= to_remove:
                break
            val = puzzle[r][c]
            puzzle[r][c] = 0
            test_board = [row[:] for row in puzzle]
            if count_solutions(test_board, 2) == 1:
                removed += 1
            else:
                puzzle[r][c] = val

        if removed > best_removed:
            best_removed = removed
            best_puzzle = puzzle
            best_solved = solved

        if removed >= to_remove * 0.8:
            return puzzle, solved

    return best_puzzle, best_solved

def solve_board(board):
    solution = [row[:] for row in board]
    def solve():
        empty = find_empty(solution)
        if not empty:
            return True
        r, c = empty
        for num in range(1, 10):
            if is_valid(solution, r, c, num):
                solution[r][c] = num
                if solve():
                    return True
                solution[r][c] = 0
        return False
    solve()
    return solution

def is_board_complete_and_valid(board):
    """Доска заполнена и является корректным судоку-решением."""
    for r in range(9):
        if sorted(board[r]) != list(range(1, 10)):
            return False
    for c in range(9):
        if sorted([board[r][c] for r in range(9)]) != list(range(1, 10)):
            return False
    for br in (0, 3, 6):
        for bc in (0, 3, 6):
            box = [board[br+i][bc+j] for i in range(3) for j in range(3)]
            if sorted(box) != list(range(1, 10)):
                return False
    return True

def find_conflicts(board):
    """Множество клеток, конфликтующих по строке/столбцу/блоку."""
    conflicts = set()
    for r in range(9):
        seen = {}
        for c in range(9):
            v = board[r][c]
            if v == 0: continue
            if v in seen:
                conflicts.add((r, c)); conflicts.add((r, seen[v]))
            else:
                seen[v] = c
    for c in range(9):
        seen = {}
        for r in range(9):
            v = board[r][c]
            if v == 0: continue
            if v in seen:
                conflicts.add((r, c)); conflicts.add((seen[v], c))
            else:
                seen[v] = r
    for br in (0, 3, 6):
        for bc in (0, 3, 6):
            seen = {}
            for i in range(3):
                for j in range(3):
                    r, c = br + i, bc + j
                    v = board[r][c]
                    if v == 0: continue
                    if v in seen:
                        conflicts.add((r, c)); conflicts.add(seen[v])
                    else:
                        seen[v] = (r, c)
    return conflicts

def cp(n):
    return curses.color_pair(n) if curses.has_colors() else 0


def draw_board(stdscr, current, fixed, sel_r, sel_c, difficulty,
               won, elapsed_time, hinted_cells):
    stdscr.clear()
    h, w = stdscr.getmaxyx()

    if h < 20 or w < 45:
        stdscr.addstr(0, 0, "Терминал слишком маленький! (мин. 45x20)")
        stdscr.refresh()
        return

    title = f" Судоку [{difficulty.upper()}] "
    stdscr.addstr(0, 2, title, curses.A_BOLD | curses.A_UNDERLINE)

    time_str = f"⏱️ {elapsed_time//60:02d}:{elapsed_time%60:02d}"
    stdscr.addstr(0, w - len(time_str) - 2, time_str, curses.A_DIM)

    stdscr.addstr(2, 2, "Q:выход R:новая H:подсказка", curses.A_DIM)

    stdscr.box()

    start_y, start_x = 4, 6
    conflicts = find_conflicts(current)

    for r in range(9):
        for c in range(9):
            x = start_x + c * 2 + c // 3
            y = start_y + r + r // 3

            val = current[r][c]
            ch = str(val) if val != 0 else "·"

            is_cursor = (r, c) == (sel_r, sel_c)

            # База
            attr = curses.A_BOLD if fixed[r][c] else curses.A_NORMAL

            # Конфликт — красный, только для нефиксированных
            if (r, c) in conflicts and not is_cursor and not fixed[r][c]:
                attr = curses.A_BOLD | cp(5)

            # Подсказанные (жёлтые), пока игрок не перепишет
            if (r, c) in hinted_cells and not won and not is_cursor and (r, c) not in conflicts:
                attr = cp(3)

            # Победа — зелёный для нефиксированных верных
            if won and not fixed[r][c] and val != 0 and not is_cursor and (r, c) not in conflicts:
                attr = curses.A_BOLD | cp(2)

            # Курсор — поверх всего
            if is_cursor:
                attr = curses.A_REVERSE | curses.A_BOLD

            stdscr.addstr(y, x, ch, attr)

    # Разделители 3x3
    sep_attr = curses.A_DIM
    for vx in [start_x + 5, start_x + 12]:
        stdscr.vline(start_y, vx, curses.ACS_VLINE, 11, sep_attr)
    for hy in [start_y + 3, start_y + 7]:
        stdscr.hline(hy, start_x, curses.ACS_HLINE, 19, sep_attr)
    for vx in [start_x + 5, start_x + 12]:
        for hy in [start_y + 3, start_y + 7]:
            try:
                stdscr.addch(hy, vx, curses.ACS_PLUS, sep_attr)
            except curses.error:
                pass

    if won:
        msg = "🎉 ПОБЕДА! 🎉  Нажмите R для новой игры"
        try:
            stdscr.addstr(16, max(2, (w - len(msg)) // 2),
                          msg, curses.A_BOLD | cp(2))
        except curses.error:
            pass

    stdscr.refresh()


def main(stdscr, difficulty):
    curses.curs_set(0)
    stdscr.nodelay(False)
    stdscr.keypad(True)

    if curses.has_colors():
        try:
            curses.start_color()
            curses.init_pair(1, curses.COLOR_CYAN,   curses.COLOR_BLACK)
            curses.init_pair(2, curses.COLOR_GREEN,  curses.COLOR_BLACK)
            curses.init_pair(3, curses.COLOR_YELLOW, curses.COLOR_BLACK)
            curses.init_pair(5, curses.COLOR_WHITE,  curses.COLOR_RED)
        except curses.error:
            pass

    puzzle, solution = generate_puzzle(difficulty)
    current = [row[:] for row in puzzle]
    fixed = [[puzzle[r][c] != 0 for c in range(9)] for r in range(9)]
    hinted_cells = set()
    sel_r, sel_c = 0, 0
    won = False
    start_time = time.time()
    elapsed = 0

    while True:
        if not won:
            elapsed = int(time.time() - start_time)
            if is_board_complete_and_valid(current):
                won = True

        draw_board(stdscr, current, fixed, sel_r, sel_c,
                   difficulty, won, elapsed, hinted_cells)

        key = stdscr.getch()

        if key in (ord('q'), ord('Q')):
            break

        if key in (ord('r'), ord('R')):
            puzzle, solution = generate_puzzle(difficulty)
            current = [row[:] for row in puzzle]
            fixed = [[puzzle[r][c] != 0 for c in range(9)] for r in range(9)]
            hinted_cells = set()
            won = False
            sel_r, sel_c = 0, 0
            start_time = time.time()
            elapsed = 0
            continue

        if key in (ord('h'), ord('H')) and not won:
            if current[sel_r][sel_c] == 0:
                current[sel_r][sel_c] = solution[sel_r][sel_c]
                hinted_cells.add((sel_r, sel_c))
            continue

        if not won:
            if key == curses.KEY_UP and sel_r > 0:
                sel_r -= 1
            elif key == curses.KEY_DOWN and sel_r < 8:
                sel_r += 1
            elif key == curses.KEY_LEFT and sel_c > 0:
                sel_c -= 1
            elif key == curses.KEY_RIGHT and sel_c < 8:
                sel_c += 1
            elif key in (curses.KEY_BACKSPACE, curses.KEY_DC, 127, 8):
                if not fixed[sel_r][sel_c]:
                    current[sel_r][sel_c] = 0
                    hinted_cells.discard((sel_r, sel_c))
            elif ord('1') <= key <= ord('9'):
                if not fixed[sel_r][sel_c]:
                    current[sel_r][sel_c] = key - ord('0')
                    hinted_cells.discard((sel_r, sel_c))


if __name__ == "__main__":
    diff = "medium"
    if len(sys.argv) > 1:
        d = sys.argv[1].lower()
        if d in ("easy", "medium", "hard"):
            diff = d

    print(f"🎮 Запуск Судоку... Уровень: {diff}")
    print("💡 Управление: Стрелки, цифры 1-9, Backspace, H-подсказка, R-новая игра")
    time.sleep(1.5)
    curses.wrapper(lambda stdscr: main(stdscr, diff))
