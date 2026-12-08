"""The arithmetic of the smoke-day record: usual, smoke hours, wind sector, one row per local day.

Run: python3 tests/test_smoke_core.py
smoke_core.py is pure (stdlib only), so nothing here needs a database or a network.
"""
import importlib.util
import os
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("smoke_core", os.path.join(ROOT, "packs", "fire", "smoke_core.py"))
S = importlib.util.module_from_spec(_spec)
sys.modules["smoke_core"] = S
_spec.loader.exec_module(S)

BALI = ZoneInfo("Asia/Makassar")
MADRID = ZoneInfo("Europe/Madrid")


def buckets_of(tz, start, days):
    """Local hourly buckets covering `days` local days from the local midnight of `start`, walked as real instants."""
    t = datetime(start.year, start.month, start.day, tzinfo=tz).astimezone(timezone.utc)
    end = datetime(start.year, start.month, start.day, tzinfo=tz).astimezone(timezone.utc)
    d = start
    while True:
        d += timedelta(days=1)
        if (d - start).days >= days:
            end = datetime(d.year, d.month, d.day, tzinfo=tz).astimezone(timezone.utc)
            break
    out = []
    while t < end:
        out.append(t.astimezone(tz))
        t += timedelta(hours=1)
    return out


def flat(tz, days, v=10.0, n=5, start=date(2026, 10, 1)):
    b = buckets_of(tz, start, days)
    return b, [v] * len(b), [n] * len(b)


def test_usual_needs_seven_days():
    b, s, c = flat(BALI, 9)
    i = [k for k, t in enumerate(b) if t.date() == date(2026, 10, 7) and t.hour == 5][0]
    assert S.usual_at(s, b, i) is None, "six prior days"
    i = [k for k, t in enumerate(b) if t.date() == date(2026, 10, 8) and t.hour == 5][0]
    assert S.usual_at(s, b, i) == 10.0
    for k, t in enumerate(b):
        if t.hour == 5 and t.date() < date(2026, 10, 8):
            s[k] = float(t.day)
    assert S.usual_at(s, b, i) == 4.0, "median of 1..7"
    assert S.rule_id() == "25/1.5/2/3/14"


def one_judged(usual, value, count=5):
    b, s, c = flat(BALI, 10, usual)
    i = len(b) - 1
    s[i], c[i] = value, count
    return S.judge(s, c, b)[i]


def test_smoke_hour_needs_line_and_ratio():
    assert one_judged(10, 36) is True
    assert one_judged(10, 30) is True
    assert one_judged(5, 20) is False, "over 1.5 times its usual but under the line"
    assert one_judged(30, 40) is False


def test_fewer_than_three_stations_is_unjudged():
    assert one_judged(10, 80, 2) is None
    assert one_judged(10, None) is None


def test_no_usual_is_unjudged():
    b, s, c = flat(BALI, 3)
    assert S.judge(s, c, b) == [None] * len(b)


def test_sector_edges():
    assert [S.sector(d) for d in (0, 22.4, 22.5, 337.5, 359.9, 180)] == ["N", "N", "NE", "N", "N", "S"]


def test_wind_across_north():
    assert S.wind_of([(350, 3), (10, 3)]) == ("ok", "N")


def test_wind_calm_and_mixed():
    assert S.wind_of([(90, 0.5), (95, 0.4)]) == ("calm", None)
    assert S.wind_of([(0, 3), (120, 3)]) == ("mixed", None)
    assert S.wind_of([]) == ("none", None)


def day_fixture():
    b, s, c = flat(BALI, 20)
    wind = {}
    for k, t in enumerate(b):
        if t.date() == date(2026, 10, 16) and t.hour in (17, 18, 19):
            s[k] = 50.0
            wind[t] = (315, 3, "measured")
    return b, s, c, wind


