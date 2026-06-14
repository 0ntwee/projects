        org     0

main_loop:
        in      a, (1)
        cp      'S'
        jr      nz, check_query

        in      a, (1)
        ld      (saved_num), a
        ld      a, 'S'
        out     (2), a
        jr      main_loop

check_query:
        ld      b, a
        ld      a, (saved_num)
        cp      b
        jr      z, known

        ld      a, '?'
        out     (2), a
        jr      main_loop

known:
        ld      a, '!'
        out     (2), a
        jr      main_loop

; --- данные (адрес 0x100) ---
        org     0x100
saved_num:
        db      0

        end
