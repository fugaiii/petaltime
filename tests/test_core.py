"""Tests for the platform-independent parts: storage, reports, the tracker and the web API.
Run: make test   (or: python3 -m unittest discover -s tests)"""
import atexit
import csv
import datetime as dt
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from unittest import mock

TMP = tempfile.mkdtemp(prefix="petaltime-test-")
atexit.register(shutil.rmtree, TMP, True)        # (nothing left behind in the temp folder)
os.environ["XDG_DATA_HOME"] = os.path.join(TMP, "data")
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, "config")
os.environ["LOCALAPPDATA"] = os.environ["APPDATA"] = TMP
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import core  # noqa: E402
import petaltime_cli as cli  # noqa: E402
import recap  # noqa: E402
import store  # noqa: E402
import webext  # noqa: E402

# Many tests record something "a while ago" and look for it under "today". Just after midnight that was
# yesterday, so here "today" always reaches at least two hours back.
real_bounds = store.range_bounds


def test_bounds(name, now=None):
    start, end, until = real_bounds(name, now)
    if name == "today" and now is None:
        start = min(start, until - dt.timedelta(hours=2))
    return start, end, until


test_bounds.__test__ = False
store.range_bounds = test_bounds


class FakePlatform(core.Platform):
    name = "test"
    commands_supported = True

    def __init__(self):
        self.streams = []
        self.cmd_log = os.path.join(TMP, "commands.log")

    def app_name(self, ids, pid=None):
        return ids[0].title() if ids else None

    def read_audio(self, skip=None):
        self.skipped = [s for s in self.streams if skip and skip(s[1])]
        return self.streams


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = tmp.name
        self.downloads = os.path.join(tmp.name, "Downloads")
        for name, value in (("FIREFOX_PROFILES", [os.path.join(tmp.name, "zen", "*")]),
                            ("CHROMIUM_PROFILES", [os.path.join(tmp.name, "chrome", "*")]),
                            ("downloads_dir", lambda: self.downloads),
                            ("dist_dir", lambda: os.path.join(tmp.name, "dist"))):
            patch = mock.patch.object(webext, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_signed_firefox_extension_is_up_to_date(self):
        """Changed the extension? Raise its version and run extension/sign.sh, or Firefox people keep the old one."""
        with zipfile.ZipFile(webext.signed_xpi()) as z, \
                open(os.path.join(webext.source_dir(), "manifest.firefox.json"), encoding="utf-8") as manifest:
            self.assertIn("META-INF/mozilla.rsa", z.namelist())
            self.assertEqual(json.loads(z.read("manifest.json")), json.load(manifest))
            for name in ("background.js", "icon.png"):
                with open(os.path.join(webext.source_dir(), name), "rb") as f:   # (git on Windows changes line endings)
                    self.assertEqual(z.read(name).replace(b"\r\n", b"\n"), f.read().replace(b"\r\n", b"\n"), name)

    def test_chromium_files(self):
        files = webext.chromium_files()
        self.assertEqual(set(files), {"manifest.json", "background.js", "meet.js", "icon.png"})
        self.assertEqual(json.loads(files["manifest.json"])["version"], core.VERSION)

    def test_firefox(self):
        self.assertEqual(webext.find(), "missing")
        path = webext.prepare("firefox")["firefox"]
        self.assertEqual(os.path.dirname(path), self.downloads)
        self.assertEqual(webext.find(), "downloaded")
        profile = os.path.join(self.home, "zen", "abc.default", "extensions")
        os.makedirs(profile)
        os.replace(path, os.path.join(profile, webext.ID + ".xpi"))   # added to the browser, download gone
        self.assertEqual(webext.find(), "ok")

    def test_chromium(self):
        folder = webext.prepare("chromium")["chromium"]
        profile = os.path.join(self.home, "chrome", "Default")
        os.makedirs(profile)
        for text, state in (("not json", "missing"), ("[]", "missing"), ('{"extensions": {"settings": {"a": 1}}}', "missing"),
                            (json.dumps({"extensions": {"settings": {"a": {"path": "x/1.0"}, "b": {"path": self.home}}}}), "missing"),
                            (json.dumps({"extensions": {"settings": {"a": {}, "b": {"path": folder}}}}), "ok")):
            with open(os.path.join(profile, "Preferences"), "w") as f:
                f.write(text)
            self.assertEqual(webext.find(), state, text)
        os.rename(folder, folder + "-moved")                          # the browser can't load it any more
        self.assertEqual(webext.find(), "missing")

    def test_terminal_notice(self):
        d = {**store.summarize(store.connect(), "today"), "extension": "missing"}
        for cols in (50, 80, 200):
            lines = ["".join(t for t, _ in line) for line in cli.report(d, cols=cols, sort_button=True)]
            self.assertTrue(any("get it (e)" in line for line in lines))
            self.assertTrue(all(cli.width(line) <= cols for line in lines if "extension" in line or "get it" in line))
        self.assertIn("type: petaltime browser", str(cli.report(d, cols=100)))
        self.assertNotIn("extension", str(cli.report({**d, "extension": "ok"}, cols=100)))


class StoreTests(unittest.TestCase):
    def test_short_breaks_count_in_the_total(self):
        day = store.range_bounds("yesterday")[0].timestamp()
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(store, "DB_PATH", os.path.join(folder, "t.db")):
            db = store.connect()
            h = day + 13 * 3600
            for a, b in ((day - 60, day - 5), (day + 5, day + 3600),        # a short break at midnight
                         (h - 10, h + 1000), (h + 1007, h + 3595), (h + 3605, h + 3700),
                         (h + 3731, h + 3800)):                             # 31 s: a real break
                db.execute("INSERT INTO intervals(kind, name, start, end) VALUES ('focus', 'App', ?, ?)", (a, b))
            d = store.summarize(db, "yesterday")
            db.close()
        hours = [b["seconds"] for b in d["buckets"]]
        self.assertEqual((hours[0], hours[13], hours[14]), (3600, 3600, 100 + 69))
        self.assertEqual(d["apps"][0]["seconds"], 3595 + 1010 + 2588 + 95 + 69)   # only the total joins them

    def test_fmt(self):
        self.assertEqual(store.fmt(45), "45 s")
        self.assertEqual(store.fmt(35 * 60), "35 m")
        self.assertEqual(store.fmt(2 * 3600 + 5 * 60), "2 h 05 m")

    def test_ranges(self):
        now = dt.datetime(2026, 12, 5, 15, 0)  # a Saturday
        self.assertEqual(store.range_bounds("week", now)[0], dt.datetime(2026, 11, 30))
        self.assertEqual(store.range_bounds("last-week", now)[:2], (dt.datetime(2026, 11, 23), dt.datetime(2026, 11, 30)))
        self.assertEqual(store.range_bounds("last-month", now)[:2], (dt.datetime(2026, 11, 1), dt.datetime(2026, 12, 1)))
        self.assertEqual(store.retention_cutoff(now), dt.datetime(2026, 11, 1))
        jan = dt.datetime(2027, 1, 10)
        self.assertEqual(store.range_bounds("last-month", jan)[0], dt.datetime(2026, 12, 1))

    def test_merge_counts_overlaps_once(self):
        merged = store.merge([(0, 10), (5, 15), (20, 30)])
        self.assertEqual(merged, [[0, 15], [20, 30]])
        self.assertEqual(store.overlap(merged, 0, 100), 25)

    def test_exit_note(self):
        self.assertEqual(store.exit_note({"failed": 0, "runs": 3, "exit_codes": []}), "")
        self.assertEqual(store.exit_note({"failed": 1, "runs": 1, "exit_codes": [2]}), "(failed, exit 2)")
        self.assertEqual(store.exit_note({"failed": 2, "runs": 5, "exit_codes": [1, 130]}), "(2 failed, exit 1, 130)")


class ThemeTests(unittest.TestCase):
    def tearDown(self):
        if os.path.exists(store.THEME_PATH):
            os.remove(store.THEME_PATH)

    def test_colours(self):
        self.assertEqual(store.parse_color("Blue"), "#87afff")
        self.assertEqual(store.parse_color("#8af"), "#88aaff")
        self.assertIsNone(store.parse_color("nope"))
        self.assertEqual(store.xterm256(store.PRESETS["pink"]), 218)
        self.assertEqual(store.xterm256(store.darker(store.PRESETS["pink"])), 175)  # the original look

    def test_default_save_and_auto_accent(self):
        t = store.load_theme()
        self.assertEqual((t["primary"], t["auto"]), ("#ffafd7", True))
        t = store.save_theme("green")
        self.assertEqual((t["primary"], t["secondary"], t["auto"]), ("#87d787", store.darker("#87d787"), True))
        t = store.save_theme("#112233", "purple")
        self.assertEqual((t["secondary"], t["auto"]), ("#af87ff", False))
        with self.assertRaises(ValueError):
            store.save_theme("notacolour")


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.platform = FakePlatform()
        self.tracker = core.Tracker(self.platform, store.CONFIG_PATH)
        with self.tracker.db:
            self.tracker.db.execute("DELETE FROM intervals")
            self.tracker.db.execute("DELETE FROM commands")

    def test_default_config_is_created(self):
        self.assertTrue(os.path.exists(store.CONFIG_PATH))
        with open(store.CONFIG_PATH, encoding="utf-8") as f:
            self.assertIn("system-apps.conf", f.read())       # explains where the system parts are
        self.assertTrue(self.tracker.rules.is_system("plasmashell"))

    def test_focus_idle_and_hidden(self):
        t = self.tracker
        t.set_window(["kate"], 0, False, ["kate"])
        self.assertIn(("focus", "Kate"), t.open)
        t.set_idle(True)
        self.assertNotIn(("focus", "Kate"), t.open)
        t.set_idle(False)
        t.set_window(["plasmashell"], 0, False, [])
        self.assertIsNone(t.focus)

    def test_system_parts_count_in_the_total_but_are_never_listed(self):
        t = self.tracker
        # KDE's Bluetooth wizard (window class, desktop file id) and the desktop: not apps.
        for ids in (["org.kde.bluedevilwizard", "bluedevil-wizard"], ["desktop-shell"]):
            t.set_window(ids, 0, False, [])
            self.assertIsNone(t.focus)
            self.assertIn(("system", "system"), t.open)
        t.open[("system", "system")][1] -= 600                # 10 minutes of it
        t.set_window(["org.kde.dolphin", "dolphin"], 0, False, [])
        self.assertIn(("focus", "Org.Kde.Dolphin"), t.open)
        self.assertNotIn(("system", "system"), t.open)
        t.flush()
        summary = store.summarize(t.db, "today")
        self.assertGreaterEqual(summary["total"], 599)        # it's screen time...
        self.assertNotIn("system", [a["name"].lower() for a in summary["apps"]])   # ...but not an app
        # Hidden by the person: never counts at all.
        t.rules.hidden = core.IdSet(["kate"])
        t.set_window(["kate"], 0, False, [])
        self.assertIsNone(t.focus)
        self.assertNotIn(("system", "system"), t.open)

    def test_pipewire_and_notification_helpers_make_no_app_sound(self):
        t = self.tracker
        self.platform.streams = [("1", ["pipewire", "PipeWire"], 1, True), ("2", ["paplay"], 2, True),
                                 ("3", ["easyeffects", "com.github.wwmm.easyeffects"], 3, True),
                                 ("4", ["spotify"], 4, True)]
        t.sample_audio()
        self.assertEqual({a[0] for a in t.audio_apps(time.time())}, {"Spotify"})
        # The equalizer's window still counts when you use it; only its sound doesn't.
        t.set_window(["com.github.wwmm.easyeffects"], 0, False, [])
        self.assertEqual(t.focus, "Com.Github.Wwmm.Easyeffects")

    def test_system_parts_list(self):
        linux, sound = core.system_apps("linux")
        windows, _ = core.system_apps("windows")
        for ids in (["plasmashell"], ["org.kde.plasma.emojier"], ["gcr-prompter"], ["gsd-power"],   # (gsd-*)
                    ["xdg-desktop-portal-gnome"], ["pipewire-pulse"], ["pinentry-qt"], ["nm-applet"],
                    ["org.freedesktop.impl.portal.desktop.kde"], ["Org.KDE.BlueDevilWizard"]):
            self.assertTrue(linux.matches(*ids), ids)
        # Apps people really spend time in, including the system's own: never on the list.
        for ids in (["org.kde.dolphin", "dolphin"], ["org.kde.gwenview"], ["org.kde.konsole"], ["systemsettings"],
                    ["org.kde.plasma-systemmonitor"], ["org.kde.discover"], ["org.gnome.Nautilus"],
                    ["org.gnome.Settings"], ["steam_app_400", "portal"], ["kate"], ["zen"], ["discord"],
                    ["org.gnome.Ptyxis"], ["xfce4-terminal"], ["thunar"], ["nemo"], ["caja"], ["pavucontrol"],
                    ["telegram-desktop"], ["code"], ["firefox"], ["io.elementary.files"], ["easyeffects"]):
            self.assertFalse(linux.matches(*ids), ids)
        for ids in (["explorer.exe"], ["windows-shell"], ["SearchHost.exe"], ["lockapp.exe", "lockapp"]):
            self.assertTrue(windows.matches(*ids), ids)
        for ids in (["file-explorer"], ["taskmgr.exe", "taskmgr"], ["systemsettings.exe"], ["notepad.exe"],
                    ["msedge.exe"], ["spotify.exe"]):
            self.assertFalse(windows.matches(*ids), ids)
        self.assertFalse(linux.matches("searchhost.exe"))      # (each system only gets its own list)
        self.assertTrue(sound.matches("easyeffects"))
        with open(core.resource("system-apps.conf"), encoding="utf-8") as f:
            entries = [line.strip() for line in f if line.strip() and not line.startswith(("#", "["))]
        self.assertEqual(entries, [e.lower() for e in entries])  # (lower case, as they're matched)

    def test_hidden_rules_wildcards_and_counting_a_system_part(self):
        path = os.path.join(TMP, "hidden.conf")
        with open(path, "w", encoding="utf-8") as f:
            f.write("[hidden]\nmy-launcher*\nDiscord\n-spectacle\n")
        rules = core.AppRules(path)
        rules.refresh()
        self.assertTrue(rules.is_hidden("my-launcher-beta"))
        self.assertTrue(rules.is_hidden("discord"))
        self.assertFalse(rules.is_hidden("spectacle"))
        self.assertFalse(rules.is_system("org.kde.spectacle", "spectacle"))   # counted as an app after all
        self.assertTrue(rules.is_system("org.kde.krunner"))
        self.assertTrue(rules.ignores_sound("discord"))
        self.assertTrue(rules.ignores_sound("pipewire"))
        self.assertFalse(rules.ignores_sound("spectacle"))

    def test_old_apps_conf_loses_the_copied_system_list(self):
        path = os.path.join(TMP, "old-apps.conf")
        old = ("# screentime app rules. Changes apply within a few seconds — no restart needed.\n\n[hidden]\n"
               "# Background/system stuff that never counts, even when focused or making sound.\n"
               "kded6\nplasmashell\nmy-own-thing\nxdg-desktop-portal-kde\n# my note\ntaskmgr.exe\n\n"
               "[always]\nclawd-pet = Clawd\n")
        with open(path, "w", encoding="utf-8") as f:
            f.write(old)
        rules = core.AppRules(path)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("kded6", text)
        self.assertNotIn("taskmgr.exe", text)
        self.assertNotIn("Background/system stuff", text)
        self.assertIn("system-apps.conf", text)
        self.assertIn("my-own-thing\n# my note\n\n[always]\nclawd-pet = Clawd\n", text)
        self.assertTrue(text.startswith("# screentime app rules."))
        rules.refresh()
        self.assertTrue(rules.is_hidden("my-own-thing"))
        self.assertEqual(rules.always, {"clawd-pet": "Clawd"})
        core.tidy_hidden_section(path)                       # nothing more to do the next time
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), text)
        # Saved by old Windows Notepad (not UTF-8): left alone, and its rules still work.
        with open(path, "wb") as f:
            f.write(b"# rules \x97 mine\n[hidden]\nkded6\nmy-game\n")
        rules = core.AppRules(path)
        rules.refresh()
        self.assertTrue(rules.is_hidden("my-game"))
        with open(path, "rb") as f:
            self.assertIn(b"kded6", f.read())

    def test_old_system_entries_are_tidied_once(self):
        t, now = self.tracker, time.time()
        rows = [("focus", "Add Bluetooth Device"), ("audio", "Pipewire"), ("focus", "Portal"), ("audio", "Discord"),
                ("focus", "Emoji Selector")]
        with t.db:
            for kind, name in rows:
                t.db.execute("INSERT INTO intervals(kind,name,start,end) VALUES (?,?,?,?)", (kind, name, now - 60, now))
        store.save_setting("system_apps_cleanup", 0)
        with t.db:
            t.forget_system_apps()
        left = sorted(t.db.execute("SELECT kind, name FROM intervals").fetchall())
        self.assertEqual(left, [("audio", "Discord"), ("focus", "Portal"), ("system", "system"), ("system", "system")])
        with t.db:
            t.db.execute("INSERT INTO intervals(kind,name,start,end) VALUES ('focus','Emoji Selector',?,?)", (now, now))
            t.forget_system_apps()                           # once only: later choices stay
        self.assertEqual(t.db.execute("SELECT count(*) FROM intervals WHERE name='Emoji Selector'").fetchone()[0], 1)

    def test_silent_streams_dont_count(self):
        t = self.tracker
        self.platform.streams = [("1", ["telegram-desktop"], 1, False), ("2", ["spotify"], 2, True)]
        t.sample_audio()
        apps = {a[0] for a in t.audio_apps(time.time())}
        self.assertIn("Spotify", apps)
        self.assertNotIn("Telegram-Desktop", apps)

    def test_game_sound_stops_counting_when_you_leave(self):
        t = self.tracker
        self.platform.streams = [("1", ["cs2"], 1, True), ("2", ["spotify"], 2, True),
                                 ("3", ["Discord.exe"], 3, True)]
        t.sample_audio()
        t.set_idle(True)                       # no input for 5 minutes: both still count
        self.assertIn(("audio", "Cs2"), t.open)
        left = t.away_since
        self.assertAlmostEqual(left, time.time() - core.IDLE_SECS, delta=2)
        game = t.open[("audio", "Cs2")]
        game[1] = left - 600                   # the game was playing for 10 minutes before you left
        t.flush()                              # ...and was saved, up to now
        t.away_since = left = time.time() - core.AWAY_SECS - 1   # 15 minutes without input
        game[1] = left - 600
        t.db.execute("UPDATE intervals SET start=? WHERE id=?", (game[1], game[0]))
        t.tick()
        keys = t.active_keys(time.time())
        self.assertNotIn(("audio", "Cs2"), keys)          # the game's lobby music stops counting...
        self.assertIn(("audio", "Spotify"), keys)         # ...music and calls don't
        self.assertIn(("audio", "Discord.Exe"), keys)
        t.flush()
        start, end = t.db.execute("SELECT start, end FROM intervals WHERE id=?", (game[0],)).fetchone()
        self.assertAlmostEqual(end, left, delta=1)        # trimmed back to when you left
        self.assertAlmostEqual(end - start, 600, delta=1)
        t.set_idle(False)                                 # back: counts again
        self.assertIn(("audio", "Cs2"), t.open)
        self.assertIsNone(t.away_since)

    def test_locking_stops_game_sound_at_once(self):
        t = self.tracker
        self.platform.streams = [("1", ["portal2_linux"], 1, True), ("2", ["vlc"], 2, True)]
        t.sample_audio()
        self.assertIn(("audio", "Portal2_Linux"), t.open)
        t.set_locked(True)
        self.assertNotIn(("audio", "Portal2_Linux"), t.open)
        self.assertIn(("audio", "Vlc"), t.open)
        t.set_locked(False)

    def test_listen_rules(self):
        path = os.path.join(TMP, "listen.conf")
        with open(path, "w") as f:
            f.write("[listen]\nmy-radio.exe\n-Discord\n")
        rules = core.AppRules(path)
        rules.refresh()
        self.assertTrue(rules.is_listen("MY-RADIO"))
        self.assertTrue(rules.is_listen("spotify.exe"))
        self.assertFalse(rules.is_listen("discord"))
        self.assertFalse(rules.is_listen("cs2.exe"))

    def test_only_the_biggest_bar_is_full_width(self):
        lay = cli.Layout(100)
        days = [{"name": "Mon", "seconds": 3600}, {"name": "Tue", "seconds": 7200}]
        bars = [line[1][0] for line in cli.ranked("By day", days, lay)[2:]]
        self.assertEqual(len(bars[1]), lay.bar)            # Tue, the biggest, fills the row
        self.assertLess(len(bars[0]), lay.bar * 0.6)        # Mon is about half

    def test_browser_sound_goes_to_websites_when_extension_runs(self):
        t = self.tracker
        self.platform.streams = [("1", ["firefox"], 1, True), ("2", ["chrome"], 2, True)]
        t.set_web(["music.example.com"], "firefox")
        t.sample_audio()
        keys = t.active_keys(time.time())
        self.assertIn(("web", "music.example.com"), keys)
        self.assertNotIn(("audio", "Firefox"), keys)       # covered by the extension
        self.assertIn(("audio", "Chrome"), keys)           # no extension in Chrome
        self.assertEqual([s[0] for s in self.platform.skipped], ["1"])   # Firefox wasn't listened to

    def test_summary_and_min_seconds(self):
        t = self.tracker
        now = time.time()
        t.closed = [[None, now - 600, now - 300, ("focus", "Kate")],
                    [None, now - 10, now - 5, ("focus", "Blip")],
                    [None, now - 400, now - 100, ("web", "youtube.com")]]
        t.flush()
        d = t.summary("today")
        names = [a["name"] for a in d["apps"]]
        self.assertIn("Kate", names)
        self.assertNotIn("Blip", names)                   # under 15 s
        self.assertEqual(d["sites"][0]["name"], "youtube.com")
        self.assertGreaterEqual(d["total"], 500)
        self.assertTrue(d["commands_supported"])

    def test_commands_grouped(self):
        t = self.tracker
        start = int((time.time() - 5) * 1e6)  # (Windows' clock for "now" is coarser than time.time())
        with open(self.platform.cmd_log, "w") as f:
            for ec in (0, 1, 0):
                f.write(f"{start}\t2000000\t{ec}\t/home\tmake\n")
        t.flush()
        top = t.summary("today")["commands"]["top"]
        rows = t.db.execute("SELECT * FROM commands").fetchall()
        self.assertTrue(top, f"no commands; rows in db: {rows}; range: {store.range_bounds('today')}; "
                             f"log exists: {os.path.exists(self.platform.cmd_log)}; start: {start}")
        self.assertEqual(top[0]["cmd"], "make")
        self.assertEqual(top[0]["runs"], 3)
        self.assertEqual(top[0]["exit_codes"], [1])

    def test_commands_can_be_sorted(self):
        now = time.time()
        rows = [("long", 500, 0, now - 4), ("often", 1, 0, now - 3), ("often", 1, 0, now - 2), ("new", 2, 0, now - 1)]
        with self.tracker.db:
            self.tracker.db.execute("DELETE FROM commands")
        real = store.range_bounds     # (a fixed range, so this also works just after midnight)
        store.range_bounds = lambda name: (store.dt.datetime.fromtimestamp(now - 3600).astimezone(),
                                           store.dt.datetime.fromtimestamp(now + 3600).astimezone(),
                                           store.dt.datetime.fromtimestamp(now + 1).astimezone())
        try:
            for sort, first in (("time", "long"), ("recent", "new"), ("runs", "often")):
                # top_commands=1: sorting has to happen before the list is cut
                d = store.summarize(self.tracker.db, "today", top_commands=1, extra_commands=rows, sort=sort)
                self.assertEqual(d["commands"]["top"][0]["cmd"], first)
                if sort != "recent":   # ("recent" always finishes the day)
                    self.assertEqual(len(d["commands"]["top"]), 1)
                self.assertEqual(d["commands"]["sort"], sort)
        finally:
            store.range_bounds = real

    def test_latest_commands_count_each_day_separately(self):
        noon = dt.datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
        today, before = noon.timestamp(), (noon - dt.timedelta(days=1)).timestamp()
        rows = [("ls", 1, 0, today)] + [("ls", 1, 0, before + i) for i in range(5)]
        real = store.range_bounds
        store.range_bounds = lambda name: (noon - dt.timedelta(days=3), noon + dt.timedelta(days=1),
                                           noon + dt.timedelta(days=1))
        try:
            def runs(sort):
                d = store.summarize(self.tracker.db, "week", extra_commands=rows, sort=sort)
                return [c["runs"] for c in d["commands"]["top"] if c["cmd"] == "ls"]
            self.assertEqual(runs("recent"), [1, 5])
            self.assertEqual(runs("runs"), [6])
            many = [(f"cmd {i}", 1, 0, today + i) for i in range(5)] + [("old", 1, 0, before)]
            d = store.summarize(self.tracker.db, "week", top_commands=2, extra_commands=many, sort="recent")
            self.assertEqual(len(d["commands"]["top"]), 5)   # whole days only
        finally:
            store.range_bounds = real

    def test_command_sort_is_remembered(self):
        self.assertEqual(store.command_sort(), "time")
        try:
            store.save_setting("command_sort", "runs")
            self.assertEqual(store.command_sort(), "runs")
            for bad in ("nonsense", ["runs"], None):
                store.save_setting("command_sort", bad)
                self.assertEqual(store.command_sort(), "time")
        finally:
            store.save_setting("command_sort", "time")

    def test_leftover_ingest_file_is_saved(self):
        t = self.tracker
        start = int((time.time() - 5) * 1e6)
        with open(self.platform.cmd_log + ".ingest", "w") as f:
            f.write(f"{start}\t1000000\t0\t/home\tleftover\n")
        with open(self.platform.cmd_log, "w") as f:
            f.write(f"{start}\t1000000\t0\t/home\tnew\n")
        t.flush()
        cmds = {c["cmd"] for c in t.summary("today")["commands"]["top"]}
        self.assertEqual(cmds, {"leftover", "new"})

    def test_junk_characters_are_removed_from_commands(self):
        t = self.tracker
        start = int((time.time() - 5) * 1e6)
        with open(self.platform.cmd_log, "wb") as f:
            f.write(f"{start}\t1000000\t0\t/home\t".encode() + b"ls\x1b[A \xff\x1bOB-la\x01\n")
            f.write(f"{start}\t1000000\t0\t/home\t".encode() + b"\x1b[1;5D\x07\n")
        t.flush()
        cmds = [c["cmd"] for c in t.summary("today")["commands"]["top"]]
        self.assertEqual(cmds, ["ls -la"])
        self.assertEqual(store.clean_text("echo 👩\u200d💻\u0000"), "echo 👩\u200d💻")

    def test_update_check(self):
        rel = {"tag_name": "v2.10.0", "html_url": "https://github.com/fugaiii/petaltime/releases/tag/v2.10.0"}
        # Always the newest release's page, so an old notice never leads to a version in between.
        self.assertEqual(core.newer_release(rel, "2.9.9"),
                         {"version": "2.10.0", "url": core.LATEST_URL, "current": "2.9.9"})
        self.assertIsNone(core.newer_release(rel, "2.10.0"))                       # same version
        self.assertIsNone(core.newer_release(rel, "3.0.0"))                        # older
        self.assertIsNone(core.newer_release(dict(rel, prerelease=True), "1.0"))   # test builds
        self.assertIsNone(core.newer_release({"tag_name": "nightly"}, "1.0"))
        odd = core.newer_release({"tag_name": "v9", "html_url": "javascript:alert(1)"}, "1.0")
        self.assertTrue(odd["url"].startswith("https://github.com/"))
        self.tracker.update = core.newer_release(rel, "1.0")
        self.assertEqual(self.tracker.summary("today")["update"]["version"], "2.10.0")

    def test_update_check_runs_at_start_and_retries_soon(self):
        calls, found = [], []
        real = (core.check_for_update, time.sleep)

        def check():
            calls.append(1)
            if calls.count(1) == 1:
                raise OSError("not online yet")
            return core.newer_release({"tag_name": "v99.0.0"}, "1.0")

        def sleep(secs):
            calls.append(secs)
            if len([c for c in calls if c == 1]) >= 2:
                raise StopIteration
        core.check_for_update, time.sleep = check, sleep
        try:
            core.update_loop(self.tracker, found.append)
        except StopIteration:
            pass
        finally:
            core.check_for_update, time.sleep = real
        # at start; failed -> again in 5 min; worked -> twice a day
        self.assertEqual(calls, [5, 1, core.UPDATE_RETRY, 1, core.UPDATE_EVERY])
        self.assertEqual(found[0]["version"], "99.0.0")

    def test_update_notice_talks_about_the_newest_version(self):
        found = core.newer_release({"tag_name": "v9.1.0"}, "8.0.0")
        text = core.update_text(found)
        self.assertIn("9.1.0 is the newest version", text)
        self.assertIn("you have 8.0.0", text)
        self.assertIn("Update now", core.update_text(found, "petaltime update", can_click=True))
        self.assertIn("Copy command", core.update_text(found, "sudo apt install petaltime"))

    def test_old_steam_names_get_the_game_name(self):
        class SteamPlatform(FakePlatform):
            def app_name(self, ids, pid=None):
                return {"steam_app_620": "Portal 2", "steam_app_9": "Steam game 9"}.get(ids[0], ids[0])
        now = time.time()
        with self.tracker.db:
            for name in ("Steam_app_620", "Steam game 620", "Steam_app_9", "steam_app_9", "Firefox"):
                self.tracker.db.execute("INSERT INTO intervals(kind, name, start, end) VALUES ('focus',?,?,?)",
                                        (name, now - 100, now - 50))
        t = core.Tracker(SteamPlatform(), store.CONFIG_PATH)   # fixes them when it starts
        names = sorted(r[0] for r in t.db.execute("SELECT name FROM intervals"))
        self.assertEqual(names, ["Firefox", "Portal 2", "Portal 2", "Steam game 9", "Steam game 9"])

    def test_timer_errors_dont_cancel_timers(self):
        self.assertTrue(core.safe(lambda: 1 / 0)())

    def test_reset_today(self):
        t = self.tracker
        now = time.time()
        t.closed = [[None, now - 600, now - 300, ("focus", "Kate")]]
        t.flush()
        t.reset("today")
        self.assertEqual(t.summary("today")["apps"], [])


