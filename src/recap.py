"""Recaps: a week, month, half a year or year in a few numbers, compared with the one before.

Everything is worked out here from the saved history; nothing extra is stored. What kind of app
something is (coding, games, music...) comes from, in this order: what the person chose, kinds.conf,
the app's own menu entry (Linux), and otherwise "browsing" for websites and "other" for apps."""
import datetime as dt

import store

PERIODS = {"week": "Week", "month": "Month", "half": "Half a year", "year": "Year"}
KINDS = {"coding": "Coding", "games": "Games", "music": "Music", "videos": "Videos", "chatting": "Chatting",
         "browsing": "Browsing", "creating": "Creating", "work": "Work and study", "other": "Other"}
SITTING_BREAK = 300    # a pause of up to this long doesn't end a "sitting"
NIGHT_ENDS = 5         # up to 5 in the morning still belongs to the night before

# Words in the Categories= line of a Linux app's menu entry. The first one that fits decides.
MENU_KINDS = [("Game", "games"), ("WebBrowser", "browsing"), ("InstantMessaging", "chatting"), ("Chat", "chatting"),
              ("IRCClient", "chatting"), ("VideoConference", "chatting"), ("Telephony", "chatting"), ("Email", "work"),
              ("IDE", "coding"), ("Development", "coding"), ("TerminalEmulator", "coding"),
              ("AudioVideoEditing", "creating"), ("Photography", "creating"), ("2DGraphics", "creating"), ("3DGraphics", "creating"),
              ("VectorGraphics", "creating"), ("RasterGraphics", "creating"), ("Viewer", "other"), ("Music", "music"),
              ("Video", "videos"), ("TV", "videos"), ("Audio", "music"), ("AudioVideo", "videos"), ("Graphics", "creating"),
              ("Office", "work"), ("Education", "work"), ("Science", "work")]


def menu_kind(categories):
    """"Qt;KDE;Graphics;Viewer;" -> "other"; None if it says nothing useful."""
    words = set(str(categories).split(";"))
    return next((kind for word, kind in MENU_KINDS if word in words), None)


def read_kinds(path):
    """kinds.conf -> {name in lower case: kind}"""
    out, kind = {}, None
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("[") and line.endswith("]"):
                kind = line[1:-1] if line[1:-1] in KINDS else None
            elif line and not line.startswith("#") and kind:
                out[line.lower()] = kind
    return out


def chosen_kinds():
    """What the person chose themselves: {name in lower case: kind}"""
    saved = store.load_settings().get("kinds")
    return {str(k).lower(): v for k, v in saved.items() if isinstance(v, str) and v in KINDS} if isinstance(saved, dict) else {}


def choose_kind(name, kind):
    """kind None: back to Petaltime's own guess."""
    name = store.clean_text(name).lower() if isinstance(name, str) else ""
    if not name or len(name) > 200 or not (kind is None or kind in KINDS):
        raise ValueError("use a name and one of: " + ", ".join(KINDS))
    kinds = chosen_kinds()
    kinds.pop(name, None)
    if kind:
        kinds[name] = kind
    store.save_setting("kinds", kinds)


def kind_finder(builtin, menu=None, chosen=None):
    """A function (name, is it a website) -> kind."""
    menu, chosen = menu or {}, chosen or {}

    def find(name, web=False):
        name = name.lower()
        if name in chosen:
            return chosen[name]
        if web:
            parts = name.split(".")     # (mail.google.com, then google.com)
            for i in range(max(1, len(parts) - 1)):
                kind = builtin.get(".".join(parts[i:]))
                if kind:
                    return kind
            return "browsing"
        if name.startswith("steam game "):
            return "games"
        return builtin.get(name) or menu.get(name) or "other"
    return find


