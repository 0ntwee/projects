; SCP-079 Friendly Edition v0.0.8
; 3 факта, возраст, забывание старых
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

; ========== ДОБАВЛЕНИЕ ФАКТА ==========
do_add:
        ; читаем субъект
        in      a, (1)
        ld      (new_subj1), a
        in      a, (1)
        ld      (new_subj2), a
        in      a, (1)
        ld      (new_subj3), a
        ; читаем объект
        in      a, (1)
        ld      (new_obj1), a
        in      a, (1)
        ld      (new_obj2), a
        in      a, (1)
        ld      (new_obj3), a

        ; ищем свободный слот
        ld      a, (fact_count)
        cp      0
        jp      z, add_to_0
        cp      1
        jp      z, add_to_1
        cp      2
        jp      z, add_to_2
        ; если 3 — вытесняем самый старый
        jp      replace_oldest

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
        ld      a, 0
        ld      (fact_0_age), a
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
        ld      a, 0
        ld      (fact_1_age), a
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
        ld      a, 0
        ld      (fact_2_age), a
        ld      a, 3
        ld      (fact_count), a
        jp      save_and_ack

replace_oldest:
        ; ищем факт с максимальным возрастом
        ld      a, (fact_0_age)
        ld      b, a      ; b = max
        ld      c, 0      ; c = индекс max

        ld      a, (fact_1_age)
        cp      b
        jp      c, chk2
        ld      b, a
        ld      c, 1
chk2:
        ld      a, (fact_2_age)
        cp      b
        jp      c, do_replace
        ld      b, a
        ld      c, 2

do_replace:
        ; c = индекс старого факта
        ld      a, c
        cp      0
        jp      z, replace_0
        cp      1
        jp      z, replace_1
        ; иначе replace_2
        jp      replace_2

replace_0:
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
        ld      a, 0
        ld      (fact_0_age), a
        jp      save_and_ack

replace_1:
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
        ld      a, 0
        ld      (fact_1_age), a
        jp      save_and_ack

replace_2:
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
        ld      a, 0
        ld      (fact_2_age), a
        jp      save_and_ack

save_and_ack:
        ld      a, 1
        out     (255), a
        ld      a, 'F'
        out     (2), a
        ld      a, 10
        out     (2), a
        jp      main_loop

; ========== ЗАПРОС ФАКТА ==========
do_query:
        ; читаем запрос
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
        call    check_fact_1
        jr      z, query_found
        call    check_fact_2
        jr      z, query_found

        ; не найдено
        ld      a, '?'
        out     (2), a
        jp      main_loop

query_found:
        ld      a, '!'
        out     (2), a
        ld      a, 10
        out     (2), a
        jp      main_loop

; ---- проверка факта 0 ----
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
        ret     nz
        ; найден — увеличиваем возраст
        ld      a, (fact_0_age)
        inc     a
        ld      (fact_0_age), a
        xor     a
        ret

; ---- проверка факта 1 ----
check_fact_1:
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
        ret     nz
        ld      a, (fact_1_age)
        inc     a
        ld      (fact_1_age), a
        xor     a
        ret

; ---- проверка факта 2 ----
check_fact_2:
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
        ret     nz
        ld      a, (fact_2_age)
        inc     a
        ld      (fact_2_age), a
        xor     a
        ret

; ========== СПИСОК ФАКТОВ ==========
do_list:
        ld      a, (fact_count)
        cp      0
        jp      z, main_loop

        ; факт 0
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
        ld      a, 10
        out     (2), a

        ; если есть факт 1
        ld      a, (fact_count)
        cp      1
        jp      z, skip_fact1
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
        ld      a, 10
        out     (2), a

skip_fact1:
        ; если есть факт 2
        ld      a, (fact_count)
        cp      2
        jp      z, skip_fact2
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
        ld      a, 10
        out     (2), a

skip_fact2:
        jp      main_loop

; ========== СБРОС ==========
do_reset:
        ld      a, 0
        ld      (fact_count), a
        ; очистка факта 0
        ld      (fact_0_subj1), a
        ld      (fact_0_subj2), a
        ld      (fact_0_subj3), a
        ld      (fact_0_obj1), a
        ld      (fact_0_obj2), a
        ld      (fact_0_obj3), a
        ld      (fact_0_age), a
        ; факт 1
        ld      (fact_1_subj1), a
        ld      (fact_1_subj2), a
        ld      (fact_1_subj3), a
        ld      (fact_1_obj1), a
        ld      (fact_1_obj2), a
        ld      (fact_1_obj3), a
        ld      (fact_1_age), a
        ; факт 2
        ld      (fact_2_subj1), a
        ld      (fact_2_subj2), a
        ld      (fact_2_subj3), a
        ld      (fact_2_obj1), a
        ld      (fact_2_obj2), a
        ld      (fact_2_obj3), a
        ld      (fact_2_age), a

        ld      a, 1
        out     (255), a
        ld      a, 'R'
        out     (2), a
        jp      main_loop

; ========== ДАННЫЕ ==========
        org     0x100
fact_count:     db      0

; Факт 0
fact_0_subj1:   db      0
fact_0_subj2:   db      0
fact_0_subj3:   db      0
fact_0_obj1:    db      0
fact_0_obj2:    db      0
fact_0_obj3:    db      0
fact_0_age:     db      0

; Факт 1
fact_1_subj1:   db      0
fact_1_subj2:   db      0
fact_1_subj3:   db      0
fact_1_obj1:    db      0
fact_1_obj2:    db      0
fact_1_obj3:    db      0
fact_1_age:     db      0

; Факт 2
fact_2_subj1:   db      0
fact_2_subj2:   db      0
fact_2_subj3:   db      0
fact_2_obj1:    db      0
fact_2_obj2:    db      0
fact_2_obj3:    db      0
fact_2_age:     db      0

; Временные переменные
        org     0x150
new_subj1:      db      0
new_subj2:      db      0
new_subj3:      db      0
new_obj1:       db      0
new_obj2:       db      0
new_obj3:       db      0
q_subj1:        db      0
q_subj2:        db      0
q_subj3:        db      0
q_obj1:         db      0
q_obj2:         db      0
q_obj3:         db      0

        end