class FlakyDB:
    """A database connection that fails at a statement containing `at`, or at the commit."""

    def __init__(self, db, at):
        self.db, self.at = db, at

    def _check(self, what):
        if self.at in what:
            raise sqlite3.OperationalError("database or disk is full")

    def execute(self, sql, *args):
        self._check(sql)
        return self.db.execute(sql, *args)

    def executemany(self, sql, *args):
        self._check(sql)
        return self.db.executemany(sql, *args)

    def commit(self):
        self._check("COMMIT")
        self.db.commit()

    def rollback(self):
        self.db.rollback()


class FailedSaveTests(unittest.TestCase):
    """Saving can fail (a full disk, a locked database...). Nothing that was counted may get lost."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()      # (its own: Windows can't delete a database that another test has open)
        self.addCleanup(folder.cleanup)
        path = mock.patch.object(store, "DB_PATH", os.path.join(folder.name, "petaltime.db"))
        path.start()
        self.addCleanup(path.stop)
        self.platform = FakePlatform()
        self.platform.cmd_log = os.path.join(folder.name, "commands.log")
        self.t = core.Tracker(self.platform, store.CONFIG_PATH)
        self.addCleanup(self.t.db.close)
        self.now = time.time()
        patch = mock.patch.object(core, "log")
        self.log = patch.start()
        self.addCleanup(patch.stop)

    def failing(self, at):
        patch = mock.patch.object(self.t, "db", FlakyDB(self.t.db, at))
        patch.start()
        return patch

    def fail_flush(self, at):
        patch = self.failing(at)
        with self.assertRaises(sqlite3.OperationalError):
            self.t.flush()
        patch.stop()

    def saved(self):
        return [(name, round(b - a)) for name, a, b in self.t.db.execute("SELECT name, start, end FROM intervals ORDER BY id")]

    def commands(self):
        return [cmd for (cmd,) in self.t.db.execute("SELECT cmd FROM commands ORDER BY id")]

    def run_command(self, cmd, code="0", start=None):
        with open(self.platform.cmd_log, "a") as f:
            f.write(f"{start or int((self.now - 5) * 1e6)}\t1000000\t{code}\t/home\t{cmd}\n")

    def test_closed_intervals_wait_for_the_next_save(self):
        for at in ("INSERT INTO intervals", "COMMIT"):
            with self.subTest(at=at):
                self.t.db.execute("DELETE FROM intervals")
                self.t.db.commit()
                self.t.closed = [[None, self.now - 600, self.now - 300, ("focus", "Kate")]]
                self.fail_flush(at)
                self.assertEqual(self.saved(), [])
                self.t.flush()
                self.t.flush()
                self.assertEqual(self.saved(), [("Kate", 300)])      # (once, not twice)

    def test_open_interval_gets_no_row_id_from_a_failed_save(self):
        """It used to keep the id of a row that was never saved: the rest of its time got lost, or went to another app."""
        game = [None, self.now - 3600, self.now, ("focus", "Game")]
        self.t.open = {game[3]: game}
        self.fail_flush("COMMIT")
        self.assertIsNone(game[0])
        self.t.open = {("focus", "Mail"): [None, self.now - 60, self.now - 30, ("focus", "Mail")]}
        self.t.flush()
        self.t.open[game[3]] = game
        game[2] += 100
        self.t.flush()
        self.assertEqual(sorted(self.saved()), [("Game", 3700), ("Mail", 30)])

    def test_commands_wait_for_the_next_save(self):
        self.run_command("make")
        self.t.closed = [[None, self.now - 600, self.now - 300, ("focus", "Kate")]]
        self.fail_flush("INSERT INTO commands")
        self.assertEqual(self.saved(), [("Kate", 300)])              # (the apps don't have to wait for them)
        self.run_command("make install")
        shown = {c["cmd"] for c in self.t.summary("today")["commands"]["top"]}
        self.assertEqual(shown, {"make", "make install"})            # still in the reports meanwhile
        self.fail_flush("INSERT INTO commands")                      # (and a second failure doesn't overwrite the first)
        self.t.flush()
        self.assertEqual(self.commands(), ["make", "make install"])

    def test_commands_are_not_saved_twice(self):
        """Stopped after saving, before the file was deleted."""
        self.run_command("make")
        with mock.patch.object(core.os, "unlink", side_effect=PermissionError), self.assertRaises(PermissionError):
            self.t.flush()
        self.t.flush()
        self.assertEqual(self.commands(), ["make"])

    def test_failed_cleanup_loses_nothing(self):
        self.t.closed = [[None, self.now - 600, self.now - 300, ("focus", "Kate")]]
        self.fail_flush("DELETE FROM intervals")
        self.assertEqual(self.saved(), [("Kate", 300)])

    def test_sound_is_trimmed_later(self):
        self.t.db.execute("INSERT INTO intervals(kind, name, start, end) VALUES ('audio', 'Game', ?, ?)", (self.now - 3000, self.now - 1))
        self.t.db.commit()
        self.t.quiet_apps, self.t.idle, self.t.away_since = {"Game"}, True, self.now - 2000
        patch = self.failing("UPDATE intervals")
        self.t.tick()                # (mustn't raise: counting goes on)
        patch.stop()
        self.t.set_idle(False)       # you're back before it could be saved
        self.t.flush()
        self.assertEqual(self.saved(), [("Game", 1000)])

    def test_one_bad_value_doesnt_stop_everything(self):
        self.t.set_web(["\ud800.com"])
        self.assertEqual(self.t.web["firefox"][0], {"?.com"})
        self.run_command("exit code", code="9" * 30)
        self.run_command("start", start="9" * 400)
        self.run_command("start", start="9" * 40)
        self.run_command("fine")
        self.t.closed = [[None, self.now - 600, self.now - 300, ("focus", name)] for name in ("\ud800", "Kate")]
        self.t.flush()
        self.assertEqual(self.saved(), [("Kate", 300)])
        self.assertEqual(self.commands(), ["fine"])
        self.assertEqual(self.t.closed, [])
        self.t.export("csv", commands=True)

    def test_deleted_by_someone_else(self):
        """The terminal deletes time itself if the tracker doesn't answer: the tracker then counts on from there."""
        iv = [None, self.now - 600, self.now - 60, ("focus", "Kate")]
        self.t.open = {iv[3]: iv}
        self.t.flush()
        self.t.db.execute("DELETE FROM intervals")
        self.t.db.commit()
        self.t.flush()
        iv[2] = self.now
        self.t.flush()
        self.assertEqual(self.saved(), [("Kate", 60)])

    def test_clock_set_back(self):
        self.t.focus = "Kate"
        with mock.patch.object(core.time, "time", return_value=self.now):
            self.t.tick()
        self.t.open[("focus", "Kate")][1] -= 3000
        self.t.flush()
        for later in (0, 10):
            with mock.patch.object(core.time, "time", return_value=self.now - 7200 + later):
                self.t.tick()
                self.t.flush()
        self.assertEqual(self.saved(), [("Kate", 3000), ("Kate", 10)])

    def test_wrong_date_at_start_deletes_nothing(self):
        self.t.closed = [[None, self.now - 600, self.now - 300, ("focus", "Kate")]]
        self.t.flush()
        t = core.Tracker(self.platform, store.CONFIG_PATH)
        self.addCleanup(t.db.close)
        later = self.now + 400 * 86400
        cutoffs = (later - 60 * 86400, later - 60 * 86400)
        with mock.patch.object(core.time, "time", return_value=later), \
                mock.patch.object(core.store, "history_cutoffs", return_value=cutoffs):
            t.flush()
            self.assertEqual(self.saved(), [("Kate", 300)])
            t.started -= 2 * 86400       # still the same date two days later: then it's true
            t.last_prune = 0
            t.flush()
            self.assertEqual(self.saved(), [])

    def test_the_web_page_hears_about_it(self):
        patch = self.failing("COMMIT")
        self.addCleanup(patch.stop)
        server = core.ThreadingHTTPServer(("127.0.0.1", 0), core.make_handler(self.t))
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        req = urllib.request.Request(f"http://127.0.0.1:{server.server_port}/api/flush", data=b"",
                                     headers={"X-Screentime": "1", "Host": f"127.0.0.1:{core.PORT}"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        self.assertEqual(e.exception.code, 500)
        e.exception.close()


    # --- a full disk when Petaltime starts: it can't even open its database
    def test_starting_when_the_database_cant_be_opened(self):
        self.t.closed = [[None, self.now - 7200, self.now - 3600, ("focus", "Kate")]]
        self.t.flush()
        self.t.db.close()
        for readable in (True, False):
            with self.subTest(readable=readable):
                real_connect, stand_in = store.connect, store.stand_in
                full = sqlite3.OperationalError("database or disk is full")
                with mock.patch.object(store, "connect", side_effect=full), \
                        mock.patch.object(store, "stand_in", side_effect=lambda: stand_in() if readable else (stand_in() and None) or
                                          (lambda db: (db.executescript(store.SCHEMA), (db, False))[1])(sqlite3.connect(":memory:", check_same_thread=False))):
                    t = core.Tracker(self.platform, store.CONFIG_PATH)
                    self.assertFalse(t.real)
                    t.closed = [[None, self.now - 600, self.now - 300, ("focus", "Mail")]]
                    apps = {a["name"] for a in t.summary("today")["apps"]}
                    self.assertEqual(apps, {"Kate", "Mail"} if readable else {"Mail"})     # (the history too, if it can be read)
                    self.assertIn("the disk is full", t.cant_save())
                    self.assertEqual("still there" in t.cant_save(), not readable)
                    t.recap("week", dt.datetime.now())
                    with self.assertRaises(sqlite3.Error):
                        t.flush()               # (still full: nothing is lost)
                    self.assertEqual(len(t.closed), 1)
                # There's room again.
                self.assertIs(store.connect, real_connect)
                t.flush()
                self.assertTrue(t.real)
                self.assertIsNone(t.cant_save())
                self.assertEqual(sorted(n for n, _ in self.saved_of(t)), ["Kate", "Mail"])
                t.db.execute("DELETE FROM intervals WHERE name = 'Mail'")
                t.db.commit()
                t.db.close()

    def saved_of(self, t):
        return [(name, round(b - a)) for name, a, b in t.db.execute("SELECT name, start, end FROM intervals ORDER BY id")]

    # --- the note while saving fails
    def test_note_while_saving_fails(self):
        self.assertIsNone(self.t.cant_save())
        self.fail_flush("COMMIT")
        note = self.t.cant_save()
        self.assertIn("can't save right now: the disk is full", note)
        self.assertIn("Your time since", note)
        self.assertEqual(self.t.summary("today")["cant_save"], note)
        self.assertEqual(self.t.status()["cant_save"], note)
        self.t.flush()
        self.assertIsNone(self.t.cant_save())

    def test_reasons_are_for_people(self):
        for error, why in (("database or disk is full", "the disk is full"), ("database is locked", "another program is using its database"),
                           ("attempt to write a readonly database", "it isn't allowed to write to its folder"),
                           ("database disk image is malformed", "its database is damaged"), ("something new", "something new")):
            with mock.patch.object(core.shutil, "disk_usage", return_value=mock.Mock(free=10 ** 10)):
                self.assertIn(why, core.save_problem(sqlite3.OperationalError(error))[0])
        with mock.patch.object(core.shutil, "disk_usage", return_value=mock.Mock(free=0)):     # (a full disk isn't always called that)
            self.assertEqual(core.save_problem(sqlite3.OperationalError("disk I/O error"))[0], "the disk is full")

    def test_note_in_the_terminal(self):
        if live is None:
            self.skipTest("no curses here")
        self.fail_flush("COMMIT")
        scr = mock.Mock()
        scr.getmaxyx.return_value = (30, 80)
        view = live.Live(scr)
        view.cant_save = self.t.cant_save()
        foot = view.footer(80, 10)
        self.assertGreater(view.alert, 1)
        self.assertEqual(" ".join(" ".join(foot[:view.alert]).split()), "! " + self.t.cant_save())      # (all of it)
        self.assertTrue(all(cli.width(line) < 80 for line in foot))
        scr.getmaxyx.return_value = (10, 60)
        view.footer(60, 10)
        self.assertEqual(view.alert, 1)
        view.cant_save = None
        view.footer(60, 10)
        self.assertEqual(view.alert, 0)

    def test_start_of_the_history_is_looked_up_once(self):
        self.t.closed = [[None, self.now - 600, self.now - 300, ("focus", "Kate")]]
        self.t.flush()
        self.assertEqual(self.t._first(), self.now - 600)
        with mock.patch.object(self.t, "db", None):
            self.assertEqual(self.t._first(), self.now - 600)
        self.t.reset("today")
        self.assertIsNone(self.t._first())

    def test_logged_out(self):
        self.t.set_window(["kate"])
        self.t.set_locked(True)
        self.t.desktop_gone()
        self.assertEqual((self.t.focus, self.t.locked, self.t.idle, self.t.open), (None, False, False, {}))
        self.t.set_window(["kate"])              # (logged in again, the same window)
        self.assertEqual(self.t.focus, "Kate")


class SmallThingsTests(unittest.TestCase):
    def test_log_on_a_full_disk(self):
        """On Windows this stopped the tracking for good: the message about the full disk didn't fit on it."""
        full = mock.Mock()
        full.write.side_effect = full.flush.side_effect = OSError(28, "No space left on device")
        with mock.patch.object(core, "_log_file", full):
            core.log("hello")
            self.assertTrue(core.safe(lambda: 1 / 0)())
        with mock.patch.object(core, "_log_file", None), mock.patch.object(core.sys, "stderr", full):
            core.log("hello")

    def test_without_curses_there_is_still_a_report(self):
        """openSUSE's Python comes without it: `petaltime` crashed."""
        out = io.StringIO()
        out.isatty = lambda: True
        without = {name: module for name, module in sys.modules.items() if name != "petaltime_live"}
        with mock.patch.dict(sys.modules, {**without, "curses": None}, clear=True), mock.patch.object(sys, "argv", ["petaltime"]), \
                mock.patch.object(sys, "stdin", mock.Mock(isatty=lambda: True)), mock.patch.object(sys, "stdout", out), \
                mock.patch.object(cli, "needs_setup", return_value=False), mock.patch.object(cli, "API", "http://127.0.0.1:9"):
            cli.main()
        self.assertIn("curses module", out.getvalue())
        self.assertIn("Today", out.getvalue())

    def test_settings_saved_at_the_same_moment(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(store, "SETTINGS_PATH", os.path.join(folder, "settings.json")):
            def save(n):
                for i in range(20):
                    store.save_setting(f"{n} {i}", i)
            threads = [threading.Thread(target=save, args=(n,)) for n in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(len(store.load_settings()), 80)
            store.save_setting("kinds", {"krita": ["odd"], "kate": "coding"})
            self.assertEqual(recap.chosen_kinds(), {"kate": "coding"})

    @unittest.skipIf(os.name == "nt", "Windows has no such permissions")
    def test_nobody_else_can_look(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "petaltime")
            os.mkdir(path)
            os.chmod(path, 0o755)
            store.private_folder(path)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o700)

    def test_tracker_that_says_no_or_nothing(self):
        answers = {"code": 500}

        class Handler(core.BaseHTTPRequestHandler):
            def do_POST(self):
                if answers["code"]:
                    body = b'{"error": "Petaltime couldn\'t save that: the disk is full"}'
                    self.send_response(answers["code"])
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    answers["wait"].wait(5)

            def log_message(self, *args):
                pass

        server = core.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with mock.patch.object(cli, "API", f"http://127.0.0.1:{server.server_port}"):
            out = cli.change_apps("hide", "Discord")
            self.assertFalse(out["ok"])
            self.assertIn("the disk is full", out["message"])
            # It's running but slow: the saved data mustn't be changed behind its back.
            answers.update(code=None, wait=threading.Event())
            with self.assertRaises(cli.Problem):
                cli.ask_tracker("/api/reset?range=today", {}, timeout=.2)
            answers["wait"].set()


try:
    import petaltimed
except (ImportError, SystemExit):
    petaltimed = None


@unittest.skipUnless(petaltimed, "needs the Linux tracker's modules")
class IdleHelperTests(unittest.TestCase):
    def idle_after(self, script):
        with tempfile.TemporaryDirectory() as folder:
            helper = os.path.join(folder, "helper")
            with open(helper, "w") as f:
                f.write("#!/bin/sh\n" + script)
            os.chmod(helper, 0o755)
            tracker, loop = mock.Mock(), petaltimed.GLib.MainLoop()
            with mock.patch.object(petaltimed, "IDLE_BIN", helper), mock.patch.object(petaltimed, "log"):
                watch = petaltimed.WaylandIdle(tracker)
                petaltimed.GLib.timeout_add(500, loop.quit)
                loop.run()
                watch.proc.kill()
                watch.proc.wait()
            return [c.args[0] for c in tracker.set_idle.call_args_list]

    def test_two_lines_at_once(self):
        self.assertEqual(self.idle_after("printf 'idle\\nactive\\n'; exec sleep 3"), [True, False])

    def test_half_a_line(self):
        self.assertEqual(self.idle_after("printf 'id'; sleep .1; printf 'le\\n'; exec sleep 3"), [True])

    def test_helper_stops_while_idle(self):
        self.assertEqual(self.idle_after("echo idle"), [True, False])


class PackageTests(unittest.TestCase):
    """Installed with a package manager (.deb/.rpm/.apk/AUR): see `make install` and packaging/."""

    def make_app(self, kind=None, version=core.VERSION):
        app = tempfile.mkdtemp(dir=TMP)
        os.makedirs(os.path.join(app, "src"))
        with open(os.path.join(app, "src", "core.py"), "w") as f:
            f.write(f'"""Petaltime"""\nVERSION = "{version}"\n')
        if kind is not None:
            with open(os.path.join(app, ".packaged"), "w") as f:
                f.write(kind + "\n")
        return app

    def test_packaged_or_not(self):
        self.assertEqual(core.packaged(self.make_app()), "")             # git install
        self.assertEqual(core.packaged(self.make_app("rpm")), "rpm")
        self.assertEqual(core.packaged(self.make_app("something")), "deb")
        self.assertEqual(core.packaged(), "")                            # (this checkout)

    def test_how_to_update(self):
        self.assertEqual(core.update_command(self.make_app()), "petaltime update")
        self.assertEqual(core.package_update_how(self.make_app()), "")
        for kind, word in [("deb", "apt"), ("rpm", "petaltime"), ("apk", "apk"), ("arch", "yay")]:
            app = self.make_app(kind)
            self.assertIn(word, core.update_command(app))
            self.assertIn("petaltime", core.update_command(app))   # just Petaltime, to the newest version
            self.assertIn(core.update_command(app), core.package_update_how(app))

    def test_changelog_has_this_version(self):
        """Release pages start with what's new, taken from CHANGELOG.md."""
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "CHANGELOG.md"), encoding="utf-8") as f:
            parts = f.read().split("\n## ")
        self.assertTrue(parts[1].startswith(core.VERSION + "\n"), f"add a '## {core.VERSION}' part at the top of CHANGELOG.md")
        self.assertIn("\n- ", parts[1])

    def test_browser_choice(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"PATH": folder}), \
                mock.patch.object(cli, "give_extensions") as give, mock.patch.object(cli.sys, "stdin") as stdin, \
                mock.patch("builtins.print"):
            listdir = os.listdir
            stdin.isatty.return_value = True
            with open(os.path.join(folder, "brave-browser"), "w"), \
                    mock.patch.object(cli.os, "listdir", lambda p: listdir(p) if p == folder else []):
                self.assertEqual(cli.installed_browsers(), "chromium")
                for typed, choice in ((["1"], "firefox"), ([""], "chromium"), (["9", "both"], "both"), (["4"], "none")):
                    with mock.patch("builtins.input", side_effect=typed):
                        cli.browser([])
                    self.assertEqual(store.browser_choice(), choice)
                    give.assert_called_with(choice)
                with mock.patch("builtins.input", side_effect=EOFError):   # skipped: the old choice stays
                    cli.browser(["--window"])
                self.assertEqual(store.browser_choice(), "none")
            with self.assertRaises(SystemExit):
                cli.browser(["netscape"])

    @unittest.skipIf(os.name == "nt", "the release is put together on Linux")
    def test_release_file_names(self):
        """Discover shows a downloaded package by its file name up to the first dot."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        folder = tempfile.mkdtemp(dir=TMP)
        for name in ("petaltime_3.4.10-1_amd64.deb", "petaltime_3.4.10-1_arm64.deb", "petaltime-3.4.10-1.x86_64.rpm",
                     "petaltime-3.4.10-1.aarch64.rpm", "petaltime_3.4.10-r1_x86_64.apk", "petaltime_3.4.10-r1_aarch64.apk",
                     "petaltime_3.4.10-1_i386.deb", "petaltime_3.4.10-r1_x86.apk"):
            open(os.path.join(folder, name), "w").close()
        for _ in range(2):   # (running it again changes nothing)
            subprocess.run(["bash", os.path.join(root, "packaging", "release-names.sh"), folder, "3.4.10"],
                           check=True, stdout=subprocess.DEVNULL)
            self.assertEqual(sorted(os.listdir(folder)), [f"petaltime_v3-4-10-by-fugaiii.{arch}.{kind}"
                                                          for arch in ("amd64", "arm64", "i386") for kind in ("apk", "deb", "rpm")
                                                          if (arch, kind) != ("i386", "rpm")])
        self.assertEqual({n.split(".")[0] for n in os.listdir(folder)}, {"petaltime_v3-4-10-by-fugaiii"})

    def test_version_on_disk_notices_upgrades_and_removal(self):
        self.assertEqual(core.version_on_disk(self.make_app(version=core.VERSION)), core.VERSION)
        self.assertEqual(core.version_on_disk(self.make_app(version="99.0.0")), "99.0.0")
        self.assertIsNone(core.version_on_disk(os.path.join(TMP, "no-such-app")))
        self.assertEqual(core.version_on_disk(), core.VERSION)

    def test_update_command_points_to_the_package_manager(self):
        import contextlib
        import io
        old, old_copy = cli.ROOT, core.copy_to_clipboard
        cli.ROOT = self.make_app("deb")
        copied = []
        try:
            core.copy_to_clipboard = lambda text: copied.append(text) or True
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                cli.update([])          # must not try git or the installer
        finally:
            cli.ROOT, core.copy_to_clipboard = old, old_copy
        self.assertIn("installed as a package", out.getvalue())
        self.assertEqual(copied, ["sudo apt update && sudo apt install --only-upgrade petaltime"])
        self.assertIn(copied[0], out.getvalue())
        self.assertIn("It's copied for you", out.getvalue())

    def test_needs_setup_once_per_version(self):
        old, old_is_root = cli.ROOT, cli.is_root
        marker = os.path.join(store.CONFIG_DIR, ".setup-version")
        try:
            cli.is_root = lambda: False     # (CI containers run as root, where setup is never offered)
            cli.ROOT = self.make_app()
            self.assertFalse(cli.needs_setup())                   # git installs run install.sh themselves
            cli.ROOT = self.make_app("deb")
            if os.path.exists(marker):
                os.unlink(marker)
            self.assertTrue(cli.needs_setup())
            os.makedirs(store.CONFIG_DIR, exist_ok=True)
            with open(marker, "w") as f:
                f.write("1.0.0\n")
            self.assertTrue(cli.needs_setup())                    # set up by an older version
            with open(marker, "w") as f:
                f.write(core.VERSION + "\n")
            self.assertFalse(cli.needs_setup())
            cli.is_root = lambda: True
            os.unlink(marker)
            self.assertFalse(cli.needs_setup())                   # never for root (sudo petaltime ...)
        finally:
            cli.ROOT, cli.is_root = old, old_is_root
            if os.path.exists(marker):
                os.unlink(marker)

    def test_tracker_restarts_only_after_seeing_a_change_twice(self):
        try:
            import petaltimed
        except (ImportError, SystemExit) as e:   # (it exits when dbus or gi are missing)
            self.skipTest(f"needs the Linux tracker's modules ({e})")
        tracker = core.Tracker(FakePlatform(), os.path.join(TMP, "pkg-apps.conf"))
        quit_calls, execs = [], []
        watch = petaltimed.PackageWatch(tracker, lambda: quit_calls.append(1))
        real_disk, real_exec = core.version_on_disk, os.execv
        try:
            os.execv = lambda *a: execs.append(a)
            petaltimed.own_children = lambda: []
            core.version_on_disk = lambda app_dir=None: core.VERSION
            self.assertTrue(watch.check())
            core.version_on_disk = lambda app_dir=None: "99.0.0"
            watch.check()
            self.assertEqual(execs, [])                     # maybe mid-upgrade: wait
            watch.check()
            self.assertEqual(len(execs), 1)                 # same new version again: restart into it
            with open(petaltimed.UPDATED_MARKER) as f:
                self.assertEqual(f.read(), core.VERSION)    # so the new one says "Petaltime updated"
            os.unlink(petaltimed.UPDATED_MARKER)
            core.version_on_disk = lambda app_dir=None: None
            watch.check()
            self.assertEqual(quit_calls, [])
            watch.check()
            self.assertEqual(quit_calls, [1])               # uninstalled: stop
        finally:
            core.version_on_disk, os.execv = real_disk, real_exec


class SteamTests(unittest.TestCase):
    """Steam games are named from Steam's own files, never shown as "Steam_app_<id>"."""

    def make_steam(self):
        root = tempfile.mkdtemp(dir=TMP)
        other = tempfile.mkdtemp(dir=TMP)          # a second Steam library (another drive)
        for lib, appid, name in ((root, "620", "Portal 2"), (other, "400", 'The "Portal"')):
            os.makedirs(os.path.join(lib, "steamapps"), exist_ok=True)
            with open(os.path.join(lib, "steamapps", f"appmanifest_{appid}.acf"), "w") as f:
                f.write('"AppState"\n{\n\t"appid"\t\t"%s"\n\t"name"\t\t"%s"\n'
                        '\t"UserConfig"\n\t{\n\t\t"language"\t\t"english"\n\t}\n}\n'
                        % (appid, name.replace('"', '\\"')))
        with open(os.path.join(root, "steamapps", "libraryfolders.vdf"), "w") as f:
            f.write('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n'
                    '\t"1"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n' % (root, other))
        return core.SteamGames(roots=[root]), root

    def test_ids(self):
        self.assertEqual(core.steam_app_id("steam_app_620"), "620")
        self.assertEqual(core.steam_app_id("Steam_App_620"), "620")
        self.assertEqual(core.steam_app_id("Steam game 620"), "620")
        self.assertIsNone(core.steam_app_id("steam_app_0"))
        self.assertIsNone(core.steam_app_id("steam"))
        self.assertIsNone(core.steam_app_id(None))

    def test_names_from_steam_libraries(self):
        steam, root = self.make_steam()
        self.assertEqual(steam.name("steam_app_620"), "Portal 2")
        self.assertEqual(steam.name("Steam_app_400"), 'The "Portal"')        # from the second library
        self.assertEqual(steam.name("steam_app_12345"), "Steam game 12345")  # not installed
        self.assertIsNone(steam.name("firefox"))
        # A game installed later is found (after the next look at the library).
        with open(os.path.join(root, "steamapps", "appmanifest_12345.acf"), "w") as f:
            f.write('"AppState"\n{\n\t"appid"\t\t"12345"\n\t"name"\t\t"Celeste"\n}\n')
        os.utime(os.path.join(root, "steamapps"), (time.time() + 5, time.time() + 5))
        steam.checked = 0
        self.assertEqual(steam.name("steam_app_12345"), "Celeste")
        self.assertIsNone(core.SteamGames(roots=[os.path.join(TMP, "no-steam")]).name("x"))
        self.assertEqual(core.SteamGames(roots=[]).name("steam_app_7"), "Steam game 7")

    def test_linux_tracker_finds_system_parts(self):
        try:
            import petaltimed
        except (ImportError, SystemExit) as e:   # (it exits when dbus or gi are missing)
            self.skipTest(f"needs the Linux tracker's modules ({e})")
        names = petaltimed.Names(steam=core.SteamGames(roots=[]))
        names.app_dirs = []
        names.idx = {"systemsettings": "System Settings"}
        names._maybe_rebuild = lambda: None
        self.assertEqual(names.lookup("kcm_kscreen", "kcmshell6"), "System Settings")   # one settings page
        self.assertEqual(names.lookup("org.kde.kcmshell6"), "System Settings")
        self.assertEqual(names.lookup("kcm_kscreen.desktop"), "System Settings")
        # Sound: loopbacks and filters only pass sound along; notification dings aren't listening.
        dump = [{"type": "PipeWire:Interface:Client", "id": 5, "info": {"props": {"application.name": "Zen"}}}]
        for serial, props in ((1, {"application.process.binary": "zen", "client.id": 5}),
                              (2, {"application.process.binary": "pipewire", "node.link-group": "loopback-1-2"}),
                              (3, {"application.process.binary": "dolphin", "media.role": "event"})):
            dump.append({"type": "PipeWire:Interface:Node", "info": {"state": "running", "props": {
                "media.class": "Stream/Output/Audio", "object.serial": serial, **props}}})
        with mock.patch.object(petaltimed, "run_json", return_value=dump):
            audio = petaltimed.Audio()
            self.assertEqual([s[0] for s in audio._pipewire()], [1])
        pactl = ("Sink Input #7\n\tOwner Module: n/a\n\tCorked: no\n\tProperties:\n\t\tapplication.name = \"VLC\"\n"
                 "Sink Input #8\n\tOwner Module: 25\n\tCorked: no\n\tProperties:\n\t\tapplication.name = \"Loopback\"\n"
                 "Sink Input #9\n\tOwner Module: n/a\n\tCorked: no\n\tProperties:\n\t\tmedia.role = \"event\"\n")
        with mock.patch.object(petaltimed.subprocess, "run",
                               return_value=subprocess.CompletedProcess([], 0, pactl.encode(), b"")):
            self.assertEqual([s[0] for s in audio._pulse()], ["7"])

        # X11: the desktop, panels and docks are reported as "desktop-shell", whatever program draws them.
        class FakeX:
            root = 1
            props = {(1, "_NET_ACTIVE_WINDOW"): [10], (1, "_NET_CLIENT_LIST"): [10, 11],
                     (10, "WM_CLASS"): b"desktop_window\0Caja\0", (10, "_NET_WM_WINDOW_TYPE"): [101],
                     (11, "WM_CLASS"): b"caja\0Caja\0", (11, "_NET_WM_PID"): [42]}

            def atom(self, name):
                return {"_NET_WM_WINDOW_TYPE_DESKTOP": 101, "_NET_WM_STATE_HIDDEN": 200}.get(name, 999)

            def prop(self, win, name):
                return self.props.get((win, name))

            def text(self, win, name):
                return ""
        x = FakeX()
        focus = petaltimed.X11Focus(x)
        self.assertEqual(focus.poll()[:2], (["desktop-shell"], 0))
        x.props[(1, "_NET_ACTIVE_WINDOW")] = [11]
        self.assertEqual(focus.poll()[:2], (["Caja", "caja"], 42))     # a file manager window: an app

    def test_linux_tracker_never_shows_steam_app(self):
        try:
            import petaltimed
        except (ImportError, SystemExit) as e:   # (it exits when dbus or gi are missing)
            self.skipTest(f"needs the Linux tracker's modules ({e})")
        steam, _ = self.make_steam()
        names = petaltimed.Names(steam=steam)
        names.app_dirs = []
        self.assertEqual(names.lookup("steam_app_620"), "Portal 2")
        self.assertEqual(names.lookup(None, "steam_app_999"), "Steam game 999")
        self.assertEqual(names.lookup("steam_app_999", "Steam_app_999"), "Steam game 999")
        self.assertEqual(names.lookup("org.kde.konsole"), "Konsole")   # everything else as before


