; Old AI v0.0.7 — 3 факта + цикл (только безопасные команды)
        org     0

main_loop:
        in      a, (1)

        cp      'R'
        jr      nz, check_qm
        jp      do_reset

check_qm:
        cp      '?'
        jr      nz, check_f
        jp      do_list

check_f:
        cp      'F'
        jr      nz, check_q
        jp      do_add

check_q:
        cp      'Q'
        jr      nz, main_loop
        jp      do_query


do_add:
        ; читаем subj
        in      a, (1)
        ld      (new_subj1), a
        in      a, (1)
        ld      (new_subj2), a
        in      a, (1)
        ld      (new_subj3), a
        ; читаем obj
        in      a, (1)
        ld      (new_obj1), a
        in      a, (1)
        ld      (new_obj2), a
        in      a, (1)
        ld      (new_obj3), a

        ; добавляем в первый свободный слот
        ld      a, (fact_count)
        cp      0
        jp      z, add_to_0
        cp      1
        jp      z, add_to_1
        cp      2
        jp      z, add_to_2
        ; если 3 — пропускаем
        jp      skip_save

add_to_0:
        ld      a, (new_subj1)
        ld      (fact_0_subj1), a
        ld      a, (new_subj2)
        ld      (fact_0_subj2), a
        ld      a, (new_subj3)
        ld      (fact_0_subj3), a
        ld      a, (new_obj1)
        ld      (fact_0_obj1), a
        ld      a, (new_obj2)
        ld      (fact_0_obj2), a
        ld      a, (new_obj3)
        ld      (fact_0_obj3), a
        ld      a, 1
        ld      (fact_count), a
        jp      save_and_ack

add_to_1:
        ld      a, (new_subj1)
        ld      (fact_1_subj1), a
        ld      a, (new_subj2)
        ld      (fact_1_subj2), a
        ld      a, (new_subj3)
        ld      (fact_1_subj3), a
        ld      a, (new_obj1)
        ld      (fact_1_obj1), a
        ld      a, (new_obj2)
        ld      (fact_1_obj2), a
        ld      a, (new_obj3)
        ld      (fact_1_obj3), a
        ld      a, 2
        ld      (fact_count), a
        jp      save_and_ack

add_to_2:
        ld      a, (new_subj1)
        ld      (fact_2_subj1), a
        ld      a, (new_subj2)
        ld      (fact_2_subj2), a
        ld      a, (new_subj3)
        ld      (fact_2_subj3), a
        ld      a, (new_obj1)
        ld      (fact_2_obj1), a
        ld      a, (new_obj2)
        ld      (fact_2_obj2), a
        ld      a, (new_obj3)
        ld      (fact_2_obj3), a
        ld      a, 3
        ld      (fact_count), a

save_and_ack:
        ld      a, 1
        out     (255), a    ; сигнал сохранения
        ld      a, 'F'
        out     (2), a
        jp      main_loop

skip_save:
        ld      a, 'F'
        out     (2), a
        jp      main_loop


; === QUERY ===
do_query:
        in      a, (1)
        ld      (q_subj1), a
        in      a, (1)
        ld      (q_subj2), a
        in      a, (1)
        ld      (q_subj3), a
        in      a, (1)
        ld      (q_obj1), a
        in      a, (1)
        ld      (q_obj2), a
        in      a, (1)
        ld      (q_obj3), a

        ; проверяем факт 0
        call    check_fact_0
        jr      z, query_found
        ; факт 1
        call    check_fact_1
        jr      z, query_found
        ; факт 2
        call    check_fact_2
        jr      z, query_found

        ld      a, '?'
        out     (2), a
        jp      main_loop

query_found:
        ld      a, '!'
        out     (2), a
        jp      main_loop


; === ПОДПРОГРАММЫ ПРОВЕРКИ ===
check_fact_0:
        ld      a, (q_subj1)
        ld      b, a
        ld      a, (fact_0_subj1)
        cp      b
        ret     nz
        ld      a, (q_subj2)
        ld      b, a
        ld      a, (fact_0_subj2)
        cp      b
        ret     nz
        ld      a, (q_subj3)
        ld      b, a
        ld      a, (fact_0_subj3)
        cp      b
        ret     nz
        ld      a, (q_obj1)
        ld      b, a
        ld      a, (fact_0_obj1)
        cp      b
        ret     nz
        ld      a, (q_obj2)
        ld      b, a
        ld      a, (fact_0_obj2)
        cp      b
        ret     nz
        ld      a, (q_obj3)
        ld      b, a
        ld      a, (fact_0_obj3)
        cp      b
        ret


check_fact_1:  ; аналогично
        ld      a, (q_subj1)
        ld      b, a
        ld      a, (fact_1_subj1)
        cp      b
        ret     nz
        ld      a, (q_subj2)
        ld      b, a
        ld      a, (fact_1_subj2)
        cp      b
        ret     nz
        ld      a, (q_subj3)
        ld      b, a
        ld      a, (fact_1_subj3)
        cp      b
        ret     nz
        ld      a, (q_obj1)
        ld      b, a
        ld      a, (fact_1_obj1)
        cp      b
        ret     nz
        ld      a, (q_obj2)
        ld      b, a
        ld      a, (fact_1_obj2)
        cp      b
        ret     nz
        ld      a, (q_obj3)
        ld      b, a
        ld      a, (fact_1_obj3)
        cp      b
        ret


