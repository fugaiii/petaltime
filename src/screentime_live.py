"""Full-screen live view for screentime: clickable tabs, refreshes every second.
Started by running `screentime` with no arguments (or `screentime live`)."""
import curses
import locale
import os
import time

import screentime_cli as cli
import store

TABS = list(store.RANGES)           # today, yesterday, week, last-week, month, last-month
WHEEL_UP = getattr(curses, "BUTTON4_PRESSED", 0)
WHEEL_DOWN = getattr(curses, "BUTTON5_PRESSED", 0x200000)


class Live:
    def __init__(self, scr):
        self.scr = scr
        self.tab = 0
        self.scroll = 0
        self.tab_spans = []          # (x_start, x_end, index) for mouse clicks
        self.lines, self.live, self.updated = [], True, ""
        self.hint_until = time.monotonic() + 5   # the key help shows for 5 s (press ? to see it again)

    # --- drawing helpers
    def put(self, y, x, text, attr=0):
        """Write text at (y, x), clipped to the screen by display width. Returns the new x."""
        h, w = self.scr.getmaxyx()
        if y >= h:
            return x
        for ch in text:
            cw = cli.width(ch)
            if x + cw > w - 1:
                break
            try:
                self.scr.addstr(y, x, ch, attr)
            except curses.error:
                pass
            x += cw
        return x

    def draw(self):
        scr = self.scr
        scr.erase()
        h, w = scr.getmaxyx()

        # Tabs
        x, self.tab_spans = 1, []
        for i, key in enumerate(TABS):
            label = f" {store.TITLES[key]} "
            attr = curses.A_REVERSE | curses.A_BOLD if i == self.tab else curses.A_DIM
            start = x
            x = self.put(0, x, label, attr)
            self.tab_spans.append((start, x, i))
            x += 1
        self.put(1, 0, "─" * (w - 1), curses.A_DIM)

        # Report body (the title line is skipped: the selected tab already says it)
        body = self.lines[1:]
        room = max(1, h - 3)
        self.scroll = max(0, min(self.scroll, max(0, len(body) - room)))
        for row, line in enumerate(body[self.scroll: self.scroll + room]):
            x = 0
            for text, style in line:
                x = self.put(row + 2, x, text, self.styles.get(style, 0))

        # Footer
        more = "  ↓ more" if self.scroll + room < len(body) else ""
        state = "" if self.live else "  daemon not running — saved data"
        hint = " click a tab or press 1–6 · ←/→ switch · ↑/↓ or wheel scroll · q quit" \
            if time.monotonic() < self.hint_until else ""
        foot = f"{hint}{more}{state}"
        self.put(h - 1, 0, foot, curses.A_DIM)
        self.put(h - 1, max(0, w - len(self.updated) - 2), self.updated, curses.A_DIM)
        scr.refresh()

    # --- data
    def refresh_data(self):
        d, self.live = cli.fetch(TABS[self.tab])
        self.lines = cli.report(d, self.live, cols=self.scr.getmaxyx()[1] - 1)
        self.updated = time.strftime("%H:%M:%S")

    def select(self, i):
        if i != self.tab:
            self.tab, self.scroll = i % len(TABS), 0
            self.refresh_data()

    # --- main loop
    def run(self):
        curses.curs_set(0)
        curses.start_color()
        curses.use_default_colors()
        many = curses.COLORS >= 256
        curses.init_pair(1, 218 if many else curses.COLOR_MAGENTA, -1)   # light pink headings
        curses.init_pair(2, 244 if many else curses.COLOR_WHITE, -1)     # grey bars
        curses.init_pair(3, 175 if many else curses.COLOR_MAGENTA, -1)   # darker pink for bold text
        self.styles = {
            # Explicit color: Konsole's theme otherwise draws bold text blue.
            "bold": curses.color_pair(3) | curses.A_BOLD,
            "dim": curses.A_DIM,
            "head": curses.color_pair(1) | curses.A_BOLD,
            "bar": 0,
            "bar2": curses.color_pair(2) if many else curses.A_DIM,
        }
        curses.mousemask(curses.ALL_MOUSE_EVENTS)
        curses.mouseinterval(0)
        self.scr.keypad(True)
        self.scr.timeout(250)
        last = 0.0
        while True:
            if time.monotonic() - last >= 1:
                self.refresh_data()
                last = time.monotonic()
            self.draw()
            key = self.scr.getch()
            if key in (ord("q"), ord("Q"), 27):
                return
            if key == ord("?"):
                self.hint_until = time.monotonic() + 5
            if ord("1") <= key <= ord(str(len(TABS))):
                self.select(key - ord("1"))
            elif key in (curses.KEY_RIGHT, ord("\t"), ord("l")):
                self.select(self.tab + 1)
            elif key in (curses.KEY_LEFT, curses.KEY_BTAB, ord("h")):
                self.select(self.tab - 1)
            elif key in (curses.KEY_DOWN, ord("j")):
                self.scroll += 1
            elif key in (curses.KEY_UP, ord("k")):
                self.scroll -= 1
            elif key == curses.KEY_NPAGE:
                self.scroll += self.scr.getmaxyx()[0] - 4
            elif key == curses.KEY_PPAGE:
                self.scroll -= self.scr.getmaxyx()[0] - 4
            elif key == curses.KEY_MOUSE:
                try:
                    _, mx, my, _, bstate = curses.getmouse()
                except curses.error:
                    continue
                if bstate & WHEEL_UP:
                    self.scroll -= 3
                elif bstate & WHEEL_DOWN:
                    self.scroll += 3
                elif my == 0 and bstate & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                    for start, end, i in self.tab_spans:
                        if start <= mx < end:
                            self.select(i)
            elif key == curses.KEY_RESIZE:
                curses.update_lines_cols()   # pick up the new window size, then re-lay out
                self.refresh_data()


def main():
    locale.setlocale(locale.LC_ALL, "")
    os.environ.setdefault("ESCDELAY", "25")   # make Esc quit immediately
    try:
        curses.wrapper(lambda scr: Live(scr).run())
    except KeyboardInterrupt:
        pass
