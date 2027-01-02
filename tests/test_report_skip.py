"""A report with nothing in it is not sent (REPORT_SKIP_EMPTY, docs/SPEC_alerts.md §10).

Node #1 sent four reports a day and most of them ended "Nothing needs doing before the next report". The keeper's
words, 2 January 2027: "too many and most say nothing". What is held here: a report that has something to tell always
goes; the report the day's rhythm starts from always goes, so a quiet house still hears from its node once a day;
the report that carries a night held by quiet hours always goes and is the only one that opens "Overnight and this
morning"; a skipped report is still written, because the row is the lock and the page shows it; and the next report
that is sent covers everything since the last one somebody read.
Run: PYTHONPATH=app python3 tests/test_report_skip.py
"""
import os
import sys
from datetime import datetime, timedelta

os.environ.setdefault("DATABASE_URL", "postgresql://x/x")
os.environ.setdefault("NODE_TZ", "Asia/Makassar")
sys.path.insert(0, "app")

import report  # noqa: E402
import settings as st  # noqa: E402

# ---------------------------------------------------------------- the setting
assert st.RUNTIME["REPORT_SKIP_EMPTY"][0] == "alerts" and "REPORT_SKIP_EMPTY" in st.PUBLIC
assert st.CHOICES["REPORT_SKIP_EMPTY"] == ("1", "0")
assert "(default)" in st.RUNTIME["REPORT_SKIP_EMPTY"][4] and "first report of each day always goes" in st.RUNTIME["REPORT_SKIP_EMPTY"][4]

# ---------------------------------------------------------------- the sheet says whether it had anything to tell
META = {"node": "n", "locale": "en", "tz": "Asia/Makassar", "local_time": "12:00", "local_date": "2026-12-30",
        "local_weekday": "Wednesday", "local_hour": 12, "window_hours": 6, "held_hours": 0,
        "folds_a_held_report": False, "truncated": 0}
ROOM = {"sensor_id": "k", "name": "Kitchen", "metric": "pm25", "indoor": True, "local": True, "kind": "sensor",
        "mean_15m": 6.0, "mean_1h": 6.0, "last": 6.0}
CALM = {"meta": META, "now": [ROOM], "series": [], "alerts": [], "open_act": [], "open_events": [], "sensors_quiet": [],
        "observations": [], "rules": [], "health": {"ok": True, "checks": []}, "facility": None}


def told(b):
    said = []
    text = report.sheet(b, "en", said)
    return said, text


said, text = told(CALM)
assert said == [] and report.T["en"]["todo_none"] in text, (said, text)
assert report.sheet(CALM, "en") == text, "asking what it said must not change what it says"

loud = {**CALM, "series": [{"sensor_id": "k", "metric": "pm25", "name": "Kitchen", "local": True, "indoor": True,
                            "kind": "sensor", "notability": 4.0, "usual": 6.0, "mean": 40.0}]}
assert told(loud)[0] == ["happened"], told(loud)
stopped = {**CALM, "sensors_quiet": [{"sensor_id": "p", "name": "Porch", "indoor": False, "local": True, "silent_hours": 9}]}
assert "todo" in told(stopped)[0], told(stopped)
failing = {**CALM, "health": {"ok": False, "checks": [{"check": "a backup in the last 2 days", "ok": False, "fix": "run planetai backup"}]}}
assert "todo" in told(failing)[0], told(failing)
not_theirs = {**CALM, "health": {"ok": False, "checks": [{"check": "no source errors", "ok": False, "fix": "errors: open-meteo 429"}]}}
assert told(not_theirs)[0] == [], "a source refusing is not the household's to fix, and is no reason to write to them"
hot = {**CALM, "open_events": [{"issue": "heat", "kind": "sustained", "at": "2026-12-30T10:00:00+08:00", "rooms": ["Kitchen"]}]}
assert "happened" in told(hot)[0], told(hot)
print("the sheet says when it has something to tell: what happened, or something to do; a calm one says neither")

# ---------------------------------------------------------------- the loop: which reports go
SRC = open("app/main.py").read()
code = SRC[SRC.index("def _held_hours"):SRC.index("def _morning")]


