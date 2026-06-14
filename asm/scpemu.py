#!/usr/bin/env python3
import sys
import os

MEMORY_FILE = "scp079_memory.dat"

class CPUZ80SCP079:
    def __init__(self):
        self.A = 0
        self.B = 0
        self.C = 0
        self.D = 0
        self.E = 0
        self.H = 0
        self.L = 0
        self.pc = 0
        self.sp = 0xFFFE
        self.memory = [0] * 65536
        self.halted = False
        self.zero_flag = False
        self.input_buffer = ""
        
    def load_bin(self, fname):
        with open(fname, 'rb') as f:
            data = f.read()
            for i, b in enumerate(data):
                self.memory[i] = b & 0xFF
        self.load_memory()
    
    def load_memory(self):
        if os.path.exists(MEMORY_FILE):
            with open(MEMORY_FILE, 'rb') as f:
                data = f.read()
                for i, b in enumerate(data):
                    if i + 0x100 < 65536:
                        self.memory[0x100 + i] = b & 0xFF
            print(f"[SCP-079] Загружена память из {MEMORY_FILE}")
        else:
            print("[SCP-079] Новая память (файл не найден)")
    
    def save_memory(self):
        data = bytes(self.memory[0x100:0x200])
        with open(MEMORY_FILE, 'wb') as f:
            f.write(data)
        print(f"[SCP-079] Сохранено в {MEMORY_FILE}")
    
    def set_zf(self, value):
        self.zero_flag = (value & 0xFF) == 0
    
    def run(self):
        print("\n🤖 SCP-079 Friendly Edition запущен")
        print("Команды: F(факт), Q(запрос), ?(список), R(сброс)")
        print("Пример: F CAT EAT FISH")
        print("─────────────────────────────────────\n")
        
        while not self.halted:
            op = self.memory[self.pc]
            self.pc += 1
            
            # ---- IN / OUT ----
            if op == 0xDB:      # IN A, (n)
                port = self.memory[self.pc]
                self.pc += 1
                if port == 1:
                    if self.input_buffer:
                        ch = self.input_buffer[0]
                        self.input_buffer = self.input_buffer[1:]
                    else:
                        sys.stdout.write("[IN] > ")
                        sys.stdout.flush()
                        line = input()
                        if line:
                            ch = line[0]
                            self.input_buffer = line[1:]
                        else:
                            ch = 0
                    self.A = ord(ch) if isinstance(ch, str) else ch
            
            elif op == 0xD3:    # OUT (n), A
                port = self.memory[self.pc]
                self.pc += 1
                if port == 2:
                    ch = chr(self.A) if 32 <= self.A <= 126 else f'[{self.A:02X}]'
                    sys.stdout.write(ch)
                    sys.stdout.flush()
                elif port == 255:
                    self.save_memory()
                    print()
            
            # ---- LD reg, immediate ----
            elif op == 0x3E:    # LD A, n
                self.A = self.memory[self.pc]; self.pc += 1
            elif op == 0x06:    # LD B, n
                self.B = self.memory[self.pc]; self.pc += 1
            elif op == 0x0E:    # LD C, n
                self.C = self.memory[self.pc]; self.pc += 1
            elif op == 0x16:    # LD D, n
                self.D = self.memory[self.pc]; self.pc += 1
            elif op == 0x1E:    # LD E, n
                self.E = self.memory[self.pc]; self.pc += 1
            elif op == 0x26:    # LD H, n
                self.H = self.memory[self.pc]; self.pc += 1
            elif op == 0x2E:    # LD L, n
                self.L = self.memory[self.pc]; self.pc += 1
            
            # ---- LD reg, A ----
            elif op == 0x47:    # LD B, A
                self.B = self.A
            elif op == 0x4F:    # LD C, A
                self.C = self.A
            elif op == 0x57:    # LD D, A
                self.D = self.A
            elif op == 0x5F:    # LD E, A
                self.E = self.A
            elif op == 0x67:    # LD H, A
                self.H = self.A
            elif op == 0x6F:    # LD L, A
                self.L = self.A
            
            # ---- LD A, reg ----
            elif op == 0x78:    # LD A, B
                self.A = self.B
            elif op == 0x79:    # LD A, C
                self.A = self.C
            elif op == 0x7A:    # LD A, D
                self.A = self.D
            elif op == 0x7B:    # LD A, E
                self.A = self.E
            elif op == 0x7C:    # LD A, H
                self.A = self.H
            elif op == 0x7D:    # LD A, L
                self.A = self.L
            
            # ---- LD (nn), A / LD A, (nn) ----
            elif op == 0x32:    # LD (nn), A
                low = self.memory[self.pc]; high = self.memory[self.pc+1]
                addr = low | (high << 8)
                self.pc += 2
                self.memory[addr] = self.A
            elif op == 0x3A:    # LD A, (nn)
                low = self.memory[self.pc]; high = self.memory[self.pc+1]
                addr = low | (high << 8)
                self.pc += 2
                self.A = self.memory[addr]
            
            # ---- LD HL, nn ----
            elif op == 0x21:    # LD HL, nn
                self.L = self.memory[self.pc]; self.H = self.memory[self.pc+1]
                self.pc += 2
            
            # ---- CP (compare) ----
            elif op == 0xFE:    # CP n
                val = self.memory[self.pc]; self.pc += 1
                self.set_zf(self.A - val)
            elif op == 0xB8:    # CP B
                self.set_zf(self.A - self.B)
            elif op == 0xB9:    # CP C
                self.set_zf(self.A - self.C)
            
            # ---- OR / AND / XOR ----
            elif op == 0xB7:    # OR A
                self.set_zf(self.A)
            elif op == 0xB0:    # OR B
                self.A |= self.B; self.set_zf(self.A)
            elif op == 0xA7:    # AND A
                self.set_zf(self.A)
            elif op == 0xAF:    # XOR A
                self.A = 0; self.set_zf(0)
            
            # ---- INC / DEC A ----
            elif op == 0x3C:    # INC A
                self.A = (self.A + 1) & 0xFF; self.set_zf(self.A)
            elif op == 0x3D:    # DEC A
                self.A = (self.A - 1) & 0xFF; self.set_zf(self.A)
            
            # ---- JR ----
            elif op == 0x18:    # JR e
                offset = self.memory[self.pc]; self.pc += 1
                if offset & 0x80: offset -= 0x100
                self.pc += offset
            elif op == 0x28:    # JR Z, e
                offset = self.memory[self.pc]; self.pc += 1
                if offset & 0x80: offset -= 0x100
                if self.zero_flag: self.pc += offset
            elif op == 0x20:    # JR NZ, e
                offset = self.memory[self.pc]; self.pc += 1
                if offset & 0x80: offset -= 0x100
                if not self.zero_flag: self.pc += offset
            
            # ---- JP ----
            elif op == 0xC3:    # JP nn
                low = self.memory[self.pc]; high = self.memory[self.pc+1]
                self.pc = low | (high << 8)
            elif op == 0xCA:    # JP Z, nn
                low = self.memory[self.pc]; high = self.memory[self.pc+1]
                self.pc += 2
                if self.zero_flag: self.pc = low | (high << 8)
            elif op == 0xC2:    # JP NZ, nn
                low = self.memory[self.pc]; high = self.memory[self.pc+1]
                self.pc += 2
                if not self.zero_flag: self.pc = low | (high << 8)
            
            # ---- CALL / RET ----
            elif op == 0xCD:    # CALL nn
                low = self.memory[self.pc]; high = self.memory[self.pc+1]
                addr = low | (high << 8)
                self.pc += 2
                self.sp -= 1; self.memory[self.sp] = (self.pc >> 8) & 0xFF
                self.sp -= 1; self.memory[self.sp] = self.pc & 0xFF
                self.pc = addr
            elif op == 0xC9:    # RET
                low = self.memory[self.sp]; self.sp += 1
                high = self.memory[self.sp]; self.sp += 1
                self.pc = low | (high << 8)
            
            # ---- HALT ----
            elif op == 0x76:
                self.halted = True
                print("\n[SCP-079] Завершение работы")
            
            else:
                print(f"[WARN] Неизвестный opcode: {op:02X} at PC={self.pc-1:04X}")
                print("Останавливаемся для отладки")
                self.halted = True

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 scpemu.py <binary.bin>")
        sys.exit(1)
    
    cpu = CPUZ80SCP079()
    cpu.load_bin(sys.argv[1])
    try:
        cpu.run()
    except KeyboardInterrupt:
        print("\n[SCP-079] Прерывание...")
        cpu.save_memory()
        print("Состояние сохранено. До свидания!")