check_fact_2:  ; аналогично
        ld      a, (q_subj1)
        ld      b, a
        ld      a, (fact_2_subj1)
        cp      b
        ret     nz
        ld      a, (q_subj2)
        ld      b, a
        ld      a, (fact_2_subj2)
        cp      b
        ret     nz
        ld      a, (q_subj3)
        ld      b, a
        ld      a, (fact_2_subj3)
        cp      b
        ret     nz
        ld      a, (q_obj1)
        ld      b, a
        ld      a, (fact_2_obj1)
        cp      b
        ret     nz
        ld      a, (q_obj2)
        ld      b, a
        ld      a, (fact_2_obj2)
        cp      b
        ret     nz
        ld      a, (q_obj3)
        ld      b, a
        ld      a, (fact_2_obj3)
        cp      b
        ret


; === LIST ===
do_list:
        ld      a, (fact_count)
        or      a
        jp      z, main_loop

        ; --- Вывод факт 0 ---
        ld      a, (fact_0_subj1)
        out     (2), a
        ld      a, (fact_0_subj2)
        out     (2), a
        ld      a, (fact_0_subj3)
        out     (2), a
        ld      a, ' '
        out     (2), a
        ld      a, (fact_0_obj1)
        out     (2), a
        ld      a, (fact_0_obj2)
        out     (2), a
        ld      a, (fact_0_obj3)
        out     (2), a

        ; --- Проверка: есть ли факт 1? ---
        ld      a, (fact_count)
        cp      2
        jp      c, skip_fact1   ; ← ЭТО НУЖНО УБРАТЬ

        ; Вместо этого:
        ld      a, (fact_count)
        cp      1
        jp      z, skip_fact1   ; если count == 1 — пропустить факт1+
        cp      2
        jp      z, print_fact1  ; если count == 2 — печатать факт1
        ; иначе (3) — печатать факт1 и факт2

print_fact1:
        ld      a, 10      ; новая строка
        out     (2), a
        ld      a, (fact_1_subj1)
        out     (2), a
        ld      a, (fact_1_subj2)
        out     (2), a
        ld      a, (fact_1_subj3)
        out     (2), a
        ld      a, ' '
        out     (2), a
        ld      a, (fact_1_obj1)
        out     (2), a
        ld      a, (fact_1_obj2)
        out     (2), a
        ld      a, (fact_1_obj3)
        out     (2), a

        ; проверка на факт 2
        ld      a, (fact_count)
        cp      3
        jp      nz, skip_fact2

        ld      a, 10
        out     (2), a
        ld      a, (fact_2_subj1)
        out     (2), a
        ld      a, (fact_2_subj2)
        out     (2), a
        ld      a, (fact_2_subj3)
        out     (2), a
        ld      a, ' '
        out     (2), a
        ld      a, (fact_2_obj1)
        out     (2), a
        ld      a, (fact_2_obj2)
        out     (2), a
        ld      a, (fact_2_obj3)
        out     (2), a

skip_fact2:
skip_fact1:
        jp      main_loop


; === RESET ===
do_reset:
        ld      a, 0
        ld      (fact_count), a
        ; очистка всех байтов
        ld      (fact_0_subj1), a
        ld      (fact_0_subj2), a
        ld      (fact_0_subj3), a
        ld      (fact_0_obj1), a
        ld      (fact_0_obj2), a
        ld      (fact_0_obj3), a
        ld      (fact_1_subj1), a
        ld      (fact_1_subj2), a
        ld      (fact_1_subj3), a
        ld      (fact_1_obj1), a
        ld      (fact_1_obj2), a
        ld      (fact_1_obj3), a
        ld      (fact_2_subj1), a
        ld      (fact_2_subj2), a
        ld      (fact_2_subj3), a
        ld      (fact_2_obj1), a
        ld      (fact_2_obj2), a
        ld      (fact_2_obj3), a

        ld      a, 1
        out     (255), a
        ld      a, 'R'
        out     (2), a
        jp      main_loop



; ============ ДАННЫЕ ============
        org     0x100
fact_count:     db 0

; Факт 0
fact_0_subj1:   db 0
fact_0_subj2:   db 0
fact_0_subj3:   db 0
fact_0_obj1:    db 0
fact_0_obj2:    db 0
fact_0_obj3:    db 0

; Факт 1
fact_1_subj1:   db 0
fact_1_subj2:   db 0
fact_1_subj3:   db 0
fact_1_obj1:    db 0
fact_1_obj2:    db 0
fact_1_obj3:    db 0

; Факт 2
fact_2_subj1:   db 0
fact_2_subj2:   db 0
fact_2_subj3:   db 0
fact_2_obj1:    db 0
fact_2_obj2:    db 0
fact_2_obj3:    db 0

; Временные данные
        org     0x150
new_subj1:      db 0
new_subj2:      db 0
new_subj3:      db 0
new_obj1:       db 0
new_obj2:       db 0
new_obj3:       db 0
q_subj1:        db 0
q_subj2:        db 0
q_subj3:        db 0
q_obj1:         db 0
q_obj2:         db 0
q_obj3:         db 0

        end