def day(hours, bundles, quiet_hours=(), skip="1", memory_at=(), before=(), anchor=6):
    """Run the loop at each local hour of one day. `bundles` maps an hour to the bundle the node has then."""
    rows, sent, logged = list(before), [], []

    class Cur:
        def execute(self, sql, args=None):
            s = " ".join(sql.split())
            self.one = None
            if s.startswith("SELECT 1 FROM reports WHERE due_local ="):
                self.one = {"x": 1} if any(r["due_local"] == args[0] for r in rows) else None
            elif s.startswith("SELECT coalesce(max(coalesce(due_local, ts)) FILTER (WHERE sent)"):
                done = [r["due_local"] for r in rows if r["sent"]]
                held = [r["due_local"] for r in rows if r["held_quiet"]]
                self.one = {"since": max(done) if done else (min(held) - timedelta(hours=args["every"]) if held else None)}
            elif s.startswith("SELECT 1 FROM reports WHERE held_quiet AND ts >"):
                last = max([r["due_local"] for r in rows if r["sent"]], default=datetime.min)
                self.one = {"x": 1} if any(r["held_quiet"] and r["due_local"] > last for r in rows) else None
            elif s.startswith("INSERT INTO reports"):
                rows.append({"due_local": args[0], "window": args[1], "text": args[2], "sent": args[4], "held_quiet": args[5]})
                self.one = {"id": len(rows)}
            else:
                raise AssertionError(f"a query this test does not know: {s[:90]}")

        def fetchone(self):
            return self.one

    class NS:
        pass

    now = {}
    rep, sett, packs_, log, placewords = NS(), NS(), NS(), NS(), NS()
    rep.bundle = lambda cur, every, held_hours=0: {**bundles.get(now["h"], CALM), "meta": {**META, "window_hours": every + held_hours,
                                                                                            "folds_a_held_report": bool(held_hours)}}
    rep.sheet, rep.held_hours = report.sheet, report.held_hours
    sett.get = lambda k, d=None: skip if k == "REPORT_SKIP_EMPTY" else d
    sett.num = lambda k, d=0: anchor if k == "REPORT_ANCHOR" else d
    packs_.emit = lambda *a: None
    log.info = lambda *a: logged.append(a[0] % a[1:])
    placewords.is_house = lambda: True
    g = dict(report=rep, settings=sett, packs=packs_, log=log, placewords=placewords, Jsonb=lambda x: x,
             _local_now=lambda: datetime(2026, 12, 30, now["h"], 5), _report_hours=lambda: [0, 6, 12, 18],
             _report_every=lambda: 6, LOCALE=lambda: "en", _quiet=lambda lvl: now["h"] in quiet_hours,
             _morning=lambda cur, due, used: "yesterday, in a sentence" if now["h"] in memory_at else "",
             notify=lambda lvl, text, home="", home_before_last=False: sent.append((now["h"], text, home)))
    exec(code, g)
    for h in hours:
        now["h"] = h
        g["run_report"](Cur())
        g["run_report"](Cur())          # a second minute inside the window: the row is the lock
    return rows, sent, logged


# a calm day: four reports due, the night's held, and one message reaches the phone
rows, sent, logged = day([0, 6, 12, 18], {}, quiet_hours=(0,))
assert [r["due_local"].hour for r in rows] == [0, 6, 12, 18], "every due report is written, sent or not: the row is the lock"
assert [h for h, _, _ in sent] == [6], f"a calm day is one message, the morning's: {[h for h, _, _ in sent]}"
assert sent[0][1].startswith(report.T["en"]["folded"]), "the morning after a held night opens with the night"
assert [(r["sent"], r["held_quiet"]) for r in rows] == [(False, True), (True, False), (False, False), (False, False)], rows
assert sum("not sent: nothing new" in x for x in logged) == 2, logged

# something happens at noon: that report goes, and says so without "Overnight"
rows, sent, _ = day([0, 6, 12, 18], {12: loud}, quiet_hours=(0,))
assert [h for h, _, _ in sent] == [6, 12], [h for h, _, _ in sent]
assert not sent[1][1].startswith(report.T["en"]["folded"]), sent[1][1]

# nothing at noon, something at six in the evening: the evening report covers both windows, and is no night
rows, sent, _ = day([0, 6, 12, 18], {18: stopped}, quiet_hours=(0,))
assert [h for h, _, _ in sent] == [6, 18], [h for h, _, _ in sent]
assert rows[3]["window"] == 12, f"the report that goes covers everything since the last one read: {rows[3]['window']} h"
assert not sent[1][1].startswith(report.T["en"]["folded"]), "a skipped noon is not a night"

# no quiet hours at all: the report the day starts from still goes, and only that one. Never one at midnight to say
# that nothing happened.
rows, sent, _ = day([0, 6, 12, 18], {})
assert [h for h, _, _ in sent] == [6], [h for h, _, _ in sent]
assert not sent[0][1].startswith(report.T["en"]["folded"]), "no night was held, so none is announced"
rows, sent, _ = day([0, 6, 12, 18], {}, anchor=18)
assert [h for h, _, _ in sent] == [18], "the day starts where the household set it"

# the morning memory rides the first report it can; a report carrying it is never skipped
rows, sent, _ = day([0, 6, 12, 18], {}, memory_at=(12,))
assert [h for h, _, _ in sent] == [6, 12] and sent[1][2] == "yesterday, in a sentence", sent

# the household that wants every report sets 0 and gets the four of them
rows, sent, _ = day([0, 6, 12, 18], {}, skip="0")
assert [h for h, _, _ in sent] == [0, 6, 12, 18], [h for h, _, _ in sent]

print("a calm day is one message; a report with something to tell always goes; a skipped one is written and folded into the next")
