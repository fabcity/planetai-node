"""warn_pg without a database: a fake cursor that holds the three tables in lists, and fake pack modules.
Run: PYTHONPATH=app python3 tests/test_warn_pg.py
"""
import json
import logging
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@127.0.0.1:1/x")
os.environ["NODE_TZ"] = "Asia/Makassar"
os.environ["NODE_KIND"] = "community"
os.environ.pop("WARN_RUN_FRESH_H", None)
os.environ["PACKS_DIR"] = str(Path(__file__).resolve().parent.parent / "packs")
os.environ["PACKS_ENABLED"] = "forecast,coast,fire"
os.environ["PACK_OUT"] = __import__("tempfile").mkdtemp()

import packs  # noqa: E402
import warn as W  # noqa: E402
import warn_pg as P  # noqa: E402

TZ = ZoneInfo("Asia/Makassar")
at = lambda s: datetime.fromisoformat(s).replace(tzinfo=TZ)  # noqa: E731
MIN = timedelta(minutes=1)

WORDS = {
    "possible": {"en": "{icon} Heavy possible {when[en]}, {lo}-{hi} mm.", "id": "{icon} Mungkin {when[id]}, {lo}-{hi} mm."},
    "still_on": {"en": "{icon} Still on for {when[en]}, up to {hi} mm.", "id": "{icon} Masih {when[id]}, sampai {hi} mm."},
    "off": {"en": "{icon} Off for {when[en]}.", "id": "{icon} Batal {when[id]}."},
    "back_on": {"en": "{icon} Back for {when[en]}, up to {hi} mm.", "id": "{icon} Lagi {when[id]}, sampai {hi} mm."},
}
SRC2 = ("forecast-bmkg", "forecast-om")
RAIN = W.Hazard("rain", "fpack", "rain", SRC2, (), 50, 25, "mm", "R", WORDS,
                reads={s: (s,) for s in SRC2})
HEAT = W.Hazard("heat", "fpack", "heat", SRC2, (), 39, 37, "°C", "H", {},          # no words at all: still opens
                reads={s: (s,) for s in SRC2})
SWELL = W.Hazard("swell", "cpack", "waves", ("forecast-marine", "forecast-gfswave"), (), 2.5, 1.25, "m", "S", WORDS,
                 reads={"forecast-marine": ("forecast-marine",), "forecast-gfswave": ("forecast-gfswave",)})
SMOKE = W.Hazard("smoke", "spack", "air", ("forecast-cams", "firms-upwind"), ("calm-morning",), 25, 13, "µg/m³", "M", WORDS,
                 reads={"forecast-cams": ("forecast-cams",), "firms-upwind": ("firms-fires", "forecast-bmkg"),
                        "calm-morning": ("forecast-bmkg",)})


