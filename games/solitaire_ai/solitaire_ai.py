#!/usr/bin/env python3
import curses
import random
import sys
import time
import copy
from collections import deque

SUITS = ['♠', '♥', '♦', '♣']
RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']

def safe_add(stdscr, y, x, s, attr=0):
    try:
        h, w = stdscr.getmaxyx()
        if 0 <= y < h and 0 <= x < w - len(s):
            stdscr.addstr(y, x, s, attr)
    except curses.error:
        pass

class Card:
    def __init__(self, suit, rank):
        self.suit = suit
        self.rank = rank
        self.face_up = False
    
    @property
    def color_pair(self):
        return 1 if self.suit in (1, 2) else 2
    
    def __str__(self):
        if not self.face_up:
            return "[##]"
        return f"[{RANKS[self.rank]:>2}{SUITS[self.suit]}]"
    
    def copy(self):
        c = Card(self.suit, self.rank)
        c.face_up = self.face_up
        return c

class Solitaire:
    def __init__(self):
        self.last_move = None
        self.state_history = deque(maxlen=50)
        self.king_move_history = set()  # храним (src, dst) для королей
        self.consecutive_draws = 0
        self.move_log = []
        self.reset()
        self.no_progress_counter = 0
        self.last_foundation_count = 0

    def reset(self):
        deck = [Card(s, r) for s in range(4) for r in range(13)]
        random.shuffle(deck)
        self.stock = []
        self.waste = []
        self.foundations = [[] for _ in range(4)]
        self.tableau = [[] for _ in range(7)]
        
        idx = 0
        for i in range(7):
            for j in range(i + 1):
                c = deck[idx]
                idx += 1
                c.face_up = (j == i)
                self.tableau[i].append(c)
        self.stock = deck[idx:]
        self.last_move = None
        self.move_log.clear()
        self.state_history.clear()
        self.king_move_history.clear()
        self.consecutive_draws = 0

    def count_all_cards(self):
        total = len(self.stock) + len(self.waste)
        total += sum(len(f) for f in self.foundations)
        total += sum(len(p) for p in self.tableau)
        return total

    def get_state_hash(self):
        h = []
        h.append('F:' + ','.join(f"{f[-1].rank}:{f[-1].suit}" if f else '-' for f in self.foundations))
        for pile in self.tableau:
            h.append('T:' + '|'.join(f"{c.rank}{c.suit}{1 if c.face_up else 0}" for c in pile))
        h.append(f"W:{len(self.waste)}")
        h.append(f"S:{len(self.stock)}")
        return hash(';'.join(h))

    def can_place_foundation(self, card, f_idx):
        pile = self.foundations[f_idx]
        if not pile:
            return card.rank == 0
        top = pile[-1]
        return top.suit == card.suit and card.rank == top.rank + 1

    def can_place_tableau(self, card, pile_idx):
        pile = self.tableau[pile_idx]
        if not pile:
            return card.rank == 12
        top = pile[-1]
        if not top.face_up:
            return False
        return card.rank == top.rank - 1 and card.color_pair != top.color_pair

    def is_valid_stack(self, pile, start_idx):
        if start_idx >= len(pile):
            return False
        for i in range(start_idx, len(pile) - 1):
            curr = pile[i]
            nxt = pile[i + 1]
            if curr.rank != nxt.rank + 1 or curr.color_pair == nxt.color_pair:
                return False
        return True

    def count_hidden(self):
        return sum(1 for p in self.tableau for c in p if not c.face_up)

    def draw_stock(self):
        if self.stock:
            c = self.stock.pop()
            c.face_up = True
            self.waste.append(c)
            self.consecutive_draws = 0
            return f"📥 Взял {c}"
        elif self.waste:
            cnt = len(self.waste)
            for c in reversed(self.waste):
                c.face_up = False
                self.stock.append(c)
            self.waste.clear()
            self.consecutive_draws += 1
            if self.consecutive_draws >= 3:
                self.no_progress_counter += 1
                return None
            return f"🔄 Переворот колоды ({cnt} карт)"
        return None

    def get_best_move(self):
        candidates = []

        # Ходы между столами
        for src in range(7):
            pile = self.tableau[src]
            if not pile:
                continue
            first_up = -1
            for i, c in enumerate(pile):
                if c.face_up:
                    first_up = i
                    break
            if first_up == -1:
                continue
            max_len = len(pile) - first_up
            for cnt in range(1, max_len + 1):
                bottom_card = pile[first_up + cnt - 1]
                if cnt > 1 and not self.is_valid_stack(pile, first_up):
                    continue
                for dst in range(7):
                    if src == dst:
                        continue
                    if self.can_place_tableau(bottom_card, dst):
                        opens = (first_up + cnt == len(pile))
                        is_king = (bottom_card.rank == 12)
                        is_empty_dst = (not self.tableau[dst])
                        
                        # НЕ разрешаем перемещать короля на пустой столбец, если это уже делали без прогресса
                        if is_king and is_empty_dst:
                            move_key = (src, dst)
                            if move_key in self.king_move_history:
                                continue  # уже перемещали этого короля туда-обратно
                        if opens:
                            prio = 500
                            reason = "🔓 ОТКРЫТИЕ"
                        elif is_king and is_empty_dst:
                            # Понижаем приоритет, чтобы избежать бесцельных перекладываний
                            prio = 150
                            reason = "👑 Король на пустое (низкий приоритет)"
                        else:
                            prio = 200
                            reason = "📦 Перемещение"
                        
                        candidates.append({
                            'type': 'T2T', 'src': src, 'dst': dst,
                            'count': cnt, 'start_idx': first_up,
                            'prio': prio, 'reason': reason,
                            'is_king_move': is_king and is_empty_dst,
                            'king_key': (src, dst) if is_king and is_empty_dst else None
                        })

        # Ходы в фундамент со стола
        for src in range(7):
            if self.tableau[src] and self.tableau[src][-1].face_up:
                c = self.tableau[src][-1]
                for f in range(4):
                    if self.can_place_foundation(c, f):
                        opens = (len(self.tableau[src]) == 1) or (len(self.tableau[src]) > 1 and not self.tableau[src][-2].face_up)
                        prio = 350 if opens else 300
                        candidates.append({
                            'type': 'T2F', 'src': src, 'dst': f,
                            'prio': prio, 'reason': f"🏠 В дом ({SUITS[f]})"
                        })

        # Ходы в фундамент из сброса
        if self.waste:
            c = self.waste[-1]
            for f in range(4):
                if self.can_place_foundation(c, f):
                    candidates.append({
                        'type': 'W2F', 'src': 'waste', 'dst': f,
                        'prio': 280, 'reason': f"🏠 В дом из сброса ({SUITS[f]})"
                    })

        # Ходы из сброса на стол
        if self.waste:
            c = self.waste[-1]
            for dst in range(7):
                if self.can_place_tableau(c, dst):
                    has_hidden = any(not card.face_up for card in self.tableau[dst])
                    prio = 180 if has_hidden else 150
                    candidates.append({
                        'type': 'W2T', 'src': 'waste', 'dst': dst,
                        'prio': prio, 'reason': "⬇️ Из сброса на стол"
                    })

        # Сортировка
        candidates.sort(key=lambda x: x['prio'], reverse=True)

        # Проверка на цикл (хеш)
        cur_hash = self.get_state_hash()
        if cur_hash in self.state_history:
            # Если состояние повторяется, предпочитаем взять новую карту
            if self.stock or self.waste:
                return {'type': 'DRAW', 'prio': 10, 'reason': '🔄 Цикл состояний - берём карту'}

        # Отсев обратных ходов (только для T2T)
        if self.last_move and self.last_move.get('type') == 'T2T':
            last_src = self.last_move.get('src')
            last_dst = self.last_move.get('dst')
            filtered = []
            for m in candidates:
                if m['type'] == 'T2T' and m['src'] == last_dst and m['dst'] == last_src:
                    continue
                filtered.append(m)
            if filtered:
                candidates = filtered

        if candidates:
            return candidates[0]

        if self.stock or self.waste:
            return {'type': 'DRAW', 'prio': 10, 'reason': '🎴 Нет ходов - тянем карту'}
        return None

    def execute_move(self, move):
        if move['type'] == 'DRAW':
            res = self.draw_stock()
            if res is None:
                return None
            self.last_move = move
            return res

        src = move['src']
        dst = move['dst']
        mtype = move['type']
        cards = []

        if src == 'waste':
            if not self.waste:
                return "⚠️ Ошибка: пустой сброс"
            cards = [self.waste.pop()]
        else:
            pile = self.tableau[src]
            cnt = move.get('count', 1)
            start = move.get('start_idx', len(pile) - cnt)
            if start + cnt > len(pile):
                return "⚠️ Ошибка: диапазон"
            for i in range(start, start + cnt):
                if not pile[i].face_up:
                    return "⚠️ Ошибка: закрытая карта"
            cards = pile[start:start + cnt]
            del pile[start:start + cnt]
            if pile and not pile[-1].face_up:
                pile[-1].face_up = True

        if mtype in ('T2F', 'W2F'):
            if not self.can_place_foundation(cards[0], dst):
                return f"⚠️ Ошибка: нельзя положить {cards[0]} на фундамент {dst}"
            self.foundations[dst].append(cards[0])
        elif mtype in ('T2T', 'W2T'):
            if not self.can_place_tableau(cards[-1], dst):
                return f"⚠️ Ошибка: нельзя положить {cards[-1]} на столбец {dst}"
            self.tableau[dst].extend(cards)
        else:
            return f"⚠️ Неизвестный ход {mtype}"

        # Запоминаем перемещение короля на пустой столбец
        if move.get('is_king_move'):
            self.king_move_history.add(move['king_key'])
            # Очищаем историю, если она слишком большая
            if len(self.king_move_history) > 100:
                self.king_move_history.clear()

        self.state_history.append(self.get_state_hash())
        self.last_move = move
        return f"{move['reason']}: {cards[-1]} ({src}->{dst})"

    def ai_step(self):
        move = self.get_best_move()
        if not move:
            return None, "💀 Тупик - нет ходов"
        result = self.execute_move(move)
        if result is None:
            return None, "⚠️ Ход не выполнен"
        log = f"#{len(self.move_log)+1} [{move['prio']:3d}] {result}"
        self.move_log.append(log)
        total_found = sum(len(f) for f in self.foundations)
        if total_found == 52:
            return log, "🏆 ПОБЕДА! 🏆"
        return log, None

