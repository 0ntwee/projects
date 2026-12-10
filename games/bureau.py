#!/usr/bin/env python3
"""
БЮРО НАХОДОК — терминальная игра в духе Disco Elysium.
Один файл, curses, без зависимостей.
"""
import curses
import locale
import sys

locale.setlocale(locale.LC_ALL, "")


# ============================================================
# ГОЛОСА
# ============================================================

VOICE_LABEL = {
    "registry":    "РЕЕСТР",
    "strangeness": "СТРАННОСТЬ",
    "memory":      "ПАМЯТЬ",
}
VOICE_COLOR = {"registry": 1, "strangeness": 2, "memory": 3}


# ============================================================
# КОНТЕНТ
# ============================================================

# Поля предмета:
#   title   — заголовок в правой панели
#   desc    — многострочное описание
#   options — список вариантов
#       text          — надпись на кнопке
#       effects       — dict голос -> дельта
#       flags         — set флагов, которые ставим
#       voice         — какой голос комментирует
#       voice_line    — что он говорит
#       result        — текст после выбора
#   key     — True если ключевой предмет
#   note    — короткая запись в блокнот после выбора

ITEMS = {
    # ------- СМЕНА 1 -------
    "letter_01": {
        "title": "ПИСЬМО БЕЗ АДРЕСА",
        "desc": (
            "Тонкий конверт. Штамп размыт — не разобрать город.\n"
            "На обороте карандашом, чужим почерком:\n"
            "  «если найдёшь — не читай, сожги.»\n"
            "\n"
            "Бумага пахнет дымом."
        ),
        "options": [
            {"text": "вскрыть",
             "effects": {"strangeness": 1}, "flags": {"letter_opened"},
             "voice": "strangeness", "voice_line": "А что, если это про тебя?",
             "result": "Внутри одна строка, тем же чужим почерком:\n"
                       "  «вспомни третье окно».\n"
                       "Ты не помнишь никакого третьего окна.",
             "note": "письмо №1 — «вспомни третье окно»"},
            {"text": "отложить",
             "effects": {}, "flags": {"letter_deferred"},
             "voice": None, "voice_line": "",
             "result": "Ты кладёшь письмо в ящик «позже».\nЯщик уже полон.",
             "note": "письмо №1 отложено"},
            {"text": "сжечь, не читая",
             "effects": {"registry": 1, "memory": -1}, "flags": {"letter_burned"},
             "voice": "registry", "voice_line": "Правильно. Инструкция ясна.",
             "result": "Бумага вспыхивает быстро.\nПепел пахнет детством.",
             "note": "письмо №1 сожжено"},
            {"text": "записать в архив",
             "effects": {"registry": 2}, "flags": {"letter_archived"},
             "voice": "registry", "voice_line": "Каждой вещи — номер и полку.",
             "result": "Ты вписываешь письмо в журнал.\nСтрока появляется сама, будто ты её уже писал.",
             "note": "письмо №1 в архиве"},
        ],
    },

    "watch": {
        "title": "ЧАСЫ ОСТАНОВИЛИСЬ",
        "desc": (
            "Механические, стальные, на ремешке из кожи.\n"
            "Стрелки стоят на 03:14.\n"
            "\n"
            "Секундная стрелка дёргается, но не двигается."
        ),
        "options": [
            {"text": "завести",
             "effects": {"strangeness": 1}, "flags": {"watch_wound"},
             "voice": "strangeness", "voice_line": "Они показывают не время. Они показывают день.",
             "result": "Стрелки не двигаются.\nНо секундная начинает идти назад.",
             "note": "часы: идут назад"},
            {"text": "выставить время",
             "effects": {"registry": 1}, "flags": {"watch_set"},
             "voice": "registry", "voice_line": "Приведи в порядок. Так учили.",
             "result": "Ты выставляешь 06:00 — конец смены.\nЧерез минуту стрелки снова на 03:14.",
             "note": "часы: возвращаются на 03:14"},
            {"text": "оставить как есть",
             "effects": {"memory": 1}, "flags": {"watch_left"},
             "voice": "memory", "voice_line": "Не трогай. Пусть помнит.",
             "result": "Ты ставишь часы на полку.\nОни тихо тикают — но не в такт.",
             "note": "часы: оставлены"},
        ],
    },

    "hare": {
        "title": "ЗАВОДНОЙ ЗАЯЦ",
        "desc": (
            "Плюшевый. Один глаз-пуговица потерян.\n"
            "Заводной ключ на спине — сломан.\n"
            "\n"
            "На бирке выцветшим: «А. Л.»"
        ),
        "options": [
            {"text": "починить ключ",
             "effects": {"memory": 2}, "flags": {"hare_fixed"},
             "voice": "memory", "voice_line": "У тебя был такой. Ты его потерял.",
             "result": "Ты вставляешь ключ обратно.\nЗаяц дёргается один раз и замирает.\nТебе почему-то хочется плакать.",
             "note": "заяц: починен, «А. Л.»",
             "key": True},
            {"text": "выбросить в утиль",
             "effects": {"registry": 1, "memory": -2}, "flags": {"hare_thrown"},
             "voice": "registry", "voice_line": "Не подлежит восстановлению.",
             "result": "Ты несёшь зайца в бак.\nОн смотрит тебе в спину единственным глазом.",
             "note": "заяц: выброшен"},
            {"text": "записать и убрать",
             "effects": {"registry": 1}, "flags": {"hare_stored"},
             "voice": None, "voice_line": "",
             "result": "Ты вписываешь зайца в журнал.\nПолка 4, ряд 2, клетка пустая.",
             "note": "заяц: в журнале"},
        ],
    },

    "ring": {
        "title": "КОЛЬЦО С ГРАВИРОВКОЙ",
        "desc": (
            "Тонкое, серебряное. Слегка тёплое.\n"
            "Внутри выгравировано: «А. Л. — М. Л.»\n"
            "и дата — 03.14"
        ),
        "options": [
            {"text": "примерить",
             "effects": {"strangeness": 1, "memory": 1}, "flags": {"ring_worn"},
             "voice": "memory", "voice_line": "Оно твоё. Оно всегда было твоё.",
             "result": "Кольцо садится как влитое.\nТы не помнишь, чтобы носил его.\nНо оно помнит.",
             "note": "кольцо: подошло", "key": True},
            {"text": "положить в конверт",
             "effects": {"registry": 1}, "flags": {"ring_stored"},
             "voice": "registry", "voice_line": "Владелец найдётся. Всегда находится.",
             "result": "Ты запечатываешь кольцо.\nЧерез секунду понимаешь, что не написал адрес.",
             "note": "кольцо: в конверте без адреса"},
            {"text": "спрятать в карман",
             "effects": {"strangeness": 2, "registry": -1}, "flags": {"ring_pocketed"},
             "voice": "strangeness", "voice_line": "Никому не говори.",
             "result": "Кольцо в кармане. Тёплое.",
             "note": "кольцо: у тебя"},
        ],
    },

    # ------- СМЕНА 2 -------
    "cassette": {
        "title": "КАССЕТА С НАДПИСЬЮ",
        "desc": (
            "Плёнка, 60 минут.\n"
            "На наклейке — выцветшие буквы: «для того, кто помнит».\n"
            "В бюро есть магнитофон. Он ничей."
        ),
        "options": [
            {"text": "послушать",
             "effects": {"memory": 2, "strangeness": 1}, "flags": {"cassette_played"},
             "voice": "memory", "voice_line": "Это твой голос. Ты просто ещё не слышишь.",
             "result": "Ты нажимаешь play.\n\nНа плёнке — тишина. Потом шёпот.\nЭто твой голос. Он говорит:\n  «верни зайца на полку 4, ряд 2».\n\nТы никогда не записывал кассет.",
             "note": "кассета: мой голос, «полка 4, ряд 2»", "key": True},
            {"text": "перемотать и убрать",
             "effects": {"registry": 1}, "flags": {"cassette_stored"},
             "voice": "registry", "voice_line": "Не твоё — не трогай.",
             "result": "Ты убираешь кассету.\nОна тихо щёлкает сама по себе.",
             "note": "кассета: убрана"},
            {"text": "разобрать",
             "effects": {"strangeness": 2}, "flags": {"cassette_taken_apart"},
             "voice": "strangeness", "voice_line": "Внутри — не плёнка.",
             "result": "Ты откручиваешь винты.\nВнутри кассеты — не плёнка, а тонкая чёрная нить.\nОна пахнет дымом. Как письмо.",
             "note": "кассета: внутри нить, пахнет дымом"},
        ],
    },

    "photo": {
        "title": "ФОТОГРАФИЯ",
        "desc": (
            "Чёрно-белая, помятая.\n"
            "Улица, дождь, три окна.\n"
            "В третьем окне — человек. Лица не разобрать."
        ),
        "options": [
            {"text": "рассмотреть третье окно",
             "effects": {"strangeness": 2, "memory": 1}, "flags": {"photo_third_window"},
             "voice": "strangeness", "voice_line": "Вот оно. Третье окно.",
             "result": "Ты подносишь фото ближе.\nЧеловек в третьем окне — это ты.\nТы стоишь в своей комнате. Ты смотришь вниз, на улицу.\nТы помнишь этот день.",
             "note": "фото: третье окно — я", "key": True},
            {"text": "подшить в дело",
             "effects": {"registry": 2}, "flags": {"photo_filed"},
             "voice": "registry", "voice_line": "Дело №148. Подшить.",
             "result": "Ты кладёшь фото в папку.\nЧерез минуту достаёшь — но на нём только два окна.",
             "note": "фото: подшито, окон стало два"},
            {"text": "порвать",
             "effects": {"registry": 1, "memory": -1}, "flags": {"photo_torn"},
             "voice": None, "voice_line": "",
             "result": "Ты рвёшь фотографию.\nКлочки падают на пол. Один из них — окно.",
             "note": "фото: порвано"},
        ],
    },

    "key": {
        "title": "КЛЮЧ ОТ СЕЙФА",
        "desc": (
            "Маленький, латунный.\n"
            "К бирке привязан ярлык: «сейф в подсобке».\n"
            "\n"
            "В бюро есть сейф. Ты никогда его не открывал."
        ),
        "options": [
            {"text": "пойти к сейфу",
             "effects": {"strangeness": 1}, "flags": {"safe_opened"},
             "voice": "strangeness", "voice_line": "Ты давно хотел посмотреть, что там.",
             "result": "Ключ поворачивается без усилия.\n\nВнутри сейфа — детская куртка, сложенная вчетверо.\nИ записка: «смена 4 — твоя».",
             "note": "сейф: куртка, записка про смену 4"},
            {"text": "сдать в архив",
             "effects": {"registry": 2}, "flags": {"key_archived"},
             "voice": "registry", "voice_line": "Не твоя зона ответственности.",
             "result": "Ты убираешь ключ в ящик «сдано».\nНочью слышишь, как в подсобке щёлкает замок.",
             "note": "ключ: сдан"},
            {"text": "оставить у себя",
             "effects": {"strangeness": 2, "registry": -1}, "flags": {"key_kept"},
             "voice": "strangeness", "voice_line": "Пригодится.",
             "result": "Ключ ложится в карман рядом с кольцом.\nОни тихо звенят, как будто знакомы.",
             "note": "ключ: у тебя"},
        ],
    },

    "book": {
        "title": "КНИГА «ЗАРЕЧЬЕ»",
        "desc": (
            "Тонкий роман, без автора.\n"
            "На форзаце — библиотечный штамп города, которого нет на карте.\n"
            "Закладка на странице 47."
        ),
        "options": [
            {"text": "прочесть страницу 47",
             "effects": {"memory": 2}, "flags": {"book_read"},
             "voice": "memory", "voice_line": "Ты уже читал это. В детстве.",
             "result": "Стр. 47:\n\n«И тогда мальчик понял, что бюро находок — это место,\nкуда попадают вещи, которые кто-то забыл,\nпотому что сам захотел быть забытым».\n\nТы закрываешь книгу. Ты её помнишь.",
             "note": "книга: стр. 47 — про бюро и того, кто хотел забыться", "key": True},
            {"text": "вернуть в библиотеку",
             "effects": {"registry": 2}, "flags": {"book_returned"},
             "voice": "registry", "voice_line": "Не наша. В библиотеку.",
             "result": "Ты пытаешься найти библиотеку.\nГорода нет на карте. Библиотеки нет на карте.\nТы кладёшь книгу обратно на полку.",
             "note": "книга: город не найден"},
            {"text": "оставить на полке",
             "effects": {"strangeness": 1}, "flags": {"book_left"},
             "voice": None, "voice_line": "",
             "result": "Книга остаётся на полке.\nТы замечаешь, что закладка всегда на 47, куда бы ты ни положил её.",
             "note": "книга: закладка сама на 47"},
        ],
    },
}