class Cur:
    """The three tables and what P's SQL does to them; nothing else."""

    def __init__(self):
        self.runs, self.heads, self.outcomes, self.sql = [], [], [], []
        self.rows, self.rowcount, self._id = [], 0, 0

    def execute(self, sql, args=()):
        s = " ".join(sql.split())
        self.sql.append((s, args))
        self.rows, self.rowcount = [], 0
        if s.startswith("SELECT DISTINCT ON (source, day) source, day, value, peak_hour, at FROM warn_runs"):
            hazard, days, since = args
            best = {}
            for r in sorted(self.runs, key=lambda r: r["at"]):
                if r["hazard"] == hazard and r["day"] in days and r["at"] >= since:
                    best[(r["source"], r["day"])] = r
            self.rows = [dict(r) for r in best.values()]
        elif s.startswith("INSERT INTO warn_runs"):
            hazard, source, day, value, peak, lead, when = args
            if not any((r["hazard"], r["source"], r["day"], r["at"]) == (hazard, source, day, when) for r in self.runs):
                self.runs.append(dict(hazard=hazard, source=source, day=day, value=value, peak_hour=peak, lead_h=lead, at=when))
        elif s.startswith("SELECT id, state, messages, back_on_used, last_eval_at, last_eval_agree, updated_at FROM warn_heads"):
            self.rows = [dict(h) for h in self.heads if (h["hazard"], h["day"]) == tuple(args)]
        elif s.startswith("INSERT INTO warn_heads"):
            hazard, day, state, texts, opened, updated, last_at, last_agree = args
            assert "%s::jsonb" in s and "sent" not in s.split("VALUES")[0], s     # sent keeps its default, false
            if not any((h["hazard"], h["day"]) == (hazard, day) for h in self.heads):
                self._id += 1
                self.heads.append(dict(id=self._id, hazard=hazard, day=day, state=state, sent=False, texts=json.loads(texts),
                                       opened_at=opened, updated_at=updated, last_eval_at=last_at, last_eval_agree=last_agree,
                                       messages=1, back_on_used=False))
        elif s.startswith("UPDATE warn_heads SET state = 'lapsed'"):
            when, day = args
            for h in self.heads:
                if h["day"] <= day and h["state"] in ("possible", "still_on", "back_on"):
                    h.update(state="lapsed", updated_at=when)
                    self.rowcount += 1
        elif s.startswith("UPDATE warn_heads SET state = %s"):
            state, texts, updated, back_on_state, last_at, last_agree, hid = args
            h = next(h for h in self.heads if h["id"] == hid)
            h.update(state=state, texts=json.loads(texts), updated_at=updated, messages=h["messages"] + 1,
                     back_on_used=h["back_on_used"] or back_on_state, last_eval_at=last_at, last_eval_agree=last_agree)
        elif s.startswith("UPDATE warn_heads SET last_eval_at = %s"):
            last_at, last_agree, hid = args
            next(h for h in self.heads if h["id"] == hid).update(last_eval_at=last_at, last_eval_agree=last_agree)
        elif s.startswith("SELECT 1 FROM warn_outcomes"):
            self.rows = [{"?column?": 1}] if any((o["hazard"], o["day"]) == tuple(args) for o in self.outcomes) else []
        elif s.startswith("INSERT INTO warn_outcomes"):
            hazard, day, value, src, when = args
            if not any((o["hazard"], o["day"]) == (hazard, day) for o in self.outcomes):
                self.outcomes.append(dict(hazard=hazard, day=day, value=value, src=src, made_at=when))
        else:
            raise AssertionError(f"SQL the fake does not know: {s}")

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def fetchall(self):
        return self.rows

    def inserts(self, table):
        return [a for s, a in self.sql if s.startswith(f"INSERT INTO {table}")]


class Mod:
    """A pack's warn.py: `values[(hazard, source)]` is {day: (value, peak)}, `outs[hazard]` the outcome."""

    def __init__(self, values=None, outs=None, boom=()):
        self.values, self.outs, self.boom, self.calls = values or {}, outs or {}, set(boom), []

    def day_values(self, cur, hazard, source, days, tz):
        self.calls.append((hazard, source, list(days)))
        if source in self.boom:
            raise RuntimeError("secret detail that must not be logged")
        return {d: v for d, v in self.values.get((hazard, source), {}).items() if d in days}

    def outcome(self, cur, hazard, day, tz):
        got = self.outs.get(hazard)
        return got(day) if callable(got) else got


REAL_MODULE = packs.module
MODS = {}
HZ = [RAIN, HEAT, SWELL]
REAL_HAZARDS = W.hazards
W.hazards = lambda get=None: list(HZ)
packs.module = lambda pack, name="adapter", on_only=True: MODS.get(pack)


def rd(*sensors):
    return [(datetime(2026, 12, 8, 2, 0, tzinfo=ZoneInfo("UTC")), s, "m", 1.0) for s in sensors]


class Capture(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


cap = Capture()
logging.getLogger("planetai.warn").addHandler(cap)
logging.getLogger("planetai.warn").setLevel(logging.INFO)

NOW = at("2026-12-08T10:00")
D8, D9, D10 = date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 10)

# --- BMKG readings only: run rows for its two hazards, nothing opened, no swell touched
MODS.clear()
MODS["fpack"] = Mod({("rain", "forecast-bmkg"): {D9: (60.0, 14), D10: (5.0, 9)}, ("heat", "forecast-bmkg"): {D9: (38.0, 13)}})
MODS["cpack"] = Mod({("swell", "forecast-marine"): {D9: (3.0, 10)}})
c = Cur()
assert P.after_poll(c, rd("forecast-bmkg"), NOW) == 0
runs = {(r["hazard"], r["source"], r["day"]): r for r in c.runs}
assert set(runs) == {("rain", "forecast-bmkg", D9), ("rain", "forecast-bmkg", D10), ("heat", "forecast-bmkg", D9)}, set(runs)
r = runs[("rain", "forecast-bmkg", D9)]
assert (r["value"], r["peak_hour"], r["at"]) == (60.0, 14, NOW) and r["lead_h"] == 20.0, r    # 06:00 on the 9th is 20 h away
assert runs[("rain", "forecast-bmkg", D10)]["lead_h"] == 44.0
assert c.heads == [] and c.outcomes == []
assert MODS["cpack"].calls == [], "no swell sensor in the readings, so the coast pack is not asked"
print("  BMKG readings alone: run rows for rain and heat, nothing opened, the swell pack not asked")