# ------------------ Отрисовка и main (без изменений) ------------------
def draw_game(stdscr, game, auto_mode):
    stdscr.clear()
    h, w = stdscr.getmaxyx()
    if h < 20 or w < 70:
        safe_add(stdscr, 0, 0, "Нужен терминал шире (70x20)", curses.A_BOLD)
        stdscr.refresh()
        return

    gw = w // 2
    lx = gw + 2

    safe_add(stdscr, 0, 2, " K L O N D I K E   S O L I T A I R E ", curses.A_BOLD | curses.A_UNDERLINE)
    safe_add(stdscr, 1, 2, f"Cards: {game.count_all_cards()}/52", curses.A_DIM)
    
    stock_str = f"[{len(game.stock):2d}]" if game.stock else "[  ]"
    safe_add(stdscr, 2, 2, stock_str, curses.A_DIM)
    if game.waste:
        safe_add(stdscr, 2, 8, str(game.waste[-1]), curses.color_pair(game.waste[-1].color_pair) | curses.A_BOLD)
    else:
        safe_add(stdscr, 2, 8, "[  ]", curses.A_DIM)
    
    for i in range(4):
        x = 14 + i * 6
        safe_add(stdscr, 2, x, f"[{SUITS[i]}]", curses.A_DIM)
        if game.foundations[i]:
            safe_add(stdscr, 2, x + 3, str(game.foundations[i][-1]), curses.color_pair(game.foundations[i][-1].color_pair) | curses.A_BOLD)

    for col in range(7):
        pile = game.tableau[col]
        x = 2 + col * 6
        for i, c in enumerate(pile):
            y = 4 + i
            if y >= h - 5:
                break
            attr = curses.color_pair(c.color_pair) | curses.A_BOLD if c.face_up else curses.A_DIM
            safe_add(stdscr, y, x, str(c), attr)

    for y in range(h):
        safe_add(stdscr, y, gw, "│", curses.A_DIM)

    safe_add(stdscr, 0, lx, " AI DECISION LOG ", curses.A_BOLD | curses.A_UNDERLINE)
    hidden = game.count_hidden()
    found = sum(len(f) for f in game.foundations)
    safe_add(stdscr, 1, lx, f"🔒 Скрыто: {hidden} | 🏠 В домах: {found}/52", curses.A_DIM)
    if auto_mode:
        safe_add(stdscr, 2, lx, "🤖 AI IS RUNNING...", curses.A_BOLD | curses.color_pair(3))
    
    log_lines = game.move_log[-(h - 6):]
    for i, line in enumerate(log_lines):
        y = 4 + i
        if y >= h - 3:
            break
        if "ОШИБКА" in line:
            color = curses.color_pair(1)
        elif "ОТКРЫТИЕ" in line or "Дом" in line or "победа" in line.lower():
            color = curses.color_pair(3)
        else:
            color = curses.color_pair(2)
        safe_add(stdscr, y, lx, line[:w - lx - 1], color)

    safe_add(stdscr, h - 1, 2, "SPACE: Шаг | A: Авто | +/-: Скорость | R: Сброс | Q: Выход", curses.A_DIM)
    stdscr.refresh()

