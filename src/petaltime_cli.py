#!/usr/bin/env python3
"""Usage: petaltime [COMMAND]

  petaltime                  live full-screen view (clickable tabs, updates every second)
  petaltime today            print a report (also: yesterday, week, last-week, month, last-month)
  petaltime recap [PERIOD]   a week, month, half-year or year in a few numbers (add "last" for the one before)
  petaltime kinds            what kind of app everything is, for recaps (petaltime kinds NAME KIND to correct one)
  petaltime status           what is being tracked right now, and how
  petaltime apps             which apps don't count (petaltime apps hide NAME / count NAME)
  petaltime color [C1 [C2]]  show or change the colours (terminal and dashboard)
  petaltime dashboard        open the web dashboard (http://127.0.0.1:7777)
  petaltime reset RANGE      delete tracked time for today, week or month
  petaltime history [TIME]   how long your time is kept: 2 months, 6 months, 1 year or forever
  petaltime export [csv|json] [FILE]   save your whole history as a file (--commands: terminal commands too)
  petaltime browser          choose your browser and get the extension for it (websites with sound)
  petaltime update           update to the newest version (keeps your data)
  petaltime setup            set Petaltime up for you again (shell hooks, GNOME extension, autostart)
  petaltime updates on|off   turn the twice-a-day check for new versions on or off
  petaltime reminder on|off  mention the web version after the live view, or not
  petaltime --version        show the version
  petaltime --help           show this help

Older time than you keep is deleted automatically (2 months at first; see petaltime history)."""
import datetime as dt
import difflib
import getpass
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import textwrap
import unicodedata
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import recap as recaps  # noqa: E402
import store  # noqa: E402
import webext  # noqa: E402

PORT = 7777
API = f"http://127.0.0.1:{PORT}"
ALIASES = {"lastweek": "last-week", "last_week": "last-week", "lastmonth": "last-month", "last_month": "last-month"}
TIME_W = 10          # width of the "Time spent" column
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Styles used in report lines: ANSI codes for printed output (the live view maps them to curses
# colours). "head" uses the theme's main colour, "bold" its accent; see `petaltime color`.
TRUECOLOR = os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit")


def fg(hex_color):
    if TRUECOLOR:
        r, g, b = store.rgb(hex_color)
        return f"38;2;{r};{g};{b}"
    return f"38;5;{store.xterm256(hex_color)}"


def ansi_styles(theme=None):
    theme = theme or store.load_theme()
    return {
        "bold": f"\033[1;{fg(theme['secondary'])}m",   # accent (explicit: some themes turn plain bold blue)
        "dim": "\033[2m",
        "head": f"\033[1;{fg(theme['primary'])}m",     # section headings
        "bar": "",                                      # default (white) bars ...
        "bar2": "\033[38;5;244m",                      # ... alternating with grey bars
    }


# ---------------------------------------------------------------- data
_db = None


def fetch(rng, sort="time", order="desc"):
    """Live numbers from the daemon (includes the last unsaved minute); saved data if it's down."""
    global _db
    try:
        with urllib.request.urlopen(f"{API}/api/summary?range={rng}&sort={sort}&order={order}", timeout=2) as r:
            return json.load(r), True
    except Exception:
        if _db is None:   # (the live view asks every second: keep one connection)
            _db = store.connect()
        return store.summarize(_db, rng, sort=sort, order=order, hidden=local_rules().is_hidden), False


_rules = None


def local_rules():
    """apps.conf, read here when the tracker isn't running (it's reread when it changes)."""
    global _rules
    import core
    if _rules is None:
        _rules = core.AppRules(store.CONFIG_PATH)
    _rules.refresh()
    return _rules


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


def compact(seconds, minutes_unit=True):
    """Short duration for narrow calendar cells: 9h36m (or 9h36 when even tighter), 50m, 45s."""
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds}s"
    if seconds < 3600:
        return f"{seconds // 60}m"
    return f"{seconds // 3600}h{seconds // 60 % 60:02d}" + ("m" if minutes_unit else "")


def tightest(seconds):
    return compact(seconds, minutes_unit=False)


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
    vmax = max(i["seconds"] for i in items)   # (not items[0]: "By day" is in calendar order)
    for n, i in enumerate(items):
        lines.append([(f"  {clip(i['name'], lay.name)}  {store.fmt(i['seconds']):>{TIME_W}}   ", None),
                      (bar(i["seconds"], vmax, lay.bar), "bar" if n % 2 == 0 else "bar2")])
    return lines


