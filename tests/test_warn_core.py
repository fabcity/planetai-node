"""The pure core of warnings ahead: days, agreement, state steps, scorecard, proposals, rendering.

    PYTHONPATH=app python3 tests/test_warn_core.py
"""
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
os.environ.setdefault("DATABASE_URL", "postgresql://unused/never-connected")

import warn as W  # noqa: E402

TZ = ZoneInfo("Asia/Makassar")
at = lambda s: datetime.fromisoformat(s).replace(tzinfo=TZ)  # noqa: E731

# --- days
assert W.day_of(at("2026-12-09T23:00"), TZ) == date(2026, 12, 9)
assert W.day_of(at("2026-12-10T04:00"), TZ) == date(2026, 12, 9)      # night belongs to the evening before
assert W.day_of(at("2026-12-10T06:00"), TZ) == date(2026, 12, 10)
assert W.day_of(datetime.fromisoformat("2026-12-09T20:30+00:00"), TZ) == date(2026, 12, 9)   # 04:30 local on the 10th
assert W.days_ahead(at("2026-12-09T08:00"), TZ) == [date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)]
assert W.days_ahead(at("2026-12-09T13:00"), TZ) == [date(2026, 12, 10), date(2026, 12, 11)]
assert W.days_ahead(at("2026-12-10T02:00"), TZ) == [date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)]
assert W.days_ahead(at("2026-12-09T11:59"), TZ)[0] == date(2026, 12, 9)
assert W.days_ahead(at("2026-12-09T12:00"), TZ)[0] == date(2026, 12, 10)

# --- agreement
rain = W.Hazard("rain", "forecast", "rain", ("forecast-bmkg", "forecast-om"), (), 50, 25, "mm", "🌧️", {})
assert W.agrees(rain, {"forecast-bmkg": 52, "forecast-om": 26})
assert W.agrees(rain, {"forecast-bmkg": 26, "forecast-om": 52})
assert not W.agrees(rain, {"forecast-bmkg": 52, "forecast-om": 24})
assert not W.agrees(rain, {"forecast-bmkg": 40, "forecast-om": 40})       # neither is at the line
assert not W.agrees(rain, {"forecast-bmkg": 52})                          # one source never agrees
assert not W.agrees(rain, {"forecast-bmkg": 52, "forecast-om": None})
assert W.agrees(rain, {"forecast-bmkg": 52, "forecast-om": 26, "other": 0})   # only h.sources count
assert not W.agrees(rain, {"other-a": 99, "other-b": 99})
smoke = W.Hazard("smoke", "fires", "air", ("cams", "fires"), (), 25, 13, "µg/m³", "x", {},
                 reach=1, per_source={"fires": (1, 1)})
assert smoke.reach == 1 and smoke.reads == {}
assert W.agrees(smoke, {"cams": 25, "fires": 1})                          # the fires source has its own line
assert W.agrees(smoke, {"cams": 13, "fires": 1})                          # fires at its line, cams at half
assert not W.agrees(smoke, {"cams": 12, "fires": 1})
assert not W.agrees(smoke, {"cams": 30, "fires": 0})                      # fires below its own half
try:
    rain.line = 1
    raise SystemExit("Hazard must be frozen")
except AttributeError:
    pass

