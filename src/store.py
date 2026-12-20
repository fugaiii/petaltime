"""Shared storage + reporting for petaltime (used by the daemon and the CLI)."""
import colorsys
import contextlib
import csv
import datetime as dt
import io
import json
import os
import re
import sqlite3
import threading
import unicodedata

if os.name == "nt":
    DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "petaltime")
    CONFIG_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "petaltime")
else:
    DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "petaltime")
    CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "petaltime")
DB_PATH = os.path.join(DATA_DIR, "petaltime.db")


def migrate_from_screentime():
    """Petaltime used to be called Screentime: move its data and settings over (once)."""
    for new in (DATA_DIR, CONFIG_DIR):
        old = os.path.join(os.path.dirname(new), "screentime")
        if os.path.isdir(old) and not os.path.islink(old) and not os.path.exists(new):
            try:
                os.rename(old, new)
            except OSError:
                pass
    for suffix in ("", "-wal", "-shm"):
        old = os.path.join(DATA_DIR, "screentime.db" + suffix)
        if os.path.exists(old) and not os.path.exists(DB_PATH + suffix):
            try:
                os.rename(old, DB_PATH + suffix)
            except OSError:
                pass


migrate_from_screentime()
CONFIG_PATH = os.path.join(CONFIG_DIR, "apps.conf")

SCHEMA = """
CREATE TABLE IF NOT EXISTS intervals(
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,      -- focus | audio | meeting | always | web | system (not an app: total only)
    name TEXT NOT NULL,      -- app name, or website hostname for kind=web
    start REAL NOT NULL,     -- unix seconds
    end REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS intervals_end ON intervals(end);
CREATE TABLE IF NOT EXISTS commands(
    id INTEGER PRIMARY KEY,
    start REAL NOT NULL,
    duration REAL NOT NULL,
    exit INTEGER,
    cwd TEXT,
    cmd TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS commands_start ON commands(start);
CREATE TABLE IF NOT EXISTS options(key TEXT PRIMARY KEY, value TEXT);   -- (about the data itself: see history())
"""

RANGES = ("today", "yesterday", "week", "last-week", "month", "last-month")
TITLES = {"today": "Today", "yesterday": "Yesterday", "week": "This week", "last-week": "Last week",
          "month": "This month", "last-month": "Last month"}
SINGLE_DAY = ("today", "yesterday")
SHORT_BREAK = 30      # breaks up to this long (switching windows, the desktop, a panel...) still count in the total
MIN_APP_SECONDS = 15   # apps and sites used for less than this in a period aren't listed (still in the total)


def private_folder(path):
    """Make a folder (if needed) that only this person can look into: what you did when is nobody else's business."""
    os.makedirs(path, mode=0o700, exist_ok=True)
    if os.name != "nt" and os.stat(path).st_mode & 0o077:      # (made by an older version)
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def connect():
    private_folder(DATA_DIR)
    db = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
    db.executescript(SCHEMA)
    return db


@contextlib.contextmanager
def transaction(db):
    """Everything in here is saved, or none of it. (Not just `with db`: before Python 3.11 that leaves
    a half-done save open when the commit itself fails, and the next save would add everything twice.)"""
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def stand_in():
    """For when connect() fails (a full disk, at start): the saved history, read only, if that much works;
    otherwise an empty database in memory. Nothing is ever saved into it. Returns (connection, has the history)."""
    db = None
    try:
        db = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=10, check_same_thread=False)
        db.execute("SELECT 1 FROM intervals LIMIT 1").fetchall()
        db.execute("SELECT 1 FROM commands LIMIT 1").fetchall()
        return db, True
    except sqlite3.Error:
        if db is not None:
            db.close()           # (Windows: an open file can't be replaced or deleted)
        return empty_database(), False


def empty_database():
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.executescript(SCHEMA)
    return db