# ============================================================
# ДНИ
# ============================================================

DAYS = [
    {
        "title": "СМЕНА 1 · ПОСТУПЛЕНИЕ",
        "intro": (
            "БЮРО НАХОДОК. Ночная смена.\n"
            "Город присылает вещи. Ты решаешь, что с ними делать.\n"
            "Смена с 22:00 до 06:00. Первая твоя.\n"
            "\n"
            "Инструкция на стене:\n"
            "  вернуть владельцу — если найдёшь;\n"
            "  сохранить — если важно;\n"
            "  уничтожить — если нельзя хранить.\n"
            "\n"
            "Пробел — продолжить."
        ),
        "items": ["letter_01", "watch", "hare", "ring"],
    },
    {
        "title": "СМЕНА 2 · СТРАННОСТИ",
        "intro": (
            "Ты снова здесь. Или ты не уходил.\n"
            "\n"
            "В ящике «позже» что-то тихо шевелится.\n"
            "Часы на полке всё ещё показывают 03:14.\n"
            "\n"
            "Пробел — продолжить."
        ),
        "items": ["cassette", "photo", "key", "book"],
    },
    # Заглушки — заполним на следующем шаге
    {
        "title": "СМЕНА 3 · ВОЗВРАТЫ",
        "intro": "Смена 3. Здесь пока пусто.\n\nПробел — закончить смену.",
        "items": [],
    },
    {
        "title": "СМЕНА 4 · ЛИЧНОЕ",
        "intro": "Смена 4. Здесь пока пусто.\n\nПробел — закончить смену.",
        "items": [],
    },
    {
        "title": "СМЕНА 5 · СДАЧА",
        "intro": "Смена 5. Здесь пока пусто.\n\nПробел — финал.",
        "items": [],
    },
]