class ReportTests(unittest.TestCase):
    def sample(self, rng):
        start, end, now = store.range_bounds(rng)
        buckets = [{"label": label, "seconds": 3600 * 4 + 40 * 60 if a <= now else 0, "future": a > now}
                   for label, a, b in store.buckets_for(rng, start, end)]
        return {"range": rng, "title": store.TITLES[rng], "start": start.isoformat(), "now": now.isoformat(),
                "total": 50000, "buckets": buckets, "apps": [{"name": "Kate", "seconds": 4000}],
                "sites": [], "commands": {"count": 0, "total": 0, "top": []}}

    def test_every_range_renders_at_many_widths(self):
        for rng in store.RANGES:
            for cols in (50, 80, 120, 200):
                lines = cli.report(self.sample(rng), True, cols)
                for line in lines:
                    text = "".join(t for t, _ in line)
                    self.assertLessEqual(cli.width(text.rstrip()), max(cols, 50), (rng, cols, text))

    def test_sorted_commands_fit_the_window(self):
        for sort in store.COMMAND_SORTS:
            for rng in ("today", "month"):
                d = self.sample(rng)
                d["commands"] = {"count": 12, "total": 900, "sort": sort, "top": [
                    {"cmd": "x" * 300, "seconds": 900, "runs": 12, "failed": 0, "exit_codes": [], "last": time.time()}]}
                for cols in (80, 120):
                    lines = cli.report(d, True, cols, sort_button=True)
                    for line in lines:
                        self.assertLessEqual(cli.width("".join(t for t, _ in line).rstrip()), cols)
                    on = [t.strip() for line in lines for t, style in line if style == "sort_on"]
                    self.assertEqual(on, [store.COMMAND_SORTS[sort][0]])

    def test_latest_commands_get_a_column_per_day(self):
        noon = dt.datetime(2026, 12, 6, 12, 0)
        d = self.sample("week")
        d["commands"] = {"count": 12, "total": 12, "sort": "recent", "top": [
            {"cmd": cmd, "seconds": 73000, "runs": 12, "failed": 3, "exit_codes": [1, 127],
             "last": (noon - dt.timedelta(days=day, hours=h)).timestamp()}
            for day in range(4) for h, cmd in enumerate(("ls", "x" * 300, "日本" * 60))]}
        dates = [f"{noon - dt.timedelta(days=i):%a %d %b}" for i in range(4)]
        for cols, per_row in ((50, 1), (97, 1), (120, 2), (180, 3), (240, 4), (400, 4)):
            lines = ["".join(t for t, _ in line) for line in cli.report(d, True, cols, sort_button=True)]
            for line in lines:
                self.assertLessEqual(cli.width(line), cols)
            heads = [line for line in lines if any(x in line for x in dates)]
            self.assertEqual([sum(x in line for x in dates) for line in heads],
                             [len(dates[i: i + per_row]) for i in range(0, 4, per_row)], cols)
            if per_row == 1:   # centred in the window, two empty lines before the next day
                left = heads[0].index(dates[0])
                self.assertLessEqual(abs(left - (cols - left - len(dates[0]))), 2)
                i = lines.index(heads[1])
                self.assertEqual([x.strip() for x in lines[i - 2: i]], ["", ""])
                self.assertTrue(lines[i - 3].strip())

    def test_a_long_day_leaves_no_gap_beside_it(self):
        """Commands by date: each day goes into the shortest column, so the short days fill the space
        next to a long one instead of starting a new row below it."""
        noon = dt.datetime(2026, 12, 6, 12, 0)
        sizes = [9, 1, 1, 1, 1, 1]
        d = self.sample("week")
        d["commands"] = {"count": 14, "total": 14, "sort": "recent", "top": [
            {"cmd": f"day{day}-{i}", "seconds": 5, "runs": 1, "failed": 0, "exit_codes": [],
             "last": (noon - dt.timedelta(days=day, minutes=i)).timestamp()}
            for day, n in enumerate(sizes) for i in range(n)]}
        picks = []
        lines = ["".join(t for t, _ in line) for line in cli.report(d, True, 130, sort_button=True, picks=picks)]
        dates = [f"{noon - dt.timedelta(days=i):%a %d %b}" for i in range(len(sizes))]
        rows = {date: next(n for n, line in enumerate(lines) if date in line) for date in dates}
        self.assertEqual(rows[dates[0]], rows[dates[1]])            # two columns side by side
        long_day_ends = rows[dates[0]] + 2 + 9
        self.assertLess(rows[dates[2]], long_day_ends, rows)         # the next short days fill the space beside it
        self.assertLess(rows[dates[3]], long_day_ends, rows)
        for p in picks:                                              # (and copy mode still finds each command)
            self.assertIn(p["cmd"], lines[p["line"]][p["x"]: p["x"] + p["width"]])

    def test_single_day_has_its_date_on_the_left(self):
        d = self.sample("week")
        d["commands"] = {"count": 1, "total": 480, "sort": "recent", "top": [
            {"cmd": "petal", "seconds": 480, "runs": 1, "failed": 0, "exit_codes": [],
             "last": dt.datetime(2026, 12, 7, 0, 51).timestamp()}]}
        for cols in (80, 240):
            text = ["".join(t for t, _ in line).rstrip() for line in cli.report(d, True, cols)]
            self.assertEqual(text[-2:], [f"  {dt.date(2026, 12, 7):%a %d %b}", "  00:51  petal — 8 m"])

    def test_totals_include_commands(self):
        for rng in store.RANGES:
            for cols in (50, 80, 200):
                d = self.sample(rng)
                d["commands"] = {"count": 1, "total": 480, "top": []}
                text = "\n".join("".join(t for t, _ in line) for line in cli.report(d, True, cols))
                self.assertIn("8 m spent in commands", text)
                self.assertIn("1 command run", text)
                self.assertEqual(" a day" in text, rng not in store.SINGLE_DAY)

    def test_picks_point_at_the_commands(self):
        """The live view's copy mode relies on where report() says each command is."""
        top = [{"cmd": f"command{i} " + "x" * 200, "seconds": 5, "runs": 1 + i % 3, "failed": 0, "exit_codes": [],
                "last": (dt.datetime(2026, 12, 6, 12, 0) - dt.timedelta(hours=9 * i)).timestamp()} for i in range(12)]
        for rng in ("today", "week"):
            for sort in store.COMMAND_SORTS:
                for cols in (60, 130, 240):
                    d, picks = self.sample(rng), []
                    d["commands"] = {"count": 12, "total": 60, "sort": sort, "top": top}
                    lines = cli.report(d, True, cols, sort_button=True, picks=picks)
                    self.assertEqual([p["cmd"] for p in picks], [c["cmd"] for c in top])   # the full text
                    for p in picks:
                        text = "".join(t for t, _ in lines[p["line"]])[p["x"]: p["x"] + p["width"]]
                        self.assertIn(p["cmd"].split()[0] + " ", text)

    def test_month_grid_formats(self):
        d = self.sample("month")
        wide = "".join(t for line in cli.report(d, True, 120) for t, _ in line)
        narrow = "".join(t for line in cli.report(d, True, 80) for t, _ in line)
        self.assertIn("4 h 40 m", wide)
        self.assertIn("4h40m", narrow)