# ---------------------------------------------------------------- periods
def bounds(period, start):
    """(start, end) of the period that `start` is in, as datetimes at midnight."""
    day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        a = day - dt.timedelta(days=day.weekday())
        return a, a + dt.timedelta(days=7)
    if period == "month":
        a = day.replace(day=1)
        return a, (a + dt.timedelta(days=32)).replace(day=1)
    if period == "half":
        first = day.month <= 6
        return day.replace(month=1 if first else 7, day=1), dt.datetime(day.year + (not first), 7 if first else 1, 1)
    if period == "year":
        return day.replace(month=1, day=1), dt.datetime(day.year + 1, 1, 1)
    raise ValueError(f"use one of: {', '.join(PERIODS)}")


def before(period, start):
    """The same kind of period, right before the one that starts at `start`."""
    return bounds(period, start - dt.timedelta(days=1))


def periods(period, first, now):
    """Every period with something in it, newest first. first: when the history starts (unix seconds or None)."""
    out = []
    a, b = bounds(period, now)
    while first is not None and b.timestamp() > first and len(out) < 2000:
        out.append({"start": a.date().isoformat(), "end": (b - dt.timedelta(days=1)).date().isoformat(), "so_far": b > now})
        a, b = before(period, a)
    return out


def newest_finished(first, now):
    """The newest month, half year or year that's over and worth a recap (at least a week of it was tracked)."""
    best = None
    for period in ("month", "half", "year"):      # (they can end on the same day: the longest one wins)
        a, b = before(period, bounds(period, now)[0])
        if first is not None and first <= (b - dt.timedelta(days=7)).timestamp() and (best is None or b >= best[0]):
            best = (b, {"period": period, "start": a.date().isoformat()})
    return best and best[1]


# ---------------------------------------------------------------- the numbers
def tally(rows, s, e, kind_of):
    """Time between s and e (unix seconds). rows: (kind, name, start, end), without what the person left out."""
    everything, items, kinds = [], {}, {}
    for sort, name, a, b in rows:
        a, b = max(a, s), min(b, e)
        if b <= a:
            continue
        everything.append((a, b))
        if sort != "system":
            web = sort == "web"
            items.setdefault((web, name), []).append((a, b))
    length = lambda spans: sum(b - a for a, b in store.merge(spans))
    for (web, name), spans in items.items():
        kinds.setdefault(kind_of(name, web), []).extend(spans)
    return {"spans": store.merge(everything, store.SHORT_BREAK),
            "items": {key: round(length(spans)) for key, spans in items.items()},
            "kinds": {kind: round(length(spans)) for kind, spans in kinds.items()}}


def by_day_and_hour(spans):
    days, hours = {}, [0.0] * 24
    for a, b in spans:
        while a < b:
            t = dt.datetime.fromtimestamp(a)
            stop = min(b, (t.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)).timestamp())
            if stop <= a:            # (the hour that's repeated when the clocks go back)
                stop = min(b, a + 3600)
            days[t.date()] = days.get(t.date(), 0) + stop - a
            hours[t.hour] += stop - a
            a = stop
    return days, hours


