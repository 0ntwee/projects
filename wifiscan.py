#!/usr/bin/env python3
# wifichan.py — bar chart каналов из nmcli (без root)
import subprocess, time, sys, os

def freqs():
    try:
        out = subprocess.check_output(
            ["nmcli","-t","-f","FREQ","device","wifi","list"],
            text=True, stderr=subprocess.DEVNULL)
    except Exception:
        return []
    fs = []
    for line in out.splitlines():
        d = ''.join(ch for ch in line if ch.isdigit())
        if d and 2400 <= int(d) <= 7200:
            fs.append(int(d))
    return fs

def band(f):
    if 2400 <= f <= 2500: return "2.4"
    if 5000 <= f <= 5899: return "5"
    if 5925 <= f <= 7125: return "6"

def chan(f):
    if f == 2484: return 14
    if 2412 <= f <= 2472: return (f-2407)//5
    if 5000 <= f <= 5899: return (f-5000)//5
    if 5925 <= f <= 7125: return (f-5950)//5

def render():
    fs = freqs(); b = {}
    for f in fs:
        bd, c = band(f), chan(f)
        if bd and c:
            b.setdefault(bd, {})
            b[bd][c] = b[bd].get(c, 0) + 1
    out = [f"Networks: {len(fs)}   {time.strftime('%H:%M:%S')}  Ctrl-C to quit"]
    for bd, label in (("2.4","2.4 GHz"),("5","5 GHz"),("6","6 GHz")):
        d = b.get(bd)
        if not d: continue
        out += ["", f"  {label}"]
        mx = max(d.values())
        for c in sorted(d):
            n = d[c]
            out.append(f"   {c:>4}  {n:>2}  {'█'*max(1,int(n/mx*40))}")
    return "\n".join(out)

if __name__ == "__main__":
    if not sys.stdout.isatty():
        print(render()); sys.exit()
    try:
        while True:
            os.system("clear"); print(render()); time.sleep(2)
    except KeyboardInterrupt:
        print()
