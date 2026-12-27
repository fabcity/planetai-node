"""When a figure is on time, what its date reads as, and whether it can be used (app/usable.py).
Run: PYTHONPATH=app python3 tests/test_usable.py
"""
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, "app")
from usable import beat_seconds, due, due_at, span, this_hour, time_word, timing, verdict  # noqa: E402


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


now = utc(2026, 1, 2, 12, 0)


def ago(minutes):
    return now - timedelta(minutes=minutes)


assert [beat_seconds(b) for b in ("PT1M", "PT5M", "PT15M", "PT1H", "PT3H")] == [60, 300, 900, 3600, 10800]
assert [beat_seconds(b) for b in ("P1D", "P8D", "P30D", "P1Y", "P2W")] == [86400, 691200, 2592000, 31536000, 1209600]
assert beat_seconds("P1M") == 30 * 86400 and beat_seconds("P1DT2H30M5S") == 95405
for bad in (None, "once", "", "P", "PT", "P1DT", "5 minutes", "PT1.5H", "P-1D", "pt5m", 300):
    assert beat_seconds(bad) is None, bad
print("  ok - beat_seconds")

FIVE = "PT5M"                                        # any beat under 20 minutes counts as 20
assert timing(ago(60), FIVE, now) == "on_time"       # never less than an hour
assert timing(ago(61), FIVE, now) == "due"
assert timing(ago(120), FIVE, now) == "due"
assert timing(ago(121), FIVE, now) == "history"
assert timing(ago(60), None, now) == "on_time"       # no beat gets 20 minutes
assert timing(ago(61), None, now) == "due"
assert timing(ago(61), "when it rains", now) == "due"    # a beat nobody can read counts as none
assert timing(ago(3 * 1440), "P1D", now) == "on_time"
assert timing(ago(3 * 1440 + 1), "P1D", now) == "due"
assert timing(ago(6 * 1440), "P1D", now) == "due"
assert timing(ago(6 * 1440 + 1), "P1D", now) == "history"
assert timing(ago(999999), "once", now) == "once"
assert timing(None, "P1D", now) == "none"
assert timing(None, "once", now) == "none"
assert timing(ago(-4), FIVE, now) == "on_time"       # a clock a little ahead
assert timing(ago(-10), FIVE, now) == "none"         # further ahead: no date anyone can trust
assert timing(ago(-10), "once", now) == "none"
assert timing(ago(61).replace(tzinfo=None), FIVE, now) == "due"    # no zone is read as UTC
print("  ok - timing")

assert this_hour(ago(60), now) and not this_hour(ago(61), now) and not this_hour(ago(-10), now)
assert this_hour(ago(-4), now) and not this_hour(None, now)
print("  ok - this_hour")

assert span(utc(2025, 7, 1), "year", "Etc/UTC") == (utc(2025, 1, 1), utc(2026, 1, 1))
assert span(utc(2025, 7, 1), "month", "Etc/UTC") == (None, None)
assert span(None, "year", "Etc/UTC") == (None, None)
first, after = span(utc(2025, 7, 1), "year", "Asia/Tokyo")    # midnight in the node's zone
assert first.isoformat() == "2025-01-01T00:00:00+09:00" and after.isoformat() == "2026-01-01T00:00:00+09:00"
print("  ok - span")


def words(at, grain, tz="Etc/UTC", when=now):
    w = time_word(at, grain, when, tz)
    return w and (w["en"], w["id"], w["es"])


assert set(time_word(ago(5), "day", now, "Etc/UTC")) == {"en", "id", "es"}
for grain in ("hour", "day"):
    assert words(ago(5), grain) == ("today", "hari ini", "hoy")
    assert words(utc(2026, 1, 1, 9), grain) == ("1 Jan", "1 Jan", "1 ene")
assert words(utc(2026, 8, 17), "day") == ("17 Aug", "17 Agu", "17 ago")
assert words(utc(2026, 5, 3), "day") == ("3 May", "3 Mei", "3 may")
# a day from another year says which one
for grain in ("hour", "day"):
    assert words(utc(2025, 1, 1, 9), grain) == ("1 Jan 2025", "1 Jan 2025", "1 ene 2025")
    assert words(utc(2026, 1, 1, 9), grain) == ("1 Jan", "1 Jan", "1 ene")
# the node's zone decides the year: 23:30 UTC on 31 Dec is already 1 Jan in Tokyo
eve = utc(2025, 12, 31, 23, 30)
assert words(eve, "day") == ("31 Dec 2025", "31 Des 2025", "31 dic 2025")
assert words(eve, "day", "Asia/Tokyo") == ("1 Jan", "1 Jan", "1 ene")
assert words(utc(2026, 1, 15), "month") == ("Jan 2026", "Jan 2026", "ene 2026")
assert words(utc(2025, 12, 1), "month") == ("Dec 2025", "Des 2025", "dic 2025")
assert words(utc(2025, 7, 1), "year") == ("the year 2025", "tahun 2025", "el año 2025")
assert words(utc(2020, 3, 1), "once") == ("read once", "dibaca sekali", "leído una vez")
for grain in ("hour", "day", "month", "year", "once"):
    assert words(None, grain) is None
