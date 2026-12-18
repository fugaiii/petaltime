"""Serves the dashboard with made-up data on http://127.0.0.1:47777 (for README screenshots).
Also prints a terminal report: python3 assets/demo.py [--print RANGE COLS]
With --long there's more than a year of history, for recaps. With --live it opens the terminal's live view.
It always pretends to be the same Saturday evening, so screenshots only change when Petaltime does."""
import atexit
import datetime as dt
import os
import random
import shutil
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="petaltime-demo-")
atexit.register(shutil.rmtree, TMP, True)        # (removed again when the program ends)
os.environ["XDG_DATA_HOME"] = os.environ["XDG_CONFIG_HOME"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))
import core  # noqa: E402
import store  # noqa: E402

# Never write made-up data into a real database (this happens if something imported `store`
# before this file set the folders above).
if not os.path.realpath(store.DB_PATH).startswith(os.path.realpath(TMP) + os.sep):
    sys.exit(f"demo: refusing to write demo data to {store.DB_PATH}; run this file directly")

random.seed(7)
db = store.connect()
now = dt.datetime(2026, 11, 28, 21, 30)
real_bounds = store.range_bounds
store.range_bounds = lambda name, at=None: real_bounds(name, at or now)
apps = [("Firefox", 2.2), ("Visual Studio Code", 2.0), ("Discord", 0.8), ("Konsole", 0.7),
        ("Portal 2", 0.6), ("Zoom Workplace", 0.5), ("Files", 0.25), ("Telegram", 0.15), ("Krita", 0.4)]
sites = [("music.apple.com", 1.1), ("youtube.com", 0.7), ("twitch.tv", 0.3), ("open.spotify.com", 0.2)]
cmds = [("sudo apt upgrade", 95, 0), ("make", 40, 0), ("make", 38, 2), ("python3 train.py", 1900, 0),
        ("git push", 4, 0), ("cargo build --release", 160, 0), ("pytest", 25, 1), ("ssh pi@raspberrypi", 700, 0)]
start_day = (now.replace(day=1) - dt.timedelta(days=12)).replace(hour=0, minute=0, second=0, microsecond=0)
day = start_day
with db:
    while day.date() <= now.date():
        if random.random() < 0.85:
            t = day.replace(hour=9) + dt.timedelta(minutes=random.randint(0, 120))
            for name, hours in apps + sites:
                kind = "web" if "." in name else "focus"
                if random.random() < 0.75:
                    length = hours * random.uniform(0.4, 1.3) * 3600
                    end = min(t + dt.timedelta(seconds=length), now)
                    if end > t:
                        db.execute("INSERT INTO intervals(kind,name,start,end) VALUES (?,?,?,?)",
                                   (kind, name, t.timestamp(), end.timestamp()))
                    if kind == "focus":
                        t = end + dt.timedelta(minutes=random.randint(1, 40))
            for cmd, secs, ec in cmds:
                if random.random() < 0.5 and day + dt.timedelta(hours=20) < now:
                    db.execute("INSERT INTO commands(start,duration,exit,cwd,cmd) VALUES (?,?,?,?,?)",
                               ((day + dt.timedelta(hours=random.randint(10, 20))).timestamp(),
                                secs * random.uniform(0.7, 1.3), ec, "/home/me", cmd))
        day += dt.timedelta(days=1)


if "--long" in sys.argv:      # more than a year of history, for trying out recaps (the days above stay the same)
    rnd = random.Random(11)
    more = apps + [("Blender", 0.5), ("LibreOffice Writer", 0.6), ("Hollow Knight", 0.9), ("Steam", 0.1), ("GIMP", 0.3)]
    taste = {name: [rnd.uniform(0.2, 1.8) for _ in range(40)] for name, _ in more + sites}       # (changes every month)
    old = start_day - dt.timedelta(days=430)
    with db:
        store.save_history(db, "forever")
        while old < start_day:
            m = (old.year - 2025) * 12 + old.month
            if rnd.random() < 0.88:
                t = old.replace(hour=9) + dt.timedelta(minutes=rnd.randint(0, 150))
                for name, hours in rnd.sample(more, len(more)) + sites:
                    if rnd.random() < 0.6:
                        end = t + dt.timedelta(hours=hours * taste[name][m % 40] * rnd.uniform(0.3, 1.1))
                        db.execute("INSERT INTO intervals(kind,name,start,end) VALUES (?,?,?,?)",
                                   ("web" if "." in name else "focus", name, t.timestamp(), end.timestamp()))
                        t = t if "." in name else end + dt.timedelta(minutes=rnd.choice((1, 2, 4, 15, 50)))
            old += dt.timedelta(days=1)


class Demo(core.Platform):
    name = "demo"
    commands_supported = True

    def app_name(self, ids, pid=None):
        return ids[0]

    def app_kinds(self):
        return {"hollow knight": "games"}


def main():
    if "--print" in sys.argv:
        import petaltime_cli as cli
        i = sys.argv.index("--print")
        rng, cols = sys.argv[i + 1], int(sys.argv[i + 2])
        cli.print_report(cli.report(store.summarize(db, rng), True, cols))
        return
    core.PORT = 47777
    if "--live" in sys.argv:
        import petaltime_cli
        import petaltime_live
        petaltime_cli.API = "http://127.0.0.1:47777"
        try:
            core.start_server(core.Tracker(Demo(), store.CONFIG_PATH))
        except OSError:
            pass            # (the demo is running already: use that one)
        petaltime_live.main()
        return
    server = core.start_server(core.Tracker(Demo(), store.CONFIG_PATH))
    print("demo dashboard on http://127.0.0.1:47777", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
