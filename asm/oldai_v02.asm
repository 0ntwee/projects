        org     0

main_loop:
        in      a, (1)          ; читаем первый байт
        cp      'S'             ; это команда сохранения?
        jr      nz, check_query

        ; --- SAVE ---
        in      a, (1)          ; читаем значение
        ld      (saved_num), a  ; сохраняем в память
        ld      a, 'S'
        out     (2), a          ; подтверждаем
        jr      main_loop

check_query:
        ; --- QUERY ---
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
saved_num:
        db      0               ; начальное значение — 0

        end
