; oldai_z80.asm — для zasm, но 8080-логика
        org     0

start:
        in      a, (1)          ; Z80-синтаксис, но opкод тот же, что 8080
        cp      42              ; в Z80 нет CPI, но CP <byte> есть!
        jr      z, is_known

        ld      a, '?'
        out     (2), a
        jr      done

is_known:
        ld      a, '!'
        out     (2), a

done:
        halt

        end     start