def range_bounds(name, now=None):
    """Return (start, end_of_period, now) as local datetimes. For past periods, now = their end."""
    now = now or dt.datetime.now()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week = today - dt.timedelta(days=today.weekday())
    month = today.replace(day=1)
    if name == "today":
        return today, today + dt.timedelta(days=1), now
    if name == "yesterday":
        return today - dt.timedelta(days=1), today, today
    if name == "week":
        return week, week + dt.timedelta(days=7), now
    if name == "last-week":
        return week - dt.timedelta(days=7), week, week
    if name == "month":
        return month, (month + dt.timedelta(days=32)).replace(day=1), now
    if name == "last-month":
        return (month - dt.timedelta(days=1)).replace(day=1), month, month
    raise ValueError(f"unknown range {name!r}; use one of {', '.join(RANGES)}")


# How long to keep the history: key -> (label, months). Whole months, this one included.
HISTORY = {"2": ("2 months", 2), "6": ("6 months", 6), "12": ("1 year", 12), "forever": ("forever", None)}
COMMAND_MONTHS = 2    # terminal commands can hold private things: they never stay longer than this


def retention_cutoff(now=None, months=2):
    """Data older than this is deleted: 2 months = this month and last month."""
    start = range_bounds("month", now)[0]
    for _ in range(months - 1):
        start = (start - dt.timedelta(days=1)).replace(day=1)
    return start


def history(db):
    """How long this history is kept (a key of HISTORY). It's saved in the database, next to the data: if it
    were in the settings file and that got lost, months of history would be deleted by mistake.
    Anything we can't read means: don't delete."""
    row = db.execute("SELECT value FROM options WHERE key='history'").fetchone()
    if row is None:
        return "2"
    return row[0] if row[0] in HISTORY else "forever"


def save_history(db, keep):
    """Caller commits."""
    if keep not in HISTORY:
        raise ValueError(f"use one of: {', '.join(HISTORY)}")
    db.execute("INSERT OR REPLACE INTO options(key, value) VALUES ('history', ?)", (keep,))


def remembered_kinds(db):
    """Kinds of apps noted down while they were installed (see recap.py): {name in lower case: kind}"""
    row = db.execute("SELECT value FROM options WHERE key='kinds'").fetchone()
    try:
        saved = json.loads(row[0]) if row else {}
    except ValueError:
        saved = {}
    return {str(k): str(v) for k, v in saved.items()} if isinstance(saved, dict) else {}


def remember_kinds(db, kinds):
    """Adds the kinds of every app in the history. Only writes when there's something new. Caller commits."""
    saved = remembered_kinds(db)
    used = {name.lower() for (name,) in db.execute("SELECT DISTINCT name FROM intervals WHERE kind NOT IN ('web', 'system')")}
    new = {**saved, **{name: kinds[name] for name in used if name in kinds}}
    if new != saved:
        db.execute("INSERT OR REPLACE INTO options(key, value) VALUES ('kinds', ?)", (json.dumps(new, ensure_ascii=False),))


def history_cutoffs(keep, now=None):
    """(apps and websites, commands): unix times before which they're deleted. None: never."""
    months = HISTORY[keep][1]
    return (months and retention_cutoff(now, months).timestamp(), retention_cutoff(now, COMMAND_MONTHS).timestamp())


def days_before(db, before):
    """On how many days something was tracked before `before` (unix seconds)."""
    return 0 if before is None else db.execute(
        "SELECT COUNT(DISTINCT date(start, 'unixepoch', 'localtime')) FROM intervals WHERE start < ?", (before,)).fetchone()[0]


def history_info(db):
    first = db.execute("SELECT MIN(start) FROM intervals").fetchone()[0]
    size = os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0     # (not its -wal file: that's only a buffer)
    return {"keep": history(db), "since": first and dt.date.fromtimestamp(first).isoformat(), "bytes": size}


def change_history(db, keep, sure=False):
    """Keep the history longer or shorter. Shorter can delete older time: that's only done when `sure`.
    Returns {"ok", "days" (that were or would be deleted), ...history_info()}."""
    if keep not in HISTORY:
        raise ValueError(f"use one of: {', '.join(HISTORY)}")
    cutoffs = history_cutoffs(keep)
    days = days_before(db, cutoffs[0])
    ok = sure or not days
    if ok:
        with transaction(db):
            save_history(db, keep)
            prune(db, *cutoffs)
    return {"ok": ok, "days": days, **history_info(db)}