# ============================================================
# СОСТОЯНИЕ
# ============================================================

class State:
    def __init__(self):
        self.day = 0
        self.stats = {"registry": 0, "strangeness": 0, "memory": 0}
        self.flags = set()
        self.shelf = list(DAYS[0]["items"])
        self.selected = 0
        self.mode = "intro"      # intro | shelf | result | journal | ending
        self.result_text = ""
        self.result_voice = None
        self.result_voice_line = ""
        self.journal = []
        self.history = []
        self.end_win = None      # финальный заголовок
        self.end_text = ""
        self.msg = ""            # краткая строка внизу


# ============================================================
# ЦВЕТА
# ============================================================

def init_colors():
    if not curses.has_colors():
        return
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN,    -1)   # РЕЕСТР
    curses.init_pair(2, curses.COLOR_MAGENTA, -1)   # СТРАННОСТЬ
    curses.init_pair(3, curses.COLOR_YELLOW,  -1)   # ПАМЯТЬ
    curses.init_pair(4, curses.COLOR_GREEN,   -1)   # акцент / ключевое
    curses.init_pair(5, curses.COLOR_RED,     -1)   # внимание


def cpair(n):
    return curses.color_pair(n) if curses.has_colors() else curses.A_NORMAL


# ============================================================
# ОТРИСОВКА
# ============================================================

