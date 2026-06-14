#!/usr/bin/env python3
"""
Solitaire AI v3.5 – эволюция с кроссовером, адаптивной мутацией, большей популяцией.
Запуск:
  python solitaire_ai.py               # игра с лучшими весами
  python solitaire_ai.py --train 1000  # обучение (по умолчанию 1000 поколений)
  python solitaire_ai.py --plot        # график
"""

import curses
import random
import sys
import time
import json
import os
from collections import deque

SUITS = ['♠', '♥', '♦', '♣']
RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
WEIGHTS_FILE = "solitaire_weights.json"
HISTORY_FILE = "solitaire_history.json"

DEFAULT_WEIGHTS = {
    'opens': 500,
    'king_to_empty': 400,
    'opens_foundation': 350,
    'waste_to_foundation': 280,
    'waste_to_tableau_hidden': 180,
    'waste_to_tableau': 150,
    'normal_move': 200,
    'draw': 10
}

# ------------------ Безопасный вывод ------------------
def safe_add(stdscr, y, x, s, attr=0):
    try:
        h, w = stdscr.getmaxyx()
        if 0 <= y < h and 0 <= x < w - len(s):
            stdscr.addstr(y, x, s, attr)
    except curses.error:
        pass

# ------------------ Карта ------------------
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

# ------------------ Базовый пасьянс ------------------
class Solitaire:
    def __init__(self):
        self.reset(keep_log=False)
    def reset(self, keep_log=False):
        deck = [Card(s, r) for s in range(4) for r in range(13)]
        random.shuffle(deck)
        self.stock = []
        self.waste = []
        self.foundations = [[] for _ in range(4)]
        self.tableau = [[] for _ in range(7)]
        idx = 0
        for i in range(7):
            for j in range(i+1):
                c = deck[idx]; idx += 1
                c.face_up = (j == i)
                self.tableau[i].append(c)
        self.stock = deck[idx:]
        self.last_move = None
        self.state_history = deque(maxlen=50)
        self.king_move_history = set()
        self.consecutive_draws = 0
        if not keep_log:
            self.move_log = []
        else:
            self.move_log = self.move_log[-100:]
    def count_all_cards(self):
        return len(self.stock)+len(self.waste)+sum(len(f) for f in self.foundations)+sum(len(p) for p in self.tableau)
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
        return top.suit == card.suit and card.rank == top.rank+1
    def can_place_tableau(self, card, pile_idx):
        pile = self.tableau[pile_idx]
        if not pile:
            return card.rank == 12
        top = pile[-1]
        if not top.face_up:
            return False
        return card.rank == top.rank-1 and card.color_pair != top.color_pair
    def is_valid_stack(self, pile, start_idx):
        if start_idx >= len(pile):
            return False
        for i in range(start_idx, len(pile)-1):
            curr = pile[i]
            nxt = pile[i+1]
            if curr.rank != nxt.rank+1 or curr.color_pair == nxt.color_pair:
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
                return None
            return f"🔄 Переворот колоды ({cnt} карт)"
        return None
    def execute_move(self, move):
        if move['type'] == 'DRAW':
            res = self.draw_stock()
            if res is None:
                return None
            self.last_move = move
            return res
        src, dst, mtype = move['src'], move['dst'], move['type']
        cards = []
        if src == 'waste':
            if not self.waste:
                return "⚠️ Пустой сброс"
            cards = [self.waste.pop()]
        else:
            pile = self.tableau[src]
            cnt = move.get('count', 1)
            start = move.get('start_idx', len(pile)-cnt)
            if start+cnt > len(pile):
                return "⚠️ Диапазон"
            for i in range(start, start+cnt):
                if not pile[i].face_up:
                    return "⚠️ Закрытая карта"
            cards = pile[start:start+cnt]
            del pile[start:start+cnt]
            if pile and not pile[-1].face_up:
                pile[-1].face_up = True
        if mtype in ('T2F','W2F'):
            if not self.can_place_foundation(cards[0], dst):
                return f"⚠️ Нельзя {cards[0]} на фундамент {dst}"
            self.foundations[dst].append(cards[0])
        elif mtype in ('T2T','W2T'):
            if not self.can_place_tableau(cards[-1], dst):
                return f"⚠️ Нельзя {cards[-1]} на столбец {dst}"
            self.tableau[dst].extend(cards)
        else:
            return f"⚠️ Неизвестный ход {mtype}"
        if move.get('is_king_move'):
            self.king_move_history.add(move['king_key'])
            if len(self.king_move_history) > 100:
                self.king_move_history.clear()
        self.state_history.append(self.get_state_hash())
        self.last_move = move
        return f"{move['reason']}: {cards[-1]} ({src}->{dst})"
    def is_won(self):
        return sum(len(f) for f in self.foundations) == 52

