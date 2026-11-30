#!/usr/bin/env python3
"""screentime                            — live full-screen view (clickable tabs, updates every second).
   screentime [today|yesterday|week|last-week|month|last-month]  — print a report once.
   screentime dashboard                   — open the dashboard in your browser.
   screentime reset [today|week|month]    — delete tracked time (and commands) for that period.

Data is kept for this month and last month; anything older is deleted automatically."""
import datetime as dt
import json
import os
import shutil
import sys
import unicodedata
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import store  # noqa: E402

API = "http://127.0.0.1:7777"
ALIASES = {"lastweek": "last-week", "last_week": "last-week", "lastmonth": "last-month", "last_month": "last-month"}
TIME_W = 10          # width of the "Time spent" column
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Styles used in report lines. ANSI codes for printed output; the live view maps them to curses colors.
ANSI = {
    "bold": "\033[1;38;5;175m",     # darker pink (set explicitly: some themes turn plain bold blue)
    "dim": "\033[2m",
    "head": "\033[1;38;5;218m",     # light pink section headings
    "bar": "",                       # default (white) bars ...
    "bar2": "\033[38;5;244m",       # ... alternating with grey bars
}


# ---------------------------------------------------------------- data
def fetch(rng):
    """Live numbers from the daemon (includes the last unsaved minute); saved data if it's down."""
    try:
        with urllib.request.urlopen(f"{API}/api/summary?range={rng}", timeout=2) as r:
            return json.load(r), True
    except Exception:
        return store.summarize(store.connect(), rng), False