# --- both agree for tomorrow: one possible, sent false, en and id texts with no placeholder left
MODS["fpack"].values[("rain", "forecast-om")] = {D9: (30.0, 20)}
assert P.after_poll(c, rd("forecast-om"), NOW + 5 * MIN) == 1
assert len(c.heads) == 1, c.heads
h = c.heads[0]
assert (h["hazard"], h["day"], h["state"], h["sent"], h["messages"]) == ("rain", D9, "possible", False, 1), h
assert h["texts"]["en"] == "R Heavy possible tomorrow afternoon, 30-60 mm.", h["texts"]        # the higher source peaks at 14:00
assert h["texts"]["id"] == "R Mungkin besok siang, 30-60 mm.", h["texts"]
assert not any("{" in x or "}" in x for x in h["texts"].values())
assert h["last_eval_agree"] is True and h["opened_at"] == NOW + 5 * MIN
assert [r["source"] for r in c.runs if r["hazard"] == "rain" and r["source"] == "forecast-om"] == ["forecast-om"]
print("  BMKG and the model agreeing for tomorrow: one possible head, sent false, en and id texts filled")

# --- heat with no words at all: the head still opens, with empty texts
MODS["fpack"].values[("heat", "forecast-bmkg")] = {D9: (41.0, 13)}
MODS["fpack"].values[("heat", "forecast-om")] = {D9: (38.5, 14)}
assert P.after_poll(c, rd("forecast-bmkg", "forecast-om"), NOW + 10 * MIN) == 1
heat = next(h for h in c.heads if h["hazard"] == "heat")
assert heat["state"] == "possible" and heat["texts"] == {"en": "", "id": ""}, heat
print("  a hazard without words still opens, with empty texts")

# --- a private node does nothing, and does not touch the database
import placewords  # noqa: E402
os.environ["NODE_KIND"] = "home"
assert placewords.is_house()
p = Cur()
assert P.after_poll(p, rd("forecast-bmkg", "forecast-om"), NOW) == 0 and p.sql == [] and p.runs == []
assert P.outcomes_job(at("2026-12-09T08:00"), p) == 0 and p.sql == []
os.environ["NODE_KIND"] = "community"
print("  a private node: no run rows, no heads, no outcomes, no SQL at all")

# --- no packs on: nothing to do
saved = list(HZ)
HZ.clear()
p = Cur()
assert P.after_poll(p, rd("forecast-bmkg"), NOW) == 0 and p.sql == []
HZ.extend(saved)

# --- a pack's warn.py that raises is logged by type, and the others still run
MODS["fpack"] = Mod({("rain", "forecast-bmkg"): {D9: (60.0, 14)}, ("rain", "forecast-om"): {D9: (30.0, 20)}}, boom={"forecast-om"})
MODS["cpack"] = Mod({("swell", "forecast-marine"): {D9: (3.0, 10)}})
c = Cur()
cap.lines.clear()
assert P.after_poll(c, rd("forecast-bmkg", "forecast-om", "forecast-marine"), NOW) == 0
got = {(r["hazard"], r["source"]) for r in c.runs}
assert ("rain", "forecast-bmkg") in got and ("swell", "forecast-marine") in got and ("rain", "forecast-om") not in got, got
assert any("RuntimeError" in line for line in cap.lines), cap.lines
assert not any("secret detail" in line for line in cap.lines), "the message of the exception is never logged"
assert c.heads == [], "one source failed: the hazard evaluates on one source and never agrees"
print("  a raising warn.py is logged by type; the other sources and packs still write their runs")


class Broken(Cur):
    def execute(self, sql, args=()):
        raise RuntimeError("db is down: postgresql://user:pw@host")


cap.lines.clear()
assert P.after_poll(Broken(), rd("forecast-bmkg"), NOW) == 0
assert cap.lines and all("pw@host" not in line and "db is down" not in line for line in cap.lines), cap.lines
assert P.outcomes_job(at("2026-12-09T08:00"), Broken()) == 0
print("  a failing database never raises out of after_poll or outcomes_job, and nothing of its message is logged")