# ------------------ Обучаемая версия ------------------
class TrainableSolitaire(Solitaire):
    def __init__(self, weights=None):
        super().__init__()
        self.weights = weights.copy() if weights else DEFAULT_WEIGHTS.copy()
        self.no_progress_counter = 0
        self.last_foundation_count = 0
        self.penalty = 0
        self.repeat_move_penalty = 0
    def reset(self, keep_log=False):
        super().reset(keep_log)
        self.no_progress_counter = 0
        self.last_foundation_count = 0
        self.penalty = 0
        self.repeat_move_penalty = 0
    def get_best_move(self):
        candidates = []
        # T2T
        for src in range(7):
            pile = self.tableau[src]
            if not pile: continue
            first_up = -1
            for i,c in enumerate(pile):
                if c.face_up:
                    first_up = i
                    break
            if first_up == -1: continue
            max_len = len(pile)-first_up
            for cnt in range(1, max_len+1):
                if cnt>1 and not self.is_valid_stack(pile, first_up): continue
                bottom = pile[first_up+cnt-1]
                for dst in range(7):
                    if src==dst: continue
                    if not self.can_place_tableau(bottom, dst): continue
                    opens = (first_up+cnt == len(pile))
                    is_king = (bottom.rank==12)
                    empty_dst = (not self.tableau[dst])
                    if is_king and empty_dst:
                        if (src,dst) in self.king_move_history: continue
                    if opens:
                        prio = self.weights['opens']
                        reason = "🔓 ОТКРЫТИЕ"
                    elif is_king and empty_dst:
                        prio = self.weights['king_to_empty']
                        reason = "👑 Король на пустое"
                    else:
                        prio = self.weights['normal_move']
                        reason = "📦 Перемещение"
                    candidates.append({'type':'T2T','src':src,'dst':dst,'count':cnt,'start_idx':first_up,
                                       'prio':prio,'reason':reason,
                                       'is_king_move':is_king and empty_dst,
                                       'king_key':(src,dst) if is_king and empty_dst else None})
        # T2F
        for src in range(7):
            pile = self.tableau[src]
            if pile and pile[-1].face_up:
                c = pile[-1]
                for f in range(4):
                    if self.can_place_foundation(c,f):
                        opens = (len(pile)==1) or (len(pile)>1 and not pile[-2].face_up)
                        prio = self.weights['opens_foundation'] if opens else self.weights['opens_foundation']-50
                        candidates.append({'type':'T2F','src':src,'dst':f,'prio':prio,'reason':f"🏠 В дом ({SUITS[f]})"})
        # W2F
        if self.waste:
            c = self.waste[-1]
            for f in range(4):
                if self.can_place_foundation(c,f):
                    candidates.append({'type':'W2F','src':'waste','dst':f,'prio':self.weights['waste_to_foundation'],
                                       'reason':f"🏠 В дом из сброса ({SUITS[f]})"})
        # W2T
        if self.waste:
            c = self.waste[-1]
            for dst in range(7):
                if self.can_place_tableau(c,dst):
                    has_hidden = any(not card.face_up for card in self.tableau[dst])
                    prio = self.weights['waste_to_tableau_hidden'] if has_hidden else self.weights['waste_to_tableau']
                    candidates.append({'type':'W2T','src':'waste','dst':dst,'prio':prio,'reason':"⬇️ Из сброса на стол"})
        candidates.sort(key=lambda x: x['prio'], reverse=True)
        cur_hash = self.get_state_hash()
        if cur_hash in self.state_history:
            self.penalty += 1
            if self.stock or self.waste:
                return {'type':'DRAW','prio':self.weights['draw'],'reason':'🔄 Цикл - берём карту'}
        if self.last_move and self.last_move.get('type')=='T2T':
            last_src, last_dst = self.last_move.get('src'), self.last_move.get('dst')
            filtered = []
            for m in candidates:
                if m['type']=='T2T' and m['src']==last_dst and m['dst']==last_src:
                    self.repeat_move_penalty += 1
                    continue
                filtered.append(m)
            if filtered:
                candidates = filtered
        if candidates:
            return candidates[0]
        if self.stock or self.waste:
            return {'type':'DRAW','prio':self.weights['draw'],'reason':'🎴 Нет ходов - тянем карту'}
        return None
    def ai_step(self):
        move = self.get_best_move()
        if not move:
            return None, "💀 Тупик - нет ходов"
        res = self.execute_move(move)
        if res is None:
            return None, "⚠️ Ход не выполнен"
        log = f"#{len(self.move_log)+1} [{move['prio']:3d}] {res}"
        self.move_log.append(log)
        cur_found = sum(len(f) for f in self.foundations)
        if cur_found == self.last_foundation_count:
            self.no_progress_counter += 1
        else:
            self.no_progress_counter = 0
            self.last_foundation_count = cur_found
        if self.is_won():
            return log, "🏆 ПОБЕДА! 🏆"
        return log, None
    def get_fitness(self, max_steps=2000):
        self.reset()
        self.penalty = 0
        self.repeat_move_penalty = 0
        steps = 0
        while steps < max_steps and not self.is_won():
            _, err = self.ai_step()
            if err and "Тупик" in err:
                break
            steps += 1
        score = sum(len(f) for f in self.foundations)
        penalty = self.penalty * 0.2 + self.repeat_move_penalty * 0.1
        return max(0, score - penalty)

