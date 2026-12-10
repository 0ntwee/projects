import curses
import sys

def main():
    try:
        stdscr = curses.initscr()
    except Exception as e:
        print(f"initscr failed: {e}", file=sys.stderr)
        return 1

    try:
        curses.noecho()
        curses.cbreak()
        stdscr.keypad(True)

        stdscr.clear()
        stdscr.addstr(0, 0, "Hello World")
        stdscr.refresh()
        stdscr.getkey()

    finally:
        curses.nocbreak()
        curses.echo()
        curses.endwin()

    return 0

if __name__ == '__main__':
    sys.exit(main())