# --- one day failing leaves the other days of the hazard for that poll
MODS["fpack"] = Mod({("rain", s): {D9: v, D10: v} for s, v in (("forecast-bmkg", (60.0, 14)), ("forecast-om", (30.0, 20)))})


class FailsD9(Cur):
    def execute(self, sql, args=()):
        if sql.lstrip().startswith("SELECT id, state") and args[1] == D9:
            raise RuntimeError("day 9 broke")
        super().execute(sql, args)


c = FailsD9()
cap.lines.clear()
assert P.after_poll(c, rd("forecast-bmkg", "forecast-om"), NOW) == 1
assert [h["day"] for h in c.heads] == [D10] and any("RuntimeError" in line for line in cap.lines), (c.heads, cap.lines)
print("  a day that fails is logged by type and the hazard's other days still evaluate")

# --- a source whose last run is older than WARN_RUN_FRESH_H is ignored
MODS["fpack"] = Mod({("rain", "forecast-bmkg"): {D9: (60.0, 14)}, ("rain", "forecast-om"): {D9: (30.0, 20)}})
c = Cur()
c.runs.append(dict(hazard="rain", source="forecast-bmkg", day=D9, value=60.0, peak_hour=14, lead_h=20.0, at=NOW - timedelta(hours=13)))
assert P.after_poll(c, rd("forecast-om"), NOW) == 0 and c.heads == [], "BMKG has been silent 13 h: one source never agrees"
c = Cur()
c.runs.append(dict(hazard="rain", source="forecast-bmkg", day=D9, value=60.0, peak_hour=14, lead_h=20.0, at=NOW - timedelta(hours=11)))
assert P.after_poll(c, rd("forecast-om"), NOW) == 1 and c.heads[0]["state"] == "possible", "11 h old is still fresh"
os.environ["WARN_RUN_FRESH_H"] = "6"
c = Cur()
c.runs.append(dict(hazard="rain", source="forecast-bmkg", day=D9, value=60.0, peak_hour=14, lead_h=20.0, at=NOW - timedelta(hours=11)))
assert P.after_poll(c, rd("forecast-om"), NOW) == 0, "the window is a setting"
os.environ.pop("WARN_RUN_FRESH_H")
print("  a run older than WARN_RUN_FRESH_H is ignored; the window is a setting")

# --- a source that stops answering pauses an open heads-up; it does not cancel it
MODS["fpack"] = Mod({("rain", "forecast-bmkg"): {D9: (60.0, 14)}, ("rain", "forecast-om"): {D9: (30.0, 20)}})
c = Cur()
assert P.after_poll(c, rd("forecast-bmkg", "forecast-om"), NOW) == 1
head = c.heads[0]
assert (head["state"], head["messages"], head["last_eval_agree"]) == ("possible", 1, True)
opened_eval = head["last_eval_at"]
silent = NOW + timedelta(hours=17, minutes=30)            # the model's last run is 17.5 h old, past the 12 h window
assert P.after_poll(c, rd("forecast-bmkg"), silent) == 0
assert (head["state"], head["messages"], head["last_eval_at"], head["last_eval_agree"]) == ("possible", 1, opened_eval, True), head
assert P.after_poll(c, rd("forecast-bmkg"), silent + 3 * timedelta(hours=1)) == 0 and head["last_eval_at"] == opened_eval
# a source stale for days of a head in "still_on" or "off" is held as well
for state in ("still_on", "off"):
    c2 = Cur()
    c2.heads.append(dict(id=1, hazard="rain", day=D9, state=state, sent=False, texts={}, opened_at=NOW, updated_at=NOW,
                         last_eval_at=NOW, last_eval_agree=state == "still_on", messages=2, back_on_used=False))
    c2.runs.append(dict(hazard="rain", source="forecast-om", day=D9, value=5.0, peak_hour=1, lead_h=1.0, at=NOW - timedelta(hours=20)))
    assert P.after_poll(c2, rd("forecast-bmkg"), NOW) == 0
    assert (c2.heads[0]["state"], c2.heads[0]["messages"], c2.heads[0]["last_eval_at"]) == (state, 2, NOW), (state, c2.heads[0])