# ------------------ Функции для работы с весами ------------------
def load_weights():
    if os.path.exists(WEIGHTS_FILE):
        with open(WEIGHTS_FILE, 'r') as f:
            return json.load(f)
    return DEFAULT_WEIGHTS.copy()
def save_weights(weights):
    with open(WEIGHTS_FILE, 'w') as f:
        json.dump(weights, f, indent=2)
def save_history(history):
    with open(HISTORY_FILE, 'w') as f:
        json.dump(history, f, indent=2)
def load_history():
    if os.path.exists(HISTORY_FILE):
        with open(HISTORY_FILE, 'r') as f:
            return json.load(f)
    return []
def random_weights():
    return {k: random.randint(30, 700) for k in DEFAULT_WEIGHTS}
def mutate(weights, strength=0.15):
    new = weights.copy()
    for k in new:
        if random.random() < 0.3:
            factor = 1 + random.uniform(-strength, strength)
            new[k] = max(5, int(new[k] * factor))
    return new
def crossover(w1, w2):
    keys = list(w1.keys())
    point = random.randint(1, len(keys)-1)
    child = {}
    for i, k in enumerate(keys):
        child[k] = w1[k] if i < point else w2[k]
    return child
def evaluate_weights(weights, games=2):
    total = 0
    for _ in range(games):
        total += TrainableSolitaire(weights).get_fitness()
    return total / games

