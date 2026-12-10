import curses

def main(stdscr):
    # Clear screen
    stdscr.clear()
    # This is where we might get the error
    try:
        curses.cbreak()
    except Exception as e:
        stdscr.addstr(0, 0, f"cbreak failed: {e}")
        stdscr.refresh()
        stdscr.getkey()
        return

    stdscr.addstr(0, 0, "cbreak succeeded")
    stdscr.refresh()
    stdscr.getkey()

    # Now try nocbreak
    try:
        curses.nocbreak()
    except Exception as e:
        stdscr.addstr(1, 0, f"nocbreak failed: {e}")
        stdscr.refresh()
        stdscr.getkey()
        return

    stdscr.addstr(1, 0, "nocbreak succeeded")
    stdscr.refresh()
    stdscr.getkey()

    # End curses
    curses.endwin()

if __name__ == '__main__':
    curses.wrapper(main)