def test_day_row():
    b, s, c, wind = day_fixture()
    rows = {r["day"]: r for r in S.days_of(s, c, b, wind)}
    r = rows[date(2026, 10, 16)]
    assert (r["smoke_hours"], r["judged_hours"], r["high_hours"], r["peak"], r["first_hour"]) == (3, 24, 3, 50.0, 17)
    assert (r["sector"], r["wind"], r["stations"]) == ("NW", "measured", 5)
    assert r["hour_mask"] == (1 << 17) | (1 << 18) | (1 << 19)
    q = rows[date(2026, 10, 17)]
    assert q["smoke_hours"] == 0 and q["first_hour"] is None and q["sector"] is None and q["hour_mask"] == 0


def test_first_fourteen_days_have_no_row():
    b, s, c, wind = day_fixture()
    rows = S.days_of(s, c, b, wind)
    assert rows[0]["day"] == date(2026, 10, 15) and len(rows) == 6


def test_always_high_place_counts_high_hours():
    b, s, c = flat(BALI, 20, 60.0)
    r = S.days_of(s, c, b, {})[0]
    assert r["smoke_hours"] == 0 and r["high_hours"] == 24 and r["judged_hours"] == 24


def test_silent_day_is_not_clean():
    b, s, c = flat(BALI, 20)
    for k, t in enumerate(b):
        if t.date() == date(2026, 10, 16):
            s[k], c[k] = None, 0
    rows = {r["day"]: r for r in S.days_of(s, c, b, {})}
    assert rows[date(2026, 10, 16)]["judged_hours"] == 0 and rows[date(2026, 10, 16)]["smoke_hours"] == 0


def test_partial_edge_days_are_left_out():
    b, s, c = flat(BALI, 20)
    rows = S.days_of(s[3:-5], c[3:-5], b[3:-5], {})
    assert rows[0]["day"] == date(2026, 10, 16) and rows[-1]["day"] == date(2026, 10, 19)


def test_wind_label_forecast_calm_none():
    b, s, c = flat(BALI, 20)
    wind = {}
    for k, t in enumerate(b):
        if t.date() == date(2026, 10, 16) and t.hour in (17, 18):
            s[k] = 50.0
            wind[t] = (90, 3, "forecast")
        if t.date() == date(2026, 10, 17) and t.hour == 3:
            s[k] = 50.0
            wind[t] = (90, 0.2, "measured")
        if t.date() == date(2026, 10, 18) and t.hour == 3:
            s[k] = 50.0
    rows = {r["day"]: r for r in S.days_of(s, c, b, wind)}
    assert (rows[date(2026, 10, 16)]["wind"], rows[date(2026, 10, 16)]["sector"]) == ("forecast", "E")
    assert (rows[date(2026, 10, 17)]["wind"], rows[date(2026, 10, 17)]["sector"]) == ("calm", None)
    assert (rows[date(2026, 10, 18)]["wind"], rows[date(2026, 10, 18)]["sector"]) == ("none", None)


def test_fall_back_day_has_25_hours():
    b, s, c = flat(MADRID, 20, start=date(2026, 10, 10))
    assert sum(1 for t in b if t.date() == date(2026, 10, 25)) == 25
    rows = {r["day"]: r for r in S.days_of(s, c, b, {})}
    assert rows[date(2026, 10, 25)]["judged_hours"] == 25


def test_fall_back_repeated_hour_sets_one_bit():
    b, s, c = flat(MADRID, 20, start=date(2026, 10, 10))
    for k, t in enumerate(b):
        if t.date() == date(2026, 10, 25) and t.hour == 2:
            s[k] = 50.0
    r = {r["day"]: r for r in S.days_of(s, c, b, {})}[date(2026, 10, 25)]
    assert r["smoke_hours"] == 2 and r["hour_mask"] == 1 << 2 and r["first_hour"] == 2


def test_usual_across_dst_uses_same_local_hour():
    b, s, c = flat(MADRID, 20, start=date(2026, 10, 10))
    for k, t in enumerate(b):
        s[k] = float(t.hour)
    i = [k for k, t in enumerate(b) if t.date() == date(2026, 10, 26) and t.hour == 9][0]
    assert S.usual_at(s, b, i) == 9.0


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
print("  ok: usual, smoke hours, wind sector, one row per local day")
sys.exit(0)