class AppChoiceTests(unittest.TestCase):
    """The dashboard's Apps ⚙ menu, the live view's "a" and `petaltime apps`: the checks, then apps.conf."""
    def setUp(self):
        self.path = os.path.join(TMP, "apps-choice.conf")
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("# my notes\n[hidden]\n# hidden apps\nsteam*\n\n[names]\nfoo = Foo\n")
        self.rules = core.AppRules(self.path)
        self.known = {"discord": "Discord", "com.discordapp.discord": "Discord", "telegram": "Telegram",
                      "steam": "Steam", "spectacle": "Spectacle", "zen": "Zen Browser", "zen browser": "Zen Browser"}

    def change(self, action, text):
        result = core.change_app_rules(self.rules, action, text, self.known)
        self.rules.mtime = None
        self.rules.refresh()
        return result

    def read(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def test_names_people_type(self):
        for text, ok in [("Discord", True), ("日本語アプリ", True), ("", False), ("   ", False), (None, False), (42, False),
                         (["Discord"], False), ("x" * 121, False), ("a#b", False), ("disc*", False), ("-spectacle", False),
                         ("[x]", False), ("Disc​ord", False), ("Disc\x00ord", False), ("Disc\nord", True)]:
            name, why = core.clean_app_name(text)
            self.assertEqual((name is not None, why is None), (ok, ok), repr(text))
        self.assertEqual(core.clean_app_name("  Visual   Studio\tCode \n")[0], "Visual Studio Code")

    def test_stop_counting_and_count_again(self):
        r = self.change("hide", "  discord ")
        self.assertTrue(r["ok"], r)
        self.assertIn("“Discord”", r["message"])                    # written the way reports show it
        text = self.read()
        self.assertTrue(text.startswith("# my notes\n[hidden]\n# hidden apps\nsteam*\nDiscord\n\n[names]\nfoo = Foo\n"), text)
        self.assertTrue(self.rules.is_hidden("discord"))
        self.assertFalse(self.change("hide", "DISCORD")["ok"])      # already left out
        self.assertTrue(self.change("count", "Discord")["ok"])
        self.assertEqual(core.app_rule_lines(self.path), (["steam*"], []))
        self.assertFalse(self.rules.is_hidden("discord"))
        self.assertFalse(self.change("count", "discord")["ok"])     # already counted

    def test_what_cant_be_changed_here_says_why(self):
        r = self.change("hide", "Discrod")
        self.assertFalse(r["ok"])
        self.assertEqual(r["suggestions"], ["Discord"])
        r = self.change("hide", "steam")                             # left out by "steam*"
        self.assertFalse(r["ok"])
        self.assertIn("steam*", r["message"])
        self.assertFalse(self.change("count", "Steam")["ok"])        # the pattern stays as it is
        self.assertIn("steam*", self.read())
        self.assertFalse(self.change("delete", "Discord")["ok"])
        self.assertFalse(self.change("hide", 42)["ok"])
        before = self.read()
        for bad in ("", "a#b", "x*", "-x", "[hidden]"):
            self.assertFalse(self.change("hide", bad)["ok"], bad)
        self.assertEqual(self.read(), before)                       # nothing written for any of them

    def test_parts_of_the_system(self):
        known = {**self.known, "desktop-shell": "desktop-shell", "org.kde.plasmashell": "Plasma",
                 "plasma-emojier": "Emoji Selector", "emoji selector": "Emoji Selector",       # (a part, by its id)
                 "org.kde.discover": "Discover", "org.kde.discover.notifier": "Discover"}     # (an app store, and its notifier)
        # "Count an app" offers them (but not the desktop itself, nor an app that shares a name with one)
        self.assertEqual(core.system_suggestions(self.rules, known, []), ["Emoji Selector", "Plasma", "Spectacle"])
        self.known = known
        r = self.change("count", "emoji selector")                  # known by the name reports would show
        self.assertTrue(r["ok"], r)
        self.assertEqual(core.app_rule_lines(self.path), (["steam*"], ["Emoji Selector"]))
        self.assertFalse(self.rules.is_system("plasma-emojier", name="Emoji Selector"))
        self.assertTrue(self.change("hide", "Emoji Selector")["ok"])
        self.assertFalse(self.change("count", "Discover")["ok"])     # already counted (the app store)
        self.assertFalse(self.change("hide", "spectacle")["ok"])    # never counted anyway
        r = self.change("count", "Spectacle")
        self.assertTrue(r["ok"], r)
        self.assertIn("part of the system", r["message"])
        self.assertIn("-Spectacle", self.read())
        self.assertFalse(self.rules.is_system("spectacle"))
        self.assertEqual(core.app_rule_lines(self.path), (["steam*"], ["Spectacle"]))
        self.assertEqual(core.system_suggestions(self.rules, known, ["Spectacle"]), ["Emoji Selector", "Plasma"])
        r = self.change("hide", "spectacle")                        # back to a part of the system
        self.assertTrue(r["ok"], r)
        self.assertIn("part of the system again", r["message"])
        self.assertEqual(core.app_rule_lines(self.path), (["steam*"], []))
        self.assertTrue(self.rules.is_system("spectacle"))

    def test_apps_conf_without_the_section_or_in_another_encoding(self):
        with open(self.path, "w", encoding="utf-8", newline="") as f:
            f.write("[names]\r\nfoo = Foo")                           # (Windows line ends, no last one)
        self.assertTrue(self.change("hide", "telegram")["ok"])
        with open(self.path, encoding="utf-8", newline="") as f:
            self.assertEqual(f.read(), "[names]\r\nfoo = Foo\r\n\r\n[hidden]\r\nTelegram\r\n")
        with open(self.path, "wb") as f:
            f.write("[hidden]\n# café — old Notepad\n".encode("cp1252"))
        r = self.change("hide", "discord")
        self.assertFalse(r["ok"])
        self.assertIn("UTF-8", r["message"])
        os.remove(self.path)                                         # (no apps.conf yet: starts from the default)
        self.assertTrue(self.change("hide", "discord")["ok"])
        self.assertIn("\nDiscord\n", self.read())

    def test_tracker_applies_it_at_once_and_reports_leave_it_out(self):
        t = core.Tracker(FakePlatform(), store.CONFIG_PATH)
        with t.db:
            t.db.execute("DELETE FROM intervals")
            t.db.execute("INSERT INTO intervals(kind, name, start, end) VALUES ('focus', 'Kate', ?, ?)",
                         (time.time() - 900, time.time() - 300))
            t.db.execute("INSERT INTO intervals(kind, name, start, end) VALUES ('web', 'youtube.com', ?, ?)",
                         (time.time() - 900, time.time() - 600))
        t.set_window(["kate"], 0, False, ["kate"])
        before = t.summary("today")
        self.assertIn("Kate", [a["name"] for a in before["apps"]])
        self.addCleanup(lambda: core.edit_hidden_section(store.CONFIG_PATH, remove=["Kate", "youtube.com"]))
        r = t.change_apps("hide", "kate")
        self.assertTrue(r["ok"], r)
        self.assertIsNone(t.focus)                                   # the focused window stops counting now
        after = t.summary("today")
        self.assertNotIn("Kate", [a["name"] for a in after["apps"]])
        self.assertLess(after["total"], before["total"] - 290)       # its earlier time is gone from the total too
        self.assertGreater(after["total"], 290)                      # (YouTube's 5 minutes, at the same time, stay)
        self.assertTrue(t.change_apps("hide", "youtube.com")["ok"])  # websites as well
        self.assertEqual(t.summary("today")["sites"], [])
        t.set_web(["youtube.com", 42, None, {"x": 1}, "example.org"], "firefox")
        self.assertEqual(t.web["firefox"][0], {"example.org"})
        self.assertIn("Kate", t.app_rules()["hidden"])
        self.assertIsInstance(t.app_rules()["system"], list)
        with mock.patch.object(cli, "API", "http://127.0.0.1:9"):     # (the tracker isn't running)
            self.assertIsInstance(cli.app_rules()["system"], list)

    def test_commands_both_ways(self):
        db = store.connect()
        with db:
            db.execute("DELETE FROM commands")
        now = time.time()
        cmds = [("short", 2, 0, now - 50), ("long", 600, 0, now - 4000), ("middle", 30, 0, now - 10)]
        top = lambda **kw: [c["cmd"] for c in store.summarize(db, "today", extra_commands=cmds, **kw)["commands"]["top"]]
        self.assertEqual(top(sort="time"), ["long", "middle", "short"])
        self.assertEqual(top(sort="time", order="asc"), ["short", "middle", "long"])
        self.assertEqual(top(sort="recent", order="asc"), ["long", "short", "middle"])
        self.assertEqual(top(sort="banana", order="sideways"), ["long", "middle", "short"])   # (the usual)
        self.assertEqual(store.order_label("time", "asc"), "shortest first")


class CliInputTests(unittest.TestCase):
    """Typing the "wrong" thing gets a clear message, never a Python error (and never a change)."""
    def setUp(self):
        patch = mock.patch.object(cli, "API", "http://127.0.0.1:9")    # (never the real tracker)
        patch.start()
        self.addCleanup(patch.stop)

    def exits(self, func, *args):
        with self.assertRaises(SystemExit) as caught:
            func(*args)
        self.assertIsInstance(caught.exception.code, str)              # a message, not a crash
        return caught.exception.code

    def test_odd_options(self):
        self.assertIn("on", self.exits(cli.updates_setting, ["maybe"]))
        self.assertIn("unknown option", self.exits(cli.update, ["--whatever"]))
        self.assertIn("type a colour", self.exits(cli.color, ["  "]))
        self.assertIn("at most two", self.exits(cli.color, ["pink", "blue", "red"]))
        self.assertIn("which app", self.exits(cli.apps, ["hide"]))
        self.assertIn("unknown option", self.exits(cli.apps, ["frobnicate"]))
        self.assertEqual(store.parse_color("Grey"), store.PRESETS["gray"])
        self.assertEqual(store.parse_color("petal"), store.PRESETS["pink"])

    def test_reset_question_answered_with_ctrl_d(self):
        for answer in (EOFError, KeyboardInterrupt, "maybe", ""):
            with mock.patch("builtins.input", side_effect=answer if not isinstance(answer, str) else [answer]), \
                    mock.patch.object(cli.urllib.request, "urlopen") as sent, mock.patch("sys.stdout"):
                cli.reset("today")
            sent.assert_not_called()                                    # nothing deleted

    def test_dashboard_without_a_desktop_says_where_it_is(self):
        with mock.patch.dict(os.environ, {"SSH_CONNECTION": "10.0.0.2 5000 10.0.0.5 22"}, clear=False), \
                mock.patch.object(cli.os, "execvp") as opened, mock.patch("builtins.print") as said:
            os.environ.pop("DISPLAY", None)
            os.environ.pop("WAYLAND_DISPLAY", None)
            cli.dashboard()
        opened.assert_not_called()
        text = " ".join(str(c.args[0]) for c in said.call_args_list)
        self.assertIn("ssh -L 7777:127.0.0.1:7777", text)
        self.assertIn("@10.0.0.5", text)


class RecapTests(unittest.TestCase):
    NOW = dt.datetime(2026, 12, 18, 12)

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(store.SCHEMA)
        self.addCleanup(self.db.close)

    def add(self, when, minutes, name="Krita", kind="focus"):
        t = dt.datetime(*when).timestamp()
        self.db.execute("INSERT INTO intervals(kind,name,start,end) VALUES (?,?,?,?)", (kind, name, t, t + minutes * 60))

    def get(self, period, *start, now=None, hidden=None):
        find = recap.kind_finder(recap.read_kinds(core.resource("kinds.conf")))
        return recap.recap(self.db, period, dt.datetime(*start), now or self.NOW, find, hidden)

    def test_bounds(self):
        for period, day, a, b in (("week", (2026, 12, 20), (2026, 12, 14), (2026, 12, 21)), ("month", (2026, 12, 31), (2026, 12, 1), (2027, 1, 1)),
                                  ("half", (2026, 6, 30), (2026, 1, 1), (2026, 7, 1)), ("half", (2026, 7, 1), (2026, 7, 1), (2027, 1, 1)),
                                  ("year", (2028, 2, 29), (2028, 1, 1), (2029, 1, 1))):
            self.assertEqual(recap.bounds(period, dt.datetime(*day, 13, 5)), (dt.datetime(*a), dt.datetime(*b)), (period, day))
        self.assertEqual(recap.before("half", dt.datetime(2026, 1, 1))[0], dt.datetime(2025, 7, 1))

    def test_periods_start_with_the_history(self):
        first = dt.datetime(2026, 11, 30, 8).timestamp()
        self.assertEqual([p["start"] for p in recap.periods("month", first, self.NOW)], ["2026-12-01", "2026-11-01"])
        self.assertEqual([p["so_far"] for p in recap.periods("week", first, self.NOW)], [True, False, False])
        self.assertEqual(recap.periods("year", None, self.NOW), [])

    def test_a_recap_is_only_announced_when_there_is_enough_in_it(self):
        self.assertIsNone(recap.newest_finished(dt.datetime(2026, 11, 30).timestamp(), self.NOW))
        self.assertIsNone(recap.newest_finished(None, self.NOW))
        self.assertEqual(recap.newest_finished(dt.datetime(2026, 11, 10).timestamp(), self.NOW), {"period": "month", "start": "2026-11-01"})
        self.assertEqual(recap.newest_finished(dt.datetime(2026, 3, 1).timestamp(), dt.datetime(2027, 1, 2)), {"period": "year", "start": "2026-01-01"})

    def test_kinds(self):
        find = recap.kind_finder(recap.read_kinds(core.resource("kinds.conf")), {"doom": "games", "krita": "other"}, {"discord": "work"})
        for name, web, kind in (("Visual Studio Code", False, "coding"), ("KRITA", False, "creating"), ("Doom", False, "games"), ("Discord", False, "work"),
                                ("Never heard of it", False, "other"), ("Steam game 620", False, "games"), ("music.youtube.com", True, "music"),
                                ("m.youtube.com", True, "videos"), ("mail.google.com", True, "work"), ("example.org", True, "browsing"), ("localhost", True, "coding")):
            self.assertEqual(find(name, web), kind, name)
        for text, kind in (("Game;ActionGame;", "games"), ("Qt;KDE;Graphics;Viewer;", "other"), ("AudioVideo;Audio;Player;", "music"),
                           ("Utility;", None), ("", None), ("Network;WebBrowser;", "browsing")):
            self.assertEqual(recap.menu_kind(text), kind, text)

    def test_every_built_in_name_has_one_kind(self):
        with open(core.resource("kinds.conf"), encoding="utf-8") as f:
            lines = [x.strip() for x in f if x.strip() and not x.startswith("#")]
        sections = [x[1:-1] for x in lines if x.startswith("[")]
        names = [x for x in lines if not x.startswith("[")]
        self.assertEqual(sections, list(recap.KINDS))
        self.assertEqual(len(names), len(set(names)), [n for n in names if names.count(n) > 1])
        self.assertEqual(names, [n.lower() for n in names])

    def test_a_game_stays_a_game_after_it_is_uninstalled(self):
        self.add((2026, 12, 2, 10), 60, "Obscure Game")
        store.remember_kinds(self.db, {"obscure game": "games", "never used": "games"})
        changes = self.db.total_changes
        store.remember_kinds(self.db, {})
        self.assertEqual(store.remembered_kinds(self.db), {"obscure game": "games"})
        self.assertEqual(self.db.total_changes, changes)           # (nothing new: nothing written)
        self.db.execute("UPDATE options SET value='broken' WHERE key='kinds'")
        self.assertEqual(store.remembered_kinds(self.db), {})

    def test_an_average_weekday(self):
        for day in (2, 9):                                         # (two Wednesdays, and the 16th with nothing)
            self.add((2026, 12, day, 10), 60)
        self.assertEqual(self.get("month", 2026, 12, 1)["weekdays"], [0, 0, 2400, 0, 0, 0, 0])

    def test_choosing_a_kind(self):
        try:
            recap.choose_kind("Krita", "work")
            self.assertEqual(recap.chosen_kinds(), {"krita": "work"})
            recap.choose_kind("KRITA", None)
            self.assertEqual(recap.chosen_kinds(), {})
            for name, kind in (("Krita", "nonsense"), ("", "work"), (None, "work"), (["x"], "work")):
                with self.assertRaises(ValueError):
                    recap.choose_kind(name, kind)
        finally:
            store.save_setting("kinds", {})

    def test_numbers_match_the_report(self):
        self.add((2026, 11, 1, 10), 60)
        self.add((2026, 12, 2, 10), 60)
        self.add((2026, 12, 2, 10, 30), 60, "youtube.com", "web")
        self.add((2026, 12, 3, 23), 180, "Hollow")                 # (past midnight)
        self.add((2026, 12, 4, 15), 5, "system", "system")
        self.add((2026, 12, 5, 9), 500, "Secret")
        hidden = lambda n: n == "Secret"
        r = self.get("month", 2026, 12, 1, hidden=hidden)
        real = store.range_bounds
        with mock.patch.object(store, "range_bounds", lambda name, now=None: real(name, now or self.NOW)):
            report = store.summarize(self.db, "month", hidden=hidden)
        self.assertEqual(r["total"], report["total"])
        self.assertEqual([(i["name"], i["seconds"]) for i in r["apps"]], [(i["name"], i["seconds"]) for i in report["apps"]])
        self.assertEqual((r["days"], r["busiest"], r["latest"]), (3, {"date": "2026-12-04", "seconds": 7500}, {"date": "2026-12-04", "time": "02:00"}))
        self.assertEqual(r["longest"], {"date": "2026-12-03", "seconds": 10800})
        self.assertEqual(sum(r["hours"]), r["total"])
        self.assertEqual({k["key"]: k["seconds"] for k in r["kinds"] if k["seconds"]}, {"creating": 3600, "videos": 3600, "other": 10800})

    def test_comparing_with_the_same_part_of_the_month_before(self):
        self.add((2026, 11, 1, 10), 60)
        self.add((2026, 11, 25, 10), 600)                          # (later in the month than today: doesn't count yet)
        self.add((2026, 12, 2, 10), 90)
        self.assertEqual(self.get("month", 2026, 12, 1)["before"], {"start": "2026-11-01", "total": 3600})
        self.assertEqual(self.get("month", 2026, 12, 1)["apps"][0]["before"], 3600)
        self.assertEqual(self.get("month", 2026, 12, 1, now=dt.datetime(2027, 1, 5))["before"]["total"], 660 * 60)
        self.assertIsNone(self.get("month", 2026, 11, 1)["before"])      # (nothing was tracked in October)

    def test_missing_commands_are_only_mentioned_when_some_are_missing(self):
        add = lambda *when: self.db.execute("INSERT INTO commands(start,duration,exit,cwd,cmd) VALUES (?,5,0,'/','make')", (dt.datetime(*when).timestamp(),))
        add(2026, 12, 2, 10)
        self.add((2026, 11, 30, 10), 60)
        self.assertTrue(self.get("year", 2026, 1, 1)["commands"]["complete"])        # (counting since November 30: nothing was deleted)
        self.add((2026, 8, 1, 10), 60)
        self.assertFalse(self.get("year", 2026, 1, 1)["commands"]["complete"])
        self.assertTrue(self.get("month", 2026, 12, 1)["commands"]["complete"])

    def test_an_empty_recap(self):
        r = self.get("year", 2026, 1, 1)
        self.assertEqual((r["total"], r["apps"], r["busiest"], r["longest"], r["latest"], r["commands"], r["before"]), (0, [], None, None, None, None, None))


try:
    import curses

    import petaltime_live as live
except ImportError:        # (Windows has no curses, and no live view)
    curses = live = None


class FakeCurses:
    """The parts of curses the live view uses. Colours are remembered, nothing is sent to a terminal."""
    def __init__(self, colors=256):
        self.COLORS, self.pairs = colors, {}

    def __getattr__(self, name):
        return getattr(curses, name)

    def init_pair(self, n, fg, bg):
        self.pairs[n] = fg

    def color_pair(self, n):
        return n << 8

    def nothing(self, *args):
        return None

    curs_set = start_color = use_default_colors = mousemask = mouseinterval = update_lines_cols = nothing


class FakeScreen:
    """Presses the given keys (a string, or numbers like curses.KEY_DOWN), then quits. Keeps what was on screen
    before each key in `seen`, and the colours of the last picture in `cells`."""
    def __init__(self, rows, cols, keys):
        self.size, self.keys, self.cells, self.seen = (rows, cols), [ord(k) if isinstance(k, str) else k for k in keys] + [27] * 4 + [ord("q")], {}, []

    def getmaxyx(self):
        return self.size

    def erase(self):
        self.cells = {}

    def addstr(self, y, x, ch, attr=0):
        self.cells[y, x] = (ch, attr)

    def picture(self):
        return "\n".join("".join(self.cells.get((y, x), (" ", 0))[0] for x in range(self.size[1])).rstrip() for y in range(self.size[0]))

    def getch(self):
        self.seen.append((self.picture(), dict(self.cells)))
        return self.keys.pop(0)

    def keypad(self, on):
        pass

    timeout = keypad

    def refresh(self):
        pass


@unittest.skipIf(live is None, "no terminal view on Windows")
class LiveViewTests(unittest.TestCase):
    """The live view and the commands it shares its logic with, without a tracker (so on the saved data)."""
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patch in (mock.patch.object(cli, "API", "http://127.0.0.1:9"), mock.patch.object(cli, "_db", None),
                      mock.patch.object(store, "DATA_DIR", folder.name), mock.patch.object(store, "DB_PATH", os.path.join(folder.name, "test.db"))):
            patch.start()
            self.addCleanup(patch.stop)
        self.db = store.connect()
        self.addCleanup(store.save_setting, "kinds", {})
        self.addCleanup(self.db.close)
        t = dt.datetime.now().replace(hour=0, minute=0, second=1, microsecond=0)
        with self.db:
            for days, name, kind in ((0, "Krita", "focus"), (0, "Konsole", "focus"), (0, "youtube.com", "web"), (400, "Old game", "focus")):
                start = (t - dt.timedelta(days=days)).timestamp()
                self.db.execute("INSERT INTO intervals(kind,name,start,end) VALUES (?,?,?,?)", (kind, name, start, start + 1800 + len(name)))
            store.save_history(self.db, "forever")

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM intervals").fetchone()[0]

    def run_live(self, keys, rows=44, cols=130, colors=256):
        scr = FakeScreen(rows, cols, keys)
        with mock.patch.object(live, "curses", FakeCurses(colors)):
            view = live.Live(scr)
            view.run()
        return scr, view

    def bars(self, cells):
        return [next(cells[y, x][1] for x in range(130) if cells.get((y, x), " ")[0] == "█") for y in range(44)
                if any(cells.get((y, x), " ")[0] == "█" for x in range(130))]

    def test_bars_stay_different_behind_a_menu(self):
        for colors in (256, 8):
            for key in "ame?":
                scr, _ = self.run_live(key, rows=29, colors=colors)      # (low enough to leave out the hours)
                before, behind = self.bars(scr.seen[0][1]), self.bars(scr.seen[1][1])
                self.assertNotEqual(before[0], before[1], (key, colors))
                self.assertNotEqual(behind[0], behind[1], (key, colors))        # (they were both dimmed white)
            styles = self.run_live("m", colors=256)[1].behind
            self.assertEqual(len({styles["bar"], styles["bar2"], styles["head"], styles[None]}), 4)

    def test_the_keys_stay_at_the_bottom(self):
        with mock.patch.object(live.time, "monotonic", side_effect=iter(range(0, 10 ** 7, 100)).__next__):      # (every look at the clock: 100 s later)
            for rows, cols, keys in ((44, 130, "7maa"), (24, 60, "7m"), (12, 60, "7m"), (30, 236, "")):
                for picture, _ in self.run_live(keys, rows, cols)[0].seen:
                    bottom = " ".join(picture.split("\n")[-2:])
                    self.assertIn("q quit", bottom, (rows, cols))
                    self.assertIn("1–7 tabs", bottom, (rows, cols))

    def test_only_a_clear_yes_deletes(self):
        down = [curses.KEY_DOWN]
        today = ["m", curses.KEY_END, curses.KEY_UP, curses.KEY_UP, 10]         # Settings, then "Today…"
        for answer in ([], [27], [10], ["n"], ["q"], [curses.KEY_RIGHT, curses.KEY_LEFT, 10], down + [10], [" "], ["y", 10]):
            scr, _ = self.run_live(today + answer)
            self.assertIn("Delete today's time?", scr.seen[len(today)][0])
            self.assertEqual(self.count(), 4, answer)
        self.run_live(today + [curses.KEY_RIGHT, 10])
        self.assertEqual(self.count(), 1)                                        # (only the old game is left)

    def test_a_shorter_history_asks_first(self):
        shorter = ["m", curses.KEY_HOME, 10]                                     # "2 months"
        scr, _ = self.run_live(shorter + [10])
        self.assertIn("That deletes 1 day of older time", " ".join(scr.seen[3][0].split()))
        self.assertEqual((self.count(), store.history(self.db)), (4, "forever"))
        self.run_live(shorter + [curses.KEY_RIGHT, 10])
        self.assertEqual((self.count(), store.history(self.db)), (3, "2"))

    def test_export_never_overwrites(self):
        with tempfile.TemporaryDirectory() as folder:
            names = [os.path.basename(cli.save_export(b"x", "csv", folder=folder)) for _ in range(3)]
            self.assertEqual(len(set(names)), 3)
            with self.assertRaises(cli.Problem):
                cli.save_export(b"y", "csv", os.path.join(folder, names[0]))
            with open(os.path.join(folder, names[0]), "rb") as f:
                self.assertEqual(f.read(), b"x")
            with self.assertRaises(cli.Problem):
                cli.save_export(b"y", "csv", folder=os.path.join(folder, "not here"))

    def test_recaps_tab(self):
        scr, view = self.run_live("7ppppbn")
        pictures = [p for p, _ in scr.seen]
        self.assertIn("What you did", pictures[1])
        self.assertIn("Creating", pictures[1])
        self.assertEqual(view.period, "month")                                   # (four times p: all the way round)
        scr, _ = self.run_live(["7", "w", 10])
        self.assertIn("Kinds of apps", scr.seen[2][0])
        self.assertIn("● ", scr.seen[3][0])

    def test_an_empty_history(self):
        with self.db:
            self.db.execute("DELETE FROM intervals")
        scr, _ = self.run_live("7pbnwm")
        self.assertIn("nothing to look back on yet", scr.seen[1][0])
        self.assertEqual(cli.all_kinds(), [])

    def test_recap_lines_fit(self):
        r = cli.get_recap("month", dt.date.today().replace(day=1).isoformat())
        for before in (None, 60):
            data = {**r, "before": before and {"start": "2026-11-01", "total": 60},
                    "apps": [{**i, "before": before} for i in r["apps"]], "kinds": [{**k, "before": before} for k in r["kinds"]]}
            for cols in (50, 60, 84, 100, 236):
                for line in cli.recap_lines(data, cols, "2"):
                    self.assertLessEqual(cli.width("".join(t for t, _ in line)), cols, line)

    def test_names_of_recaps(self):
        for args, name in ((("month", "2026-11-01", "2026-11-30"), "November 2026"), (("week", "2026-11-30", "2026-12-06"), "30 November – 6 December 2026"),
                           (("week", "2026-12-14", "2026-12-20", True), "14 – 20 December 2026 so far"), (("half", "2026-01-01", "2026-06-30"), "January – June 2026"),
                           (("year", "2026-01-01", "2026-12-31"), "2026")):
            self.assertEqual(cli.recap_name(*args), name)
        self.assertEqual([cli.difference(*x) for x in ((7200, 3600), (0, 3600), (3600, 3630), (60, 0), (60, None))],
                         ["1 h 00 m more", "1 h 00 m less", "about the same", "new", ""])

    def test_kinds_by_name(self):
        for text, key in (("Games", "games"), ("work and study", "work"), ("guess", ""), ("video", "videos"), ("nonsense", None)):
            self.assertEqual(cli.kind_key(text), key)
        with mock.patch("builtins.print") as said:
            cli.kinds(["krita", "work", "and", "study"])
            self.assertIn("Work and study", said.call_args[0][0])
            self.assertEqual(recap.chosen_kinds(), {"krita": "work"})
            cli.kinds(["Krita", "guess"])
        self.assertEqual(recap.chosen_kinds(), {})
        for args in (["Krta", "work"], ["Krita"], ["Krita", "nonsense"]):
            with self.assertRaises(SystemExit):
                cli.kinds(args)


class HourTests(unittest.TestCase):
    def test_only_the_hours_between_the_first_and_the_last(self):
        buckets = [{"label": f"{h:02d}", "seconds": {9: 3600, 11: 5}.get(h, 0)} for h in range(24)]
        self.assertEqual([(i["name"], i["seconds"]) for i in cli.hours_used(buckets)], [("09:00", 3600), ("10:00", 0), ("11:00", 5)])
        self.assertEqual(cli.hours_used([{"label": "00", "seconds": 0}] * 24), [])


class WebReminderTests(unittest.TestCase):
    def test_it_can_be_turned_off_and_stays_quiet_over_ssh(self):
        try:
            with mock.patch.dict(os.environ):
                os.environ.pop("SSH_CONNECTION", None)
                self.assertIn(cli.API, cli.web_reminder())
                with mock.patch("builtins.print"):
                    cli.reminder(["off"])
                self.assertIsNone(cli.web_reminder())
                with mock.patch("builtins.print"):
                    cli.reminder(["on"])
                os.environ["SSH_CONNECTION"] = "1 2 3 4"
                self.assertIsNone(cli.web_reminder())
        finally:
            store.save_setting("web_reminder", True)


class HistoryTests(unittest.TestCase):
    """How long the history is kept, and exporting it. Nothing may ever be deleted by mistake."""
    NOW = dt.datetime(2026, 12, 18, 12)

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(store.SCHEMA)
        for month in range(1, 13):
            t = dt.datetime(2026, month, 10, 9).timestamp()
            self.db.execute("INSERT INTO intervals(kind,name,start,end) VALUES ('focus','Krita',?,?)", (t, t + 3600))
            self.db.execute("INSERT INTO commands(start,duration,exit,cwd,cmd) VALUES (?,60,0,'/','make')", (t,))
        real = store.range_bounds
        patch = mock.patch.object(store, "range_bounds", lambda name, now=None: real(name, now or self.NOW))
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.db.close)

    def months(self, table="intervals"):
        return [dt.datetime.fromtimestamp(t).month for (t,) in self.db.execute(f"SELECT start FROM {table} ORDER BY start")]

    def test_cutoffs_are_whole_months(self):
        for months, first in ((2, (2026, 11)), (6, (2026, 7)), (12, (2026, 1))):
            self.assertEqual(store.retention_cutoff(self.NOW, months), dt.datetime(*first, 1))
        self.assertEqual(store.retention_cutoff(dt.datetime(2026, 1, 31), 6), dt.datetime(2025, 8, 1))

    def test_two_months_unless_chosen_and_unsure_means_keep(self):
        self.assertEqual(store.history(self.db), "2")
        self.db.execute("INSERT INTO options VALUES ('history', 'nonsense')")
        self.assertEqual(store.history(self.db), "forever")       # (never delete because of a broken setting)
        with self.assertRaises(ValueError):
            store.change_history(self.db, "3")

    def test_the_setting_lives_with_the_data_not_in_the_settings_file(self):
        with mock.patch.object(store, "load_settings", return_value={}):     # (settings.json lost)
            store.change_history(self.db, "12")
            self.assertEqual(store.history(self.db), "12")

    def test_longer_deletes_no_app_time_but_commands_still_go(self):
        out = store.change_history(self.db, "12")
        self.assertEqual((out["ok"], out["days"], out["keep"]), (True, 0, "12"))
        self.assertEqual(self.months(), list(range(1, 13)))
        self.assertEqual(self.months("commands"), [11, 12])
        store.change_history(self.db, "forever")
        store.prune(self.db, *store.history_cutoffs(store.history(self.db), dt.datetime(2036, 1, 1)))
        self.assertEqual(len(self.months()), 12)                  # (ten years later, all of it is there)

    def test_shorter_asks_first(self):
        store.change_history(self.db, "12")
        out = store.change_history(self.db, "6")
        self.assertEqual((out["ok"], out["days"], out["keep"]), (False, 6, "12"))
        self.assertEqual(len(self.months()), 12)
        self.assertTrue(store.change_history(self.db, "6", sure=True)["ok"])
        self.assertEqual(self.months(), list(range(7, 13)))

    def test_export_matches_the_reports(self):
        day = dt.datetime(2026, 12, 18, 0)
        at = lambda h, m=0: (day + dt.timedelta(hours=h, minutes=m)).timestamp()
        rows = [("focus", "Krita", at(9), at(10)), ("audio", "Krita", at(9, 30), at(10, 30)), ("web", "youtube.com", at(10), at(11)),
                ("focus", "Secret", at(11), at(12)), ("system", "system", at(8), at(8, 10)), ("focus", "Blink", at(7), at(7) + 5),
                ("focus", "Night", at(-1), at(1))]
        self.db.executemany("INSERT INTO intervals(kind,name,start,end) VALUES (?,?,?,?)", rows)
        hidden = lambda n: n == "Secret"
        days = store.export_days(self.db, hidden=hidden, commands=True)
        self.assertEqual([d["date"] for d in days][-2:], ["2026-12-17", "2026-12-18"])
        report = store.summarize(self.db, "today", hidden=hidden)
        self.assertEqual(days[-1]["total"], report["total"])
        self.assertEqual({i["name"]: i["seconds"] for i in days[-1]["apps"]}, {i["name"]: i["seconds"] for i in report["apps"]})
        self.assertEqual(days[-1]["websites"], report["sites"])
        self.assertEqual(days[-2]["apps"], [{"name": "Night", "seconds": 3600}])      # (cut at midnight)
        self.assertNotIn("Secret", store.export_text(days, "json"))
        self.assertNotIn("make", store.export_text(store.export_days(self.db), "csv"))    # (commands only when asked for)

    def test_export_files(self):
        days = [{"date": "2026-12-18", "total": 60, "apps": [{"name": 'A, "B"', "seconds": 60}], "websites": [],
                 "commands": [{"name": "=HYPERLINK(1)", "seconds": 1.5, "runs": 2}]}]
        rows = list(csv.reader(store.export_text(days, "csv").splitlines()))
        self.assertEqual(rows, [["date", "type", "name", "seconds", "runs"], ["2026-12-18", "total", "", "60", ""],
                                ["2026-12-18", "app", 'A, "B"', "60", ""], ["2026-12-18", "command", "'=HYPERLINK(1)", "1.5", "2"]])
        self.assertEqual(json.loads(store.export_text(days, "json"))["days"], days)

    def test_ways_to_say_it(self):
        for text, key in (("6", "6"), ("6 months", "6"), ("1 Year", "12"), ("12", "12"), ("Forever", "forever"), ("2 months", "2"),
                          ("3 weeks", None), ("", None)):
            self.assertEqual(cli.history_key(text), key, text)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        core.PORT = 47778
        cls.tracker = core.Tracker(FakePlatform(), store.CONFIG_PATH)
        cls.server = core.start_server(cls.tracker)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def req(self, path, method="GET", headers=None, body=None):
        r = urllib.request.Request(f"http://127.0.0.1:47778{path}", method=method, data=body,
                                   headers={"Host": "127.0.0.1:47778", **(headers or {})})
        try:
            with urllib.request.urlopen(r, timeout=5) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_apps_endpoint_with_odd_requests(self):
        post = lambda body: self.req("/api/apps", "POST", {"X-Screentime": "1"}, body)
        for body in (b"nope", b"[]", b"null", b'"hide"', b"{}", b'{"action": "hide"}'):
            self.assertEqual(post(body)[0], 400, body)
        code, out = post(b'{"action": "hide", "app": 42}')
        self.assertEqual((code, json.loads(out)["ok"]), (200, False))
        self.assertEqual(self.req("/api/apps", "POST", {}, b"{}")[0], 403)     # (not from a web page)
        self.assertEqual(self.req("/api/summary?order=sideways")[0], 400)
        self.assertIn("hidden", json.loads(self.req("/api/apps")[1]))
        self.assertEqual(self.req("/api/theme", "POST", {"X-Screentime": "1"}, b"nope"), (400, b'{"error": "bad body"}'))

    def test_page_arrives_in_the_chosen_colours(self):
        before = store.load_theme()
        try:
            store.save_theme("#5fd7af", "#112233")
            self.assertIn(b'<html lang="en" style="--c1: #5fd7af; --c2: #112233">', self.req("/")[1])
        finally:
            store.save_theme(before["primary"], None if before["auto"] else before["secondary"])

    def test_firefox_extension_is_served_for_adding(self):
        with urllib.request.urlopen("http://127.0.0.1:47778/petaltime-firefox.xpi", timeout=5) as r, \
                open(webext.signed_xpi(), "rb") as f:
            self.assertEqual(r.headers["Content-Type"], "application/x-xpinstall")
            self.assertEqual(r.read(), f.read())

    def test_browser_menu(self):
        def summary():
            return json.loads(self.req("/api/summary")[1])

        def choose(body, headers={"X-Screentime": "1"}):
            return self.req("/api/browser", "POST", headers, body)
        web, self.tracker.web = self.tracker.web, {}
        self.addCleanup(setattr, self.tracker, "web", web)
        store.save_setting("browser", None)
        self.assertEqual(summary()["extension"], "ok")
        with mock.patch.object(FakePlatform, "find_extension", lambda _: "missing"), \
                mock.patch.object(FakePlatform, "give_extensions", lambda _, c: {c: "folder"}), \
                mock.patch.object(core, "EXTENSION_EVERY", -1), mock.patch.object(self.tracker, "_extension_in_files", False):
            self.assertEqual(summary()["extension"], "missing")
            self.assertFalse(summary()["ask_browser"])                  # Linux asks in a terminal
            with mock.patch.object(FakePlatform, "asks_on_dashboard", True):
                self.assertTrue(summary()["ask_browser"])
                self.assertEqual(choose(b'{"browser":"firefox"}', {})[0], 403)
                self.assertEqual(choose(b'{"browser":"firefox"}', {"X-Screentime": "1", "Host": "evil.example"})[0], 403)
                for bad in (b"", b"[]", b'{"browser":"netscape"}', b'{"browser":["firefox"]}'):
                    self.assertEqual(choose(bad)[0], 400)
                self.assertTrue(summary()["ask_browser"])
                self.assertEqual(json.loads(choose(b'{"browser":"firefox"}')[1]), {"paths": {"firefox": "folder"}})
                self.assertFalse(summary()["ask_browser"])
                self.assertEqual(json.loads(choose(b'{"browser":"firefox","files":false}')[1]), {"paths": {}})
            for picked, choice in (("none", "firefox"), ("chromium", "both"), ("none", "both")):
                choose(json.dumps({"browser": picked}).encode())
                self.assertEqual(store.browser_choice(), choice)
            # Reporting in: it's there. Closed browser with its files somewhere unusual: still there, for a day.
            now = time.time()
            for seconds, state in ((1, "ok"), (3600, "ok"), (90000, "missing")):
                self.tracker.web = {"firefox": (set(), now - seconds)}
                self.assertEqual(self.tracker.extension_state(), state)
            # Removed from a browser where we could see it: say so right away.
            self.tracker._extension_in_files, self.tracker.web = True, {"firefox": (set(), now - 60)}
            self.assertEqual(self.tracker.extension_state(), "missing")

    def test_tab_icon(self):
        for path in ("/icon.png", "/favicon.ico"):
            code, body = self.req(path)
            self.assertEqual(code, 200)
            self.assertTrue(body.startswith(b"\x89PNG"))
        self.assertIn(b'href="/icon.png"', self.req("/")[1])

    def test_dashboard_and_summary(self):
        code, body = self.req("/")
        self.assertEqual(code, 200)
        self.assertIn(b'<h1><a href="https://github.com/fugaiii/petaltime"', body)   # (the name is a button to GitHub)
        code, body = self.req("/api/summary?range=week")
        self.assertEqual(json.loads(body)["range"], "week")

    def test_dashboard_is_complete_and_uses_its_own_menus(self):
        page = self.req("/")[1].decode()
        ids = set(re.findall(r'\bid="([\w-]+)"', page))
        self.assertLessEqual(set(re.findall(r'\$\("([\w-]+)"\)', page)), ids)      # (everything the script looks for is there)
        self.assertNotRegex(page, r"<select|<datalist|\b(confirm|alert|prompt)\(")   # (no menus or questions made by the browser)
        self.assertNotIn("TEMPORARY", page)
        for look in ("auto", "light", "dark"):
            self.assertIn(f'data-look="{look}"', page)
        for period in recap.PERIODS:
            self.assertIn(f'data-p="{period}"', page)
        for url in re.findall(r'(?:src|href)="(http[^"]+)"|url\((http[^)]+)\)', page):    # (nothing is loaded from the internet)
            self.assertTrue("".join(url).startswith("https://github.com/fugaiii/petaltime"), url)

    def test_recaps_over_the_web(self):
        out = json.loads(self.req("/api/recaps?period=week")[1])
        self.assertEqual(list(out["kinds"]), list(recap.KINDS))
        self.assertEqual(json.loads(self.req("/api/recap?period=half&start=2026-08-03")[1])["start"], "2026-07-01")
        for bad in ("/api/recaps?period=decade", "/api/recap?period=month", "/api/recap?period=month&start=soon", "/api/recap?period=year&start=0001-01-01"):
            self.assertEqual(self.req(bad)[0], 400, bad)
        post = lambda body, head={"X-Screentime": "1"}: self.req("/api/kinds", "POST", head, body)[0]
        for body in (b"nope", b"[]", b"{}", b'{"name": "Krita", "kind": "x"}', b'{"name": 5, "kind": "work"}'):
            self.assertEqual(post(body), 400, body)
        self.assertEqual(post(b'{"name": "Krita", "kind": "work"}', {}), 403)
        self.assertEqual((post(b'{"name": "Krita", "kind": "work"}'), post(b'{"name": "Krita", "kind": null}')), (200, 200))

    def test_history_and_export_over_the_web(self):
        post = lambda body, head={"X-Screentime": "1"}: self.req("/api/history", "POST", head, body)
        try:
            for body in (b"nope", b"[]", b"{}", b'{"keep": "3"}', b'{"keep": ["2"]}', b'{"keep": null}'):
                self.assertEqual(post(body)[0], 400, body)
            self.assertEqual(post(b'{"keep": "6"}', {})[0], 403)       # (not from a web page)
            self.assertTrue(json.loads(post(b'{"keep": "forever"}')[1])["ok"])
            self.assertEqual(json.loads(self.req("/api/history")[1])["keep"], "forever")
        finally:
            post(b'{"keep": "2", "sure": true}')
        code, body = self.req("/api/export")
        self.assertEqual((code, body[:8]), (200, b"\xef\xbb\xbfdate,"))
        self.assertIn("days", json.loads(self.req("/api/export?format=json&commands=1")[1]))
        self.assertEqual(self.req("/api/export?format=exe")[0], 400)

    def test_website_can_be_found(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "packaging", "site", "index.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertIn('name="google-site-verification"', page)       # (Google Search Console looks for it again and again)
        self.assertNotIn("noindex", page)
        with open(os.path.join(root, "packaging", "site", "sitemap.xml"), encoding="utf-8") as f:
            self.assertIn(re.search(r'rel="canonical" href="([^"]+)"', page)[1], f.read())
        with open(os.path.join(root, "packaging", "make-repos.sh"), encoding="utf-8") as f:
            publish = f.read()
        for name in re.findall(r'(?:src|srcset)="([\w-]+)\.png"', page):     # (every picture on it is published)
            self.assertIn(name + ":", publish)

    def test_the_fonts_licence_ships_everywhere(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for path in ("Makefile", "packaging/nfpm.yaml", "windows/build.ps1"):
            with open(os.path.join(root, path), encoding="utf-8") as f:
                self.assertIn("OFL-GoogleSans.txt", f.read(), path)
        with open(os.path.join(root, "src", "OFL-GoogleSans.txt"), encoding="utf-8") as f:
            self.assertIn("SIL OPEN FONT LICENSE", f.read().upper())

    def test_post_needs_header_and_right_host(self):
        self.assertEqual(self.req("/api/web", "POST", body=b'{"sites":[]}')[0], 403)
        self.assertEqual(self.req("/", headers={"Host": "evil.example:47778"})[0], 403)
        code, _ = self.req("/api/web", "POST", {"X-Screentime": "1"}, b'{"sites":["a.com"],"browser":"chromium"}')
        self.assertEqual(code, 200)
        self.assertIn("chromium", self.tracker.web)

    def test_theme_api(self):
        code, body = self.req("/api/theme", "POST", {"X-Screentime": "1"}, b'{"primary":"teal"}')
        self.assertEqual((code, json.loads(body)["primary"]), (200, "#5fd7af"))
        self.assertEqual(json.loads(self.req("/api/summary?range=today")[1])["theme"]["primary"], "#5fd7af")
        self.assertEqual(self.req("/api/theme", "POST", {"X-Screentime": "1"}, b'{"primary":"zzz"}')[0], 400)
        self.assertEqual(self.req("/api/theme", "POST", body=b'{"primary":"red"}')[0], 403)
        os.remove(store.THEME_PATH)

    def test_preflight_only_for_extensions(self):
        self.assertEqual(self.req("/api/web", "OPTIONS", {"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(self.req("/api/web", "OPTIONS", {"Origin": "chrome-extension://abc"})[0], 204)


if __name__ == "__main__":
    unittest.main()