# --- states
t0 = at("2026-12-08T09:00")
day_start = at("2026-12-10T06:00")
h = timedelta(hours=1)
MIN = timedelta(minutes=1)
S = W.step
assert S(None, True, t0, day_start, None, 0, False) == "possible"
assert S("possible", False, t0 + 6 * h, day_start, (t0, True), 1, False) is None
assert S("possible", True, t0 + 12 * h, day_start, (t0 + 6 * h, False), 1, False) is None
# two evaluations without agreement, 6 h apart -> off
assert S("possible", False, t0 + 12 * h, day_start, (t0 + 6 * h, False), 1, False) == "off"
assert S("possible", False, t0 + 8 * h, day_start, (t0 + 6 * h, False), 1, False) is None
assert S("possible", False, t0 + 6 * h, day_start, None, 1, False) is None            # no earlier evaluation
assert S("still_on", False, t0 + 12 * h, day_start, (t0 + 6 * h, False), 2, False) == "off"
# within 12 h of the day's start and still agreeing -> still_on, once
assert S("possible", True, at("2026-12-09T19:00"), day_start, (at("2026-12-09T13:00"), True), 1, False) == "still_on"
assert S("possible", True, at("2026-12-09T17:59"), day_start, (at("2026-12-09T13:00"), True), 1, False) is None
assert S("possible", True, at("2026-12-09T18:00"), day_start, (at("2026-12-09T13:00"), True), 1, False) == "still_on"
assert S("still_on", True, at("2026-12-09T23:00"), day_start, (at("2026-12-09T19:00"), True), 2, False) is None
# a still_on follows a heads-up only 6 h after its state last changed (changed_at); without it, as before
opened = at("2026-12-09T20:00")
for gap, want in ((timedelta(minutes=5), None), (timedelta(hours=5, minutes=59), None), (6 * h, "still_on"), (7 * h, "still_on")):
    assert S("possible", True, opened + gap, day_start, (opened, True), 1, False, opened) == want, (gap, want)
assert S("possible", True, opened + 5 * MIN, day_start, (opened, True), 1, False) == "still_on", "no changed_at, no wait"
assert S("possible", True, opened + 5 * MIN, day_start, (opened, True), 1, False, None) == "still_on"
assert S("possible", True, at("2026-12-09T17:59"), day_start, (at("2026-12-09T08:00"), True), 1, False, at("2026-12-09T08:00")) is None   # still outside the 12 h
assert S("possible", True, at("2026-12-09T18:00"), day_start, (at("2026-12-09T08:00"), True), 1, False, at("2026-12-09T08:00")) == "still_on"
assert S("possible", False, opened + 6 * h, day_start, (opened, False), 1, False, opened) == "off", "off keeps its own rule"
assert S("off", True, opened + 5 * MIN, day_start, (opened, True), 2, False, opened) == "back_on", "back_on has no gap"
# possible is only opened from nothing
assert S("possible", True, t0, day_start, None, 1, False) is None
assert S("off", False, t0 + 12 * h, day_start, (t0 + 6 * h, False), 2, False) is None
assert S("lapsed", True, t0, day_start, None, 1, False) is None
assert S(None, False, t0, day_start, None, 0, False) is None
assert S(None, True, at("2026-12-09T19:00"), day_start, None, 0, False) == "possible"
# back on, once
assert S("off", True, at("2026-12-09T19:00"), day_start, (at("2026-12-09T13:00"), True), 2, False) == "back_on"
assert S("off", True, at("2026-12-09T19:00"), day_start, (at("2026-12-09T13:00"), False), 2, True) is None
assert S("possible", True, at("2026-12-09T19:00"), day_start, (at("2026-12-09T13:00"), False), 2, True) == "still_on"
# at most three messages a hazard and day
assert S("back_on", False, at("2026-12-10T01:00"), day_start, (at("2026-12-09T19:00"), False), 3, True) is None
assert S(None, True, t0, day_start, None, 3, False) is None
assert S("possible", False, t0 + 12 * h, day_start, (t0 + 6 * h, False), 3, False) is None
assert S("off", True, at("2026-12-09T19:00"), day_start, None, 3, False) is None
assert S("possible", False, t0 + 12 * h, day_start, (t0 + 6 * h, False), 2, False) == "off"



def run_steps(times, agree_at, day_start):
    """Carry state, last_eval (the start of the current run of identical results) and sent through evaluations."""
    state, last, sent, used, out = None, None, 0, False, []
    for t in times:
        a = agree_at(t)
        new = S(state, a, t, day_start, last, sent, used)
        if last is None or last[1] != a:
            last = (t, a)
        if new:
            out.append((t.strftime("%d %H:%M"), new))
            state, sent, used = new, sent + 1, used or new == "back_on"
    return out