# the model comes back and the forecasts no longer agree: the six hours of disagreement start there, not before
MODS["fpack"] = Mod({("rain", "forecast-bmkg"): {D9: (60.0, 14)}, ("rain", "forecast-om"): {D9: (10.0, 20)}})
back = NOW + 18 * timedelta(hours=1)
assert P.after_poll(c, rd("forecast-om"), back) == 0
assert (head["state"], head["last_eval_at"], head["last_eval_agree"]) == ("possible", back, False), head
assert P.after_poll(c, rd("forecast-om"), back + timedelta(hours=5, minutes=59)) == 0 and head["state"] == "possible"
assert P.after_poll(c, rd("forecast-om"), back + timedelta(hours=6, minutes=1)) == 1 and head["state"] == "off", head
# with no heads-up open, a stale source opens nothing
c3 = Cur()
assert P.after_poll(c3, rd("forecast-bmkg"), NOW) == 0 and c3.heads == []
print("  a source that stops answering holds an open heads-up as it is; the off rule starts when the model returns")

# --- an infinite or absurd setting never stops the record
for bad in ("inf", "1e999", "nan", "1e30", "-5", "0"):
    os.environ["WARN_RUN_FRESH_H"] = bad
    assert P._fresh() == timedelta(hours=12), (bad, P._fresh())
os.environ["WARN_RUN_FRESH_H"] = "6"
assert P._fresh() == timedelta(hours=6)
os.environ.pop("WARN_RUN_FRESH_H")
for key in ("WARN_BAR_DAYS", "WARN_BAR_WARNED", "WARN_BAR_FALSE_PER_HIT"):
    for bad in ("inf", "1e999", "nan", "-1"):
        os.environ[key] = bad
        assert P._bar() == (3, 2, 1.0), (key, bad, P._bar())
    os.environ.pop(key)
print("  an infinite, huge or negative freshness window or bar setting is the default")

# --- the real manifests: every source of every hazard is reached by a sensor id some pack writes
import yaml  # noqa: E402

packs.module = REAL_MODULE
real = REAL_HAZARDS()
assert {h.id for h in real} == {"rain", "heat", "swell", "smoke"}, [h.id for h in real]
root = Path(__file__).resolve().parent.parent / "packs"
written = set()
for ch in root.glob("*/channels.yml"):
    written |= {r["source"] for r in yaml.safe_load(ch.read_text()) or []}
for pk in root.glob("*/pack.yaml"):
    for m in (yaml.safe_load(pk.read_text()) or {}).get("metrics") or []:
        if isinstance(m, dict) and m.get("sensor_id"):
            written.add(m["sensor_id"])
for h in real:
    for src in dict.fromkeys(h.sources + h.scored):
        ids = set(h.reads.get(src, (src,)))
        assert ids & written, f"{h.id}: {src} is read from {sorted(ids)}, and no pack writes any of them, so no run is ever recorded"
print("  the real manifests: every source of every hazard, calm-morning included, is triggered by a sensor a pack writes")
packs.module = lambda pack, name="adapter", on_only=True: MODS.get(pack)

# --- scored-only sources are recorded, never part of the agreement
MODS["spack"] = Mod({("smoke", "forecast-cams"): {D9: (30.0, 15)}, ("smoke", "firms-upwind"): {D9: (0.0, None)},
                     ("smoke", "calm-morning"): {D9: (1.0, None)}})
HZ.append(SMOKE)
c = Cur()
assert P.after_poll(c, rd("forecast-cams", "forecast-bmkg"), NOW) == 0
assert {r["source"] for r in c.runs if r["hazard"] == "smoke"} == {"forecast-cams", "firms-upwind", "calm-morning"}
assert c.heads == []
MODS["spack"].values[("smoke", "firms-upwind")] = {D9: (30.0, None)}
assert P.after_poll(c, rd("forecast-bmkg"), NOW + MIN) == 1
sm = c.heads[0]
assert sm["state"] == "possible" and sm["texts"]["en"] == "M Heavy possible tomorrow afternoon, 30-30 mm.", sm["texts"]
HZ.remove(SMOKE)
print("  a scored-only source is written as a run and left out of the agreement; a source with no peak borrows the other's")

