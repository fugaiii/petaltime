"""Full-screen live view for petaltime: clickable tabs, refreshes every second.
Started by running `petaltime` with no arguments (or `petaltime live`)."""
import curses
import datetime as dt
import locale
import os
import sqlite3
import textwrap
import time

import petaltime_cli as cli
import recap as recaps
import store
import webext

TABS = [*store.RANGES, "recap"]     # today, yesterday, week, last-week, month, last-month, and recaps
TITLES = {**store.TITLES, "recap": "Recaps"}
SHORT_TITLES = {"today": "Today", "yesterday": "Yest.", "week": "Week", "last-week": "Last wk", "month": "Month",
                "last-month": "Last mo", "recap": "Recaps"}      # (narrow windows)
PERIODS = {"week": "Week", "month": "Month", "half": "Half a year", "year": "Year"}
RECAP_EVERY = 60                    # seconds between adding a recap up again (a year is a lot to add up)
WHEEL_UP = getattr(curses, "BUTTON4_PRESSED", 0)
WHEEL_DOWN = getattr(curses, "BUTTON5_PRESSED", 0x200000)
CLICK = curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED | curses.BUTTON1_DOUBLE_CLICKED | curses.BUTTON1_TRIPLE_CLICKED


class Live:
    def __init__(self, scr):
        self.scr = scr
        self.tab = 0
        self.scroll = 0
        self.tab_spans = []          # (x_start, x_end, index) for mouse clicks
        self.lines, self.live, self.updated = [], True, ""
        self.theme = None
        self.update = None           # {"version", ...} when there's a newer version
        self.cant_save = None        # what to say when the tracker can't save right now
        self.alert = 0               # how many of the bottom lines say so
        self.picker = None           # colour picker: {"sel": index, "target": "main"|"accent", "rows": [...]}
        self.ext = None              # browser extension menu: {"sel": 0|1, "steps": [...], "copy", "spans": [...]}
        self.ext_span = None         # (y, x_start, x_end) of its button
        self.message = ("", 0.0)
        self.sort = store.command_sort()
        self.order = store.command_order()
        self.sort_spans = []         # (y, x_start, x_end, sort) for mouse clicks ("order": the ↓/↑ button)
        self.menu = None             # a menu: {"title", "rows": [(kind, text, what it does)], "sel", "spans", "back"}
        self.ask = None              # a yes/no question: {"title", "text", "yes", "sel": 0 (no) | 1, "act", "spans"}
        self.help = None             # the list of keys: {"top": first line shown}
        self.data = {}
        self.extension = "ok"
        self.with_commands = False   # export: terminal commands too
        self.period, self.start = "month", None      # which recap
        self.periods, self.keep = [], "2"
        self.recap, self.recap_at = None, 0.0
        self.copy_span = None        # (y, x_start, x_end) of the copy button
        self.picks = []              # every command on the page: {"line", "x", "width", "cmd"}
        self.pick = None             # copy mode: index of the chosen command in self.picks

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

        # Tabs (shorter names when they don't all fit)
        behind = bool(self.ext or self.menu or self.ask or self.help)
        styles = self.behind if behind else self.styles          # (the page is dimmed behind a menu)
        names, gap = TITLES, 1
        if sum(cli.width(TITLES[k]) + 3 for k in TABS) > w - 1:
            names, gap = SHORT_TITLES, 0
        x, self.tab_spans = 1 if gap else 0, []
        for i, key in enumerate(TABS):
            start = x
            x = self.put(0, x, f" {names[key]} ", self.styles["sort_on"] if i == self.tab else curses.A_DIM)
            self.tab_spans.append((start, x, i))
            x += gap
        self.put(1, 0, "─" * (w - 1), curses.A_DIM)

        # Report body (the title line is skipped: the selected tab already says it)
        body = self.lines[1:]
        foot = self.footer(w, len(body))
        room = self.room = max(1, h - 2 - len(foot))
        self.space = h - len(foot)                  # (menus stay above the keys)
        self.scroll = max(0, min(self.scroll, max(0, len(body) - room)))
        self.sort_spans, self.copy_span, self.ext_span = [], None, None
        by_label = {f" {v[0]} ": key for key, v in store.COMMAND_SORTS.items()}
        for row, line in enumerate(body[self.scroll: self.scroll + room]):
            x = 0
            for text, style in line:
                start = x
                x = self.put(row + 2, x, text, styles.get(style[0] if isinstance(style, tuple) else style, styles[None]))
                if style in ("sort", "sort_on") and text in by_label:
                    self.sort_spans.append((row + 2, start, x, by_label[text]))
                elif style == "order":
                    self.sort_spans.append((row + 2, start, x, "order"))
                elif isinstance(style, tuple):             # (a button of the recaps: ("sort", "period:week")...)
                    self.sort_spans.append((row + 2, start, x, style[1]))
                elif style == "copy":
                    self.copy_span = (row + 2, start, x)
                elif style == "ext":
                    self.ext_span = (row + 2, start, x)
        if self.pick is not None:   # an arrow in front of the chosen command
            p = self.picks[self.pick]
            y = p["line"] - 1 - self.scroll
            if 0 <= y < room:
                self.put(y + 2, p["x"] - 2, "▸", self.styles["head"])

        if self.picker:
            self.draw_picker()
        if self.ext:
            self.draw_ext()
        if self.menu:
            self.draw_menu()
        if self.help:
            self.draw_help()
        if self.ask:
            self.draw_ask()

        # Footer: the key help, a message or a tip (two lines if it needs them), and the time on the right
        for i, line in enumerate(foot):
            self.put(h - len(foot) + i, 0, line, self.styles["red"] if i < self.alert else curses.A_DIM)
        self.put(h - 1, max(0, w - len(self.updated) - 2), self.updated, curses.A_DIM)
        scr.refresh()

    KEY_HELP = ["1–7 tabs", "←/→ switch", "↑/↓ scroll", "s sort", "o reverse", "y copy a command",
                "a which apps count", "c colours", "m settings menu", "? help", "q quit"]
    KEY_HELP_SHORT = ["1–7 tabs", "↑/↓ scroll", "y copy", "m menu", "? all keys", "q quit"]
    RECAP_HELP = ["1–7 tabs", "←/→ switch", "↑/↓ scroll", "p week/month/year", "b earlier", "n later", "y year", "w wrong kind",
                  "c colours", "m settings menu", "? help", "q quit"]
    RECAP_HELP_SHORT = ["1–7 tabs", "p period", "b earlier", "n later", "m menu", "? all keys", "q quit"]

    KEY_HELP_TINY = ["1–7 tabs", "m menu", "? all keys", "q quit"]

    def hints(self, w):
        """The keys, always at the bottom. The most important ones when the window is too small for all of them."""
        full, short = (self.RECAP_HELP, self.RECAP_HELP_SHORT) if TABS[self.tab] == "recap" else (self.KEY_HELP, self.KEY_HELP_SHORT)
        text = " · ".join(full)
        if self.scr.getmaxyx()[0] < 16:
            return text if cli.width(text) < w - 12 else " · ".join(self.KEY_HELP_TINY)
        return text if cli.width(text) < w * 2 - len(self.updated) - 24 else " · ".join(short)

    def footer(self, w, body_lines):
        """The bottom lines: the keys (or a message), never under the clock. A new version gets a line of its own."""
        state = "" if self.live else "daemon not running — saved data"
        if time.monotonic() < self.message[1]:
            text = self.message[0]
        elif self.pick is not None:
            text = "copy a command: arrow keys choose · Enter or a click copies · Esc cancels"
        else:
            text = self.hints(w)
        above, self.alert = [], 0
        if self.cant_save and self.pick is None:
            if self.scr.getmaxyx()[0] < 16:            # (a low window: only what's wrong, on one line)
                above = [" " + cli.clip("! " + self.cant_save.split(". ")[0], w - 3).rstrip()]
            else:
                above = [" " + line for line in textwrap.wrap("! " + self.cant_save, max(20, w - 4))]
            self.alert = len(above)
        elif self.update and self.pick is None and self.scr.getmaxyx()[0] >= 12:
            above = [" " + cli.clip(f"Petaltime {self.update['version']} is the newest version: press u to copy the command for it", w - 3).rstrip()]
        elif self.ready_recap() and self.pick is None and TABS[self.tab] != "recap" and self.scr.getmaxyx()[0] >= 12:
            above = [" " + cli.clip(f"Your {self.ready_name()} recap is ready: press 7 to see it", w - 3).rstrip()]
        room = max(1, self.scr.getmaxyx()[0] - 3 - len(above))
        if self.scroll + room < body_lines:
            text += "  ↓ more"
        if state:
            text += ("  " if text else "") + state
        last = max(4, w - len(self.updated) - 4)          # (the clock's corner)
        if cli.width(text) + 1 <= last:
            return above + [" " + text]
        # Too long for one line: break it at a " · " (or a space), where the two lines come out about as long
        # as each other; if it doesn't fit even then, the end is cut off.
        sep = " · " if " · " in text else " "
        parts = text.split(sep)
        fits = [(abs(cli.width(sep.join(parts[:k])) - cli.width(sep.join(parts[k:]))), k) for k in range(1, len(parts))
                if cli.width(sep.join(parts[:k])) + 1 <= w - 1 and cli.width(sep.join(parts[k:])) + 1 <= last]
        if fits:
            k = min(fits)[1]
        else:              # (the most that fits on the first line)
            k = 0
            while k < len(parts) and cli.width(sep.join(parts[:k + 1])) + 1 <= w - 1:
                k += 1
            if not k:      # (one very long word)
                return above + [" " + cli.clip(text, last - 1)]
        return above + [" " + sep.join(parts[:k]), " " + cli.clip(sep.join(parts[k:]), last - 1)]

    # --- colours
    def apply_theme(self, theme):
        """Main colour for headings, accent for totals. Follows changes made on the dashboard too."""
        if theme == self.theme:
            return
        self.theme = theme
        if curses.COLORS >= 256:
            curses.init_pair(1, store.xterm256(theme["primary"]), -1)
            curses.init_pair(3, store.xterm256(theme["secondary"]), -1)
            curses.init_pair(9, store.xterm256(store.darker(theme["primary"])), -1)     # (headings behind a menu)

    def picker_rows(self):
        rows = [(name, hex_) for name, hex_ in store.PRESETS.items()]
        if self.picker["target"] == "accent":
            rows.insert(0, ("automatic", store.darker(self.theme["primary"])))
        return rows + [("custom…", None)]

    def draw_picker(self):
        h, w = self.space, self.scr.getmaxyx()[1]
        p = self.picker
        rows = p["rows"] = self.picker_rows()
        bw, bh = 46, len(rows) + 5
        top, left = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
        title = " Main colour " if p["target"] == "main" else " Accent colour "
        self.box(top, left, bh, bw, title, self.styles["bold"])
        current = self.theme["primary"] if p["target"] == "main" else self.theme["secondary"]
        p["spans"] = []
        for i, (name, hex_) in enumerate(rows):
            y = top + 1 + i
            attr = curses.A_REVERSE if i == p["sel"] else 0
            x = left + 2
            if hex_ and curses.COLORS >= 256:
                pair = 20 + i
                curses.init_pair(pair, -1, store.xterm256(hex_))
                x = self.put(y, x, "    ", curses.color_pair(pair))
            else:
                x = self.put(y, x, "    ")
            if p["target"] == "main":
                chosen = hex_ == current
            elif name == "automatic":
                chosen = self.theme["auto"]
            else:
                chosen = not self.theme["auto"] and hex_ == current
            mark = " ✓" if chosen else ""
            self.put(y, x, f" {name:<12}{hex_ or '':<9}{mark}".ljust(bw - 8), attr)
            p["spans"].append((y, i))
        other = "a: pick the accent colour" if p["target"] == "main" else "a: back to the main colour"
        self.put(top + bh - 3, left + 2, "Enter/click apply · Esc close", curses.A_DIM)
        self.put(top + bh - 2, left + 2, other, curses.A_DIM)

    def box(self, top, left, height, width, title, attr):
        for y in range(height):
            a, fill, b = "╭─╮" if y == 0 else "╰─╯" if y == height - 1 else "│ │"
            self.put(top + y, left, a + fill * (width - 2) + b, attr)
        self.put(top, left + 2, title, self.styles["head"])

    # --- browser extension
    EXT_OPTIONS = [("firefox", " Firefox type ", ["Firefox, Zen,", "LibreWolf, Floorp,", "Waterfox"]),
                   ("chromium", " Chrome type ", ["Chrome, Chromium,", "Brave, Edge,", "Vivaldi, Opera"])]

    def draw_ext(self):
        """Two choices side by side; then the steps for the chosen one."""
        h, w = self.space, self.scr.getmaxyx()[1]
        e = self.ext
        e["spans"] = []
        if e.get("steps"):
            cells = min(w - 6, max(map(cli.width, e["steps"])))
            rows = []
            for text in e["steps"]:      # (narrow window: long lines continue on the next one)
                indent = " " * (len(text) - len(text.lstrip()))
                rows += textwrap.wrap(text, max(20, cells), subsequent_indent=indent + "  ", break_on_hyphens=False)
            bw, bh = cells + 4, len(rows) + 4
            top, left = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
            self.box(top, left, bh, bw, " Add the extension ", self.styles["bold"])
            for i, text in enumerate(rows):
                self.put(top + 1 + i, left + 2, text)
            found = "✓ it's in your browser · " if self.extension == "ok" else ""
            what = "address" if e["sel"] == 0 else "path"
            self.put(top + bh - 2, left + 2, cli.clip(f"{found}y copy the {what} · ← back · Esc close", cells), curses.A_DIM)
            return
        bw, bh = 52, 8
        top, left = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
        self.box(top, left, bh, bw, " Which browser do you use? ", self.styles["bold"])
        for i, (_, title, names) in enumerate(self.EXT_OPTIONS):
            x, on = left + 2 + i * 25, i == e["sel"]
            self.box(top + 1, x, 5, 23, title, self.styles["head"] if on else curses.A_DIM)
            for j, name in enumerate(names):
                self.put(top + 2 + j, x + 2, name, self.styles["strong"] if on else curses.A_DIM)
            e["spans"].append((top + 1, top + 6, x, x + 23, i))
        self.put(top + bh - 2, left + 2, "←/→ choose · Enter or click · Esc close", curses.A_DIM)

    def choose_ext(self, i):
        family = self.EXT_OPTIONS[i][0]
        try:
            path = webext.prepare(family)[family]
            store.save_setting("browser", webext.also(family))
        except OSError as e:
            self.ext = None
            self.say(f"couldn't get the extension ready: {e}", 8)
            return
        self.ext.update(sel=i, copy=f"{cli.API}/{webext.XPI}" if family == "firefox" else path,
                        steps=cli.extension_steps(family, path))

    def ext_key(self, key):
        e = self.ext
        if key in (27, ord("e"), ord("q")):
            self.ext = None
        elif e.get("steps"):
            if key in (curses.KEY_LEFT, ord("h"), curses.KEY_BACKSPACE, 127):
                e["steps"] = None
            elif key == ord("y"):
                import core
                ok = core.copy_to_clipboard(e["copy"])
                self.say("✓ copied" if ok else "couldn't copy: install wl-clipboard (Wayland) or xclip (X11)")
        elif key in (curses.KEY_LEFT, curses.KEY_RIGHT, ord("h"), ord("l"), ord("\t")):
            e["sel"] = 1 - e["sel"]
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")):
            self.choose_ext(e["sel"])
        elif key == curses.KEY_MOUSE:
            press, my, mx = self.mouse()
            for y1, y2, x1, x2, i in e["spans"]:
                if press == "click" and y1 <= my < y2 and x1 <= mx < x2:
                    self.choose_ext(i)
                    break

    def ask_hex(self):
        return (self.ask_line(" colour (#rrggbb or a name, Esc cancels): ", list(store.PRESETS), 30) or "").strip()

    def ask_line(self, prompt, suggestions=(), limit=120):
        """A one-line text box on the bottom line. Enter: the text; Esc: None. Tab completes from
        `suggestions` (again: the next match), Backspace deletes, Ctrl+U clears."""
        text, matches, turn = "", [], 0
        curses.curs_set(1)
        self.scr.timeout(-1)
        try:
            while True:
                h, w = self.scr.getmaxyx()
                self.put(h - 1, 0, " " * (w - 1))
                x = self.put(h - 1, 0, cli.clip(prompt, max(10, w // 2)).rstrip() + " ", self.styles["head"])
                room, shown = max(1, w - x - 2), text
                while cli.width(shown) > room:          # (long text: keep its end, where you type, in view)
                    shown = shown[1:]
                end = self.put(h - 1, x, shown)
                try:
                    self.scr.move(h - 1, min(end, w - 2))
                except curses.error:
                    pass
                self.scr.refresh()
                try:
                    ch = self.scr.get_wch()
                except curses.error:
                    continue
                if ch in ("\n", "\r", curses.KEY_ENTER):
                    return text
                if ch == "\x1b":
                    return None
                if ch == "\t":
                    if not matches:
                        matches = [n for n in suggestions if n.lower().startswith(text.strip().lower())] or \
                                  [n for n in suggestions if text.strip().lower() in n.lower()]
                        turn = 0
                    if matches:
                        text, turn = matches[turn % len(matches)], turn + 1
                    continue
                matches = []
                if ch in (curses.KEY_BACKSPACE, "\x7f", "\b", "\x08"):
                    text = text[:-1]
                elif ch == "\x15":                         # Ctrl+U
                    text = ""
                elif ch == curses.KEY_RESIZE:
                    curses.update_lines_cols()
                elif isinstance(ch, str) and ch.isprintable() and len(text) < limit:
                    text += ch
        finally:
            curses.curs_set(0)
            self.scr.timeout(250)

    def choose(self, i):
        name, hex_ = self.picker["rows"][i]
        if hex_ is None:
            hex_ = store.parse_color(self.ask_hex())
            if not hex_:
                self.say("not a colour — try something like #87afff")
                return
        try:
            if self.picker["target"] == "main":
                accent = None if self.theme["auto"] else self.theme["secondary"]
                theme = cli.set_theme(hex_, accent)
            else:
                theme = cli.set_theme(self.theme["primary"], None if name == "automatic" else hex_)
        except (ValueError, OSError) as e:
            self.say(f"couldn't save: {e}")
            return
        self.apply_theme(theme)
        self.say("colours saved — the dashboard uses them too")

    def picker_key(self, key):
        p = self.picker
        n = len(p.get("rows") or self.picker_rows())
        if key in (27, ord("c"), ord("q")):
            self.picker = None
        elif key in (curses.KEY_DOWN, ord("j")):
            p["sel"] = (p["sel"] + 1) % n
        elif key in (curses.KEY_UP, ord("k")):
            p["sel"] = (p["sel"] - 1) % n
        elif key == ord("a"):
            p["target"] = "accent" if p["target"] == "main" else "main"
            p["sel"] = 0
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")):
            self.choose(p["sel"])
        elif key == curses.KEY_MOUSE:
            press, my, _ = self.mouse()
            for y, i in p.get("spans", []):
                if y == my and press == "click":
                    p["sel"] = i
                    self.choose(i)

    # --- menus: a list of lines. (kind, text, act): "pick" lines can be chosen and call act(), "on"/"off" show a
    # mark in front, "red" ones are dangerous; "head" and "note" are only text.
    CHOICES = ("pick", "on", "off", "red")

    def open_menu(self, title, rows, sel=None, back=None, keys=()):
        """sel: which line is chosen at first. back(): what Esc goes back to. keys: more keys that close it."""
        can = [i for i, row in enumerate(rows) if row[0] in self.CHOICES]
        sel = min((i for i in can if i >= (sel or 0)), default=can[-1] if can else 0)
        self.menu = {"title": title, "rows": rows, "sel": sel, "spans": [], "box": (0, 0, 0, 0), "back": back, "keys": keys}

    def draw_menu(self):
        h, w = self.space, self.scr.getmaxyx()[1]
        m = self.menu
        cells = min(max([50] + [cli.width(text) + 4 for kind, text, _ in m["rows"] if kind != "note"]), w - 6)
        rows = []                        # (long notes continue on the next line)
        for i, (kind, text, _) in enumerate(m["rows"]):
            parts = textwrap.wrap(text, cells) or [""] if kind in ("note", "head") else [text]
            rows += [(i, kind, part) for part in parts]
        at = next(n for n, row in enumerate(rows) if row[0] == m["sel"])
        fit = max(1, min(len(rows), h - 4))              # (a long list scrolls inside the box)
        first = max(0, min(at - fit // 2, len(rows) - fit))
        bw, bh = cells + 4, fit + 4
        top, left = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
        self.box(top, left, bh, bw, f" {m['title']} ", self.styles["bold"])
        m["spans"], m["box"] = [], (top, left, top + bh, left + bw)
        for y, (i, kind, text) in enumerate(rows[first: first + fit], top + 1):
            if kind not in self.CHOICES:
                self.put(y, left + 2, cli.clip(text, cells), self.styles["strong"] if kind == "head" else curses.A_DIM)
                continue
            mark = {"on": "● ", "off": "○ "}.get(kind, "")
            attr = self.styles["red"] if kind == "red" else 0
            self.put(y, left + 2, cli.clip(" " + mark + text, cells), attr | curses.A_REVERSE if i == m["sel"] else attr)
            m["spans"].append((y, left, left + bw, i))
        more = "  ↑↓ more" if fit < len(rows) else ""
        self.put(top + bh - 2, left + 2, cli.clip(f"Enter/click choose · ↑/↓ · Esc {'back' if m['back'] else 'close'}{more}", cells), curses.A_DIM)

    def menu_key(self, key):
        m = self.menu
        can = [i for i, row in enumerate(m["rows"]) if row[0] in self.CHOICES]
        press, my, mx = self.mouse() if key == curses.KEY_MOUSE else (None, 0, 0)
        step = 1 if key in (curses.KEY_DOWN, ord("j")) or press == "down" else -1 if key in (curses.KEY_UP, ord("k")) or press == "up" else 0
        if key in (27, ord("q")) or key in m["keys"]:
            self.menu = None
            if m["back"] and key != ord("q"):
                m["back"]()
        elif step and can:
            m["sel"] = can[(can.index(m["sel"]) + step) % len(can)]
        elif key in (curses.KEY_HOME, curses.KEY_END) and can:
            m["sel"] = can[0 if key == curses.KEY_HOME else -1]
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")) and can:
            m["rows"][m["sel"]][2]()
        elif press == "click":
            top, left, bottom, right = m["box"]
            if not (top <= my < bottom and left <= mx < right):      # (next to the menu: closes it, like on the dashboard)
                self.menu = None
            for y, x1, x2, i in m["spans"]:
                if y == my and x1 <= mx < x2:
                    m["sel"] = i
                    m["rows"][i][2]()
                    break

    @staticmethod
    def mouse():
        """("click" | "up" | "down" | None, y, x)"""
        try:
            _, mx, my, _, state = curses.getmouse()
        except curses.error:
            return None, 0, 0
        return ("up" if state & WHEEL_UP else "down" if state & WHEEL_DOWN else
                "click" if state & CLICK else None), my, mx

    def say(self, text, seconds=4):
        self.message = (text, time.monotonic() + seconds)

    def tried(self, act, *args):
        """Do something that can go wrong, and say so when it does. Returns its answer (None: it didn't work)."""
        try:
            return act(*args)
        except (cli.Problem, ValueError, OSError, sqlite3.Error) as e:
            self.say(f"✗ {e}", 10)

    # --- a question before something is deleted. The safe answer is chosen at first.
    def question(self, title, text, yes, act):
        self.ask = {"title": title, "text": text, "yes": yes, "sel": 0, "act": act, "spans": []}

    def draw_ask(self):
        h, w = self.space, self.scr.getmaxyx()[1]
        a = self.ask
        cells = min(52, w - 6)
        text = textwrap.wrap(a["text"], cells)
        bw, bh = cells + 4, len(text) + 6
        top, left = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
        self.box(top, left, bh, bw, "", self.styles["red"])
        self.put(top, left + 2, f" ! {a['title']} ", self.styles["red"])
        for i, line in enumerate(text):
            self.put(top + 1 + i, left + 2, line)
        y, x, a["spans"] = top + len(text) + 2, left + 2, []
        for i, label in enumerate((" Keep it ", f" {a['yes']} ")):
            attr = (self.styles["red"] if i else self.styles["strong"]) | (curses.A_REVERSE if i == a["sel"] else 0)
            end = self.put(y, x, label, attr)
            a["spans"].append((y, x, end, i))
            x = end + 2
        self.put(top + bh - 2, left + 2, cli.clip("←/→ choose · Enter or click · Esc keeps it", cells), curses.A_DIM)

    def ask_key(self, key):
        a, answer = self.ask, None
        if key in (27, ord("q"), ord("n")):
            answer = 0
        elif key in (curses.KEY_LEFT, curses.KEY_RIGHT, ord("h"), ord("l"), ord("\t")):
            a["sel"] = 1 - a["sel"]
        elif key in (curses.KEY_ENTER, 10, 13):
            answer = a["sel"]
        elif key == curses.KEY_MOUSE:
            press, my, mx = self.mouse()
            answer = next((i for y, x1, x2, i in a["spans"] if press == "click" and y == my and x1 <= mx < x2), None)
        if answer is not None:
            self.ask = None
            if answer:
                a["act"]()
            else:
                self.say("nothing deleted")

    # --- settings: the same things as on the dashboard
    def open_settings(self, sel=None):
        info = self.tried(cli.history_info) or {"keep": "2", "since": None, "bytes": 0}
        rows = [("head", "Keep my history for", None)]
        rows += [("on" if key == info["keep"] else "off", label, lambda key=key: self.keep_history(key))
                 for key, (label, _) in store.HISTORY.items()]
        rows += [("note", " ".join(cli.history_lines(info)), None), ("note", "", None),
                 ("head", "Save a copy of my history", None),
                 ("pick", "For spreadsheets (CSV)", lambda: self.export("csv")),
                 ("pick", "For programs (JSON)", lambda: self.export("json")),
                 ("on" if self.with_commands else "off", "With terminal commands", self.toggle_commands), ("note", "", None),
                 ("head", "More", None),
                 ("pick", "Which apps count…", self.open_apps),
                 ("pick", "Kinds of apps, for recaps…", self.open_kinds),
                 ("pick", "Colours…", self.open_picker),
                 ("pick", "Browser extension…", self.open_ext),
                 ("on" if store.load_settings().get("web_reminder", True) is not False else "off",
                  "Mention the web version when I quit", self.toggle_reminder), ("note", "", None),
                 ("head", "Delete tracked time (asks first)", None)]
        rows += [("red", label[:1].upper() + label[1:] + "…", lambda rng=rng: self.delete_time(rng)) for rng, label in cli.RESETS.items()]
        if sel is None:
            sel = next(i for i, row in enumerate(rows) if row[0] == "on")
        self.open_menu("Settings", rows, sel, keys=(ord("m"), ord(",")))

    def again(self):
        """Draw the settings again, with the same line chosen."""
        self.open_settings(self.menu["sel"] if self.menu else None)

    def keep_history(self, keep):
        def change(sure):
            out = self.tried(cli.set_history, keep, sure)
            if out and out["ok"]:
                self.say("✓ your screen time is kept " + ("forever" if keep == "forever" else f"for {store.HISTORY[keep][0]}"))
                self.recap_at = 0.0
                self.again()
            return out
        out = change(False)
        if out and not out["ok"]:
            days = f"{out['days']} {'day' if out['days'] == 1 else 'days'}"
            self.question(f"Keep only {store.HISTORY[keep][0]}?", f"That deletes {days} of older time for good. You can't undo this.",
                          "Delete for good", lambda: change(True))

    def toggle_commands(self):
        self.with_commands = not self.with_commands
        self.again()

    def toggle_reminder(self):
        self.tried(store.save_setting, "web_reminder", store.load_settings().get("web_reminder", True) is False)
        self.again()

    def export(self, form):
        self.say("saving…")
        self.draw()
        data = self.tried(cli.export_data, form, self.with_commands)
        if data is None:
            return
        try:                             # in the folder you're in; if that's not possible, in your home folder
            path = cli.save_export(data, form)
        except cli.Problem:
            path = self.tried(lambda: cli.save_export(data, form, folder=os.path.expanduser("~")))
        if path:
            self.say(f"✓ saved in {path}", 20)

    def delete_time(self, rng):
        def act():
            if self.tried(cli.delete_time, rng):
                self.say(f"✓ deleted everything from {cli.RESETS[rng]}, counting starts again from now", 8)
            self.recap_at = 0.0
            self.refresh_data()
            self.again()
        self.question(f"Delete {cli.RESETS[rng]}'s time?",
                      f"Everything Petaltime tracked {cli.RESETS[rng]} will be gone for good. You can't undo this.", "Delete for good", act)

    def open_picker(self):
        self.menu, self.picker = None, {"sel": 0, "target": "main"}

    def open_ext(self):
        self.menu, self.ext = None, {"sel": 0}

    # --- which apps count
    def open_apps(self, sel=None):
        data = cli.app_rules()
        rows = [("pick", "Don't count an app…", lambda: self.type_app("hide", data)),
                ("pick", "Count an app…", lambda: self.type_app("count", data))]
        if data["hidden"]:
            rows.append(("head", "Not counted (Enter: count it)", None))
            rows += [("pick", name, lambda name=name: self.change_app("count", name)) for name in data["hidden"]]
        if data["shown"]:
            rows.append(("head", "Parts of the system counted as apps (Enter: don't count)", None))
            rows += [("pick", name, lambda name=name: self.change_app("hide", name)) for name in data["shown"]]
        self.open_menu("Which apps count", rows, sel, keys=(ord("a"),))

    def type_app(self, action, data):
        if action == "count":         # the apps that aren't counted: left out, or parts of the system
            what, names = "Count", data["hidden"] + data.get("system", [])
        else:
            skip = {n.lower() for n in data["hidden"] + data.get("system", [])}
            what, names = "Don't count", [n for n in data["known"] if n.lower() not in skip]
        text = self.ask_line(f" {what} which app? (Tab completes, Esc cancels): ", names)
        if text is not None:
            self.change_app(action, text)

    def change_app(self, action, text):
        result = cli.change_apps(action, text)
        note = result["message"]
        if result.get("suggestions"):
            note += "  Did you mean: " + ", ".join(result["suggestions"]) + "?"
        self.say(("✓ " if result["ok"] else "✗ ") + note, 10)
        self.recap_at = 0.0
        self.open_apps(self.menu["sel"] if self.menu else None)
        self.refresh_data()

    # --- what kind of app everything is (recaps group time by it)
    def open_kinds(self, sel=None):
        used = (self.recap["apps"] + self.recap["sites"] if TABS[self.tab] == "recap" and self.recap else None) or self.tried(cli.all_kinds) or []
        used = sorted(used, key=lambda i: -i["seconds"])[:60]
        if not used:
            self.menu = None
            self.say("nothing tracked yet")
            return
        room = max(cli.width(i["name"]) for i in used)
        room = min(room, 34)
        rows = [("note", "Petaltime guesses what everything is. Choose one that's wrong.", None)]
        rows += [("pick", f"{cli.clip(i['name'], room)}  {recaps.KINDS[i['kind']]}", lambda n=n, i=i: self.open_kind(i, n + 1))
                 for n, i in enumerate(used)]
        self.open_menu("Kinds of apps", rows, sel, keys=(ord("w"),))

    def open_kind(self, item, at):
        def choose(kind):
            saved = self.tried(cli.choose_kind, item["name"], kind)
            self.recap_at = 0.0
            self.refresh_data()
            self.open_kinds(at)
            if saved:
                self.say(f"✓ {item['name']}: {recaps.KINDS[kind] if kind else 'Petaltime decides again'}")
        rows = [("on" if key == item["kind"] else "off", label, lambda key=key: choose(key)) for key, label in recaps.KINDS.items()]
        rows += [("note", "", None), ("pick", "Let Petaltime guess", lambda: choose(None))]
        self.open_menu(item["name"][:40], rows, next((i for i, row in enumerate(rows) if row[0] == "on"), 0), back=lambda: self.open_kinds(at))

    # --- all the keys
    HELP = [("1–7, or click a tab", "go to that tab"), ("→ Tab l  /  ← Shift+Tab h", "next / previous tab"),
            ("↑ ↓ j k, mouse wheel", "scroll"), ("PgUp PgDn", "scroll a page"),
            None, ("s", "sort the commands: duration, date or times run"), ("o", "turn that order round"), ("y", "copy a command"),
            ("e", "get the browser extension"), ("u", "copy the update command, when there's a new version"),
            None, ("p", "Recaps: week, month, half a year or year"), ("b / n", "Recaps: earlier / later"), ("y", "Recaps: another year"),
            ("w", "Recaps: something has the wrong kind"),
            None, ("m", "settings: how long your time is kept, save a copy, delete time"), ("a", "which apps count"), ("c", "colours"),
            ("? q Esc", "this list, quit"), None]
    COUNTED = ("How is time counted? The app you're using counts until 5 minutes pass without input. Anything playing sound counts "
               "too, and so do Zoom meetings and the always-on apps in your apps.conf while you're here. If two things happen at "
               "once, the total counts that time once. Apps and websites used for under 15 seconds aren't listed.")

    def draw_help(self):
        h, w = self.space, self.scr.getmaxyx()[1]
        wide = w >= 84
        rows = []
        for item in self.HELP:
            if not item:
                rows.append(("", ""))
            elif wide:
                rows.append((f"{item[0]:<28}", item[1]))
            else:                        # (narrow: what it does goes under the keys)
                rows += [(item[0], "")] + [("", "  " + part) for part in textwrap.wrap(item[1], w - 10)]
        cells = min(max(cli.width(a + b) for a, b in rows), w - 6)
        rows += [("", part) for part in textwrap.wrap(self.COUNTED, cells)]
        fit = max(1, min(len(rows), h - 4))
        top_row = self.help["top"] = max(0, min(self.help["top"], len(rows) - fit))
        bw, bh = cells + 4, fit + 4
        top, left = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
        self.box(top, left, bh, bw, " All keys ", self.styles["bold"])
        for y, (a, b) in enumerate(rows[top_row: top_row + fit], top + 1):
            x = self.put(y, left + 2, " " * cells)
            x = self.put(y, left + 2, a, self.styles["strong"])
            self.put(y, x, cli.clip(b, max(1, cells - cli.width(a))) if cells > cli.width(a) else "")
        self.put(top + bh - 2, left + 2, cli.clip("Esc close" + (" · ↑/↓ more" if fit < len(rows) else ""), cells), curses.A_DIM)

    def help_key(self, key):
        press = self.mouse()[0] if key == curses.KEY_MOUSE else None
        if key in (curses.KEY_DOWN, ord("j")) or press == "down":
            self.help["top"] += 1
        elif key in (curses.KEY_UP, ord("k")) or press == "up":
            self.help["top"] -= 1
        elif key in (27, ord("?"), ord("q"), 10, 13, ord(" "), curses.KEY_ENTER) or press == "click":
            self.help = None

    # --- recaps
    def load_recap(self):
        """The chosen recap. Added up again at most once a minute, unless something changed."""
        if self.recap and time.monotonic() - self.recap_at < RECAP_EVERY:
            return
        self.recap_at = time.monotonic()
        got = self.tried(cli.get_periods, self.period)
        self.periods, self.keep = got or ([], self.keep)
        starts = [p["start"] for p in self.periods]
        if self.start not in starts:
            self.start = starts[0] if starts else None
        self.recap = self.tried(cli.get_recap, self.period, self.start) if self.start else None

    def ready_recap(self):
        """The newest finished month, half year or year, until it's been looked at: {"period", "start"}"""
        r = self.data.get("recap")
        return r if r and store.load_settings().get("recap_seen") != f"{r['period']} {r['start']}" else None

    def ready_name(self):
        r = self.data["recap"]
        day = dt.date.fromisoformat(r["start"])
        return {"month": f"{day:%B}", "year": str(day.year)}.get(r["period"], "half-year")

    def recap_page(self, cols):
        """The buttons on top, then the recap."""
        at = next((i for i, p in enumerate(self.periods) if p["start"] == self.start), 0)
        line = [("  period (p): ", "sort")]
        for key, label in PERIODS.items():
            line.append((f" {label} ", ("sort_on" if key == self.period else "sort", "period:" + key)))
        moves = [("  ", None), (" ← earlier (b) ", ("order" if at + 1 < len(self.periods) else "sort", "earlier")),
                 (" later (n) → ", ("order" if at else "sort", "later")), ("  ", None),
                 (" wrong kind? (w) ", ("copy", "kinds"))]
        lines = [[], line] if cli.width("".join(t for t, _ in line + moves)) >= cols else [[], line + moves]
        if len(lines[1]) == len(line):
            lines.append(moves)
        years = sorted({p["start"][:4] for p in self.periods})
        if len(years) > 1:
            here = (self.start or "")[:4]
            lines.append([("  year (y):   ", "sort")] + [(f" {y} ", ("sort_on" if y == here else "sort", "year:" + y)) for y in years])
        body = cli.recap_lines(self.recap, cols, self.keep) if self.recap else [[("  nothing to look back on yet", "dim")]]
        return lines + [[]] + [[("  ", None)] + body[0]] + body[1:]

    def recap_do(self, what):
        """"period:week", "period" (the next one), "earlier", "later" or "kinds" """
        if what == "kinds":
            self.open_kinds()
            return
        starts = [p["start"] for p in self.periods]
        if what.startswith("year"):          # ("year:2025", or "year": the next one) about the same time in that year
            years = sorted({s[:4] for s in starts})
            if len(years) < 2:
                self.say("there's only one year so far")
                return
            year = what.partition(":")[2] or years[(years.index(self.start[:4]) + 1) % len(years)]
            day = lambda s: dt.date.fromisoformat(s).timetuple().tm_yday
            self.start = min((s for s in starts if s[:4] == year), key=lambda s: abs(day(s) - day(self.start)))
        elif what.startswith("period"):
            names = list(PERIODS)
            self.period = what.partition(":")[2] or names[(names.index(self.period) + 1) % len(names)]
            self.start = None
        else:
            at = (starts.index(self.start) if self.start in starts else 0) + (1 if what == "earlier" else -1)
            if not 0 <= at < len(starts):
                self.say("that's the newest one" if at < 0 else "there's nothing from before that")
                return
            self.start = starts[at]
        self.recap_at, self.scroll = 0.0, 0
        self.refresh_data()

    # --- data
    def refresh_data(self):
        if TABS[self.tab] == "recap":
            self.load_recap()
            try:
                now, self.live = cli.ask_tracker("/api/now"), True
            except (OSError, cli.Problem):
                now, self.live = {"theme": store.load_theme(), "cant_save": None}, False
            self.cant_save = now["cant_save"]
            self.apply_theme(now["theme"])
        else:
            got = self.tried(cli.fetch, TABS[self.tab], self.sort, self.order)
            if not got:                  # (no tracker, and the saved data can't be read either: keep what's there)
                if not self.data:
                    raise cli.Problem(self.message[0].lstrip("✗ "))
                self.live = False
                return
            d, self.live = got
            self.cant_save = d.get("cant_save")
            self.apply_theme(d.get("theme") or store.load_theme())
            self.data, self.extension = d, d.get("extension", "ok")
            self.update = d.get("update")
        self.layout()
        self.updated = time.strftime("%H:%M:%S")

    def layout(self):
        self.picks = []
        cols = self.scr.getmaxyx()[1] - 1
        if TABS[self.tab] == "recap":
            self.lines = self.recap_page(cols)
        else:
            self.lines = cli.report(self.data, self.live, cols=cols, sort_button=True, picks=self.picks,
                                    hours=self.scr.getmaxyx()[0] >= 40)

    # --- copying a command (the numbers stand still meanwhile, so nothing moves under the cursor)
    def start_copy(self):
        if not self.picks:
            self.say("commands are on the other tabs" if TABS[self.tab] == "recap" else "no commands to copy yet", 3)
            return
        room = getattr(self, "room", max(1, self.scr.getmaxyx()[0] - 3))
        seen = [i for i, p in enumerate(self.picks) if 0 <= p["line"] - 1 - self.scroll < room]
        self.pick = seen[0] if seen else 0
        self.message = ("", 0.0)
        self.show_pick()

    def show_pick(self):
        """Scroll so the chosen command is on screen, with a little room around it."""
        room = getattr(self, "room", max(1, self.scr.getmaxyx()[0] - 3))
        row, margin = self.picks[self.pick]["line"] - 1, min(3, (room - 1) // 2)
        self.scroll = max(row + margin - room + 1, min(self.scroll, row - margin))

    def move_pick(self, dx, dy):
        """The nearest command in that direction: up/down within a column, left/right to the next one."""
        here = self.picks[self.pick]
        if dy:
            near = [(abs(p["line"] - here["line"]), i) for i, p in enumerate(self.picks)
                    if p["x"] == here["x"] and (p["line"] - here["line"]) * dy > 0]
        else:
            near = [(abs(p["x"] - here["x"]), abs(p["line"] - here["line"]), i) for i, p in enumerate(self.picks)
                    if (p["x"] - here["x"]) * dx > 0]
        if near:
            self.pick = min(near)[-1]
            self.show_pick()

    def copy_pick(self):
        import core
        cmd, self.pick = self.picks[self.pick]["cmd"], None
        ok = core.copy_to_clipboard(cmd)
        self.say(f"✓ copied: {cmd}" if ok else "couldn't copy: install wl-clipboard (Wayland) or xclip (X11)")

    def pick_key(self, key):
        moves = {curses.KEY_UP: (0, -1), ord("k"): (0, -1), curses.KEY_DOWN: (0, 1), ord("j"): (0, 1),
                 curses.KEY_LEFT: (-1, 0), ord("h"): (-1, 0), curses.KEY_RIGHT: (1, 0), ord("l"): (1, 0)}
        if key in moves:
            self.move_pick(*moves[key])
        elif key in (curses.KEY_ENTER, 10, 13):
            self.copy_pick()
        elif key in (27, ord("y"), ord("q")):
            self.pick = None
        elif key == curses.KEY_RESIZE:
            curses.update_lines_cols()
            self.layout()               # (same commands in the same order, so the choice stays)
            self.show_pick()
        elif key == curses.KEY_MOUSE:
            press, my, mx = self.mouse()
            if press == "up":
                self.scroll -= 3
            elif press == "down":
                self.scroll += 3
            elif press == "click":
                if self.on_copy_button(mx, my):
                    self.pick = None
                    return
                for i, p in enumerate(self.picks):
                    if 2 <= my < self.scr.getmaxyx()[0] - 1 and p["line"] - 1 - self.scroll == my - 2 \
                            and p["x"] <= mx < p["x"] + p["width"]:
                        self.pick = i
                        self.copy_pick()
                        break

    def on_copy_button(self, mx, my):
        return bool(self.copy_span) and self.copy_span[0] == my and self.copy_span[1] <= mx < self.copy_span[2]

    def select(self, i):
        if i != self.tab:
            self.tab, self.scroll = i % len(TABS), 0
            ready = TABS[self.tab] == "recap" and self.ready_recap()
            if ready:                    # (go straight to the one that was announced, and don't announce it again)
                self.period, self.start, self.recap_at = ready["period"], ready["start"], 0.0
                try:
                    store.save_setting("recap_seen", f"{ready['period']} {ready['start']}")
                except OSError:
                    pass
            self.refresh_data()

    def sort_by(self, sort):
        """Order the commands by duration, date or times run ("order": turn the order round), and remember it."""
        if TABS[self.tab] == "recap":
            return
        if sort == "order":
            self.order = "asc" if self.order == "desc" else "desc"
        else:
            self.sort = sort
        try:
            store.save_setting("command_sort", self.sort)
            store.save_setting("command_order", self.order)
        except OSError:
            pass
        self.refresh_data()
        self.say(f"commands by {store.COMMAND_SORTS[self.sort][0].lower()}, "
                        f"{store.order_label(self.sort, self.order)}")

    # --- main loop
    def run(self):
        curses.curs_set(0)
        curses.start_color()
        curses.use_default_colors()
        many = curses.COLORS >= 256
        curses.init_pair(1, curses.COLOR_MAGENTA, -1)                    # headings (theme main colour)
        curses.init_pair(2, 244 if many else curses.COLOR_WHITE, -1)     # grey bars
        curses.init_pair(3, curses.COLOR_MAGENTA, -1)                    # totals (theme accent colour)
        # Bold text in the normal colour, set explicitly: Konsole draws plain bold text blue.
        # (White, or black if the terminal says its background is light.)
        light = os.environ.get("COLORFGBG", "").rpartition(";")[2] in ("7", "15")
        curses.init_pair(4, (16 if light else 231) if many else curses.COLOR_BLACK if light else curses.COLOR_WHITE, -1)
        curses.init_pair(5, 203 if many else curses.COLOR_RED, -1)       # deleting
        if many:                                                         # behind a menu: text, white bars, grey bars
            for pair, (dark_bg, light_bg) in {6: (246, 243), 7: (248, 242), 8: (240, 250)}.items():
                curses.init_pair(pair, light_bg if light else dark_bg, -1)
        curses.init_pair(9, curses.COLOR_MAGENTA, -1)                    # (headings behind a menu, see apply_theme)
        self.styles = {
            None: 0,
            "strong": curses.color_pair(4) | curses.A_BOLD,
            # Explicit color: Konsole's theme otherwise draws bold text blue.
            "bold": curses.color_pair(3) | curses.A_BOLD,
            "dim": curses.A_DIM,
            "head": curses.color_pair(1) | curses.A_BOLD,
            "sort": curses.A_DIM,
            "copy": curses.color_pair(1) | curses.A_BOLD,
            "ext": curses.color_pair(1) | curses.A_BOLD | curses.A_REVERSE,
            "sort_on": curses.color_pair(4) | curses.A_REVERSE | curses.A_BOLD,   # (chosen tab / order)
            "order": curses.color_pair(3) | curses.A_BOLD,
            "bar": 0,
            "bar2": curses.color_pair(2) if many else curses.A_DIM,
            "red": curses.color_pair(5) | curses.A_BOLD,
        }
        # The page behind a menu: everything a step darker, but nothing looks like something else. (Plain A_DIM for
        # all of it made the white and the grey bars the same, and many terminals hardly dim anything.)
        text = curses.color_pair(6) if many else curses.A_DIM
        self.behind = {
            None: text, "dim": curses.color_pair(8) if many else curses.A_DIM, "sort": curses.color_pair(8) if many else curses.A_DIM,
            "bar": curses.color_pair(7) if many else 0, "bar2": curses.color_pair(8) if many else curses.A_DIM,
            "sort_on": text | curses.A_REVERSE, "ext": text | curses.A_REVERSE,
            **dict.fromkeys(("head", "bold", "strong", "order", "copy"), curses.color_pair(9) if many else curses.color_pair(1) | curses.A_DIM),
        }
        curses.mousemask(curses.ALL_MOUSE_EVENTS)
        curses.mouseinterval(0)
        self.scr.keypad(True)
        self.scr.timeout(250)
        last = 0.0
        while True:
            if time.monotonic() - last >= 1 and self.pick is None:
                self.refresh_data()
                last = time.monotonic()
            self.draw()
            key = self.scr.getch()
            if self.ask or self.help or self.menu or self.picker is not None or self.ext is not None:
                if key == curses.KEY_RESIZE:
                    curses.update_lines_cols()
                    self.refresh_data()
                elif key != -1:
                    (self.ask_key if self.ask else self.help_key if self.help else self.menu_key if self.menu
                     else self.ext_key if self.ext else self.picker_key)(key)
                continue
            if self.pick is not None:
                if key != -1:
                    self.pick_key(key)
                continue
            if TABS[self.tab] == "recap" and key == ord("y"):
                self.recap_do("year")
                continue
            if key == ord("y"):
                self.start_copy()
                continue
            if key == ord("c"):
                self.open_picker()
                continue
            if key == ord("e"):
                self.open_ext()
                continue
            if key in (ord("m"), ord(",")):
                self.open_settings()
                continue
            if TABS[self.tab] == "recap" and key in (ord("p"), ord("b"), ord("n"), ord("w")):
                self.recap_do({"p": "period", "b": "earlier", "n": "later", "w": "kinds"}[chr(key)])
                continue
            if key == ord("a"):
                self.open_apps()
                continue
            if key == ord("o"):
                self.sort_by("order")
                continue
            if key in (ord("q"), ord("Q"), 27):
                return
            if key == ord("?"):
                self.help = {"top": 0}
                continue
            if key == ord("u") and self.update:
                import core
                cmd = cli.update_command()
                text = (f"copied `{cmd}`: quit (q), paste it (Ctrl+Shift+V) and press Enter"
                        if core.copy_to_clipboard(cmd) else f"couldn't copy: quit (q) and type `{cmd}`")
                self.say(text, 15)
            if key == ord("s"):
                sorts = list(store.COMMAND_SORTS)
                self.sort_by(sorts[(sorts.index(self.sort) + 1) % len(sorts)])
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
                press, my, mx = self.mouse()
                if press == "up":
                    self.scroll -= 3
                elif press == "down":
                    self.scroll += 3
                elif press == "click" and my == 0:
                    for start, end, i in self.tab_spans:
                        if start <= mx < end:
                            self.select(i)
                elif press == "click":
                    if self.on_copy_button(mx, my):
                        self.start_copy()
                        continue
                    if self.ext_span and self.ext_span[0] == my and self.ext_span[1] <= mx < self.ext_span[2]:
                        self.open_ext()
                        continue
                    for y, start, end, sort in self.sort_spans:
                        if y == my and start <= mx < end:
                            (self.recap_do if TABS[self.tab] == "recap" else self.sort_by)(sort)
                            break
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
    text = cli.web_reminder()
    if text:
        print(text)
        print("  (petaltime reminder off: don't say this again)")