# agreement flips every 6 h: possible once, still_on inside the last 12 h, never off
alt = [at("2026-12-08T09:00") + n * 6 * h for n in range(8)]                 # 8th 09:00 .. 10th 03:00
flip = lambda t: alt.index(t) % 2 == 0  # noqa: E731
assert run_steps(alt, flip, day_start) == [("08 09:00", "possible"), ("09 21:00", "still_on")]
# agreement for an hour, then none, every ten minutes for 10 h: off once, 6 h after the disagreement began
ten = [at("2026-12-08T09:00") + n * timedelta(minutes=10) for n in range(0, 6 * 11 + 1)]   # to 20:00
drop = lambda t: t < at("2026-12-08T10:00")  # noqa: E731
assert run_steps(ten, drop, day_start) == [("08 09:00", "possible"), ("08 16:00", "off")]
# still agreeing every ten minutes right up to the day: possible, then still_on once
near = [at("2026-12-08T09:00") + n * timedelta(minutes=10) for n in range(0, 6 * 45)]    # to 9th 21:50
assert run_steps(near, lambda t: True, day_start) == [("08 09:00", "possible"), ("09 18:00", "still_on")]

# --- scorecard
rows = [  # one hit, one miss, one false alarm, one right off, one with no outcome
    {"day": date(2026, 12, 1), "lead": "tomorrow", "sources": {"forecast-bmkg": 60, "forecast-om": 30}, "outcome": 55, "opened": True, "final_state": "still_on"},
    {"day": date(2026, 12, 2), "lead": "tomorrow", "sources": {"forecast-bmkg": 10, "forecast-om": 5}, "outcome": 70, "opened": False, "final_state": None},
    {"day": date(2026, 12, 3), "lead": "tomorrow", "sources": {"forecast-bmkg": 60, "forecast-om": 40}, "outcome": 4, "opened": True, "final_state": "still_on"},
    {"day": date(2026, 12, 4), "lead": "tomorrow", "sources": {"forecast-bmkg": 60, "forecast-om": 40}, "outcome": 0, "opened": True, "final_state": "off"},
    {"day": date(2026, 12, 5), "lead": "tomorrow", "sources": {"forecast-bmkg": 0, "forecast-om": 0}, "outcome": None, "opened": False, "final_state": None},
]
card = W.scorecard(rows, 50, 25)
c = card["tomorrow"]["pair"]
assert (c["hits"], c["misses"], c["false_alarms"], c["right_offs"], c["days_reached"]) == (1, 1, 1, 1, 2)
assert c["wrong_offs"] == 0
assert set(card) == {"today", "tomorrow", "after"}
assert card["today"]["pair"] == dict(hits=0, misses=0, false_alarms=0, right_offs=0, wrong_offs=0, days_reached=0)
assert set(card["after"]) == {"pair", "forecast-bmkg", "forecast-om"}
b = card["tomorrow"]["forecast-bmkg"]      # 60 reached 55 | 10 missed 70 | 60 false on 4 | 60 false on 0
assert (b["hits"], b["misses"], b["false_alarms"], b["right_offs"], b["wrong_offs"], b["days_reached"]) == (1, 1, 2, 0, 0, 2)
o = card["tomorrow"]["forecast-om"]        # 30 missed 55 | 5 missed 70 | 40 and 40 quiet
assert (o["hits"], o["misses"], o["false_alarms"], o["days_reached"]) == (0, 2, 0, 2)
assert not W.bar_met(card, 3, 2, 1)
# a wrong off: reached, but the heads-up was taken back
w = W.scorecard([{"day": date(2026, 12, 6), "lead": "after", "sources": {"a": 60, "b": 40}, "outcome": 80, "opened": True, "final_state": "off"}], 50, 25)
assert (w["after"]["pair"]["wrong_offs"], w["after"]["pair"]["hits"], w["after"]["pair"]["days_reached"]) == (1, 0, 1)
# a source missing from a day never warned
m = W.scorecard([{"day": date(2026, 12, 6), "lead": "today", "sources": {"a": 60}, "outcome": 80, "opened": False, "final_state": None},
                 {"day": date(2026, 12, 7), "lead": "today", "sources": {"a": None, "b": 70}, "outcome": 80, "opened": False, "final_state": None}], 50, 25)