def merge(spans, join=0):
    """Overlapping spans become one; so do spans at most `join` seconds apart."""
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + join:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def overlap(merged, a, b):
    return sum(max(0.0, min(y, b) - max(x, a)) for x, y in merged)


def buckets_for(name, start, end):
    """Chart buckets: hours for a single day, days otherwise."""
    out = []
    if name in SINGLE_DAY:
        for h in range(24):
            s = start + dt.timedelta(hours=h)
            out.append((f"{h:02d}", s, s + dt.timedelta(hours=1)))
    else:
        d = start
        while d < end:
            label = d.strftime("%a") if name in ("week", "last-week") else str(d.day)
            out.append((label, d, d + dt.timedelta(days=1)))
            d += dt.timedelta(days=1)
    return out


def clean_text(text):
    """Make text safe to show: drop control characters (from mistyped keys like arrows or Ctrl+…),
    broken bytes (shown as � or ¤) and other invisible characters; tabs/newlines become spaces."""
    # Whole key codes first (arrow keys arrive as ESC [ A), so no stray "[A" is left behind.
    text = re.sub(r"\x1b(\[[0-?]*[ -/]*[@-~]|O.|.)?", "", str(text))
    out = []
    for ch in text:
        if ch in "\t\n\r":
            out.append(" ")
        elif ch == "\u200d":   # (joins emoji like 👩‍💻)
            out.append(ch)
        elif ch == "\ufffd" or unicodedata.category(ch) in ("Cc", "Cf", "Cs", "Co", "Cn"):
            continue
        else:
            out.append(ch)
    return " ".join("".join(out).split())


# Ways to sort the commands list: key -> (label, sort key). The first one is the default.
# How commands can be ordered: (button label, sort key, what comes first going down, ... going up).
COMMAND_SORTS = {
    "time": ("Duration", lambda g: (g["seconds"], g["last"]), "longest first", "shortest first"),
    "recent": ("Date", lambda g: g["last"], "newest first", "oldest first"),
    "runs": ("Times run", lambda g: (g["runs"], g["last"]), "most first", "fewest first"),
}
COMMAND_ORDERS = ("desc", "asc")   # desc: biggest / newest first (the usual), asc: the other way round


def order_label(sort, order):
    """"longest first", "oldest first"..."""
    return COMMAND_SORTS[sort][2 if order != "asc" else 3]


def command_sort():
    """The order last chosen in the terminal."""
    value = load_settings().get("command_sort")
    return value if isinstance(value, str) and value in COMMAND_SORTS else "time"


def command_order():
    """Which way round, as last chosen in the terminal: "desc" or "asc"."""
    value = load_settings().get("command_order")
    return value if value in COMMAND_ORDERS else "desc"