# ---------------------------------------------------------------- text helpers
def width(text):
    """Display width in terminal cells (wide characters such as CJK or emoji take two)."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 0 if unicodedata.combining(ch) else 1
               for ch in text)


def clip(text, cells):
    """Pad or cut text to exactly `cells` display cells."""
    if width(text) <= cells:
        return text + " " * (cells - width(text))
    out = ""
    for ch in text:
        if width(out + ch) > cells - 1:
            break
        out += ch
    return out + "…" + " " * (cells - 1 - width(out))


def bar(v, vmax, cells):
    if vmax <= 0 or cells <= 0:
        return ""
    eighths = int(round(v / vmax * cells * 8))
    return "█" * (eighths // 8) + ("", "▏", "▎", "▍", "▌", "▋", "▊", "▉")[eighths % 8]


def short(seconds, cells):
    """Duration for a calendar cell: the normal '2 h 35 m' when it fits, else compact '2h35'."""
    full = store.fmt(seconds)
    if len(full) <= cells - 1:
        return full
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h{seconds // 60 % 60:02d}"


# ---------------------------------------------------------------- layout
class Layout:
    """Column widths depend only on the window width, never on the data,
    so switching tabs doesn't make the columns jump."""

    def __init__(self, cols):
        self.cols = max(50, cols)
        usable = self.cols - 2                      # 2-cell left indent
        self.name = max(16, min(40, usable // 3))
        self.bar = max(8, usable - self.name - 2 - TIME_W - 3)


def ranked(title, items, lay):
    lines = [[], [(title, "head")]]
    if not items:
        return lines + [[("  nothing yet", "dim")]]
    vmax = items[0]["seconds"]
    for n, i in enumerate(items):
        lines.append([(f"  {clip(i['name'], lay.name)}  {store.fmt(i['seconds']):>{TIME_W}}   ", None),
                      (bar(i["seconds"], vmax, lay.bar), "bar" if n % 2 == 0 else "bar2")])
    return lines


def month_grid(d, lay):
    """Month as a calendar: one row per week, Mon–Sun columns, week total at the end."""
    start = dt.datetime.fromisoformat(d["start"])
    days = [(start + dt.timedelta(days=i), b) for i, b in enumerate(d["buckets"])]
    label_w = 14
    cell = max(6, (lay.cols - 2 - label_w - 2) // 8)        # 7 days + week total share the width
    lines = [[], [("By week", "head")],
             [("  " + " " * label_w, None)] + [(f"{w:>{cell}}", "dim") for w in WEEKDAYS] + [(f"{'Week':>{cell + 2}}", "dim")]]
    first_monday = start - dt.timedelta(days=start.weekday())
    week = first_monday
    while week < start + dt.timedelta(days=len(days)):
        in_week = [(day, b) for day, b in days if week <= day < week + dt.timedelta(days=7)]
        first, last = in_week[0][0], in_week[-1][0]
        label = f"{first.day}–{last.day} {last:%b}" if first.day != last.day else f"{first.day} {last:%b}"
        line = [("  " + clip(label, label_w), None)]
        by_day = {day.weekday(): b for day, b in in_week}
        total = 0
        for wd in range(7):
            b = by_day.get(wd)
            if b is None or b["future"]:
                line.append((" " * cell, None))                       # outside the month / not yet
            elif b["seconds"] == 0:
                line.append((f"{'·':>{cell}}", "dim"))
            else:
                total += b["seconds"]
                line.append((f"{short(b['seconds'], cell):>{cell}}", None))
        future_week = all(b["future"] for _, b in in_week)
        week_total = "" if future_week else store.fmt(total) if total else "·"
        line.append((f"{week_total:>{cell + 2}}", "bold" if total else "dim"))
        lines.append(line)
        week += dt.timedelta(days=7)
    return lines


def report(d, live=True, cols=None, max_cmd=None):
    rng = d["range"]
    lay = Layout(cols or shutil.get_terminal_size((100, 30)).columns)
    daily = rng not in store.SINGLE_DAY
    lines = []

    title = [(f"Screen time — {d['title']}", "bold")]
    if not live:
        title.append(("  (daemon not running — showing saved data)", "dim"))
    lines.append(title)

    # Column header, with the total on the right.
    days_so_far = [b for b in d["buckets"] if not b["future"]]
    right = store.fmt(d["total"]) + " total"
    if daily:
        used = [b for b in days_so_far if b["seconds"] > 0]   # average over days you actually used
        right += f"  ·  {store.fmt(d['total'] / max(1, len(used)))} a day"
    left = f"  {clip('Name', lay.name)}  {'Time spent':>{TIME_W}}"
    gap = max(2, lay.cols - 1 - width(left) - width(right))
    lines.append([(left, "dim"), (" " * gap, None), (right, "bold")])

    if rng in ("month", "last-month"):
        lines += month_grid(d, lay)
    elif daily:
        lines += ranked("By day", [{"name": b["label"], "seconds": b["seconds"]} for b in days_so_far], lay)
    lines += ranked("Apps", d["apps"], lay)
    lines += ranked("Websites with sound", d["sites"], lay)

    c = d["commands"]
    lines += [[], [("Top commands", "head"), (f"  ({c['count']} run, {store.fmt(c['total'])} total)", "dim")]]
    if not c["top"]:
        lines.append([("  nothing yet", "dim")])
    max_cmd = max_cmd or max(20, lay.cols - 40)
    # Run counters sit in their own right-aligned column so the commands all start together.
    counters = [f"({x['runs']}×)" if x["runs"] > 1 else "" for x in c["top"]]
    cw = max([len(k) for k in counters] + [0])
    for x, k in zip(c["top"], counters):
        cmd = x["cmd"] if len(x["cmd"]) <= max_cmd else x["cmd"][: max_cmd - 1] + "…"
        line = [("  ", None)]
        if cw:
            line.append((f"{k:>{cw}}  ", "dim"))
        line.append((f"{cmd} — {store.fmt(x['seconds'])}", None))
        note = store.exit_note(x)
        if note:
            line.append((f"  {note}", "dim"))
        lines.append(line)
    return lines


def print_report(lines):
    tty = sys.stdout.isatty()
    for line in lines:
        out = ""
        for text, style in line:
            code = ANSI.get(style, "") if tty else ""
            out += f"{code}{text}\033[0m" if code else text
        print(out.rstrip())


# ---------------------------------------------------------------- commands
def reset(rng):
    if rng not in ("today", "week", "month"):
        sys.exit("screentime: reset takes today, week or month")
    since = store.range_bounds(rng)[0]
    label = {"today": "today", "week": "this week", "month": "this month"}[rng]
    answer = input(f"Delete all screen time and commands for {label} "
                   f"(since {since:%a %d %b %H:%M})? This can't be undone. [y/N] ")
    if answer.strip().lower() not in ("y", "yes"):
        print("Nothing deleted.")
        return
    try:
        # Prefer the daemon, so it also restarts what it's tracking right now.
        req = urllib.request.Request(f"{API}/api/reset?range={rng}", data=b"{}",
                                     method="POST", headers={"X-Screentime": "1"})
        urllib.request.urlopen(req, timeout=5).read()
    except Exception:
        db = store.connect()
        with db:
            store.reset(db, since.timestamp())
    print(f"Reset {label}. Counting starts again from now.")


def main():
    if len(sys.argv) == 1 or sys.argv[1].lower() == "live":
        if sys.stdout.isatty() and sys.stdin.isatty():
            import screentime_live
            return screentime_live.main()
    arg = (sys.argv[1] if len(sys.argv) > 1 else "today").lower()
    arg = ALIASES.get(arg, arg)
    if arg in ("-h", "--help", "help"):
        print(__doc__.strip())
        return
    if arg == "reset":
        return reset((sys.argv[2] if len(sys.argv) > 2 else "").lower())
    if arg in ("dashboard", "web", "open"):
        os.execvp("xdg-open", ["xdg-open", API])
    if arg not in store.RANGES:
        sys.exit(f"screentime: unknown option '{arg}' (try: screentime --help)")
    d, live = fetch(arg)
    print_report(report(d, live))


if __name__ == "__main__":
    main()