assert (m["today"]["a"]["hits"], m["today"]["a"]["misses"], m["today"]["b"]["hits"], m["today"]["b"]["misses"]) == (1, 1, 1, 1)
assert W.scorecard([], 50, 25)["tomorrow"]["pair"]["hits"] == 0
assert W.scorecard([{"day": date(2026, 12, 6), "lead": "week", "sources": {"a": 60}, "outcome": 80, "opened": False, "final_state": None}], 50, 25)["today"]["pair"]["misses"] == 0
# the bar: days that reached, hits among them, false alarms per hit
good = {"tomorrow": {"pair": dict(hits=2, misses=1, false_alarms=2, right_offs=0, wrong_offs=0, days_reached=3)}}
assert W.bar_met(good, 3, 2, 1)
assert not W.bar_met(good, 4, 2, 1)
assert not W.bar_met(good, 3, 3, 1)
assert not W.bar_met(good, 3, 2, 0.5)
assert W.bar_met({"tomorrow": {"pair": dict(hits=2, misses=0, false_alarms=0, right_offs=0, wrong_offs=0, days_reached=3)}}, 3, 2, 0)
assert not W.bar_met(W.scorecard([], 50, 25), 3, 2, 1)

# --- proposals
p = {x["line"]: x for x in W.proposals(rows, [40, 50, 60], lambda l: l / 2)}
assert p[50] == {"line": 50, "hits": 1, "misses": 1, "false_alarms": 2}   # recomputed: the off day is a false alarm too
assert p[40]["hits"] == 1 and p[40]["misses"] == 1 and p[40]["false_alarms"] == 2
assert p[60] == {"line": 60, "hits": 0, "misses": 1, "false_alarms": 3}   # opens on the 60/30 day too, but 55 stays under 60
assert [x["line"] for x in W.proposals(rows, [40, 50, 60], lambda l: l / 2)] == [40, 50, 60]
assert W.proposals([], [50], lambda l: l / 2) == [{"line": 50, "hits": 0, "misses": 0, "false_alarms": 0}]
assert W.proposals([{"day": 1, "lead": "tomorrow", "sources": {"a": 60}, "outcome": 70, "opened": True, "final_state": None}], [50], lambda l: l / 2)[0]["misses"] == 1

# --- rendering
rain = W.Hazard("rain", "forecast", "rain", ("a", "b"), (), 50, 25, "mm", "x", {
    "possible": {"en": "Rain may reach {mm} mm {day}.", "id": "Hujan bisa {mm} mm {day}."},
    "off": {"en": "The rain {day} now looks lighter."}})
assert W.render(rain, "possible", "en", {"mm": 52, "day": "tomorrow"}) == "Rain may reach 52 mm tomorrow."
assert W.render(rain, "possible", "id", {"mm": 52, "day": "besok"}) == "Hujan bisa 52 mm besok."
assert W.render(rain, "possible", "es", {"mm": 52, "day": "tomorrow"}) == "Rain may reach 52 mm tomorrow."
assert W.render(rain, "off", "id", {"day": "tomorrow"}) == "The rain tomorrow now looks lighter."
assert W.render(rain, "possible", "en", {"mm": None, "day": "tomorrow"}) == "Rain may reach — mm tomorrow."
assert W.render(rain, "back_on", "en", {}) == ""
print("warn core: days, agreement, states, scorecard")