# ------------------ Обучение с кроссовером ------------------
def train(generations=1000, pop_size=20, games_per_test=3):
    print("🧠 Эволюционное обучение v3.6 (иммигранты, 3 игры на тест)")
    print(f"Поколений: {generations}, популяция: {pop_size}, игр на особь: {games_per_test}")
    print("="*60)

    best_weights = load_weights()
    best_fitness = evaluate_weights(best_weights, games_per_test)
    history = load_history()
    print(f"Загружены веса с fitness = {best_fitness:.1f}")

    # Начальная популяция: лучший + случайные + мутации
    population = [best_weights.copy()]
    while len(population) < pop_size:
        if random.random() < 0.5:
            population.append(random_weights())
        else:
            population.append(mutate(best_weights, strength=0.3))
    fitness_list = [evaluate_weights(w, games_per_test) for w in population]
    best_idx = max(range(len(fitness_list)), key=lambda i: fitness_list[i])
    if fitness_list[best_idx] > best_fitness:
        best_fitness = fitness_list[best_idx]
        best_weights = population[best_idx].copy()
        print(f"Улучшено до fitness = {best_fitness:.1f}")
    print("─"*60)

    no_improve = 0
    current_strength = 0.2

    for gen in range(1, generations+1):
        new_pop = [best_weights.copy()]  # элита
        # Добавляем случайного иммигранта раз в несколько поколений
        immigrant_added = False
        while len(new_pop) < pop_size:
            if not immigrant_added and random.random() < 0.05:
                new_pop.append(random_weights())
                immigrant_added = True
            elif random.random() < 0.6 and len(population) > 1:
                p1, p2 = random.sample(population, 2)
                child = crossover(p1, p2)
                new_pop.append(child)
            else:
                new_pop.append(mutate(best_weights, strength=current_strength))

        # Оценка
        new_fitness = [evaluate_weights(w, games_per_test) for w in new_pop]
        cur_best_idx = max(range(len(new_fitness)), key=lambda i: new_fitness[i])
        cur_best_fit = new_fitness[cur_best_idx]
        if cur_best_fit > best_fitness:
            best_fitness = cur_best_fit
            best_weights = new_pop[cur_best_idx].copy()
            save_weights(best_weights)
            history.append({'gen': len(history)+1, 'fitness': best_fitness, 'weights': best_weights.copy()})
            save_history(history)
            print(f"Поколение {gen}: 🎉 НОВЫЙ РЕКОРД fitness = {best_fitness:.1f}")
            print("  Веса:", {k: v for k, v in best_weights.items()})
            no_improve = 0
            current_strength = 0.2
        else:
            no_improve += 1
            if no_improve > 10:
                current_strength = min(0.5, current_strength + 0.02)
            if gen % 20 == 0 or gen == generations:
                print(f"Поколение {gen}: лучший fitness = {best_fitness:.1f} (без прогресса {no_improve}, сила мутации {current_strength:.2f})")

        population = new_pop

        # Прогресс-бар
        percent = gen / generations
        bar_len = 40
        filled = int(bar_len * gen // generations)
        bar = '█' * filled + '░' * (bar_len - filled)
        sys.stdout.write(f"\rПрогресс: [{bar}] {percent*100:.1f}% (лучший fitness {best_fitness:.1f})")
        sys.stdout.flush()
    print("\n" + "="*60)
    print(f"✅ Обучение завершено. Лучший fitness: {best_fitness:.1f}")
    return best_weights, history

# ------------------ График ------------------
def plot_history():
    try:
        import matplotlib.pyplot as plt
    except ImportError:
        print("Установите matplotlib: pip install matplotlib")
        return
    history = load_history()
    if not history:
        print("Нет данных. Сначала запустите обучение.")
        return
    gens = [h['gen'] for h in history]
    fits = [h['fitness'] for h in history]
    plt.figure(figsize=(10,6))
    plt.plot(gens, fits, 'b-', linewidth=2)
    plt.xlabel('Поколение')
    plt.ylabel('Fitness')
    plt.title('Прогресс обучения Solitaire AI v3.5')
    plt.grid(True)
    plt.ylim(0, 52)
    plt.show()

# ------------------ Игровой режим ------------------
def main_game(stdscr):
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
    weights = load_weights()
    game = TrainableSolitaire(weights)
    auto = False
    step_delay = 0.1
    while True:
        h, w = stdscr.getmaxyx()
        if h < 20 or w < 70:
            safe_add(stdscr, 0, 0, "Терминал >70x20", curses.A_BOLD)
            stdscr.refresh()
            if stdscr.getch() == ord('q'): break
            continue
        stdscr.clear()
        gw = w//2
        lx = gw+2
        safe_add(stdscr,0,2," K L O N D I K E   S O L I T A I R E ", curses.A_BOLD|curses.A_UNDERLINE)
        safe_add(stdscr,1,2,f"Cards: {game.count_all_cards()}/52", curses.A_DIM)
        stock_str = f"[{len(game.stock):2d}]" if game.stock else "[  ]"
        safe_add(stdscr,2,2,stock_str, curses.A_DIM)
        if game.waste:
            safe_add(stdscr,2,8,str(game.waste[-1]), curses.color_pair(game.waste[-1].color_pair)|curses.A_BOLD)
        else:
            safe_add(stdscr,2,8,"[  ]",curses.A_DIM)
        for i in range(4):
            x = 14 + i*6
            safe_add(stdscr,2,x,f"[{SUITS[i]}]",curses.A_DIM)
            if game.foundations[i]:
                safe_add(stdscr,2,x+3,str(game.foundations[i][-1]), curses.color_pair(game.foundations[i][-1].color_pair)|curses.A_BOLD)
        for col in range(7):
            pile = game.tableau[col]
            x = 2 + col*6
            for i,c in enumerate(pile):
                y = 4+i
                if y >= h-5: break
                attr = curses.color_pair(c.color_pair)|curses.A_BOLD if c.face_up else curses.A_DIM
                safe_add(stdscr,y,x,str(c), attr)
        for y in range(h):
            safe_add(stdscr,y,gw,"│",curses.A_DIM)
        safe_add(stdscr,0,lx," AI DECISION LOG ",curses.A_BOLD|curses.A_UNDERLINE)
        hidden = game.count_hidden()
        found = sum(len(f) for f in game.foundations)
        safe_add(stdscr,1,lx,f"🔒 Скрыто: {hidden} | 🏠 В домах: {found}/52", curses.A_DIM)
        if auto:
            safe_add(stdscr,2,lx,"🤖 AI IS RUNNING...", curses.A_BOLD|curses.color_pair(3))
        log_lines = game.move_log[-(h-6):]
        for i,line in enumerate(log_lines):
            y = 4+i
            if y >= h-3: break
            if "ОШИБКА" in line: color = curses.color_pair(1)
            elif "ОТКРЫТИЕ" in line or "Дом" in line or "победа" in line.lower(): color = curses.color_pair(3)
            else: color = curses.color_pair(2)
            safe_add(stdscr,y,lx,line[:w-lx-1], color)
        safe_add(stdscr,h-1,2,"SPACE: Шаг | A: Авто | +/-: Скорость | R: Сброс | Q: Выход", curses.A_DIM)
        stdscr.refresh()
        if auto:
            stdscr.timeout(int(step_delay*1000))
        else:
            stdscr.timeout(-1)
        key = stdscr.getch()
        if key == ord('q'): break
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
            step_delay = max(0.02, step_delay-0.02)
        if auto and key == ord('-'):
            step_delay = min(0.5, step_delay+0.02)
        if auto:
            _, err = game.ai_step()
            if err and ("ПОБЕДА" in err or "Тупик" in err):
                auto = False
            time.sleep(step_delay)

# ------------------ Точка входа ------------------
if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--train":
        gens = 1000
        if len(sys.argv) > 2:
            try:
                gens = int(sys.argv[2])
            except:
                pass
        train(generations=gens, pop_size=20, games_per_test=2)
    elif len(sys.argv) > 1 and sys.argv[1] == "--plot":
        plot_history()
    else:
        print("🧠 Solitaire AI v3.5 – обучение с кроссовером и адаптивной мутацией")
        print("Управление: Пробел - шаг, A - авто, +/- скорость, R - сброс, Q - выход")
        print("Для обучения: python solitaire_ai.py --train [поколения]")
        print("Для графика:  python solitaire_ai.py --plot")
        time.sleep(1.5)
        try:
            curses.wrapper(main_game)
        except KeyboardInterrupt:
            print("\n👋 До свидания!")