def month_grid(d, lay):
    """Month as a calendar: one row per week, Mon–Sun columns, week total at the end.
    The grid fills the width. Every cell uses the same format: the normal '9 h 36 m' when all
    values fit with room to spare, otherwise the compact '9h36' — never a mix of the two."""
    start = dt.datetime.fromisoformat(d["start"])
    days = [(start + dt.timedelta(days=i), b) for i, b in enumerate(d["buckets"])]
    label_w = 12 if lay.cols >= 72 else 6                      # narrow: "1–6" instead of "1–6 Dec"
    cell = max(5, (lay.cols - 2 - label_w - 3) // 8)          # 7 days + week total share the width
    week_w = cell + 2                                          # week totals are a digit longer
    weeks = []
    week = start - dt.timedelta(days=start.weekday())
    while week < start + dt.timedelta(days=len(days)):
        weeks.append([(day, b) for day, b in days if week <= day < week + dt.timedelta(days=7)])
        week += dt.timedelta(days=7)
    totals = [sum(b["seconds"] for _, b in w if not b["future"]) for w in weeks]
    def fits(f):
        return all(len(f(b["seconds"])) + 2 <= cell for _, b in days if b["seconds"]) \
            and all(len(f(t)) + 2 <= week_w for t in totals if t)
    # Widest format that fits everywhere: '9 h 36 m', then '9h36m', then '9h36'.
    show = next((f for f in (store.fmt, compact) if fits(f)), tightest)

    lines = [[], [("By week", "head")],
             [("  " + " " * label_w, None)] + [(f"{w:>{cell}}", "dim") for w in WEEKDAYS]
             + [(f"{'Week':>{week_w}}", "dim")]]
    for in_week, total in zip(weeks, totals):
        first, last = in_week[0][0], in_week[-1][0]
        label = f"{first.day}–{last.day}" if first.day != last.day else f"{first.day}"
        if label_w >= 12:
            label += f" {last:%b}"
        line = [("  " + clip(label, label_w), None)]
        by_day = {day.weekday(): b for day, b in in_week}
        for wd in range(7):
            b = by_day.get(wd)
            if b is None:
                line.append((" " * cell, None))                       # day outside this month
            elif b["future"] or not b["seconds"]:
                line.append((f"{'·':>{cell}}", "dim"))                # nothing (yet)
            else:
                line.append((f"{show(b['seconds']):>{cell}}", None))
        line.append((f"{show(total) if total else '·':>{week_w}}", "bold" if total else "dim"))
        lines.append(line)
    return lines


DAY_W = 56        # narrowest column for one day of commands
DAY_GAP = " │  "  # between two of those columns


def day_lines(items, cells):
    """One day's commands, each line exactly `cells` wide: 14:05  (3×)  make — 2 m  (failed, exit 2)"""
    counters = [f"({x['runs']}×)" if x["runs"] > 1 else "" for x in items]
    cw = max(len(k) for k in counters)
    out = []
    for x, k in zip(items, counters):
        start = dt.datetime.fromtimestamp(x["last"]).strftime("%H:%M") + "  " + (f"{k:>{cw}}  " if cw else "")
        took, note = f" — {store.fmt(x['seconds'])}", store.exit_note(x)
        room = cells - width(start) - width(took)
        if note and width(x["cmd"]) + 2 + width(note) > room:   # tight: just the exit code
            note = "(exit " + ", ".join(map(str, x["exit_codes"][:2])) + ")"
        note = "  " + note if note else ""
        cmd = clip(x["cmd"], max(1, min(width(x["cmd"]), room - width(note))))
        pad = cells - width(start + cmd + took + note)
        out.append([(start, "dim"), (cmd + took, None), (note + " " * max(0, pad), "dim")])
    return out


def stat_lines(stats, cells):
    """"a  ·  b  ·  c" on one line, or on as few lines as fit `cells`."""
    out = [stats[0]]
    for s in stats[1:]:
        if width(out[-1]) + 5 + width(s) <= cells:
            out[-1] += "  ·  " + s
        else:
            out.append(s)
    return out


def hours_used(buckets):
    """A day's hours from the first to the last one that was used, as lines for ranked()."""
    used = [n for n, b in enumerate(buckets) if b["seconds"] >= 1]
    return [{"name": f"{b['label']}:00", "seconds": b["seconds"]} for b in buckets[used[0]: used[-1] + 1]] if used else []


def days_grid(top, lay, picks, first_line):
    """Commands by date, one block per day with the date centred above it. As many columns as fit the
    window; each day goes into the column that's shortest so far, so a long day doesn't leave big
    gaps next to it (and in a narrow window they're simply stacked), two empty lines apart. A single
    day has its date on the left, right above its commands. Fills `picks` (see report)."""
    days = {}
    for x in top:
        days.setdefault(dt.date.fromtimestamp(x["last"]), []).append(x)
    days = list(days.items())
    usable, gap = lay.cols - 4, len(DAY_GAP)      # (2 cells free on both sides)
    n = max(1, min(len(days), (usable + gap) // (DAY_W + gap)))
    cells = (usable - gap * (n - 1)) // n
    if len(days) == 1:
        block = [[(clip(f"{days[0][0]:%a %d %b}", cells), "bold")]] + day_lines(days[0][1], cells)
        picks += [{"line": first_line + 2 + k, "x": 2, "width": cells, "cmd": x["cmd"]} for k, x in enumerate(days[0][1])]
        return [[]] + [[("  ", None)] + row for row in block]
    columns = [[] for _ in range(n)]              # rows of each column
    for day, items in days:
        j = min(range(n), key=lambda c: len(columns[c]))   # (the shortest; the leftmost of equals)
        col = columns[j]
        if col:
            col += [[(" " * cells, None)]] * 2
        head = len(col) + 2
        picks += [{"line": first_line + 1 + head + k, "x": 2 + j * (cells + gap), "width": cells, "cmd": x["cmd"]}
                  for k, x in enumerate(items)]
        col += [[(f"{day:%a %d %b}".center(cells), "bold")], [(" " * cells, None)]] + day_lines(items, cells)
    lines = [[]]
    for row in range(max(map(len, columns))):
        line = [("  ", None)]
        for j, col in enumerate(columns):
            if j:
                line.append((DAY_GAP, "dim"))
            line += col[row] if row < len(col) else [(" " * cells, None)]
        lines.append(line)
    return lines


def extension_notice(state, lay, button):
    """Under "Websites with sound" when no browser has the extension."""
    text = ("  ! the extension is downloaded, but not added to a browser yet" if state == "downloaded"
            else "  ! no browser extension found, so websites can't be listed")
    get = (" show me how (e) " if state == "downloaded" else " get it (e) ") if button else "type: petaltime browser"
    get = [(get, "ext" if button else "dim")]
    if width(text) + 2 + width(get[0][0]) < lay.cols:
        return [[(text + "  ", "bold")] + get]
    return [[(text.split(", ")[0], "bold")], [("    ", None)] + get]


def report(d, live=True, cols=None, sort_button=False, picks=None, hours=True):
    """sort_button: the live view's clickable "sorted by" line under Top commands.
    picks: a list that gets {"line", "x", "width", "cmd"} for every command shown: where it is in the
    report, and its full text (the live view copies commands with it).
    hours: list today or yesterday hour by hour (the live view leaves it out in a low window)."""
    picks = [] if picks is None else picks
    rng = d["range"]
    lay = Layout(cols or shutil.get_terminal_size((100, 30)).columns)
    daily = rng not in store.SINGLE_DAY
    lines = []

    title = [(f"Petaltime — {d['title']}", "bold")]
    if not live:
        title.append(("  (daemon not running — showing saved data)", "dim"))
    lines.append(title)

    days_so_far = [b for b in d["buckets"] if not b["future"]]
    c = d["commands"]
    stats = [store.fmt(d["total"]) + " total"]
    if daily:
        used = [b for b in days_so_far if b["seconds"] > 0]   # average over days you actually used
        stats.append(f"{store.fmt(d['total'] / max(1, len(used)))} a day")
    elif d["apps"]:
        stats.append(f"{len(d['apps'])} app{'' if len(d['apps']) == 1 else 's'} used")
    stats += [f"{store.fmt(c['total'])} spent in commands", f"{c['count']} command{'' if c['count'] == 1 else 's'} run"]
    left = f"  {clip('Name', lay.name)}  {'Time spent':>{TIME_W}}"
    header = [(left, "dim")]

    if rng in ("month", "last-month"):
        # Months: totals centred on their own line, the calendar, then the column names for the
        # lists below (they don't describe the calendar).
        for text in stat_lines(stats, lay.cols - 2):
            lines.append([(" " * max(0, (lay.cols - width(text)) // 2), None), (text, "bold")])
        lines += month_grid(d, lay)
        lines += [[], header]
    else:
        # Column header, with the totals on the right.
        right = "  ·  ".join(stats)
        gap = lay.cols - 1 - width(left) - width(right)
        if gap >= 2:
            lines.append(header + [(" " * gap, None), (right, "bold")])
        else:  # narrow window: totals get their own line
            for text in stat_lines(stats, lay.cols - 3):
                lines.append([(" " * max(0, lay.cols - 1 - width(text)), None), (text, "bold")])
            lines.append(header)
        if daily:
            lines += ranked("By day", [{"name": b["label"], "seconds": b["seconds"]} for b in days_so_far], lay)
        elif hours and hours_used(d["buckets"]):
            lines += ranked("By hour", hours_used(d["buckets"]), lay)
    apps = ranked("Apps", d["apps"], lay)
    if not d["apps"] and d.get("desktop") is False:   # (a server: no apps, no windows)
        apps[2:] = [[("  no desktop on this computer, so only terminal commands are counted", "dim")]]
    lines += apps
    sites = ranked("Websites with sound", d["sites"], lay)
    if d.get("extension", "ok") != "ok":
        sites[2:] = extension_notice(d["extension"], lay, sort_button) + (sites[2:] if d["sites"] else [])
    lines += sites

    lines += [[], [("Top commands", "head")]]
    sort = c.get("sort", "time") if c.get("sort") in store.COMMAND_SORTS else "time"
    order = c.get("order", "desc")
    if sort_button:
        line = [("  sort (s): ", "sort")] + [
            (f" {v[0]} ", "sort_on" if key == sort else "sort") for key, v in store.COMMAND_SORTS.items()]
        more = [(" ", None), (f" {'↑' if order == 'asc' else '↓'} {store.order_label(sort, order)} (o) ", "order")]
        if c["top"]:
            more += [(" ", None), (" copy (y) ", "copy")]
        if width("".join(t for t, _ in line + more)) < lay.cols:
            lines.append(line + more)
        else:                    # (narrow window: the order and copy buttons go on a line of their own)
            lines += [line, [("          ", None)] + more]
    elif sort != "time" or order != "desc":
        lines[-1].append((f"  by {store.COMMAND_SORTS[sort][0].lower()}, {store.order_label(sort, order)}", "dim"))
    if not c["top"]:
        lines.append([("  nothing yet", "dim")])
    if sort == "recent" and daily and c["top"]:
        return lines + days_grid(c["top"], lay, picks, len(lines))
    max_cmd = max(20, lay.cols - (54 if sort == "recent" else 40))
    # Run counters sit in their own right-aligned column so the commands all start together.
    counters = [f"({x['runs']}×)" if x["runs"] > 1 else "" for x in c["top"]]
    cw = max(map(len, counters), default=0)
    for x, k in zip(c["top"], counters):
        cmd = x["cmd"] if len(x["cmd"]) <= max_cmd else x["cmd"][: max_cmd - 1] + "…"
        line = [("  ", None)]
        if sort == "recent":
            line.append((dt.datetime.fromtimestamp(x["last"]).strftime("%H:%M") + "  ", "dim"))
        if cw:
            line.append((f"{k:>{cw}}  ", "dim"))
        line.append((f"{cmd} — {store.fmt(x['seconds'])}", None))
        note = store.exit_note(x)
        if note:
            line.append((f"  {note}", "dim"))
        picks.append({"line": len(lines), "x": 2, "width": lay.cols - 2, "cmd": x["cmd"]})
        lines.append(line)
    return lines


def print_report(lines, theme=None):
    tty = sys.stdout.isatty()
    styles = ansi_styles(theme)
    for line in lines:
        out = ""
        for text, style in line:
            code = styles.get(style, "") if tty else ""
            out += f"{code}{text}\033[0m" if code else text
        print(out.rstrip())


# ---------------------------------------------------------------- doing things (the commands and the live view share these)
class Problem(Exception):
    """Something didn't work; the text says what, for people."""


OLD_TRACKER = "the tracker that's running is older than this command. Restart it, then try again."


def ask_tracker(path, data=None, timeout=5):
    """GET, or POST when there's data. Raises OSError when the tracker isn't running, Problem when it says no
    or doesn't answer. (That's not the same: changing the saved data is only safe when it isn't running.)"""
    req = urllib.request.Request(API + path, method="GET" if data is None else "POST",
                                 data=None if data is None else json.dumps(data).encode(),
                                 headers={"X-Screentime": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return json.loads(body) if r.headers.get_content_type() == "application/json" and "export" not in path else body
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise Problem(OLD_TRACKER) from None
        try:
            why = json.load(e)["error"]
        except (ValueError, KeyError, TypeError, OSError):
            why = f"the tracker said no ({e.code})"
        raise Problem(why) from None
    except (socket.timeout, ConnectionResetError) as e:      # (while waiting for the answer; TimeoutError only from Python 3.10)
        raise Problem("the tracker is running, but it didn't answer. Try again in a moment") from e


RESETS = {"today": "today", "week": "this week", "month": "this month"}


def delete_time(rng):
    """Delete everything tracked since the start of today, this week or this month. Returns True."""
    try:
        ask_tracker(f"/api/reset?range={rng}", {})     # (the tracker, so it also restarts what it's tracking right now)
    except OSError:  # tracker not running: edit the saved data directly
        db = store.connect()
        with store.transaction(db):
            store.reset(db, store.range_bounds(rng)[0].timestamp())
    return True


def history_info():
    """{"keep", "since", "bytes"} (see store.history_info)"""
    try:
        return ask_tracker("/api/history")
    except (OSError, Problem):
        return store.history_info(store.connect())


def set_history(keep, sure=False):
    """Keep the history longer or shorter. "ok": False means: it would delete "days" days, so ask first."""
    try:
        return ask_tracker("/api/history", {"keep": keep, "sure": sure}, timeout=30)
    except OSError:
        return store.change_history(store.connect(), keep, sure)


def history_lines(info):
    """How far it goes back, its size, and what happens to commands."""
    lines = []
    if info["since"]:
        size = f"{info['bytes'] / 1e6:.1f} MB" if info["bytes"] >= 50000 else "less than 0.1 MB"
        lines.append(f"It goes back to {dt.date.fromisoformat(info['since']):%d %B %Y} and takes up {size}.")
    return lines + [f"Terminal commands are always deleted after {store.COMMAND_MONTHS} months."]


def export_data(form, commands=False):
    """The whole history as a file's contents (bytes)."""
    try:
        return ask_tracker(f"/api/export?format={form}&commands={int(commands)}", timeout=120)
    except OSError:
        days = store.export_days(store.connect(), hidden=local_rules().is_hidden, commands=commands)
        return store.export_text(days, form).encode("utf-8-sig" if form == "csv" else "utf-8")


def save_export(data, form, path=None, folder="."):
    """Write it to `path`, or to a new file in `folder`. Never over a file that's already there. Returns the full path."""
    try:
        if path:
            path = os.path.abspath(os.path.expanduser(path))
            with open(path, "xb") as f:
                f.write(data)
            return path
        base, n = f"petaltime-{dt.date.today().isoformat()}", 1
        while True:
            path = os.path.abspath(os.path.join(folder, f"{base}{f'-{n}' if n > 1 else ''}.{form}"))
            try:
                with open(path, "xb") as f:
                    f.write(data)
                return path
            except FileExistsError:
                n += 1
    except FileExistsError:
        raise Problem(f"{path} is already there. Choose another name.") from None
    except OSError as e:
        raise Problem(f"couldn't save it: {e.strerror or e}") from None


# ---------------------------------------------------------------- recaps
PERIOD_NAMES = {"week": "week", "month": "month", "half": "half", "half-year": "half", "halfyear": "half", "year": "year"}


def local_kind_finder():
    """What kind an app is, worked out here when the tracker isn't running."""
    import core
    menu = {}
    try:
        import petaltimed
        names = petaltimed.Names()
        names.everything()
        menu = {**names.steam.kinds(), **names.kinds}
    except (ImportError, SystemExit, OSError):
        pass
    return recaps.kind_finder(recaps.read_kinds(core.resource("kinds.conf")), menu, recaps.chosen_kinds())


def get_periods(period):
    """Which recaps there are, newest first: [{"start", "end", "so_far"}], and how long the history is kept."""
    try:
        out = ask_tracker(f"/api/recaps?period={period}")
        return out["periods"], out["keep"]
    except OSError:
        db = store.connect()
        first = db.execute("SELECT MIN(start) FROM intervals").fetchone()[0]
        return recaps.periods(period, first, store.range_bounds("today")[2]), store.history(db)


def get_recap(period, start):
    """One recap (see recap.recap). start: "2026-11-01"."""
    try:
        return ask_tracker(f"/api/recap?period={period}&start={start}", timeout=30)
    except OSError:
        return recaps.recap(store.connect(), period, dt.datetime.fromisoformat(start), store.range_bounds("today")[2],
                            local_kind_finder(), local_rules().is_hidden)


def choose_kind(name, kind):
    """kind None: back to Petaltime's own guess. Returns True."""
    try:
        ask_tracker("/api/kinds", {"name": name, "kind": kind})
    except OSError:
        recaps.choose_kind(name, kind)
    return True


def day_name(text, weekday=False):
    """"2026-11-24" -> "24 November" or "Tuesday 24 November" """
    day = dt.date.fromisoformat(text)
    return f"{day:%A} {day.day} {day:%B}" if weekday else f"{day.day} {day:%B}"


def recap_name(period, start, end, so_far=False):
    """"November 2026", "14 – 20 December 2026", "January – June 2026" or "2026"."""
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    if period == "year":
        name = str(a.year)
    elif period == "month":
        name = f"{a:%B %Y}"
    elif period == "half":
        name = f"{a:%B} – {b:%B %Y}"
    else:
        name = f"{a.day}{f' {a:%B}' if a.month != b.month else ''} – {b.day} {b:%B %Y}"
    return name + (" so far" if so_far else "")


def recap_before(r):
    """"in October", "by this point in October", "the week before"..."""
    if r["period"] == "week":
        return "by this point last week" if r["so_far"] else "the week before"
    if r["period"] == "half":
        return "by this point in the half year before" if r["so_far"] else "in the half year before"
    start = dt.date.fromisoformat(r["before"]["start"])
    return ("by this point in " if r["so_far"] else "in ") + (f"{start:%B}" if r["period"] == "month" else str(start.year))


def difference(now, was):
    """"3 h 10 m more", "about the same"... ("" when there's nothing to compare with)"""
    if was is None:
        return ""
    if not was:
        return "new"
    return "about the same" if abs(now - was) < 60 else f"{store.fmt(abs(now - was))} {'more' if now > was else 'less'}"


def compared(title, items, lay):
    """Like ranked(), with how much it changed next to the time, when there's room and something to compare with."""
    if not items or lay.cols < 84 or all(i["before"] is None for i in items):
        return ranked(title, items, lay)
    vmax, room = max(i["seconds"] for i in items), max(8, lay.bar - 18)
    return [[], [(title, "head")]] + [
        [(f"  {clip(i['name'], lay.name)}  {store.fmt(i['seconds']):>{TIME_W}}   ", None),
         (f"{difference(i['seconds'], i['before']):<15}   ", "dim"),
         (bar(i["seconds"], vmax, room), "bar" if n % 2 == 0 else "bar2")] for n, i in enumerate(items)]


def recap_lines(r, cols=None, keep=None):
    """One recap as lines of (text, style), like report()."""
    lay = Layout(cols or shutil.get_terminal_size((100, 30)).columns)
    lines = [[(recap_name(r["period"], r["start"], r["end"], r["so_far"]), "bold")]]
    short = store.HISTORY[keep][0] if keep in ("2", "6") and (r["period"] == "year" or r["period"] == "half" and keep == "2") else None
    if short:
        lines.append([(line, "dim") for line in [f"  Petaltime keeps {short} of history right now, so older time is missing here."]])
    if not r["total"]:
        return lines + [[], [("  nothing here yet", "dim")]]
    days = f"{r['days']} {'day' if r['days'] == 1 else 'different days'}"
    hours = round(r["total"] / 3600)
    if hours >= 48:
        rest = f" and {hours % 24} {'hour' if hours % 24 == 1 else 'hours'}" if hours % 24 else ""
        long = f"That's {hours // 24} days{rest}, on {days}: {store.fmt(r['average'])} a day."
    else:
        long = f"That's on {days}: {store.fmt(r['average'])} a day."
    lines += [[], [("  " + store.fmt(r["total"]), "bold"), (" at the computer", None)]]
    story = [long]
    if r["before"] and r["before"]["total"]:
        change = difference(r["total"], r["before"]["total"])
        story.append(("About the same as " if change == "about the same" else change + " than ") + recap_before(r) + ".")
    for text in story:
        lines += [[("  " + part, None)] for part in textwrap.wrap(text, lay.cols - 4)]
    kinds = sorted((k for k in r["kinds"] if k["seconds"]), key=lambda k: (k["key"] == "other", -k["seconds"]))
    lines += compared("What you did", kinds, lay) + compared("Top apps", r["apps"][:10], lay)
    if r["sites"]:
        lines += compared("Websites with sound", r["sites"][:5], lay)
    peak = r["hours"].index(max(r["hours"]))
    facts = [("Busiest day", f"{day_name(r['busiest']['date'], True)}, {store.fmt(r['busiest']['seconds'])}"),
             ("Busiest hour", f"{peak:02d}:00 to {(peak + 1) % 24:02d}:00"),
             ("Longest without a break", f"{store.fmt(r['longest']['seconds'])}, on {day_name(r['longest']['date'])}")]
    if r["latest"]:
        facts.append(("Latest night", f"{r['latest']['time']}, on {day_name(r['latest']['date'])}"))
    if r["new"]:
        facts.append(("New apps" if len(r["new"]) > 1 else "New app", ", ".join(r["new"])))
    c = r["commands"]
    if c:
        facts += [("Most used command", f"{c['often']['cmd']}, run {c['often']['runs']} {'time' if c['often']['runs'] == 1 else 'times'}"),
                  ("Longest command", f"{c['longest']['cmd']}, {store.fmt(c['longest']['seconds'])}"),
                  ("Commands run", f"{c['count']}" + (f", {c['failed']} failed" if c["failed"] else "")
                   + ("" if c["complete"] else " (only the last 2 months are kept)"))]
    lines += [[], [("Other stats", "head")]]
    label = max(len(name) for name, _ in facts)
    for name, text in facts:
        lines.append([(f"  {name:<{label}}   ", "dim"), (clip(text, max(10, lay.cols - label - 7)).rstrip(), None)])
    return lines


def recap(args):
    """petaltime recap [week|month|half-year|year] [last]"""
    words = [a.lower() for a in args]
    back = 1 if "last" in words else 0
    words = [w for w in words if w not in ("last", "this", "a", "the")]
    period = PERIOD_NAMES.get("".join(words) if words else "month")
    if not period:
        sys.exit(f"petaltime: no recap for '{' '.join(args)}'. Use week, month, half-year or year (and \"last\" for the one before).")
    periods, keep = get_periods(period)
    if len(periods) <= back:
        print("There's nothing to look back on yet." if not periods else
              f"Petaltime has nothing from before {day_name(periods[-1]['start'])} {periods[-1]['start'][:4]}.")
        return
    print_report(recap_lines(get_recap(period, periods[back]["start"]), keep=keep))
    if sys.stdout.isatty() and not args:
        print("\n  petaltime recap week, half-year or year     another period")
        print("  petaltime recap month last                  the one before")


def all_kinds():
    """Every app and website in the history with its kind, most used first: [{"name", "kind", "seconds"}]"""
    found = {}
    for p in get_periods("year")[0]:
        r = get_recap("year", p["start"])
        for i in r["apps"] + r["sites"]:
            old = found.setdefault(i["name"], {"name": i["name"], "kind": i["kind"], "seconds": 0})
            old["seconds"] += i["seconds"]
    return sorted(found.values(), key=lambda i: (-i["seconds"], i["name"]))


def kind_key(text):
    """'games', 'Work and study', 'work'... -> a key of recap.KINDS; "" for "guess"; None if it isn't one."""
    text = " ".join(text.lower().split())
    names = {"guess": "", "auto": "", "automatic": "", "game": "games", "video": "videos", "chat": "chatting", "study": "work"}
    names.update({v.lower(): k for k, v in recaps.KINDS.items()}, **{k: k for k in recaps.KINDS})
    return names.get(text)


def kinds(args):
    """petaltime kinds [NAME KIND]"""
    used = all_kinds()
    if not args:
        if not used:
            print("Nothing tracked yet.")
            return
        head = ansi_styles()["head"] if sys.stdout.isatty() else ""
        for key, label in recaps.KINDS.items():
            names = [i["name"] for i in used if i["kind"] == key]
            if names:
                print(f"{head}{label}{chr(27) + '[0m' if head else ''}")
                print("\n".join(textwrap.wrap(", ".join(names), shutil.get_terminal_size((100, 30)).columns - 2,
                                               initial_indent="  ", subsequent_indent="  ", break_on_hyphens=False)))
        print('\nSomething in the wrong place? For example: petaltime kinds Krita creating')
        print("  (or: " + ", ".join(list(recaps.KINDS)) + "; guess lets Petaltime decide again)")
        return
    # The kind can be more than one word ("work and study"), and so can the name.
    split = next((k for k in range(1, len(args)) if kind_key(" ".join(args[k:])) is not None), None)
    if split is None:
        sys.exit("petaltime: say the app and its kind, for example: petaltime kinds Krita creating\n"
                 "  Kinds: " + ", ".join(recaps.KINDS) + " (or guess)")
    text, kind = " ".join(args[:split]), kind_key(" ".join(args[split:]))
    known = {i["name"].lower(): i["name"] for i in used}
    name = known.get(text.lower())
    if not name:
        close = [known[c] for c in difflib.get_close_matches(text.lower(), known, 3, 0.6)]
        sys.exit(f"petaltime: \"{text}\" isn't in your history." + (f" Did you mean: {', '.join(close)}?" if close else ""))
    choose_kind(name, kind or None)
    now = next((i["kind"] for i in all_kinds() if i["name"] == name), kind)
    print(f"{name} is now: {recaps.KINDS.get(now, now)}" + ("" if kind else " (Petaltime's own guess)"))


# ---------------------------------------------------------------- commands
def reset(rng):
    if rng not in RESETS:
        sys.exit("petaltime: reset takes today, week or month")
    since = store.range_bounds(rng)[0]
    try:
        answer = input(f"Delete all screen time and commands for {RESETS[rng]} "
                       f"(since {since:%a %d %b %H:%M})? This can't be undone. [y/N] ")
    except (EOFError, KeyboardInterrupt):     # (Ctrl+D / Ctrl+C: that's a no)
        answer = ""
        print()
    if answer.strip().lower() not in ("y", "yes"):
        print("Nothing deleted.")
        return
    try:
        delete_time(rng)
    except Problem as e:
        sys.exit(f"petaltime: {e}. Nothing deleted.")
    print(f"Reset {RESETS[rng]}. Counting starts again from now.")


def status():
    try:
        st = ask_tracker("/api/status")
    except OSError:
        sys.exit("petaltime: the tracker isn't running. Start it with: systemctl --user start petaltimed")
    tty = sys.stdout.isatty()
    head = (lambda t: f"{ansi_styles()['head']}{t}\033[0m") if tty else (lambda t: t)
    b = st.get("backends", {})
    print(head("Tracker") + f"   version {st.get('version')}, {st.get('platform')}")
    print(f"  focused window from  {b.get('focus')}")
    print(f"  idle (5 min) from    {b.get('idle')}")
    print(f"  sound from           {b.get('sound')}" + ("" if b.get("silence_check", True) else "  (can't detect silence: install parec)"))
    ext = st.get("browser_extension_seen_secs_ago") or {}
    print("  browser extension    " + (", ".join(f"{k} ({v} s ago)" for k, v in ext.items()) or {
        "ok": "installed, not seen yet (is the browser open?)", "downloaded": "downloaded, but not added to a browser yet",
    }.get(st.get("extension"), "not found (petaltime browser)")))
    if st.get("cant_save"):
        print("\n".join(textwrap.wrap("! " + st["cant_save"], 90, initial_indent="  ", subsequent_indent="    ")))
    print(head("Right now"))
    state = ("screen locked" if st["locked"] else "away (only music, videos and calls count)" if st.get("away")
             else "idle" if st["idle"] else "active")
    print(f"  you are              {state}")
    print(f"  focused app          {st.get('focus') or '-'}" +
          (f"  ({', '.join(st['focused_ids'])})" if st.get("focused_ids") else ""))
    print("  counting             " + (", ".join(st.get("counting_now", [])) or "nothing"))
    print("  open windows         " + (", ".join(st.get("open_windows", [])) or "-"))
    up = st.get("update_available")
    print(head("Updates"))
    import core
    if up:
        print(f"  {up['version']} is the newest version (you have {core.VERSION}): run `{core.update_command()}`")
    else:
        print("  " + ("up to date (checked twice a day)" if core.updates_enabled()
                      else "checking is off (petaltime updates on)"))
    print(head("Files"))
    print(f"  app rules            {st.get('config')}")
    print(f"  database             {st.get('database')}")


# ---------------------------------------------------------------- which apps count
def app_rules():
    """{"hidden", "shown", "known", "system"}: from the tracker, or worked out here when it isn't running."""
    try:
        return {"system": [], **ask_tracker("/api/apps")}       # (an older tracker doesn't say "system")
    except (OSError, Problem):
        import core
        hidden, shown = core.app_rule_lines(store.CONFIG_PATH)
        known = local_known()
        return {"hidden": hidden, "shown": shown, "known": sorted(set(known.values()), key=str.lower),
                "system": core.system_suggestions(local_rules(), known, shown)}


def change_apps(action, text):
    """action "hide" or "count". {"ok", "message", "suggestions", ...}"""
    try:
        return ask_tracker("/api/apps", {"action": action, "app": text})
    except Problem as e:
        return {"ok": False, "message": f"That didn't work: {e}.", "suggestions": []}
    except OSError:   # the tracker isn't running: change the file here
        import core
        return core.change_app_rules(local_rules(), action, text, local_known())


def local_known():
    """Apps Petaltime knows, without the tracker: installed ones and the ones in the history."""
    known = {}
    try:
        import petaltimed
        known = {str(k).lower(): str(v) for k, v in petaltimed.Names().everything().items()}
    except (ImportError, SystemExit, OSError):
        pass
    try:
        db = store.connect()
        for (name,) in db.execute("SELECT DISTINCT name FROM intervals WHERE kind != 'system'"):
            known[name.lower()] = name
    except Exception:
        pass
    return known


def apps(args):
    """petaltime apps [hide|count NAME...]"""
    if args and args[0].lower() in ("hide", "exclude", "remove", "count", "include", "add"):
        action = "hide" if args[0].lower() in ("hide", "exclude", "remove") else "count"
        if len(args) < 2:
            sys.exit(f"petaltime: which app? For example: petaltime apps {args[0].lower()} Discord")
        result = change_apps(action, " ".join(args[1:]))
        print(result["message"])
        if result.get("suggestions"):
            print("Did you mean: " + ", ".join(result["suggestions"]) + "?")
        sys.exit(0 if result["ok"] else 1)
    if args:
        sys.exit(f"petaltime: unknown option '{args[0]}' (use: petaltime apps hide NAME, or petaltime apps count NAME)")
    data = app_rules()
    print("Not counted:                          " + (", ".join(data["hidden"]) or "none"))
    if data["shown"]:
        print("Parts of the system counted as apps:  " + ", ".join(data["shown"]))
    print("Parts of the system (panels, launchers, the sound system...) aren't counted as apps unless you count one.")
    print("  petaltime apps hide NAME     don't count an app (its earlier time is left out too)")
    print("  petaltime apps count NAME    count an app, or a part of the system")
    print("  In the live view, press a.")


def get_theme():
    try:
        return ask_tracker("/api/theme")
    except (OSError, Problem):
        return store.load_theme()


def set_theme(primary, secondary=None):
    """Through the tracker if it's running (so the dashboard updates too), else straight to the file."""
    try:
        return ask_tracker("/api/theme", {"primary": primary, "secondary": secondary})
    except Problem as e:
        raise ValueError(str(e)) from None
    except OSError:
        return store.save_theme(primary, secondary)


def swatch(hex_color):
    if not sys.stdout.isatty():
        return ""
    return f"\033[{fg(hex_color)[:2].replace('38', '48')}{fg(hex_color)[2:]}m    \033[0m "


def color(args):
    """petaltime color [COLOUR [COLOUR2] | reset]"""
    if args and args[0].lower() in ("reset", "default"):
        args = ["pink"]
    if len(args) > 2:
        sys.exit("petaltime: at most two colours: the main one and the accent (for example: petaltime color pink purple)")
    if any(not a.strip() for a in args):
        sys.exit("petaltime: type a colour: a name (see `petaltime color`) or a hex code like #87afff.")
    if args:
        try:
            theme = set_theme(args[0], args[1] if len(args) > 1 else None)
        except ValueError as e:
            sys.exit(f"petaltime: {e}. Use a name (see `petaltime color`) or a hex code like #87afff.")
    else:
        theme = get_theme()
    styles = ansi_styles(theme)
    tty = sys.stdout.isatty()
    end = "\033[0m" if tty else ""
    print(f"{styles['head'] if tty else ''}Colours{end}  (used in the terminal and on the dashboard)")
    print(f"  main    {swatch(theme['primary'])}{theme['primary']}")
    print(f"  accent  {swatch(theme['secondary'])}{theme['secondary']}"
          + ("  (automatic: a darker shade of the main colour)" if theme["auto"] else ""))
    if args:
        return
    print(f"{styles['head'] if tty else ''}Choose{end}")
    print("  petaltime color NAME            one colour; the accent becomes a darker shade of it")
    print("  petaltime color MAIN ACCENT     both colours yourself (names or hex codes like #87afff)")
    print("  petaltime color reset           back to pink")
    print("  In the live view, press c.")
    print("  " + "  ".join(f"{swatch(h)}{n}" for n, h in store.PRESETS.items()))


ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))

# ---------------------------------------------------------------- browser extension
BROWSER_MENU = [("firefox", "Firefox, Zen, LibreWolf, Floorp, Waterfox"),
                ("chromium", "Chrome, Chromium, Brave, Edge, Vivaldi, Opera"),
                ("both", "Both kinds"),
                ("none", "Neither / not now")]


def installed_browsers():
    """The kind of browser this computer has: "firefox", "chromium" or "both" (also if none is found)."""
    import core
    programs = set()
    for folder in (*os.environ.get("PATH", "").split(os.pathsep), "/snap/bin", "/var/lib/flatpak/exports/bin",
                   os.path.expanduser("~/.local/share/flatpak/exports/bin")):
        try:
            programs.update(name.lower() for name in os.listdir(folder or "."))
        except OSError:
            pass
    found = [family for family, names in core.BROWSERS.items() if names & programs]
    return found[0] if len(found) == 1 else "both"


def ask_browser():
    default = installed_browsers()
    numbers = {str(i): key for i, (key, _) in enumerate(BROWSER_MENU, 1)}
    print("Petaltime can list sound by website (youtube.com instead of just \"Firefox\").")
    print("That needs a small browser extension. Which browser do you use?\n")
    for number, (key, label) in zip(numbers, BROWSER_MENU):
        print(f"  {number}) {label}" + ("   <- Enter" if key == default else ""))
    while True:
        answer = input("\nType a number and press Enter: ").strip().lower()
        choice = numbers.get(answer, answer) or default
        if choice in store.BROWSER_CHOICES:
            return choice
        print("Please type 1, 2, 3 or 4.")


def give_extensions(choice):
    """Gets the chosen extensions ready and says how to add them."""
    try:
        paths = webext.prepare(choice)
    except OSError as e:
        sys.exit(f"petaltime: couldn't get the extension ready: {e}")
    for family, path in paths.items():
        print()
        for line in extension_steps(family, path):
            print(line)
    if paths:
        print(f"\nAll the steps, with more detail: {webext.HELP}")
    print("To choose again later, type: petaltime browser")


def extension_steps(family, path):
    """How to add the extension, as short lines (also shown in the live view)."""
    if family == "chromium":
        return ["Chrome, Chromium, Brave, Edge, Vivaldi, Opera:",
                "  1. Open chrome://extensions and turn on Developer mode.",
                "  2. Click Load unpacked and choose this folder (keep it there):", f"     {path}"]
    return ["Firefox, Zen, LibreWolf, Floorp, Waterfox:",
            "  1. Open this address in that browser:", f"     {API}/{webext.XPI}",
            "  2. Click Add.",
            "If that doesn't work: in about:addons, click the gear, then",
            "  Install Add-on From File, and choose:", f"     {path}"]


def browser(args):
    """petaltime browser [firefox|chromium|both|none]. Without a choice, it asks.
    For install.sh: --auto (go by the installed browsers) and --rebuild (only pack the chosen ones again).
    For the tracker: --window (it's alone in a new terminal window, so wait before closing)."""
    arg = args[0].lower() if args else ""
    if arg == "--rebuild":
        return webext.build(store.browser_choice() or "both")
    if arg == "--auto":
        return give_extensions(installed_browsers())
    if arg and arg != "--window" and arg not in store.BROWSER_CHOICES:
        sys.exit(f"petaltime: unknown browser '{arg}' (use firefox, chromium, both or none)")
    try:
        if arg in store.BROWSER_CHOICES:
            choice = arg
        elif sys.stdin.isatty():
            choice = ask_browser()
        else:
            sys.exit("petaltime: say which one: petaltime browser firefox|chromium|both|none")
        store.save_setting("browser", choice)
        give_extensions(choice)
        if arg == "--window":
            input("\nPress Enter to close this window.")
    except (EOFError, KeyboardInterrupt):
        print("\nSkipped. To choose later, type: petaltime browser")


# ---------------------------------------------------------------- updating


def notify(summary, body):
    """Desktop notification from the command line (used by background updates)."""
    try:
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", "-a", "Petaltime", summary, body], timeout=10)
        elif shutil.which("gdbus"):
            subprocess.run(["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications",
                            "--object-path", "/org/freedesktop/Notifications",
                            "--method", "org.freedesktop.Notifications.Notify",
                            "Petaltime", "0", "", summary, body, "[]", "{}", "-1"],
                           timeout=10, stdout=subprocess.DEVNULL)
    except Exception:
        pass


def update(args):
    """git pull + ./install.sh. --auto: started from the notification (no terminal)."""
    import core
    auto = "--auto" in args
    if any(a != "--auto" for a in args):
        sys.exit(f"petaltime: unknown option '{next(a for a in args if a != '--auto')}' (just run: petaltime update)")
    out = None
    if auto:
        os.makedirs(store.DATA_DIR, exist_ok=True)
        out = open(os.path.join(store.DATA_DIR, "update.log"), "w")

    def fail(msg):
        if auto:
            notify("Petaltime update failed", msg)
        sys.exit("petaltime: " + msg)

    def git(*a):
        return subprocess.run(["git", "-C", ROOT, *a], text=True, capture_output=True)

    if core.packaged(ROOT):
        command = core.update_command(ROOT)
        print("Petaltime was installed as a package, so your package manager updates it,")
        print("straight to the newest version. Run this:\n")
        print(f"    {command}\n")
        if core.copy_to_clipboard(command):
            print("It's copied for you: paste it here (Ctrl+Shift+V) and press Enter.")
        print(f"(Or use your system's updater, or download the newest package from {core.LATEST_URL})")
        return
    if not os.path.isdir(os.path.join(ROOT, ".git")) or not shutil.which("git"):
        fail(f"this copy wasn't installed with git, so it can't update itself. Download the newest version from {core.LATEST_URL}")
    if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        fail(f"files in {ROOT} were changed by hand, so updating could lose those changes. "
             "Undo them (or run `git stash` there), then try again.")
    old, before = core.version_on_disk(ROOT), git("rev-parse", "HEAD").stdout.strip()
    print(f"Updating Petaltime in {ROOT} ...", flush=True)
    r = git("pull", "--ff-only")
    if r.returncode != 0:
        fail("couldn't download the update (are you online?): " + (r.stderr.strip().splitlines() or ["git pull failed"])[-1])
    if git("rev-parse", "HEAD").stdout.strip() == before:
        print(f"Already up to date (version {old}).")
        if auto:
            notify("Petaltime is up to date", f"You already have the newest version ({old}).")
        return
    os.makedirs(store.DATA_DIR, exist_ok=True)
    with open(os.path.join(store.DATA_DIR, ".updated-from"), "w", encoding="utf-8") as f:
        f.write(old)   # the restarted tracker announces the update
    cmd = [os.path.join(ROOT, "install.sh")]
    if auto or not sys.stdin.isatty():
        cmd += ["--skip-deps"]   # no terminal to ask for a password in
    r = subprocess.run(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT if out else None,
                       stdin=subprocess.DEVNULL if auto else None)
    if r.returncode != 0:
        fail("the installer stopped with an error. Run `petaltime update` in a terminal to see why"
             + (f" (log: {out.name})" if out else "") + ".")
    print(f"Updated from {old} to {core.version_on_disk(ROOT)}. Your data and settings are unchanged.")


def setup(args, first=False):
    """Runs install.sh. For a package install that only does the per-person part: shell hooks,
    settings, the GNOME extension, autostart (the package can't touch anyone's home folder)."""
    if first:
        print("Setting Petaltime up for you (only needed once)...", flush=True)
    r = subprocess.run([os.path.join(ROOT, "install.sh"), *args], cwd=ROOT)
    if first:
        print(flush=True)
    return r.returncode


def update_command():
    import core
    return core.update_command(ROOT)


def is_root():
    return getattr(os, "geteuid", lambda: -1)() == 0   # (Windows has no geteuid)


def needs_setup():
    """Installed by a package, but not set up for this person yet (or set up by an older version)."""
    import core
    if not core.packaged(ROOT) or is_root():
        return False
    try:
        with open(os.path.join(store.CONFIG_DIR, ".setup-version"), encoding="utf-8") as f:
            return f.read().strip() != core.VERSION
    except OSError:
        return True


def dashboard():
    """Opens the dashboard in the browser, or says where it is when there's no browser to open."""
    if (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and shutil.which("xdg-open"):
        os.execvp("xdg-open", ["xdg-open", API])
    print(f"The dashboard is at {API}")
    if os.environ.get("SSH_CONNECTION"):
        host = os.environ["SSH_CONNECTION"].split()[2]
        print(f"From your own computer: ssh -L {PORT}:127.0.0.1:{PORT} {getpass.getuser()}@{host}   then open {API} there")


def history_key(text):
    """'6', '6 months', '1 year', 'forever'... -> a key of store.HISTORY; None if it isn't one."""
    text = " ".join(text.lower().split())
    names = {"12 months": "12", "year": "12", "1 year": "12", "a year": "12", "always": "forever", "all": "forever"}
    for key, (label, _) in store.HISTORY.items():
        names[key] = names[label] = key
    return names.get(text)


def history(args):
    """petaltime history [2 months | 6 months | 1 year | forever] [--yes]"""
    yes = "--yes" in args
    text = " ".join(a for a in args if a != "--yes")
    keep = history_key(text)
    if text and not keep:
        sys.exit(f"petaltime: can't keep it for '{text}'. Use 2 months, 6 months, 1 year or forever.")

    if keep:
        out = set_history(keep, yes)
        if not out["ok"]:
            days = f"{out['days']} {'day' if out['days'] == 1 else 'days'}"
            try:
                answer = input(f"This deletes {days} of older screen time for good. Keep only {store.HISTORY[keep][0]}? [y/N] ")
            except (EOFError, KeyboardInterrupt):     # (Ctrl+D / Ctrl+C: that's a no)
                answer = ""
                print()
            if answer.strip().lower() not in ("y", "yes"):
                print("Nothing changed, nothing deleted.")
                return
            out = set_history(keep, True)
    else:
        out = history_info()
    label = store.HISTORY[out["keep"]][0]
    print("Your screen time is kept forever." if out["keep"] == "forever" else f"Your screen time is kept for {label}.")
    for line in history_lines(out):
        print("  " + line)
    if not keep:
        print("  petaltime history 1 year   to change it (2 months, 6 months, 1 year or forever)")


def export(args):
    """petaltime export [csv|json] [FILE] [--commands]"""
    commands = "--commands" in args
    args = [a for a in args if a != "--commands"]
    unknown = next((a for a in args if a.startswith("--")), None)
    if unknown:
        sys.exit(f"petaltime: unknown option '{unknown}' (petaltime export [csv|json] [FILE] [--commands])")
    form = args.pop(0).lower() if args and args[0].lower() in ("csv", "json") else None
    if len(args) > 1:
        sys.exit("petaltime: one file name, please (petaltime export [csv|json] [FILE] [--commands])")
    path = args[0] if args else None
    form = form or ("json" if path and path.lower().endswith(".json") else "csv")
    data = export_data(form, commands)
    if path == "-":
        sys.stdout.buffer.write(data)
        return
    print(f"Saved your history in {save_export(data, form, path)}")
    if not commands:
        print("  Terminal commands aren't in it (add --commands to include them).")


def web_reminder():
    """What the live view says when you quit it, or None. (Not over SSH: there the address is another computer's.)"""
    if store.load_settings().get("web_reminder", True) is False or os.environ.get("SSH_CONNECTION"):
        return None
    return f"You can also check out the web version here: {API}"


def reminder(args):
    """petaltime reminder [on|off]"""
    if args and args[0].lower() not in ("on", "off"):
        sys.exit(f"petaltime: use 'petaltime reminder on' or 'petaltime reminder off' (not '{args[0]}')")
    if args:
        store.save_setting("web_reminder", args[0].lower() == "on")
    on = store.load_settings().get("web_reminder", True) is not False
    print(f"The live view {'mentions' if on else 'no longer mentions'} the web version when you quit it.")
    if not args:
        print("  petaltime reminder on|off   to change it")


def updates_setting(args):
    import core
    if args and args[0].lower() not in ("on", "off"):
        sys.exit(f"petaltime: use 'petaltime updates on' or 'petaltime updates off' (not '{args[0]}')")
    if args:
        store.save_setting("check_updates", args[0].lower() == "on")
    on = core.updates_enabled()
    print(f"Checking for new versions is {'on' if on else 'off'}.")
    print("  (twice a day Petaltime asks GitHub for the newest version number; nothing about you is sent)")
    if not args:
        print("  petaltime updates on|off   to change it")


def main():
    if len(sys.argv) == 1 and needs_setup() and sys.stdin.isatty() and sys.stdout.isatty():
        setup(["--yes"], first=True)
    if len(sys.argv) == 1 or sys.argv[1].lower() == "live":
        if sys.stdout.isatty() and sys.stdin.isatty():
            try:
                import petaltime_live
            except ModuleNotFoundError as e:
                if not (e.name or "").endswith("curses"):
                    raise
                print("petaltime: the live view needs Python's curses module (on openSUSE: sudo zypper install python3-curses).")
                print("Here's today instead:\n")
            except ImportError as e:       # (openSUSE's Python says itself which package is missing)
                print(f"petaltime: the live view can't start. {e}\nHere's today instead:\n")
            else:
                return petaltime_live.main()
        elif len(sys.argv) > 1:
            sys.exit("petaltime: the live view needs a terminal (try: petaltime today)")
    arg = (sys.argv[1] if len(sys.argv) > 1 else "today").lower()
    arg = "today" if arg == "live" else arg
    arg = ALIASES.get(arg, arg)
    if arg in ("-h", "--help", "help"):
        print(__doc__.strip())
        return
    if arg in ("-v", "--version", "version"):
        import core
        print("petaltime", core.VERSION)
        return
    if arg in ("setup", "install"):
        sys.exit(setup(sys.argv[2:]))
    if arg == "browser":   # (before needs_setup: install.sh runs this while setting up)
        return browser(sys.argv[2:])
    if needs_setup() and sys.stdin.isatty() and sys.stdout.isatty():
        setup(["--yes"], first=True)
    if arg == "status":
        return status()
    if arg in ("apps", "app"):
        return apps(sys.argv[2:])
    if arg in ("color", "colour", "colors", "colours", "theme"):
        return color(sys.argv[2:])
    if arg == "reset":
        return reset((sys.argv[2] if len(sys.argv) > 2 else "").lower())
    if arg in ("recap", "recaps"):
        return recap(sys.argv[2:])
    if arg in ("kinds", "kind"):
        return kinds(sys.argv[2:])
    if arg == "history":
        return history(sys.argv[2:])
    if arg == "export":
        return export(sys.argv[2:])
    if arg in ("update", "upgrade"):
        return update(sys.argv[2:])
    if arg in ("updates", "update-check"):
        return updates_setting(sys.argv[2:])
    if arg == "reminder":
        return reminder(sys.argv[2:])
    if arg in ("dashboard", "web", "open"):
        return dashboard()
    if arg not in store.RANGES:
        sys.exit(f"petaltime: unknown option '{arg}' (try: petaltime --help)")
    d, live = fetch(arg, store.command_sort(), store.command_order())
    print_report(report(d, live), d.get("theme"))
    if d.get("cant_save"):
        print("\n" + "\n".join(textwrap.wrap("! " + d["cant_save"], 90, initial_indent="  ", subsequent_indent="    ")))


if __name__ == "__main__":
    try:
        main()
        sys.stdout.flush()
    except BrokenPipeError:       # (petaltime month | head: it has read enough)
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    except (Problem, sqlite3.Error, OSError) as e:
        sys.exit(f"petaltime: {e}")
    except KeyboardInterrupt:     # Ctrl+C: stop quietly, without a Python error message
        print()
        sys.exit(130)
