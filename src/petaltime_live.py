"""Full-screen live view for petaltime: clickable tabs, refreshes every second.
Started by running `petaltime` with no arguments (or `petaltime live`)."""
import curses
import locale
import os
import textwrap
import time

import petaltime_cli as cli
import store
import webext

TABS = list(store.RANGES)           # today, yesterday, week, last-week, month, last-month
HINT_SECS = 30                      # how long the key help stays at the bottom (? shows it again)
WHEEL_UP = getattr(curses, "BUTTON4_PRESSED", 0)
WHEEL_DOWN = getattr(curses, "BUTTON5_PRESSED", 0x200000)


class Live:
    def __init__(self, scr):
        self.scr = scr
        self.tab = 0
        self.scroll = 0
        self.tab_spans = []          # (x_start, x_end, index) for mouse clicks
        self.lines, self.live, self.updated = [], True, ""
        self.hint_until = time.monotonic() + HINT_SECS   # the key help (press ? to see it again)
        self.theme = None
        self.update = None           # {"version", ...} when there's a newer version
        self.picker = None           # colour picker: {"sel": index, "target": "main"|"accent", "rows": [...]}
        self.ext = None              # browser extension menu: {"sel": 0|1, "steps": [...], "copy", "spans": [...]}
        self.ext_span = None         # (y, x_start, x_end) of its button
        self.message = ("", 0.0)
        self.sort = store.command_sort()
        self.order = store.command_order()
        self.sort_spans = []         # (y, x_start, x_end, sort) for mouse clicks ("order": the ↓/↑ button)
        self.apps = None             # the "which apps count" menu: {"sel", "rows", "spans", ...}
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

        # Tabs
        x, self.tab_spans = 1, []
        for i, key in enumerate(TABS):
            label = f" {store.TITLES[key]} "
            attr = self.styles["sort_on"] if i == self.tab else curses.A_DIM
            start = x
            x = self.put(0, x, label, attr)
            self.tab_spans.append((start, x, i))
            x += 1
        self.put(1, 0, "─" * (w - 1), curses.A_DIM)

        # Report body (the title line is skipped: the selected tab already says it)
        body = self.lines[1:]
        foot = self.footer(w, len(body))
        room = self.room = max(1, h - 2 - len(foot))
        self.scroll = max(0, min(self.scroll, max(0, len(body) - room)))
        self.sort_spans, self.copy_span, self.ext_span = [], None, None
        by_label = {f" {v[0]} ": key for key, v in store.COMMAND_SORTS.items()}
        menu = self.ext or self.apps
        for row, line in enumerate(body[self.scroll: self.scroll + room]):
            x = 0
            for text, style in line:
                start = x
                x = self.put(row + 2, x, text, curses.A_DIM if menu else self.styles.get(style, 0))   # (dim behind a menu)
                if style in ("sort", "sort_on") and text in by_label:
                    self.sort_spans.append((row + 2, start, x, by_label[text]))
                elif style == "order":
                    self.sort_spans.append((row + 2, start, x, "order"))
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
        if self.apps:
            self.draw_apps()

        # Footer: the key help, a message or a tip (two lines if it needs them), and the time on the right
        for i, line in enumerate(foot):
            self.put(h - len(foot) + i, 0, line, curses.A_DIM)
        self.put(h - 1, max(0, w - len(self.updated) - 2), self.updated, curses.A_DIM)
        scr.refresh()

    KEY_HELP = ["1–6 tabs", "←/→ switch", "↑/↓ scroll", "s sort", "o reverse", "y copy a command",
                "a which apps count", "c colours", "? help", "q quit"]

    def footer(self, w, body_lines):
        """The bottom line(s): at most two, never under the clock."""
        state = "" if self.live else "daemon not running — saved data"
        if time.monotonic() < self.message[1]:
            text = self.message[0]
        elif self.pick is not None:
            text = "copy a command: arrow keys choose · Enter or a click copies · Esc cancels"
        elif time.monotonic() < self.hint_until:
            text = " · ".join(self.KEY_HELP)
        elif self.update:
            text = (f"✨ Petaltime {self.update['version']} is the newest version: run `{cli.update_command()}`"
                    " (press u to copy it)")
        else:
            text = ""
        room = max(1, self.scr.getmaxyx()[0] - 3)
        if self.scroll + room < body_lines:
            text += "  ↓ more"
        if state:
            text += ("  " if text else "") + state
        last = max(4, w - len(self.updated) - 4)          # (the clock's corner)
        if cli.width(text) + 1 <= last:
            return [" " + text]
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
                return [" " + cli.clip(text, last - 1)]
        return [" " + sep.join(parts[:k]), " " + cli.clip(sep.join(parts[k:]), last - 1)]

    # --- colours
    def apply_theme(self, theme):
        """Main colour for headings, accent for totals. Follows changes made on the dashboard too."""
        if theme == self.theme:
            return
        self.theme = theme
        if curses.COLORS >= 256:
            curses.init_pair(1, store.xterm256(theme["primary"]), -1)
            curses.init_pair(3, store.xterm256(theme["secondary"]), -1)

    def picker_rows(self):
        rows = [(name, hex_) for name, hex_ in store.PRESETS.items()]
        if self.picker["target"] == "accent":
            rows.insert(0, ("automatic", store.darker(self.theme["primary"])))
        return rows + [("custom…", None)]

    def draw_picker(self):
        h, w = self.scr.getmaxyx()
        p = self.picker
        rows = p["rows"] = self.picker_rows()
        bw, bh = 46, len(rows) + 5
        top, left = max(2, (h - bh) // 2), max(0, (w - bw) // 2)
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
        h, w = self.scr.getmaxyx()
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
            found = "✓ it's in your browser · " if self.data.get("extension") == "ok" else ""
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
            self.ext, self.message = None, (f"couldn't get the extension ready: {e}", time.monotonic() + 8)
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
                self.message = ("✓ copied" if ok else "couldn't copy: install wl-clipboard (Wayland) or xclip (X11)",
                                time.monotonic() + 4)
        elif key in (curses.KEY_LEFT, curses.KEY_RIGHT, ord("h"), ord("l"), ord("\t")):
            e["sel"] = 1 - e["sel"]
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")):
            self.choose_ext(e["sel"])
        elif key == curses.KEY_MOUSE:
            try:
                _, mx, my, _, bstate = curses.getmouse()
            except curses.error:
                return
            if bstate & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                for y1, y2, x1, x2, i in e["spans"]:
                    if y1 <= my < y2 and x1 <= mx < x2:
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
                self.message = ("not a colour — try something like #87afff", time.monotonic() + 4)
                return
        try:
            if self.picker["target"] == "main":
                accent = None if self.theme["auto"] else self.theme["secondary"]
                theme = cli.set_theme(hex_, accent)
            else:
                theme = cli.set_theme(self.theme["primary"], None if name == "automatic" else hex_)
        except (ValueError, OSError) as e:
            self.message = (f"couldn't save: {e}", time.monotonic() + 4)
            return
        self.apply_theme(theme)
        self.message = ("colours saved — the dashboard uses them too", time.monotonic() + 4)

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
            try:
                _, mx, my, _, bstate = curses.getmouse()
            except curses.error:
                return
            for y, i in p.get("spans", []):
                if y == my and bstate & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                    p["sel"] = i
                    self.choose(i)

    # --- which apps count
    def open_apps(self):
        data = cli.app_rules()
        rows = [("hide", "Don't count an app…"), ("count", "Count an app…")]
        if data["hidden"]:
            rows.append(("head", "Not counted (Enter: count it):"))
            rows += [("again", name) for name in data["hidden"]]
        if data["shown"]:
            rows.append(("head", "Parts of the system counted as apps (Enter: don't count):"))
            rows += [("system", name) for name in data["shown"]]
        sel = self.apps["sel"] if self.apps else 0
        self.apps = {"sel": min(sel, len(rows) - 1), "rows": rows, "data": data, "spans": []}
        if rows[self.apps["sel"]][0] == "head":
            self.apps["sel"] += 1

    def draw_apps(self):
        h, w = self.scr.getmaxyx()
        a = self.apps
        rows = a["rows"]
        bw = min(max(44, max(cli.width(t) for _, t in rows) + 8), w - 2)
        fit = max(1, min(len(rows), h - 6))              # (a long list scrolls inside the box)
        first = max(0, min(a["sel"] - fit // 2, len(rows) - fit))
        bh = fit + 4
        top, left = max(0, (h - bh) // 2), max(0, (w - bw) // 2)
        self.box(top, left, bh, bw, " Which apps count ", self.styles["bold"])
        a["spans"] = []
        for i in range(first, first + fit):
            kind, text = rows[i]
            y = top + 1 + i - first
            if kind == "head":
                self.put(y, left + 2, cli.clip(text, bw - 4), curses.A_DIM)
                continue
            label = f"  {text}" if kind in ("again", "system") else text
            self.put(y, left + 2, cli.clip(" " + label, bw - 4), curses.A_REVERSE if i == a["sel"] else 0)
            a["spans"].append((y, i))
        self.put(top + bh - 2, left + 2, cli.clip("Enter/click choose · ↑/↓ · Esc close", bw - 4), curses.A_DIM)

    def apps_choose(self, i):
        kind, text = self.apps["rows"][i]
        if kind == "head":
            return
        if kind in ("hide", "count"):
            data = self.apps["data"]
            if kind == "count":         # the apps that aren't counted: left out, or parts of the system
                what, names = "Count", data["hidden"] + data.get("system", [])
            else:
                skip = {n.lower() for n in data["hidden"] + data.get("system", [])}
                what, names = "Don't count", [n for n in data["known"] if n.lower() not in skip]
            text = self.ask_line(f" {what} which app? (Tab completes, Esc cancels): ", names)
            if text is None:
                return
        else:
            kind = "count" if kind == "again" else "hide"
        result = cli.change_apps(kind, text)
        note = result["message"]
        if result.get("suggestions"):
            note += "  Did you mean: " + ", ".join(result["suggestions"]) + "?"
        self.message = (("✓ " if result["ok"] else "✗ ") + note, time.monotonic() + 10)
        self.open_apps()
        self.refresh_data()

    def apps_key(self, key):
        a = self.apps
        selectable = [i for i, (kind, _) in enumerate(a["rows"]) if kind != "head"]
        if key in (27, ord("a"), ord("q")):
            self.apps = None
        elif key in (curses.KEY_DOWN, ord("j"), curses.KEY_UP, ord("k")):
            step = 1 if key in (curses.KEY_DOWN, ord("j")) else -1
            at = selectable.index(a["sel"]) if a["sel"] in selectable else 0
            a["sel"] = selectable[(at + step) % len(selectable)]
        elif key in (curses.KEY_ENTER, 10, 13, ord(" ")):
            self.apps_choose(a["sel"])
        elif key == curses.KEY_MOUSE:
            try:
                _, mx, my, _, bstate = curses.getmouse()
            except curses.error:
                return
            if bstate & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                for y, i in a["spans"]:
                    if y == my:
                        a["sel"] = i
                        self.apps_choose(i)
                        break

    # --- data
    def refresh_data(self):
        d, self.live = cli.fetch(TABS[self.tab], self.sort, self.order)
        self.apply_theme(d.get("theme") or store.load_theme())
        self.data = d
        self.layout()
        self.update = d.get("update")
        self.updated = time.strftime("%H:%M:%S")

    def layout(self):
        self.picks = []
        self.lines = cli.report(self.data, self.live, cols=self.scr.getmaxyx()[1] - 1, sort_button=True, picks=self.picks)

    # --- copying a command (the numbers stand still meanwhile, so nothing moves under the cursor)
    def start_copy(self):
        if not self.picks:
            self.message = ("no commands to copy yet", time.monotonic() + 3)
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
        self.message = (f"✓ copied: {cmd}" if ok else "couldn't copy: install wl-clipboard (Wayland) or xclip (X11)",
                        time.monotonic() + 4)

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
            try:
                _, mx, my, _, bstate = curses.getmouse()
            except curses.error:
                return
            if bstate & WHEEL_UP:
                self.scroll -= 3
            elif bstate & WHEEL_DOWN:
                self.scroll += 3
            elif bstate & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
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
            self.refresh_data()

    def sort_by(self, sort):
        """Order the commands by duration, date or times run ("order": turn the order round), and remember it."""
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
        self.message = (f"commands by {store.COMMAND_SORTS[self.sort][0].lower()}, "
                        f"{store.order_label(self.sort, self.order)}", time.monotonic() + 4)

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
        self.styles = {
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
            if self.picker is not None or self.ext is not None or self.apps is not None:
                if key == curses.KEY_RESIZE:
                    curses.update_lines_cols()
                    self.refresh_data()
                elif key != -1:
                    (self.ext_key if self.ext else self.apps_key if self.apps else self.picker_key)(key)
                continue
            if self.pick is not None:
                if key != -1:
                    self.pick_key(key)
                continue
            if key == ord("y"):
                self.start_copy()
                continue
            if key == ord("c"):
                self.picker = {"sel": 0, "target": "main"}
                continue
            if key == ord("e"):
                self.ext = {"sel": 0}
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
                self.hint_until = time.monotonic() + HINT_SECS
                self.message = ("", 0.0)
            if key == ord("u") and self.update:
                import core
                cmd = cli.update_command()
                text = (f"copied `{cmd}`: quit (q), paste it (Ctrl+Shift+V) and press Enter"
                        if core.copy_to_clipboard(cmd) else f"couldn't copy: quit (q) and type `{cmd}`")
                self.message = (text, time.monotonic() + 15)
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
                elif bstate & (curses.BUTTON1_PRESSED | curses.BUTTON1_CLICKED):
                    if self.on_copy_button(mx, my):
                        self.start_copy()
                        continue
                    if self.ext_span and self.ext_span[0] == my and self.ext_span[1] <= mx < self.ext_span[2]:
                        self.ext = {"sel": 0}
                        continue
                    for y, start, end, sort in self.sort_spans:
                        if y == my and start <= mx < end:
                            self.sort_by(sort)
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
