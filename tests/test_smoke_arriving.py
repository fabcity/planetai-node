"""The decision on smoke arriving: distance bands, a rising cell, and the stations around it.

Run: python3 tests/test_smoke_arriving.py
arriving_core.py is pure (stdlib only), so nothing here needs a database or a network.
"""
import importlib.util
import os
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIRE = os.path.join(ROOT, "packs", "fire")
if FIRE not in sys.path:
    sys.path.insert(0, FIRE)

_spec = importlib.util.spec_from_file_location("smoke_core", os.path.join(FIRE, "smoke_core.py"))
S = importlib.util.module_from_spec(_spec)
sys.modules["smoke_core"] = S
_spec.loader.exec_module(S)

_spec = importlib.util.spec_from_file_location("arriving_core", os.path.join(FIRE, "arriving_core.py"))
A = importlib.util.module_from_spec(_spec)
sys.modules["arriving_core"] = A
_spec.loader.exec_module(A)

BALI = ZoneInfo("Asia/Makassar")
DAYS = 20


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


def buckets():
    """The fixture: 20 local days of hourly buckets in Asia/Makassar from 2026-10-01, the last one to be judged."""
    return buckets_of(BALI, date(2026, 10, 1), DAYS)


def cell_of(b, tail=(), counts=5):
    """The cell over these buckets: flat at 10.0 with five stations counted, `tail` overwriting its last hours."""
    s = [10.0] * len(b)
    if tail:
        s[-len(tail):] = list(tail)
    return {"series": s, "counts": [counts] * len(b)}


def station_of(b, km=3.0, bearing=315.0, tail=()):
    """A station flat at 10.0 at `km` out and `bearing` degrees, `tail` overwriting its last hours."""
    s = [10.0] * len(b)
    if tail:
        s[-len(tail):] = list(tail)
    return {"km": km, "bearing": bearing, "series": s}


def upwind(fire_deg, wind_from):
    """True when the fire lies within 45 degrees upwind, so the wind would carry its smoke to the cell."""
    return abs((fire_deg - wind_from + 180) % 360 - 180) <= 45


def floats_of(value):
    """Every float inside a nested dict, list or tuple."""
    if isinstance(value, float):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from floats_of(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from floats_of(v)


def test_band_edges():
    assert A.band(0) == (0, 2)
    assert A.band(1.99) == (0, 2)
    assert A.band(2) == (2, 5)
    assert A.band(24.9) == (10, 25)
    assert A.band(25) is None
    assert A.band(300) is None


def test_rising_needs_two_rises():
    assert A.rising([10, 12, 14]) is True
    assert A.rising([10, 12, 12]) is False
    assert A.rising([10, None, 14]) is False
    assert A.rising([12, 14]) is False
    assert A.rising([10, 12, 14, 16], 3) is True


def test_quiet_place_says_nothing():
    b = buckets()
    sts = [station_of(b), station_of(b, km=7.0, bearing=140.0)]
    assert A.decide(cell_of(b), sts, 315.0, b, upwind) is None, "a quiet place says nothing"


def test_upwind_station_rises_first():
    b = buckets()
    st = station_of(b, km=3.0, bearing=315.0, tail=(60.0,))
    res = A.decide(cell_of(b), [st], 315.0, b, upwind)
    assert res["cause"] == "upwind"
    assert res["sector"] == "NW"
    assert res["band"] == (2, 5)
    assert res["stations"] == 1
    assert res["pm25"] == 10


def test_station_not_upwind_alone_is_nothing():
    b = buckets()
    st = station_of(b, km=3.0, bearing=315.0, tail=(60.0,))
    assert A.decide(cell_of(b), [st], 135.0, b, upwind) is None, "one station downwind is no arrival"


def test_no_wind_one_station_is_nothing():
    b = buckets()
    st = station_of(b, km=3.0, bearing=315.0, tail=(60.0,))
    assert A.decide(cell_of(b), [st], None, b, upwind) is None, "no wind, no arrival"


def test_two_stations_agree_without_wind():
    b = buckets()
    sts = [station_of(b, km=3.0, bearing=315.0, tail=(60.0,)),
           station_of(b, km=6.0, bearing=320.0, tail=(60.0,))]
    res = A.decide(cell_of(b), sts, 315.0, b, upwind)
    assert res["cause"] == "upwind"
    assert res["sector"] == "NW"
    assert res["band"] == (2, 5)
    assert res["stations"] == 2
    assert res["pm25"] == 10


def test_station_already_smoky_did_not_rise():
    b = buckets()
    st = station_of(b, km=3.0, bearing=315.0, tail=(60.0, 60.0))
    assert A.decide(cell_of(b), [st], 315.0, b, upwind) is None, "already smoky is not a rise"


def test_cell_already_at_a_smoke_hour_is_not_upwind():
    b = buckets()
    st = station_of(b, km=3.0, bearing=315.0, tail=(60.0,))
    assert A.decide(cell_of(b, tail=(60.0,)), [st], 315.0, b, upwind) is None, "the cell is already smoky"


def test_cell_rising_two_hours():
    b = buckets()
    res = A.decide(cell_of(b, tail=(10.0, 14.0, 18.0)), [station_of(b)], 315.0, b, upwind)
    assert res["cause"] == "rising"
    assert res["sector"] is None
    assert res["band"] is None
    assert res["stations"] == 0
    assert res["pm25"] == 18


def test_small_rise_is_nothing():
    b = buckets()
    res = A.decide(cell_of(b, tail=(10.0, 11.0, 12.0)), [station_of(b)], 315.0, b, upwind)
    assert res is None, "a small rise over a small usual is nothing"


def test_far_station_is_left_out():
    b = buckets()
    st = station_of(b, km=30.0, bearing=315.0, tail=(60.0,))
    assert A.decide(cell_of(b), [st], 315.0, b, upwind) is None, "beyond 25 km the station is left out"


def test_wind_across_north():
    b = buckets()
    st = station_of(b, km=4.0, bearing=350.0, tail=(60.0,))
    res = A.decide(cell_of(b), [st], 10.0, b, upwind)
    assert res["cause"] == "upwind"
    assert res["sector"] == "N" == S.sector(350.0), "the sector, never the bearing"
    assert res["band"] == (2, 5)
    assert res["stations"] == 1


def test_station_with_no_usual_did_not_rise():
    b = buckets()
    st = station_of(b)
    st["series"] = [None] * (len(b) - 3 * 24) + [60.0] * (3 * 24)  # it only reports on the last 3 days
    assert A.decide(cell_of(b), [st], 315.0, b, upwind) is None, "a rise without a usual is no rise"


def test_never_a_bearing():
    b = buckets()
    st = station_of(b, km=2.5, bearing=315.0, tail=(60.0,))
    res = A.decide(cell_of(b), [st], 315.0, b, upwind)
    assert sorted(res) == ["band", "cause", "pm25", "sector", "stations"]
    assert res["cause"] in ("upwind", "rising")
    assert isinstance(res["sector"], str)
    assert isinstance(res["stations"], int) and not isinstance(res["stations"], bool)
    assert isinstance(res["pm25"], int) and not isinstance(res["pm25"], bool)
    assert isinstance(res["band"], tuple) and all(isinstance(x, int) for x in res["band"])
    assert not list(floats_of(res)), "no float, and least of all a bearing, may leak out"


if __name__ == "__main__":
    names = [k for k in list(globals()) if k.startswith("test_")]
    for name in names:
        globals()[name]()
        print("ok  " + name)
    print(f"{len(names)} tests passed")