# --- the 5-minute poll: no agreement for 7 hours writes `off` once; last_eval_at is the start of the run
RAIN_AGREE = {("rain", "forecast-bmkg"): {D9: (60.0, 14)}, ("rain", "forecast-om"): {D9: (30.0, 20)}}
MODS["fpack"] = Mod(dict(RAIN_AGREE))
MODS["cpack"] = Mod()
c = Cur()
t = at("2026-12-08T10:00")
assert P.after_poll(c, rd("forecast-bmkg", "forecast-om"), t) == 1
MODS["fpack"].values[("rain", "forecast-om")] = {D9: (10.0, 20)}                       # the model drops it
states = ["possible"]
first_no = t + 5 * MIN
for i in range(1, 7 * 12 + 1):
    tt = t + i * 5 * MIN
    changed = P.after_poll(c, rd("forecast-bmkg", "forecast-om"), tt)
    head = c.heads[0]
    if changed:
        states.append(head["state"])
    if tt < first_no + timedelta(hours=6):
        assert head["state"] == "possible", (tt, head["state"])
    assert head["last_eval_agree"] is False and head["last_eval_at"] == first_no, (tt, head["last_eval_at"], head["last_eval_agree"])
assert states == ["possible", "off"], states
off_at = c.heads[0]["updated_at"]
assert off_at == first_no + timedelta(hours=6), off_at
flips = [a for s, a in c.sql if s.startswith("UPDATE warn_heads SET last_eval_at")]
assert len(flips) == 1, "the stored time is written once, when the result flipped, not at every poll"
assert c.heads[0]["messages"] == 2 and c.heads[0]["sent"] is False
print("  evaluating every 5 minutes with no agreement for 7 h: one off, at 6 h after the run began; the start time never moves")

# --- the run rows do not pile up while a source repeats itself
n = len([r for r in c.runs if r["source"] == "forecast-bmkg"])
assert n <= 8, n          # 84 polls over 7 h of the same value: one row an hour
print("  an unchanged value is written at most once an hour, so 84 polls leave", n, "rows")

# --- a flip-flop never produces two possible; no still_on follows within minutes; three messages is the most a day gets
MODS["fpack"] = Mod(dict(RAIN_AGREE))
c = Cur()
t = at("2026-12-08T18:30")                       # inside the 12 h before the day starts
seq = [True, True, False, True, False, False, True]
fire = []
for i, agree in enumerate(seq):
    MODS["fpack"].values[("rain", "forecast-om")] = {D9: (30.0 if agree else 10.0, 20)}
    fire.append(P.after_poll(c, rd("forecast-bmkg", "forecast-om"), t + i * 5 * MIN))
assert len(c.heads) == 1 and fire == [1, 0, 0, 0, 0, 0, 0], (c.heads, fire)
assert c.heads[0]["state"] == "possible" and c.heads[0]["messages"] == 1, "no still_on 5 minutes after the heads-up"
# agreeing every 5 minutes: nothing until 6 h after the heads-up, then the still_on, once
MODS["fpack"].values[("rain", "forecast-om")] = {D9: (30.0, 20)}
seen = []
for k in range(7, 6 * 12 + 3):
    if P.after_poll(c, rd("forecast-bmkg", "forecast-om"), t + k * 5 * MIN):
        seen.append((t + k * 5 * MIN, c.heads[0]["state"]))
assert seen == [(t + timedelta(hours=6), "still_on")], seen
assert c.heads[0]["messages"] == 2 and c.heads[0]["updated_at"] == t + timedelta(hours=6)
# six hours without agreement: off (the third), then agreement again: the cap holds, no back_on
MODS["fpack"].values[("rain", "forecast-om")] = {D9: (10.0, 20)}
start_no = t + timedelta(hours=6, minutes=40)
for k in range(0, 6 * 12 + 2):
    P.after_poll(c, rd("forecast-bmkg", "forecast-om"), start_no + k * 5 * MIN)
assert c.heads[0]["state"] == "off" and c.heads[0]["messages"] == 3, c.heads[0]
MODS["fpack"].values[("rain", "forecast-om")] = {D9: (30.0, 20)}
assert P.after_poll(c, rd("forecast-bmkg", "forecast-om"), start_no + timedelta(hours=7)) == 0
assert c.heads[0]["state"] == "off" and c.heads[0]["messages"] == 3 and c.heads[0]["back_on_used"] is False
print("  a flip-flop opens one head; no still_on within 6 h of it; the cap of three messages stops the fourth")

# --- a head that opens in the last 6 h before its day gets no still_on and ends quietly
MODS["fpack"] = Mod(dict(RAIN_AGREE))
c = Cur()
t = at("2026-12-09T00:30")                       # 5.5 h before the day starts
assert P.after_poll(c, rd("forecast-bmkg", "forecast-om"), t) == 1
for k in range(1, 6 * 12):
    assert P.after_poll(c, rd("forecast-bmkg", "forecast-om"), t + k * 5 * MIN) == 0