LEFT_W = 28


def draw_header(stdscr, state):
    h, w = stdscr.getmaxyx()
    title = f" БЮРО НАХОДОК · {DAYS[state.day]['title']} "
    stdscr.addstr(0, 2, title, curses.A_BOLD | curses.A_REVERSE)
    right = " Q:выход · Tab:блокнот "
    stdscr.addstr(0, max(2, w - len(right) - 1), right, curses.A_DIM)


def draw_status(stdscr, state):
    h, w = stdscr.getmaxyx()
    y = h - 3
    stdscr.hline(y - 1, 0, curses.ACS_HLINE, w)
    reg = state.stats["registry"]
    stg = state.stats["strangeness"]
    mem = state.stats["memory"]

    def bar(v):
        v = max(-9, min(9, v))
        n = abs(v)
        ch = "█" * n + "░" * (9 - n)
        return ch

    left = f" РЕЕСТР {reg:+d} "
    mid  = f" СТРАННОСТЬ {stg:+d} "
    right= f" ПАМЯТЬ {mem:+d} "
    stdscr.addstr(y, 1, "РЕЕСТР", curses.A_BOLD | cpair(1))
    stdscr.addstr(y, 8, bar(reg), cpair(1))
    stdscr.addstr(y, 20, "СТРАННОСТЬ", curses.A_BOLD | cpair(2))
    stdscr.addstr(y, 33, bar(stg), cpair(2))
    stdscr.addstr(y, 45, "ПАМЯТЬ", curses.A_BOLD | cpair(3))
    stdscr.addstr(y, 53, bar(mem), cpair(3))

    if state.msg:
        stdscr.addstr(y + 1, 1, state.msg[:w - 2], curses.A_DIM)


