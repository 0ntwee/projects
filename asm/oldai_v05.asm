        org     0

main_loop:
        in      a, (1)

        cp      'R'
        jr      z, do_reset

        cp      '?'
        jr      z, do_query_word

        cp      'W'
        jr      z, do_save_word

        ; иначе — проверяем как слово (сравниваем первые 3 байта)
        jr      check_word


; === SAVE WORD (ожидает 3 символа) ===
do_save_word:
        ; читаем 1-й символ
        in      a, (1)
        ld      (saved_word), a

        ; читаем 2-й
        in      a, (1)
        ld      (saved_word+1), a

        ; читаем 3-й
        in      a, (1)
        ld      (saved_word+2), a

        ; сохраняем длину = 3
        ld      a, 3
        ld      (saved_word_len), a

        ; подтверждение
        ld      a, 'W'
        out     (2), a
        jr      main_loop


; === QUERY WORD ===
do_query_word:
        ; выводим 3 символа по очереди
        ld      a, (saved_word)
        out     (2), a

        ld      a, (saved_word+1)
        out     (2), a

        ld      a, (saved_word+2)
        out     (2), a

        jr      main_loop


; === RESET ===
do_reset:
        ld      a, 0
        ld      (saved_word_len), a
        ld      (saved_word), a
        ld      (saved_word+1), a
        ld      (saved_word+2), a

        ld      a, 'R'
        out     (2), a
        jr      main_loop


; === CHECK WORD (сравниваем введённое слово) ===
check_word:
        ; A уже содержит первый символ
        ld      b, a

        ; сравниваем 1-й символ
        ld      a, (saved_word)
        cp      b
        jr      nz, unknown

        ; читаем 2-й символ
        in      a, (1)
        ld      b, a
        ld      a, (saved_word+1)
        cp      b
        jr      nz, unknown

        ; читаем 3-й символ
        in      a, (1)
        ld      b, a
        ld      a, (saved_word+2)
        cp      b
        jr      nz, unknown

        ; всё совпало
        ld      a, '!'
        out     (2), a
        jr      main_loop

unknown:
        ld      a, '?'
        out     (2), a
        jr      main_loop


; --- данные ---
        org     0x100
saved_word_len: db 0
saved_word:     ds 3    ; ровно 3 байта

        end
