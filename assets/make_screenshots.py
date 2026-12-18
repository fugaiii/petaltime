"""Makes every screenshot in the README, with made-up demo data. Run it after changing how the dashboard
or the terminal view looks:   python3 assets/make_screenshots.py
Needs Playwright (with Chromium) and the JetBrains Mono font.

The terminal pictures come from the real live view (src/petaltime_live.py), drawn on a pretend screen."""
import curses
import html
import os
import subprocess
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import demo  # noqa: E402  (first: it points Petaltime at a temporary folder and fills it with made-up data)
import core  # noqa: E402
import petaltime_cli as cli  # noqa: E402
import petaltime_live as live  # noqa: E402
import store  # noqa: E402

DASHBOARD_WIDTH = 1760
TERMINAL_COLS = 124
BG, FG, DIM = "#232629", "#e6e6e6", "#969696"


class Curses:
    """The parts of curses the live view uses, remembering colours instead of sending them to a terminal."""
    COLORS = 256

    def __init__(self):
        self.pairs = {}

    def __getattr__(self, name):        # everything else (A_BOLD, KEY_UP...) is the real thing
        return getattr(curses, name)

    def init_pair(self, n, fg, bg):
        self.pairs[n] = fg

    def color_pair(self, n):
        return n << 8

    def nothing(self, *args):
        return None

    curs_set = start_color = use_default_colors = mousemask = mouseinterval = nothing


class Screen:
    """A pretend terminal: presses the given keys, then keeps what was drawn last."""

    def __init__(self, rows, cols, keys):
        self.size, self.keys, self.cells = (rows, cols), list(keys), {}

    def getmaxyx(self):
        return self.size

    def erase(self):
        self.cells = {}

    def addstr(self, y, x, ch, attr=0):
        self.cells[y, x] = (ch, attr)

    def getch(self):
        return self.keys.pop(0)

    def keypad(self, on):
        pass

    timeout = keypad

    def refresh(self):
        pass


def xterm_rgb(n):
    """The colour of one of the 256 terminal colours (16 and up)."""
    if n >= 232:
        return (8 + 10 * (n - 232),) * 3
    n -= 16
    return tuple(0 if v == 0 else 55 + 40 * v for v in (n // 36, n // 6 % 6, n % 6))


def run_live(rng, rows):
    """Opens the live view, goes to a tab and quits. Returns the screen and how many lines the report has."""
    fake = live.curses = Curses()
    live.time = types.SimpleNamespace(monotonic=lambda: 0.0, strftime=demo.now.strftime)
    # Only ever the made-up data: never ask a running tracker for the real one.
    cli.fetch = live.cli.fetch = lambda r, sort="time", order="desc": (
        {**store.summarize(demo.db, r, sort=sort, order=order), "theme": store.load_theme()}, True)
    scr = Screen(rows, TERMINAL_COLS, [ord("1") + list(store.RANGES).index(rng), ord("q")])
    view = live.Live(scr)
    view.run()
    return scr, fake, len(view.lines)


def terminal_html(rng):
    _, _, lines = run_live(rng, 300)
    rows = lines + 4                    # just tall enough for everything: tabs, line, report, key help (2 lines)
    scr, fake, _ = run_live(rng, rows)
    out = []
    for y in range(rows):
        x, row = 0, ""
        while x < TERMINAL_COLS:
            ch, attr = scr.cells.get((y, x), (" ", 0))
            pair = attr >> 8 & 0xFF
            fg = "rgb%s" % (xterm_rgb(fake.pairs[pair]),) if pair else DIM if attr & curses.A_DIM else FG
            bg = "transparent"
            if attr & curses.A_REVERSE:
                fg, bg = BG, fg
            weight = 700 if attr & curses.A_BOLD else 400
            w = max(1, cli.width(ch))
            row += (f'<i style="color:{fg};background:{bg};font-weight:{weight};width:{w}ch">{html.escape(ch)}</i>')
            x += w
        out.append(f"<div>{row}</div>")
    return f"""<!DOCTYPE html><meta charset="utf-8"><style>
body {{ margin: 0; background: {BG}; display: inline-block; padding: 14px 16px;
        font: 15px/20px "JetBrains Mono"; font-variant-ligatures: none; }}
div {{ white-space: pre; height: 20px; display: flex; }}
i {{ font-style: normal; display: block; flex: none; height: 20px; }}
</style><body>{"".join(out)}"""


def recap_pictures():
    """The Recaps tab, dark and light. In a run of its own (--long), because it needs more than a year of history."""
    from playwright.sync_api import sync_playwright
    core.PORT = 47777
    core.start_server(core.Tracker(demo.Demo(), store.CONFIG_PATH))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for look, name in ("dark", "screenshot-recap.png"), ("light", "screenshot-recap-light.png"):
            page = browser.new_page(viewport={"width": DASHBOARD_WIDTH, "height": 1000}, color_scheme=look,
                                    reduced_motion="reduce", locale="en-US")
            page.goto("http://127.0.0.1:47777")
            page.click("#recapSee")              # ("Your October recap is ready")
            page.wait_for_timeout(1000)
            page.mouse.move(0, 0)
            page.screenshot(path=os.path.join(HERE, name), full_page=True)
        browser.close()


def main():
    if "--long" in sys.argv:
        return recap_pictures()
    subprocess.run([sys.executable, os.path.abspath(__file__), "--long"], check=True)
    from playwright.sync_api import sync_playwright
    core.PORT = 47777
    core.start_server(core.Tracker(demo.Demo(), store.CONFIG_PATH))
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for look, name in ("dark", "screenshot-dashboard.png"), ("light", "screenshot-dashboard-light.png"):   # (light: for the website)
            page = browser.new_page(viewport={"width": DASHBOARD_WIDTH, "height": 1000}, color_scheme=look,
                                    reduced_motion="reduce", locale="en-US")
            page.goto("http://127.0.0.1:47777")
            page.click("#recapLater")            # (without the line about the new recap)
            page.get_by_role("button", name="This week").click()
            page.wait_for_timeout(1000)
            page.screenshot(path=os.path.join(HERE, name), full_page=True)
        page = browser.new_page(device_scale_factor=2, viewport={"width": 1400, "height": 900})
        for rng in ("week", "month"):
            page.set_content(terminal_html(rng))
            page.evaluate("document.fonts.ready")
            page.locator("body").screenshot(path=os.path.join(HERE, f"screenshot-terminal-{rng}.png"))
        browser.close()
    print("made the screenshots in", HERE)


if __name__ == "__main__":
    main()