def draw_shelf(stdscr, state):
    h, w = stdscr.getmaxyx()
    top = 2
    bottom = h - 4

    # левая колонка — список
    stdscr.addstr(top, 1, " ПОЛКА", curses.A_BOLD | curses.A_UNDERLINE)
    for i, iid in enumerate(state.shelf):
        y = top + 2 + i
        if y >= bottom:
            break
        item = ITEMS[iid]
        mark = "●" if item.get("key") else "·"
        title = item["title"]
        if len(title) > LEFT_W - 6:
            title = title[:LEFT_W - 7] + "…"
        line = f" {i+1}. {mark} {title}"
        attr = curses.A_REVERSE if i == state.selected else curses.A_NORMAL
        stdscr.addstr(y, 1, line.ljust(LEFT_W - 1), attr)

    # разделитель
    stdscr.vline(top, LEFT_W, curses.ACS_VLINE, bottom - top)

    # правая колонка
    if state.mode == "result":
        draw_result(stdscr, state)
    elif state.shelf:
        draw_detail(stdscr, state)
    else:
        stdscr.addstr(top + 2, LEFT_W + 2, "Полка пуста.",
                      curses.A_DIM | cpair(5))


def draw_detail(stdscr, state):
    h, w = stdscr.getmaxyx()
    top = 2
    x = LEFT_W + 2
    right_w = w - x - 2
    if state.selected >= len(state.shelf):
        state.selected = 0
    iid = state.shelf[state.selected]
    item = ITEMS[iid]

    stdscr.addstr(top, x, item["title"], curses.A_BOLD | cpair(4))
    stdscr.addstr(top + 1, x, "─" * min(right_w, 50), curses.A_DIM)

    y = top + 2
    for line in item["desc"].split("\n"):
        if y >= h - 8:
            break
        stdscr.addstr(y, x, line[:right_w])
        y += 1

    y += 1
    stdscr.addstr(y, x, "ДЕЙСТВИЯ", curses.A_BOLD | curses.A_UNDERLINE)
    y += 1
    for i, opt in enumerate(item["options"]):
        if y >= h - 4:
            break
        stdscr.addstr(y, x, f" [{i+1}] {opt['text']}")
        y += 1


def draw_result(stdscr, state):
    h, w = stdscr.getmaxyx()
    top = 2
    x = LEFT_W + 2
    right_w = w - x - 2

    y = top
    if state.result_voice:
        label = VOICE_LABEL[state.result_voice]
        line = state.result_voice_line
        attr = curses.A_BOLD | cpair(VOICE_COLOR[state.result_voice])
        stdscr.addstr(y, x, f"«{label}»: {line}"[:right_w], attr)
        y += 2

    for line in state.result_text.split("\n"):
        if y >= h - 5:
            break
        stdscr.addstr(y, x, line[:right_w])
        y += 1

    y = h - 4
    stdscr.addstr(y, x, " [Пробел] — дальше", curses.A_BOLD)