assert c.heads[0]["state"] == "possible" and c.heads[0]["messages"] == 1
print("  a head opened inside the last 6 h before its day never gets a still_on")

# --- off, then back_on once when messages remain
MODS["fpack"] = Mod(dict(RAIN_AGREE))
c = Cur()
t = at("2026-12-08T10:00")                       # far from the day: possible, then silence, then off, then back_on
P.after_poll(c, rd("forecast-bmkg", "forecast-om"), t)
MODS["fpack"].values[("rain", "forecast-om")] = {D9: (10.0, 20)}
for k in range(1, 6 * 12 + 3):
    P.after_poll(c, rd("forecast-bmkg", "forecast-om"), t + k * 5 * MIN)
assert c.heads[0]["state"] == "off"
MODS["fpack"].values[("rain", "forecast-om")] = {D9: (30.0, 20)}
assert P.after_poll(c, rd("forecast-bmkg", "forecast-om"), t + timedelta(hours=7)) == 1
assert c.heads[0]["state"] == "back_on" and c.heads[0]["back_on_used"] is True and c.heads[0]["messages"] == 3
assert "Back for tomorrow" in c.heads[0]["texts"]["en"]
print("  off then agreeing again gives one back_on")

# --- time-of-day and day words, and the rendering of every real pack's words
assert P._when(date(2026, 12, 8), date(2026, 12, 8), 7) == {"en": "this morning", "id": "pagi ini"}
assert P._when(date(2026, 12, 8), date(2026, 12, 8), 23)["en"] == "tonight"
assert P._when(date(2026, 12, 8), date(2026, 12, 9), 3) == {"en": "tomorrow night", "id": "besok malam"}   # 03:00 is still the 9th's night
assert P._when(date(2026, 12, 8), date(2026, 12, 10), 19) == {"en": "the day after, in the evening", "id": "lusa malam"}
assert P._when(date(2026, 12, 8), date(2026, 12, 10), None) == {"en": "the day after", "id": "lusa"}
assert P._when(date(2026, 12, 8), date(2026, 12, 9), 17)["id"] == "besok sore" and P._when(date(2026, 12, 8), date(2026, 12, 9), 12)["id"] == "besok siang"
assert P._fmt(52.46, "mm") == "52" and P._fmt(2.54, "m") == "2.5" and P._fmt(39.0, "°C") == "39"

import importlib  # noqa: E402
importlib.reload(W)                              # the real hazards() back, from the real packs
packs.module = REAL_MODULE
real = W.hazards()
assert {h.id for h in real} == {"rain", "heat", "swell", "smoke"}, [h.id for h in real]
for hz in real:
    for st in W.STATES:
        for lang in ("en", "id"):
            txt = W.render(hz, st, lang, P._fill(hz, D10, D9, {hz.sources[0]: (60.0, 14), hz.sources[1]: (30.0, None)}))
            assert txt and "{" not in txt and "}" not in txt, (hz.id, st, lang, txt)
print("  every state of every pack's words renders in en and id with nothing left unfilled")

# --- outcomes: not before 07:00 local; then one row per hazard with an outcome, never for swell, once
W.hazards = lambda get=None: list(HZ)
packs.module = lambda pack, name="adapter", on_only=True: MODS.get(pack)
MODS["fpack"] = Mod(outs={"rain": lambda d: (31.5, "digital-subak (x)"), "heat": None})
MODS["cpack"] = Mod(outs={"swell": None})
c = Cur()
c.heads += [dict(id=1, hazard="rain", day=D8, state="possible", sent=False, texts={}, messages=1, back_on_used=False,
                 last_eval_at=NOW, last_eval_agree=True, opened_at=NOW, updated_at=NOW),
            dict(id=2, hazard="heat", day=D8, state="off", sent=False, texts={}, messages=3, back_on_used=False,
                 last_eval_at=NOW, last_eval_agree=False, opened_at=NOW, updated_at=NOW),
            dict(id=4, hazard="swell", day=date(2026, 12, 6), state="still_on", sent=False, texts={}, messages=2, back_on_used=False,
                 last_eval_at=NOW, last_eval_agree=True, opened_at=NOW, updated_at=NOW),
            dict(id=3, hazard="rain", day=D9, state="possible", sent=False, texts={}, messages=1, back_on_used=False,
                 last_eval_at=NOW, last_eval_agree=True, opened_at=NOW, updated_at=NOW)]