def summarize(db, name, top_commands=None, extra_intervals=(), extra_commands=(), sort="time", order="desc",
              hidden=None):
    """extra_intervals / extra_commands: data the daemon holds in memory and hasn't written yet,
    so live views stay current without writing to disk every second.
    hidden(name): apps and websites the person left out; their time doesn't count at all, earlier time too."""
    sort = sort if sort in COMMAND_SORTS else "time"
    order = order if order in COMMAND_ORDERS else "desc"
    start, end, now = range_bounds(name)
    s, e = start.timestamp(), min(end, now).timestamp()
    rows = db.execute(
        "SELECT kind, name, start, end FROM intervals WHERE end > ? AND start < ?",
        (s - SHORT_BREAK, e + SHORT_BREAK)   # (a little more, for short breaks around midnight)
    ).fetchall()

    everything, per = [], {}
    skip = {}
    for kind, nm, a, b in list(rows) + list(extra_intervals):
        if hidden and kind != "system":
            if nm not in skip:
                skip[nm] = bool(hidden(nm))
            if skip[nm]:
                continue
        if b > a:
            everything.append((a, b))
        a, b = max(a, s), min(b, e)
        if b <= a or kind == "system":   # (a part of the system, not an app: in the total only)
            continue
        group = "sites" if kind == "web" else "apps"
        per.setdefault((group, nm), []).append((a, b))

    merged_all = merge(everything, SHORT_BREAK)
    total = overlap(merged_all, s, e)

    def ranked(group, minimum):
        items = [
            {"name": nm, "seconds": round(overlap(merge(sp), s, e))}
            for (g, nm), sp in per.items() if g == group
        ]
        return sorted((i for i in items if i["seconds"] >= minimum), key=lambda i: -i["seconds"])

    buckets = [
        {"label": label, "seconds": round(overlap(merged_all, a.timestamp(), b.timestamp())),
         "future": a > now}
        for label, a, b in buckets_for(name, start, end)
    ]

    # Commands, grouped by identical command line. Latest first, each day is counted separately:
    # "(7×)" next to a date has to mean 7 times that day, not 7 times that week.
    top_commands = top_commands or (200 if sort == "recent" else 15)
    crows = db.execute(
        "SELECT cmd, duration, exit, start FROM commands WHERE start >= ? AND start < ?", (s, e)
    ).fetchall()
    crows += [c for c in extra_commands if s <= c[3] < e]
    groups = {}
    for cmd, dur, ex, st in crows:
        cmd = clean_text(cmd)   # (also tidies commands saved by older versions)
        if not cmd:
            continue
        key = (cmd, dt.date.fromtimestamp(st)) if sort == "recent" else cmd
        g = groups.setdefault(key, {"cmd": cmd, "seconds": 0.0, "runs": 0, "failed": 0, "exit_codes": set(), "last": 0})
        g["seconds"] += dur
        g["runs"] += 1
        g["last"] = max(g["last"], st)
        if ex:
            g["failed"] += 1
            g["exit_codes"].add(ex)
    ordered = sorted(groups.values(), key=COMMAND_SORTS[sort][1], reverse=order == "desc")
    top = ordered[:top_commands]
    if sort == "recent" and top:   # never stop in the middle of a day
        last_day = dt.date.fromtimestamp(top[-1]["last"])
        top += [g for g in ordered[top_commands:] if dt.date.fromtimestamp(g["last"]) == last_day]
    for g in top:
        g["seconds"] = round(g["seconds"], 1)
        g["exit_codes"] = sorted(g["exit_codes"])

    return {
        "range": name,
        "title": TITLES[name],
        "start": start.isoformat(timespec="minutes"),
        "now": now.isoformat(timespec="minutes"),
        "total": round(total),
        "buckets": buckets,
        "apps": ranked("apps", MIN_APP_SECONDS),
        "sites": ranked("sites", MIN_APP_SECONDS),
        "commands": {"count": len(crows), "total": round(sum(c[1] for c in crows)), "top": top,
                     "sort": sort, "order": order},
    }


def reset(db, since):
    """Remove tracked time and commands from `since` (unix seconds) onwards.
    Intervals that started earlier are cut off at `since`. Caller commits."""
    n = db.execute("DELETE FROM intervals WHERE start >= ?", (since,)).rowcount
    db.execute("UPDATE intervals SET end = ? WHERE end > ?", (since, since))
    c = db.execute("DELETE FROM commands WHERE start >= ?", (since,)).rowcount
    return {"intervals": n, "commands": c}


def prune(db, before, commands_before):
    """Delete older apps and websites, and older commands (unix seconds; None: keep them). Caller commits."""
    n = 0
    if before is not None:
        n = db.execute("DELETE FROM intervals WHERE end <= ?", (before,)).rowcount
        db.execute("UPDATE intervals SET start = ? WHERE start < ?", (before, before))
    c = db.execute("DELETE FROM commands WHERE start < ?", (commands_before,)).rowcount
    return {"intervals": n, "commands": c}