def recap(db, period, start, now, kind_of, hidden=None, extra_intervals=(), extra_commands=()):
    """start: a date in the period (datetime). Times in seconds, days as "2026-11-24"."""
    a, b = bounds(period, start)
    so_far = b > now
    s, e = a.timestamp(), min(b, now).timestamp()
    pa, pb = before(period, a)
    # The one before. A period that isn't over yet is compared with the same part of the last one.
    ps, pe = pa.timestamp(), min(pb, pa + (now - a)).timestamp() if so_far else pb.timestamp()
    first = db.execute("SELECT MIN(start) FROM intervals").fetchone()[0]
    compare = first is not None and first < ps + 86400      # (only when that one was tracked from its first day)

    skip, rows = {}, []
    for row in list(db.execute("SELECT kind, name, start, end FROM intervals WHERE end > ? AND start < ?",
                               (ps if compare else s, e))) + list(extra_intervals):
        if hidden and row[0] != "system":
            if row[1] not in skip:
                skip[row[1]] = bool(hidden(row[1]))
            if skip[row[1]]:
                continue
        rows.append(row)
    now_t, old = tally(rows, s, e, kind_of), tally(rows, ps, pe, kind_of) if compare else None
    length = lambda spans: round(sum(y - x for x, y in spans))

    def ranked(web):
        out = [{"name": name, "seconds": n, "kind": kind_of(name, web), "before": old["items"].get((web, name), 0) if old else None}
               for (w, name), n in now_t["items"].items() if w == web and n >= store.MIN_APP_SECONDS]
        return sorted(out, key=lambda i: (-i["seconds"], i["name"]))

    days, hours = by_day_and_hour(now_t["spans"])
    week = [[0.0, 0] for _ in range(7)]          # Monday to Sunday: time, and how many of them there were so far
    day = a.date()
    while day <= dt.date.fromtimestamp(max(s, e - 1)):
        if first is not None and day >= dt.date.fromtimestamp(first):
            week[day.weekday()][0] += days.get(day, 0)
            week[day.weekday()][1] += 1
        day += dt.timedelta(days=1)
    sittings = store.merge(now_t["spans"], SITTING_BREAK)
    longest = max(sittings, key=lambda x: x[1] - x[0], default=None)
    latest = None                                # how late it got, the latest night: (hours after midnight, date)
    for x, y in now_t["spans"]:
        end = dt.datetime.fromtimestamp(y)
        late = end.hour * 60 + end.minute
        if 0 < late < NIGHT_ENDS * 60 and (latest is None or late > latest[0]):
            latest = (late, end)
    known = {name for (name,) in db.execute("SELECT DISTINCT name FROM intervals WHERE start < ? AND kind != 'system'", (s,))}
    tracked_before = first is not None and first < s - 7 * 86400       # (otherwise everything would be "new")
    apps, sites = ranked(False), ranked(True)

    groups, count, failed, longest_cmd = {}, 0, 0, None
    commands = db.execute("SELECT cmd, duration, exit, start FROM commands WHERE start >= ? AND start < ?", (s, e)).fetchall()
    for cmd, dur, ex, st in commands + [c for c in extra_commands if s <= c[3] < e]:
        cmd = store.clean_text(cmd)
        if not cmd:
            continue
        count, failed = count + 1, failed + bool(ex)
        groups[cmd] = groups.get(cmd, 0) + 1
        if longest_cmd is None or dur > longest_cmd[1]:
            longest_cmd = (cmd, dur, st)
    often = max(groups.items(), key=lambda g: g[1], default=None)
    date = lambda t: dt.date.fromtimestamp(t).isoformat()
    total = length(now_t["spans"])
    busiest = max(days.items(), key=lambda d: d[1], default=None)
    return {
        "period": period, "start": a.date().isoformat(), "end": (b - dt.timedelta(days=1)).date().isoformat(), "so_far": so_far,
        "total": total, "days": len(days), "average": round(total / max(1, len(days))),
        "before": {"start": pa.date().isoformat(), "total": length(old["spans"])} if old else None,
        "apps": apps, "sites": sites,
        "kinds": [{"key": key, "name": KINDS[key], "seconds": now_t["kinds"].get(key, 0),
                   "before": old["kinds"].get(key, 0) if old else None} for key in KINDS],
        "busiest": busiest and {"date": busiest[0].isoformat(), "seconds": round(busiest[1])},
        "hours": [round(h) for h in hours],
        "weekdays": [round(t / max(1, n)) for t, n in week],      # an average Monday, Tuesday...
        "longest": longest and {"date": date(longest[0]), "seconds": round(longest[1] - longest[0])},
        "latest": latest and {"date": latest[1].date().isoformat(), "time": latest[1].strftime("%H:%M")},
        "new": [i["name"] for i in apps if i["name"] not in known][:3] if tracked_before else [],
        # Commands are only kept for two months, so recaps that started before that can't have all of them
        # (unless Petaltime itself hasn't been counting for longer).
        "commands": count and {"count": count, "failed": failed, "often": {"cmd": often[0], "runs": often[1]},
                               "longest": {"cmd": longest_cmd[0], "seconds": round(longest_cmd[1], 1), "date": date(longest_cmd[2])},
                               "complete": max(s, first or s) >= store.retention_cutoff(now, store.COMMAND_MONTHS).timestamp()} or None,
    }