assert P.outcomes_job(at("2026-12-09T06:30"), c) == 0 and c.sql == [] and c.outcomes == [], "before 07:00 nothing is written"
assert P.outcomes_job(at("2026-12-09T07:10"), c) == 1
assert [(o["hazard"], o["day"], o["value"], o["src"]) for o in c.outcomes] == [("rain", D8, 31.5, "digital-subak (x)")], c.outcomes
assert not any(o["hazard"] == "swell" for o in c.outcomes)
assert [h["state"] for h in c.heads] == ["lapsed", "off", "lapsed", "possible"], "an open head of yesterday or an earlier day lapses, an off one stays, tomorrow's is not touched"
assert P.outcomes_job(at("2026-12-09T08:10"), c) == 0 and len(c.outcomes) == 1, "written once"
MODS["fpack"].outs["heat"] = lambda d: (40.2, "median of 3 outdoor stations at 13:00")      # a later hour, the stations reported
assert P.outcomes_job(at("2026-12-09T09:10"), c) == 1 and {o["hazard"] for o in c.outcomes} == {"rain", "heat"}
MODS["cpack"] = Mod(outs={"swell": lambda d: (1.0, "x")})
assert P.outcomes_job(at("2026-12-09T10:10"), c) == 1, "(a pack that gave a swell outcome would be written: the rule is the pack's)"
c2 = Cur()
MODS["fpack"] = Mod(outs={"rain": lambda d: 1 / 0, "heat": lambda d: (41.0, "x")})
cap.lines.clear()
assert P.outcomes_job(at("2026-12-09T07:10"), c2) == 2 and {o["hazard"] for o in c2.outcomes} == {"heat", "swell"}
assert any("ZeroDivisionError" in line for line in cap.lines)
print("  outcomes: nothing before 07:00; then one row per hazard that has one, once; yesterday's open heads lapse")

# what the page says the node watches for: each rule with a forecast behind it, and the days its own agreement holds
import feeds  # noqa: E402

c4, now4, d1, d2 = Cur(), at("2026-12-09T09:00"), date(2026, 12, 10), date(2026, 12, 11)
run = lambda hz, src, day, v, when=now4: c4.runs.append(dict(hazard=hz, source=src, day=day, value=v, peak_hour=14, lead_h=20, at=when))  # noqa: E731
run("rain", "forecast-bmkg", d1, 60), run("rain", "forecast-om", d1, 30)      # one over its line, the other past half
run("rain", "forecast-bmkg", d2, 60), run("rain", "forecast-om", d2, 5)       # only one of the two says so
run("heat", "forecast-om", d1, 41)                                             # one source alone never agrees
run("swell", "forecast-marine", d1, 3, now4 - timedelta(days=3))               # too old to be a forecast
W_hazards, W.hazards = W.hazards, lambda *a, **k: [RAIN, HEAT, SWELL, SMOKE]
seen = P.watching([d1, d2], now4, c4)
assert [(x["key"], x["line"], x["unit"], x["crosses"]) for x in seen] == \
    [("rain", 50, "mm", ["2026-12-10"]), ("heat", 39, "°C", [])], seen
assert seen[0]["sources"] == ["forecast-bmkg", "forecast-om"] and seen[1]["sources"] == ["forecast-om"]
assert [x["day_starts"] for x in seen] == [6, 6], "a rule says its days run from 06:00"
labels = {f["name"]: f["label"] for f in feeds.catalogue("en")}
assert seen[0]["label"]["en"] == labels["rain"] and set(seen[0]["label"]) == {"en", "id"}, seen[0]["label"]
# a source that was switched off left its last runs behind: they neither count nor are named, and a rule with nothing else goes
without = P.watching([d1, d2], now4, c4, off={"forecast-om"})
assert [(x["key"], x["sources"], x["crosses"]) for x in without] == [("rain", ["forecast-bmkg"], [])], without
is_house, P.placewords.is_house = P.placewords.is_house, lambda: True
assert P.watching([d1, d2], now4, c4) == [], "a home runs no warning rules"
P.placewords.is_house = is_house
W.hazards = lambda *a, **k: 1 / 0
assert P.watching([d1, d2], now4, c4) == [], "a fault here never takes the forecast down"
W.hazards = W_hazards
print("  watching: a rule with a forecast behind it, the days both sources agree, nothing on a home")

print("warn_pg: the record of every run, shadow heads-ups and the daily outcomes")