def draw_journal(stdscr, state):
    h, w = stdscr.getmaxyx()
    stdscr.erase()
    stdscr.box()
    stdscr.addstr(1, 3, " БЛОКНОТ ", curses.A_BOLD | curses.A_REVERSE)
    stdscr.addstr(1, w - 12, " Tab — назад ", curses.A_DIM)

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


def draw_intro(stdscr, state):
    h, w = stdscr.getmaxyx()
    stdscr.erase()
    stdscr.box()
    text = DAYS[state.day]["intro"]
    lines = text.split("\n")
    y = max(3, (h - len(lines)) // 2 - 1)
    for line in lines:
        if y >= h - 2:
            break
        x = max(4, (w - len(line)) // 2)
        stdscr.addstr(y, x, line)
        y += 1
    stdscr.refresh()


def draw_ending(stdscr, state):
    h, w = stdscr.getmaxyx()
    stdscr.erase()
    stdscr.box()
    lines = state.end_text.split("\n")
    y = 3
    stdscr.addstr(y, 4, state.end_win, curses.A_BOLD | cpair(4))
    y += 2
    for line in lines:
        if y >= h - 3:
            break
        stdscr.addstr(y, 4, line[:w - 8])
        y += 1
    stdscr.addstr(h - 2, 4, "[Q] — выйти", curses.A_DIM)
    stdscr.refresh()


# ============================================================
# ЛОГИКА
# ============================================================

def apply_option(state, iid, opt):
    item = ITEMS[iid]
    for k, v in opt.get("effects", {}).items():
        state.stats[k] = state.stats.get(k, 0) + v
    for f in opt.get("flags", set()):
        state.flags.add(f)

    state.result_text = opt.get("result", "")
    state.result_voice = opt.get("voice")
    state.result_voice_line = opt.get("voice_line", "")
    state.mode = "result"

    note = opt.get("note")
    if note:
        state.journal.append(f"· {note}")

    state.history.append((iid, opt["text"]))


def finish_item(state):
    if state.selected < len(state.shelf):
        state.shelf.pop(state.selected)
    if state.selected >= len(state.shelf):
        state.selected = max(0, len(state.shelf) - 1)
    state.mode = "shelf"

    if not state.shelf:
        advance_day(state)


def advance_day(state):
    state.day += 1
    if state.day >= len(DAYS):
        run_ending(state)
        return
    state.shelf = list(DAYS[state.day]["items"])
    state.selected = 0
    state.mode = "intro"


def run_ending(state):
    r = state.stats["registry"]
    s = state.stats["strangeness"]
    m = state.stats["memory"]

    # Секретный финал: много памяти + все 5 ключей-флагов
    key_flags = {
        "hare_fixed", "ring_worn", "cassette_played",
        "photo_third_window", "book_read",
    }
    got_keys = key_flags & state.flags

    if len(got_keys) >= 5 and m >= 3:
        state.end_win = "ХРАНИТЕЛЬ"
        state.end_text = (
            "Ты понимаешь, наконец.\n\n"
            "Бюро — это не место. Бюро — это ты.\n"
            "Ты — тот, кто был забыт, но остался помнить других.\n\n"
            "В дверях стоит новый клерк. Молодой. Испуганный.\n"
            "Ты передаёшь ему ключ.\n"
            "«Третье окно», — говоришь ты. — «Вспомни третье окно».\n\n"
            "Ты выходишь из бюро. Впервые за долгое время — наружу.\n"
            "Улица, дождь, три окна.\n"
            "В третьем — кто-то стоит и смотрит вниз.\n"
            "Ты машешь ему рукой."
        )
    elif r >= s and r >= m and r >= 3:
        state.end_win = "РЕЕСТР"
        state.end_text = (
            "Ты остаёшься.\n\n"
            "Ведомости заполнены. Полки в порядке.\n"
            "Полка 4, ряд 2 — пусто. Ты снял зайца.\n\n"
            "Ничего не случилось.\n"
            "Часы всё ещё показывают 03:14.\n"
            "Ты сидишь. Ты ждёшь.\n"
            "Смена продолжается."
        )
    elif s >= r and s >= m and s >= 3:
        state.end_win = "СТРАННОСТЬ"
        state.end_text = (
            "Ты видишь город под городом.\n\n"
            "Он был здесь всё время, просто ты смотрел мимо.\n"
            "Улицы без карт, дома без адресов,\n"
            "люди, которых никто не помнит.\n\n"
            "Ты выходишь за дверь бюро и не возвращаешься.\n"
            "Ты не пропал. Ты просто стал одним из них."
        )
    elif m >= 3:
        state.end_win = "ПАМЯТЬ"
        state.end_text = (
            "Ты вспоминаешь всё сразу.\n\n"
            "Детство. Заводной заяц.\n"
            "Кольцо, которое ты не снял.\n"
            "Дождь и три окна.\n\n"
            "Ты возвращаешься домой.\n"
            "Дверь открыта. Свет горит.\n"
            "Но дома никого нет. Уже давно.\n\n"
            "Ты садишься на пол и закрываешь глаза.\n"
            "Ты дома."
        )
    else:
        state.end_win = "МОЛЧАНИЕ"
        state.end_text = (
            "Ты не выбираешь ни один голос.\n\n"
            "Ни реестр, ни странность, ни память.\n"
            "Ты просто сидишь до утра.\n"
            "В 06:00 приходит сменщик.\n"
            "Ты встаёшь, киваешь, уходишь.\n\n"
            "Никто не спрашивает, что было ночью.\n"
            "Никто не спрашивает, кем ты был.\n"
            "Ты — тот, кого не нашли."
        )
    state.mode = "ending"


# ============================================================
# ВВОД
# ============================================================

def handle_input(stdscr, state, key):
    if state.mode == "intro":
        if key in (ord(" "), 10, 13):
            if state.shelf:
                state.mode = "shelf"
            else:
                # пустой день — перескакиваем
                advance_day(state)
        return

    if state.mode == "ending":
        if key in (ord("q"), ord("Q")):
            sys.exit(0)
        return

    if state.mode == "journal":
        if key in (9, ord("q"), ord("Q")):
            state.mode = "shelf"
        return

    if state.mode == "result":
        if key in (ord(" "), 10, 13):
            finish_item(state)
        return

    # mode == "shelf"
    if key == 9:
        state.mode = "journal"
        return
    if key in (ord("q"), ord("Q")):
        sys.exit(0)

    if key == curses.KEY_UP and state.selected > 0:
        state.selected -= 1
    elif key == curses.KEY_DOWN and state.selected < len(state.shelf) - 1:
        state.selected += 1
    elif ord("1") <= key <= ord("9"):
        idx = key - ord("1")
        if state.shelf and idx < len(ITEMS[state.shelf[state.selected]]["options"]):
            apply_option(state, state.shelf[state.selected],
                         ITEMS[state.shelf[state.selected]]["options"][idx])


# ============================================================
# ГЛАВНЫЙ ЦИКЛ
# ============================================================

def main(stdscr):
    curses.curs_set(0)
    stdscr.keypad(True)
    init_colors()

    state = State()

    while True:
        stdscr.erase()
        h, w = stdscr.getmaxyx()
        if h < 20 or w < 60:
            stdscr.addstr(0, 0, "Терминал маловат. Нужно хотя бы 60×20.")
            stdscr.refresh()
            stdscr.getch()
            continue

        if state.mode == "intro":
            draw_intro(stdscr, state)
        elif state.mode == "journal":
            draw_journal(stdscr, state)
        elif state.mode == "ending":
            draw_ending(stdscr, state)
        else:
            draw_header(stdscr, state)
            draw_shelf(stdscr, state)
            draw_status(stdscr, state)
            stdscr.refresh()

        key = stdscr.getch()
        handle_input(stdscr, state, key)


if __name__ == "__main__":
    curses.wrapper(main)
