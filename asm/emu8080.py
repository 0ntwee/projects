#!/usr/bin/env python3
# последняя версия для oldai_v07
import sys
import os

MEMORY_FILE = "memory.dat"
BINARY_FILE = None

class CPUZ80Lite:
    def __init__(self):
        self.A = 0
        self.B = 0
        self.H = 0
        self.L = 0
        self.pc = 0
        self.sp = 0xFFFE
        self.pc = 0
        self.sp = 0xFFFE
        self.memory = [0] * 65536
        self.halted = False
        self.zero_flag = False

    def load_bin(self, fname):
        global BINARY_FILE
        BINARY_FILE = fname
        with open(fname, 'rb') as f:
            data = f.read()
            for i, b in enumerate(data):
                self.memory[i] = b & 0xFF

        # Загружаем слово из memory.dat
        self.load_memory()

    def load_memory(self):
        if os.path.exists("fact.dat"):
            with open("fact.dat", "rb") as f:
                data = f.read(7)
                if len(data) == 7:
                    for i in range(7):
                        self.memory[0x100 + i] = data[i]
                    print(f"[MEM] Факт загружен: {bytes(data[1:4])} IS {bytes(data[4:7])}")
                else:
                    self.clear_facts()
        else:
            self.clear_facts()
            print("[MEM] Файл fact.dat не найден. Память пуста.")

    def clear_facts(self):
        for i in range(7):
            self.memory[0x100 + i] = 0

    def save_memory(self):
        # Сохраняем весь блок фактов: 7 байт
        data = bytes(self.memory[0x100 : 0x100 + 7])
        with open("fact.dat", "wb") as f:
            f.write(data)
        print(f"[MEM] Факт сохранён")

    def clear_memory(self):
        for i in range(4):
            self.memory[0x100 + i] = 0

    def set_zf(self, value):
        self.zero_flag = (value & 0xFF) == 0

    def run(self):
        while not self.halted:
            op = self.memory[self.pc]
            self.pc += 1
            if op == 0xDB:      # IN A, (n)
                port = self.memory[self.pc]
                self.pc += 1
                inp = input(f"[IN {port}] > ")
                try:
                    val = int(inp) & 0xFF
                except:
                    val = ord(inp[0]) if inp else 0
                self.A = val

            elif op == 0xFE:    # CP n
                val = self.memory[self.pc]
                self.pc += 1
                self.set_zf(self.A - val)

            elif op == 0x28:    # JR Z, e
                offset = self.memory[self.pc]
                self.pc += 1
                if offset & 0x80:
                    offset -= 0x100
                if self.zero_flag:
                    self.pc += offset

            elif op == 0x20:    # JR NZ, e
                offset = self.memory[self.pc]
                self.pc += 1
                if offset & 0x80:
                    offset -= 0x100
                if not self.zero_flag:
                    self.pc += offset

            elif op == 0x3E:    # LD A, n
                self.A = self.memory[self.pc]
                self.pc += 1

            elif op == 0xD3:    # OUT (n), A
                port = self.memory[self.pc]
                self.pc += 1
                if port == 255:
                    # Сохранить факт
                    data = bytes(self.memory[0x100:0x107])
                    with open("fact.dat", "wb") as f:
                        f.write(data)
                    print("[MEM] Факт сохранён")
                else:
                    ch = chr(self.A) if 32 <= self.A <= 126 else f"\\x{self.A:02X}"
                    print(f"[OUT {port}] {ch}")

            elif op == 0x18:    # JR e
                offset = self.memory[self.pc]
                self.pc += 1
                if offset & 0x80:
                    offset -= 0x100
                self.pc += offset

            elif op == 0x32:    # LD (nn), A
                low = self.memory[self.pc]
                high = self.memory[self.pc + 1]
                addr = low | (high << 8)
                self.pc += 2
                self.memory[addr] = self.A
                # Если запись в has_fact (0x100) — сохраняем весь факт
                if addr == 0x100:
                    data = bytes(self.memory[0x100:0x107])
                    with open("fact.dat", "wb") as f:
                        f.write(data)
                    print("[MEM] Факт сохранён")

            elif op == 0x3A:    # LD A, (nn)
                low = self.memory[self.pc]
                high = self.memory[self.pc + 1]
                addr = low | (high << 8)
                self.pc += 2
                self.A = self.memory[addr]

            elif op == 0x47:    # LD B, A
                self.B = self.A

            elif op == 0xB8:    # CP B
                self.set_zf(self.A - self.B)

            elif op == 0x76:    # HALT
                self.halted = True
                print("[CPU] Halted")

            elif op == 0xCD:    # CALL addr
                low = self.memory[self.pc]
                high = self.memory[self.pc + 1]
                addr = low | (high << 8)
                self.pc += 2
                # Сохраняем текущий PC в стек
                self.sp -= 1
                self.memory[self.sp] = (self.pc >> 8) & 0xFF
                self.sp -= 1
                self.memory[self.sp] = self.pc & 0xFF
                self.pc = addr

            elif op == 0xC9:    # RET
                low = self.memory[self.sp]
                self.sp += 1
                high = self.memory[self.sp]
                self.sp += 1
                self.pc = low | (high << 8)

            elif op == 0x21:    # LD HL, nn
                low = self.memory[self.pc]
                high = self.memory[self.pc + 1]
                self.L = low
                self.H = high
                self.pc += 2

            elif op == 0xC3:    # JP nn
                low = self.memory[self.pc]
                high = self.memory[self.pc + 1]
                self.pc = low | (high << 8)

            elif op == 0xB7:    # OR A (A = A | A)
                # Это эквивалентно: если A == 0 → Z=1, иначе Z=0
                self.set_zf(self.A)

            elif op == 0xD3:    # OUT (n), A
                port = self.memory[self.pc]
                self.pc += 1
                if port == 255:
                    # Сохранить весь факт
                    data = bytes([
                        self.memory[0x100],  # has_fact
                        self.memory[0x101],  # subj1
                        self.memory[0x102],  # subj2
                        self.memory[0x103],  # subj3
                        self.memory[0x104],  # obj1
                        self.memory[0x105],  # obj2
                        self.memory[0x106],  # obj3
                    ])
                    with open("fact.dat", "wb") as f:
                        f.write(data)
                    print("[MEM] Факт сохранён")
                else:
                    ch = chr(self.A) if 32 <= self.A <= 126 else f"\\x{self.A:02X}"
                    print(f"[OUT {port}] {ch}")

            elif op == 0xCA:    # JP Z, nn
                low = self.memory[self.pc]
                high = self.memory[self.pc + 1]
                self.pc += 2
                if self.zero_flag:
                    self.pc = low | (high << 8)

            elif op == 0xC2:    # JP NZ, nn
                low = self.memory[self.pc]
                high = self.memory[self.pc + 1]
                self.pc += 2
                if not self.zero_flag:
                    self.pc = low | (high << 8)

            elif op == 0xDA:    # JP C, nn
                low = self.memory[self.pc]
                high = self.memory[self.pc + 1]
                self.pc += 2
                # Упрощённо: считаем, что Carry = False
                # Но для корректности — нужно реализовать флаг Carry
                # Пока отключим: не прыгаем
                pass  # или: if self.carry_flag: self.pc = ...

            elif op == 0xD2:    # JP NC, nn
                low = self.memory[self.pc]
                high = self.memory[self.pc + 1]
                self.pc += 2
                # if not self.carry_flag: self.pc = ...
                pass

            else:
                print(f"[WARN] Unhandled opcode: {op:02X} at PC={self.pc-1:04X}")
                self.halted = True


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 emu8080.py <binary.bin>")
        sys.exit(1)
    cpu = CPUZ80Lite()
    cpu.load_bin(sys.argv[1])  # ← теперь метод существует
    try:
        cpu.run()
    except KeyboardInterrupt:
        print("\n[MEM] Принудительное завершение.")
