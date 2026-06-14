        org     0

main_loop:
        in      a, (1)          ; читаем команду

        ; --- Команда 'R': сброс ---
        cp      'R'
        jr      z, do_reset

        ; --- Команда '?': запрос текущего значения ---
        cp      '?'
        jr      z, do_query

        ; --- Команда 'S': сохранение ---
        cp      'S'
        jr      z, do_save

        ; --- Иначе: проверяем как число ---
        jr      check_query


; === SAVE ===
do_save:
        in      a, (1)          ; читаем значение
        ld      (saved_num), a  ; сохраняем
        ld      a, 'S'
        out     (2), a
        jr      main_loop


; === QUERY (вывести текущее значение) ===
do_query:
        ld      a, (saved_num)
        out     (2), a          ; выводим байт напрямую
        jr      main_loop


; === RESET ===
do_reset:
        ld      a, 0
        ld      (saved_num), a
        ld      a, 'R'
        out     (2), a
        jr      main_loop


; === Проверка числа ===
check_query:
        ld      b, a            ; сохраним введённое
        ld      a, (saved_num)  ; загрузим сохранённое
        cp      b               ; сравниваем
        jr      z, known

        ld      a, '?'
        out     (2), a
        jr      main_loop

known:
        ld      a, '!'
        out     (2), a
        jr      main_loop


; --- данные ---
        org     0x100
saved_num:
        db      0

        end