# ---------------------------------------------------------------- export
def export_days(db, hidden=None, commands=False):
    """The whole history, one entry per day, with the same rules as the reports (see summarize).
    [{"date", "total", "apps": [{"name", "seconds"}], "websites": [...], "commands": [{"name", "seconds", "runs"}]}]"""
    everything, per, skip = [], {}, {}
    for kind, name, a, b in db.execute("SELECT kind, name, start, end FROM intervals"):
        if b <= a:
            continue
        if hidden and kind != "system":
            if name not in skip:
                skip[name] = bool(hidden(name))
            if skip[name]:
                continue
        everything.append((a, b))
        if kind != "system":
            per.setdefault(("websites" if kind == "web" else "apps", name), []).append((a, b))

    days = {}

    def day(date):
        return days.setdefault(date, {"date": date.isoformat(), "total": 0.0, "apps": [], "websites": [], "commands": []})

    def by_day(spans):     # {date: seconds}, spans cut at midnight
        out = {}
        for a, b in spans:
            while a < b:
                date = dt.date.fromtimestamp(a)
                midnight = dt.datetime.combine(date + dt.timedelta(days=1), dt.time()).timestamp()
                out[date] = out.get(date, 0) + min(b, midnight) - a
                a = midnight
        return out

    for date, seconds in by_day(merge(everything, SHORT_BREAK)).items():
        day(date)["total"] = round(seconds)
    for (group, name), spans in per.items():
        for date, seconds in by_day(merge(spans)).items():
            if round(seconds) >= MIN_APP_SECONDS:
                day(date)[group].append({"name": name, "seconds": round(seconds)})
    if commands:
        runs = {}
        for cmd, dur, start in db.execute("SELECT cmd, duration, start FROM commands"):
            cmd = clean_text(cmd)
            if cmd:
                r = runs.setdefault((dt.date.fromtimestamp(start), cmd), [0.0, 0])
                r[0] += dur
                r[1] += 1
        for (date, cmd), (seconds, n) in runs.items():
            day(date)["commands"].append({"name": cmd, "seconds": round(seconds, 1), "runs": n})
    for d in days.values():
        for group in ("apps", "websites", "commands"):
            d[group].sort(key=lambda i: (-i["seconds"], i["name"]))
        if not commands:
            del d["commands"]
    return [days[date] for date in sorted(days)]


def export_text(days, form):
    """The export as a file's text: "csv" for spreadsheets, "json" for programs."""
    if form == "json":
        return json.dumps({"app": "Petaltime", "exported": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                           "days": days}, ensure_ascii=False, indent=1) + "\n"
    out = io.StringIO()
    sheet = csv.writer(out)
    sheet.writerow(["date", "type", "name", "seconds", "runs"])
    for d in days:
        sheet.writerow([d["date"], "total", "", d["total"], ""])
        for group, kind in (("apps", "app"), ("websites", "website"), ("commands", "command")):
            for i in d.get(group, ()):
                # (spreadsheets run text that starts like a formula: an apostrophe makes it plain text)
                name = "'" + i["name"] if i["name"][:1] in "=+-@" else i["name"]
                sheet.writerow([d["date"], kind, name, i["seconds"], i.get("runs", "")])
    return out.getvalue()