# 23:30 UTC on 1 Jan is already 2 Jan in Tokyo, the same day as `now` there
late = utc(2026, 1, 1, 23, 30)
assert words(late, "day") == ("1 Jan", "1 Jan", "1 ene")
assert words(late, "day", "Asia/Tokyo") == ("today", "hari ini", "hoy")
assert words(utc(2026, 1, 31, 23, 30), "month", "Asia/Tokyo")[0] == "Feb 2026"
for unknown in ("Nowhere/Town", "", "../x", "Asia"):
    assert words(late, "day", unknown) == ("1 Jan", "1 Jan", "1 ene"), unknown
assert words(late.replace(tzinfo=None), "day", "Asia/Tokyo") == ("today", "hari ini", "hoy")
# a reading a few minutes ahead of the clock is read as now, and nothing further ahead is
night = datetime(2026, 12, 31, 14, 57, tzinfo=timezone.utc)                       # 23:57 in Tokyo
for grain in ("hour", "day"):
    assert words(night + timedelta(minutes=3), grain, "Asia/Tokyo", night) == ("today", "hari ini", "hoy")
    assert words(night + timedelta(minutes=10), grain, "Asia/Tokyo", night)[0] == "1 Jan 2027"
assert words(night + timedelta(minutes=3), "month", "Asia/Tokyo", night)[0] == "Dec 2026"
assert words(night + timedelta(minutes=3), "year", "Asia/Tokyo", night)[0] == "the year 2026"
print("  ok - time_word")

assert verdict(ago(5), "on_time", True, True, None) == {
    "word": "usable", "dated": True, "on_time": True, "free": True, "whole": True, "agrees": None}
assert verdict(ago(5), "on_time", True, False, True)["word"] == "usable"      # a second source that agrees
assert verdict(ago(5), "on_time", True, None, None)["word"] == "with_care"
assert verdict(ago(5), "on_time", True, False, False)["word"] == "with_care"
assert verdict(ago(5), "due", True, True, None)["word"] == "with_care"
assert verdict(ago(5), "history", True, True, None)["word"] == "with_care"
assert verdict(ago(5), "on_time", False, True, None)["word"] == "with_care"
assert verdict(ago(5), "once", True, True, None)["word"] == "usable"          # fetched once has no beat
assert verdict(None, "none", True, True, None) == {
    "word": "not_yet", "dated": False, "on_time": False, "free": True, "whole": True, "agrees": None}
assert verdict(ago(-10), "none", True, True, None)["word"] == "not_yet"       # a date nobody can trust
assert verdict(None, "once", True, True, None)["word"] == "not_yet"
print("  ok - verdict")

# the moment a reading stops being on time: three beats on, and a beat never counts for less than 20 minutes
second = timedelta(seconds=1)
for beat, stays in (("PT5M", timedelta(minutes=60)), ("PT1H", timedelta(hours=3)), ("P1D", timedelta(days=3)),
                    ("P30D", timedelta(days=90)), (None, timedelta(minutes=60)), ("often", timedelta(minutes=60))):
    at = ago(5)
    end = due(at, beat, "on_time")
    assert end == at + stays, (beat, end)
    assert end == due_at(at, timedelta(seconds=beat_seconds(beat) or 0)), beat
    assert timing(at, beat, end - second) == "on_time" and timing(at, beat, end + second) == "due", beat
    assert verdict(at, timing(at, beat, end - second), True, True, None)["word"] == "usable", beat
    assert verdict(at, timing(at, beat, end + second), True, True, None)["word"] == "with_care", beat
    assert not this_hour(at, end + second), beat                       # fresh is never said once due has passed
assert due(ago(5).replace(tzinfo=None), "P1D", "on_time") == ago(5) + timedelta(days=3)
assert due(None, "P1D", "none") is None and due(ago(-10), "P1D", "none") is None
assert due(ago(5), "once", "once") is None
assert due(ago(5), "P99999999Y", "on_time") is None                    # a pack's beat too long to write as a date
print("  ok - due")

# a reading's date comes with the node's own zone: beats are counted in hours that passed, over a clock change too
madrid = ZoneInfo("Europe/Madrid")
for name, at, end in (
        ("spring", datetime(2026, 3, 29, 1, 30, tzinfo=madrid), utc(2026, 3, 29, 3, 30)),
        ("autumn", datetime(2026, 10, 25, 1, 30, tzinfo=madrid), utc(2026, 10, 25, 2, 30))):
    assert due(at, "PT1H", "on_time") == end, (name, due(at, "PT1H", "on_time").isoformat())
    for zone in (timezone.utc, madrid):
        assert timing(at, "PT1H", (end - second).astimezone(zone)) == "on_time", (name, zone)
        assert timing(at, "PT1H", (end + second).astimezone(zone)) == "due", (name, zone)
print("  ok - due over a clock change")