def main(stdscr):
    curses.curs_set(0)
    stdscr.keypad(True)
    if curses.has_colors():
        try:
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_RED, -1)
            curses.init_pair(2, curses.COLOR_YELLOW, -1)
            curses.init_pair(3, curses.COLOR_GREEN, -1)
        except:
            pass

    game = Solitaire()
    auto = False
    step_delay = 0.1

    while True:
        draw_game(stdscr, game, auto)
        if auto:
            stdscr.timeout(int(step_delay * 1000))
        else:
            stdscr.timeout(-1)
        key = stdscr.getch()

        if key == ord('q'):
            break
        if key == ord('r'):
            game.reset()
            auto = False
            continue
        if key == ord(' '):
            _, err = game.ai_step()
            if err and "ПОБЕДА" in err:
                auto = False
        if key == ord('a'):
            auto = not auto
            if not auto:
                stdscr.timeout(-1)
        if auto and key == ord('+'):
            step_delay = max(0.02, step_delay - 0.02)
        if auto and key == ord('-'):
            step_delay = min(0.5, step_delay + 0.02)
        if auto:
            _, err = game.ai_step()
            if err and ("ПОБЕДА" in err or "Тупик" in err):
                auto = False
            time.sleep(step_delay)

if __name__ == "__main__":
    print("🧠 Solitaire AI v2.2 (исправлены циклы с королями)")
    print("🎮 Управление: Пробел - шаг, A - авто, +/- скорость, R - сброс, Q - выход")
    time.sleep(1.5)
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        print("\n👋 До свидания!")
