; Old AI v0.0.6 — фактограф (без дальних JR)
        org     0

        in      a, (1)

        ; Проверка на 'R'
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
        jr      nz, done
        jp      do_query

done:
        halt


do_add:
        in      a, (1)
        ld      (subj1), a
        in      a, (1)
        ld      (subj2), a
        in      a, (1)
        ld      (subj3), a
        in      a, (1)
        ld      (obj1), a
        in      a, (1)
        ld      (obj2), a
        in      a, (1)
        ld      (obj3), a
        ld      a, 1
        ld      (has_fact), a
        ld      a, 'F'
        out     (2), a
        jp      done

do_query:
        in      a, (1)
        ld      b, a
        ld      a, (subj1)
        cp      b
        jr      nz, not_found
        in      a, (1)
        ld      b, a
        ld      a, (subj2)
        cp      b
        jr      nz, not_found
        in      a, (1)
        ld      b, a
        ld      a, (subj3)
        cp      b
        jr      nz, not_found
        in      a, (1)
        ld      b, a
        ld      a, (obj1)
        cp      b
        jr      nz, not_found
        in      a, (1)
        ld      b, a
        ld      a, (obj2)
        cp      b
        jr      nz, not_found
        in      a, (1)
        ld      b, a
        ld      a, (obj3)
        cp      b
        jr      nz, not_found
        ld      a, '!'
        out     (2), a
        jp      done

not_found:
        ld      a, '?'
        out     (2), a
        jp      done


do_list:
        ld      a, (has_fact)
        or      a
        jr      z, list_end
        ld      a, (subj1)
        out     (2), a
        ld      a, (subj2)
        out     (2), a
        ld      a, (subj3)
        out     (2), a
        ld      a, ' '
        out     (2), a
        ld      a, (obj1)
        out     (2), a
        ld      a, (obj2)
        out     (2), a
        ld      a, (obj3)
        out     (2), a
list_end:
        jp      done


do_reset:
        ld      a, 0
        ld      (has_fact), a
        ld      (subj1), a
        ld      (subj2), a
        ld      (subj3), a
        ld      (obj1), a
        ld      (obj2), a
        ld      (obj3), a
        ld      a, 'R'
        out     (2), a
        jp      done


        org     0x100
has_fact:       db 0
subj1:          db 0
subj2:          db 0
subj3:          db 0
obj1:           db 0
obj2:           db 0
obj3:           db 0

        end