def fmt(seconds):
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds} s"
    if seconds < 3600:
        return f"{seconds // 60} m"
    h, m = divmod(seconds // 60, 60)
    return f"{h} h {m:02d} m"


def exit_note(c):
    """'(failed, exit 1)' — only for commands that failed."""
    if not c["failed"]:
        return ""
    codes = ", ".join(str(x) for x in c["exit_codes"])
    if c["runs"] == 1:
        return f"(failed, exit {codes})"
    return f"({c['failed']} failed, exit {codes})"


# ---------------------------------------------------------------- small settings
SETTINGS_PATH = os.path.join(CONFIG_DIR, "settings.json")
_saving = threading.Lock()     # (the dashboard can save two things at the same moment)


def read_json(path):
    """The settings saved in a file; {} if it's missing or broken."""
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def write_json(path, data):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def load_settings():
    return read_json(SETTINGS_PATH)


def save_setting(key, value):
    with _saving:
        write_json(SETTINGS_PATH, {**load_settings(), key: value})


BROWSER_CHOICES = {"firefox": ("firefox",), "chromium": ("chromium",), "both": ("firefox", "chromium"), "none": ()}


def browser_choice():
    """Which browser extension this person wants (a key of BROWSER_CHOICES); None if they haven't said."""
    value = load_settings().get("browser")
    return value if isinstance(value, str) and value in BROWSER_CHOICES else None


# ---------------------------------------------------------------- colour theme
# Shared by the terminal views and the web dashboard. "primary" is the main colour (headings,
# bars); "secondary" is the accent (totals, outlines) and, if not chosen, a darker shade of primary.
THEME_PATH = os.path.join(CONFIG_DIR, "theme.json")
PRESETS = {
    "pink": "#ffafd7", "red": "#ff8787", "orange": "#ffaf5f", "yellow": "#ffd75f",
    "green": "#87d787", "teal": "#5fd7af", "cyan": "#5fd7ff", "blue": "#87afff",
    "purple": "#af87ff", "lavender": "#d7afff", "gray": "#bcbcbc",
}
COLOR_ALIASES = {"grey": "gray", "petal": "pink", "rose": "pink", "violet": "purple", "aqua": "cyan", "mint": "teal"}
DEFAULT_PRIMARY = PRESETS["pink"]
_theme_cache = (None, None)


def parse_color(text):
    """'blue', '#87afff', '87afff' or '#8af' -> '#87afff' (None if not a colour)."""
    if not text:
        return None
    t = str(text).strip().lower()
    t = COLOR_ALIASES.get(t, t)
    if t in PRESETS:
        return PRESETS[t]
    t = t.lstrip("#")
    if len(t) == 3:
        t = "".join(c * 2 for c in t)
    if len(t) == 6 and all(c in "0123456789abcdef" for c in t):
        return "#" + t
    return None


def rgb(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def darker(hex_color):
    """A darker, softer shade of the same hue (pink #ffafd7 -> about #d787af)."""
    r, g, b = (c / 255 for c in rgb(hex_color))
    hue, light, sat = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(hue, max(0.0, light - 0.16), sat * 0.55)
    return "#" + "".join(f"{round(c * 255):02x}" for c in (r, g, b))


def load_theme():
    """{'primary': '#rrggbb', 'secondary': '#rrggbb', 'auto': True if secondary is automatic}"""
    global _theme_cache
    try:
        st = os.stat(THEME_PATH)
        mtime = (st.st_mtime_ns, st.st_size)
    except OSError:
        mtime = None
    if _theme_cache[0] != mtime or _theme_cache[1] is None:
        data = read_json(THEME_PATH)
        primary = parse_color(data.get("primary")) or DEFAULT_PRIMARY
        secondary = parse_color(data.get("secondary"))
        _theme_cache = (mtime, {"primary": primary, "secondary": secondary or darker(primary),
                                "auto": secondary is None})
    return dict(_theme_cache[1])


def save_theme(primary, secondary=None):
    """Save colours (names or hex). secondary=None means 'a darker shade of primary'."""
    global _theme_cache
    p, s = parse_color(primary), parse_color(secondary) if secondary else None
    if not p or (secondary and not s):
        raise ValueError("not a colour: " + str(primary if not p else secondary))
    with _saving:
        write_json(THEME_PATH, {"primary": p, "secondary": s})
    _theme_cache = (None, None)   # file timestamps can be too coarse to notice a quick second save
    return load_theme()


def xterm256(hex_color):
    """Nearest colour in the 256-colour terminal palette."""
    r, g, b = rgb(hex_color)
    steps = [0, 95, 135, 175, 215, 255]
    idx = [min(range(6), key=lambda i: abs(steps[i] - c)) for c in (r, g, b)]
    cube = 16 + 36 * idx[0] + 6 * idx[1] + idx[2]
    cube_rgb = [steps[i] for i in idx]
    gray_i = max(0, min(23, round((sum((r, g, b)) / 3 - 8) / 10)))
    gray = 8 + 10 * gray_i

    def dist(c):
        return sum((x - y) ** 2 for x, y in zip(c, (r, g, b)))
    return cube if dist(cube_rgb) <= dist((gray,) * 3) else 232 + gray_i
