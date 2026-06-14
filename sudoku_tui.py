#!/usr/bin/env python3
import random
import curses
import sys
import time
from functools import lru_cache

def is_valid(board, r, c, num):
    if num in board[r]: return False
    if num in [board[i][c] for i in range(9)]: return False
    br, bc = 3 * (r // 3), 3 * (c // 3)
    for i in range(br, br + 3):
        for j in range(bc, bc + 3):
            if board[i][j] == num: return False
    return True

def find_empty(board):
    """Находит первую пустую клетку (оптимизация для count_solutions)"""
    for r in range(9):
        for c in range(9):
            if board[r][c] == 0:
                return (r, c)
    return None

def count_solutions(board, limit=2):
    """Подсчёт решений с ранним прерыванием"""
    empty = find_empty(board)
    if not empty:
        return 1
    
    r, c = empty
    count = 0
    
    # Сначала пробуем числа, которые могут быстрее дать решение
    for num in range(1, 10):
        if is_valid(board, r, c, num):
            board[r][c] = num
            count += count_solutions(board, limit - count)
            board[r][c] = 0
            if count >= limit:
                return count
    return count

def generate_solved():
    """Генерация полностью решённого судоку"""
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
    """Генерация пазла с гарантированной уникальностью"""
    targets = {"easy": 35, "medium": 45, "hard": 55}
    to_remove = targets.get(difficulty, 45)
    
    max_attempts = 10  # Защита от бесконечного цикла
    
    for attempt in range(max_attempts):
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
            
            # Проверяем уникальность решения
            test_board = [row[:] for row in puzzle]
            if count_solutions(test_board, 2) == 1:
                removed += 1
            else:
                puzzle[r][c] = val
        
        # Если получилось удалить достаточно клеток - возвращаем
        if removed >= to_remove * 0.8:  # Хотя бы 80% от цели
            return puzzle, solved
    
    # Если с первой попытки не вышло, возвращаем то, что получилось
    print(f"⚠️ Сгенерировано с {removed}/{to_remove} удалениями")
    return puzzle, solved

def solve_board(board):
    """Решает судоку (для подсказок)"""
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

def draw_board(stdscr, current, fixed, sel_r, sel_c, difficulty, won, elapsed_time, show_hint=False, hint_r=None, hint_c=None):
    """Отрисовка игрового поля"""
    stdscr.clear()
    h, w = stdscr.getmaxyx()
    
    if h < 20 or w < 45:
        stdscr.addstr(0, 0, "Терминал слишком маленький! (мин. 45x20)")
        stdscr.refresh()
        return
    
    # Заголовок и информация
    title = f" Судоку [{difficulty.upper()}] "
    stdscr.addstr(0, 2, title, curses.A_BOLD | curses.A_UNDERLINE)
    
    # Время и управление
    time_str = f"⏱️ {elapsed_time//60:02d}:{elapsed_time%60:02d}"
    stdscr.addstr(0, w - len(time_str) - 2, time_str, curses.A_DIM)
    
    controls = "Q:выход R:новая H:подсказка"
    stdscr.addstr(2, 2, controls, curses.A_DIM)
    
    # Рамка
    stdscr.box()
    
    # Отрисовка сетки
    start_y, start_x = 4, 6
    
    for r in range(9):
        for c in range(9):
            x = start_x + c * 2 + c // 3
            y = start_y + r + r // 3
            
            val = current[r][c]
            ch = str(val) if val != 0 else "·"
            
            # Определяем атрибуты
            if fixed[r][c]:
                attr = curses.A_BOLD
            else:
                attr = curses.A_NORMAL
            
            # Подсказка
            if show_hint and (r, c) == (hint_r, hint_c):
                attr = curses.A_BLINK | curses.color_pair(3) if curses.has_colors() else curses.A_REVERSE
            
            # Выделение выбранной клетки
            if (r, c) == (sel_r, sel_c):
                attr = curses.A_REVERSE
            
            # Победа
            if won and not fixed[r][c] and val != 0:
                attr = curses.A_BOLD | curses.color_pair(2) if curses.has_colors() else attr
            
            stdscr.addstr(y, x, ch, attr)
    
    # Разделители блоков 3x3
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
    
    # Сообщение о победе
    if won:
        msg = "🎉 ПОБЕДА! 🎉  Нажмите R для новой игры"
        stdscr.addstr(16, max(2, (w - len(msg)) // 2), msg, curses.A_BOLD | curses.color_pair(2))
    
    stdscr.refresh()

def main(stdscr, difficulty):
    # Настройка curses
    curses.curs_set(0)
    stdscr.nodelay(False)
    stdscr.keypad(True)
    
    # Настройка цветов
    if curses.has_colors():
        try:
            curses.start_color()
            curses.init_pair(1, curses.COLOR_CYAN, curses.COLOR_BLACK)
            curses.init_pair(2, curses.COLOR_GREEN, curses.COLOR_BLACK)
            curses.init_pair(3, curses.COLOR_YELLOW, curses.COLOR_BLACK)
        except curses.error:
            pass
    
    # Инициализация игры
    puzzle, solution = generate_puzzle(difficulty)
    current = [row[:] for row in puzzle]
    fixed = [[puzzle[r][c] != 0 for c in range(9)] for r in range(9)]
    sel_r, sel_c = 0, 0
    won = False
    start_time = time.time()
    show_hint = False
    hint_r, hint_c = None, None
    
    while True:
        elapsed = int(time.time() - start_time)
        
        # Проверка победы (правильное сравнение)
        if not won:
            # Сравниваем каждую клетку
            won = all(current[r][c] == solution[r][c] for r in range(9) for c in range(9))
            if won:
                start_time = time.time() - elapsed  # Замораживаем таймер
        
        draw_board(stdscr, current, fixed, sel_r, sel_c, difficulty, won, elapsed, show_hint, hint_r, hint_c)
        
        # Сбрасываем подсказку после отображения
        if show_hint:
            show_hint = False
        
        key = stdscr.getch()
        
        # Обработка клавиш
        if key in (ord('q'), ord('Q')):
            break
        
        if key in (ord('r'), ord('R')):
            puzzle, solution = generate_puzzle(difficulty)
            current = [row[:] for row in puzzle]
            fixed = [[puzzle[r][c] != 0 for c in range(9)] for r in range(9)]
            won = False
            sel_r, sel_c = 0, 0
            start_time = time.time()
            continue
        
        # Подсказка
        if key in (ord('h'), ord('H')) and not won:
            if current[sel_r][sel_c] == 0:
                hint_val = solution[sel_r][sel_c]
                current[sel_r][sel_c] = hint_val
                show_hint = True
                hint_r, hint_c = sel_r, sel_c
            continue
        
        if not won:
            # Навигация
            if key == curses.KEY_UP and sel_r > 0:
                sel_r -= 1
            elif key == curses.KEY_DOWN and sel_r < 8:
                sel_r += 1
            elif key == curses.KEY_LEFT and sel_c > 0:
                sel_c -= 1
            elif key == curses.KEY_RIGHT and sel_c < 8:
                sel_c += 1
            
            # Ввод/удаление
            elif key in (curses.KEY_BACKSPACE, curses.KEY_DC, 127, 8):
                if not fixed[sel_r][sel_c]:
                    current[sel_r][sel_c] = 0
            
            elif ord('1') <= key <= ord('9'):
                if not fixed[sel_r][sel_c]:
                    current[sel_r][sel_c] = key - ord('0')
            
            # Автоматическая проверка при заполнении
            elif key == ord(' '):  # Пробел - автоматическая проверка
                won = all(current[r][c] == solution[r][c] for r in range(9) for c in range(9))
                if won:
                    start_time = time.time() - elapsed

if __name__ == "__main__":
    diff = "medium"
    if len(sys.argv) > 1:
        d = sys.argv[1].lower()
        if d in ("easy", "medium", "hard"):
            diff = d
    
    print(f"🎮 Запуск Судоку... Уровень: {diff}")
    print("💡 Управление: Стрелки, цифры 1-9, Backspace, H-подсказка, R-новая игра")
    time.sleep(1.5)  # Даём время прочитать инструкцию
    curses.wrapper(lambda stdscr: main(stdscr, diff))
