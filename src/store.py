"""Shared storage + reporting for screentime (used by the daemon and the CLI)."""
import datetime as dt
import os
import sqlite3

if os.name == "nt":
    DATA_DIR = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "screentime")
    CONFIG_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "screentime")
else:
    DATA_DIR = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "screentime")
    CONFIG_DIR = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "screentime")
DB_PATH = os.path.join(DATA_DIR, "screentime.db")
CONFIG_PATH = os.path.join(CONFIG_DIR, "apps.conf")

SCHEMA = """
CREATE TABLE IF NOT EXISTS intervals(
    id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL,      -- focus | audio | meeting | always | web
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
"""

RANGES = ("today", "yesterday", "week", "last-week", "month", "last-month")
TITLES = {"today": "Today", "yesterday": "Yesterday", "week": "This week", "last-week": "Last week",
          "month": "This month", "last-month": "Last month"}
SINGLE_DAY = ("today", "yesterday")
MIN_APP_SECONDS = 15   # apps and sites used for less than this in a period aren't listed (still in the total)


def connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=NORMAL")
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


def retention_cutoff(now=None):
    """Data older than the start of last month is deleted."""
    return range_bounds("last-month", now)[0]


def merge(spans):
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1]:
            if b > out[-1][1]:
                out[-1][1] = b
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


def summarize(db, name, top_commands=15, extra_intervals=(), extra_commands=()):
    """extra_intervals / extra_commands: data the daemon holds in memory and hasn't written yet,
    so live views stay current without writing to disk every second."""
    start, end, now = range_bounds(name)
    s, e = start.timestamp(), min(end, now).timestamp()
    rows = db.execute(
        "SELECT kind, name, start, end FROM intervals WHERE end > ? AND start < ?", (s, e)
    ).fetchall()

    everything, per = [], {}
    for kind, nm, a, b in list(rows) + list(extra_intervals):
        a, b = max(a, s), min(b, e)
        if b <= a:
            continue
        everything.append((a, b))
        group = "sites" if kind == "web" else "apps"
        per.setdefault((group, nm), []).append((a, b))

    merged_all = merge(everything)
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

    # Commands, grouped by identical command line.
    crows = db.execute(
        "SELECT cmd, duration, exit, start FROM commands WHERE start >= ? AND start < ?", (s, e)
    ).fetchall()
    crows += [c for c in extra_commands if s <= c[3] < e]
    groups = {}
    for cmd, dur, ex, st in crows:
        g = groups.setdefault(cmd, {"cmd": cmd, "seconds": 0.0, "runs": 0, "failed": 0, "exit_codes": set(), "last": 0})
        g["seconds"] += dur
        g["runs"] += 1
        g["last"] = max(g["last"], st)
        if ex:
            g["failed"] += 1
            g["exit_codes"].add(ex)
    top = sorted(groups.values(), key=lambda g: -g["seconds"])[:top_commands]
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
        "commands": {"count": len(crows), "total": round(sum(c[1] for c in crows)), "top": top},
    }


def reset(db, since):
    """Remove tracked time and commands from `since` (unix seconds) onwards.
    Intervals that started earlier are cut off at `since`. Caller commits."""
    n = db.execute("DELETE FROM intervals WHERE start >= ?", (since,)).rowcount
    db.execute("UPDATE intervals SET end = ? WHERE end > ?", (since, since))
    c = db.execute("DELETE FROM commands WHERE start >= ?", (since,)).rowcount
    return {"intervals": n, "commands": c}


def prune(db, before):
    """Delete everything before `before` (unix seconds): the 2-month retention. Caller commits."""
    n = db.execute("DELETE FROM intervals WHERE end <= ?", (before,)).rowcount
    db.execute("UPDATE intervals SET start = ? WHERE start < ?", (before, before))
    c = db.execute("DELETE FROM commands WHERE start < ?", (before,)).rowcount
    return {"intervals": n, "commands": c}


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
