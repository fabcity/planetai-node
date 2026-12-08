"""What the forecast pack gives warnings ahead for rain and heat: each source's value for a day, and what the day
turned out to be.

A day runs from 06:00 to 06:00 local time (`warn.day_of`). Both functions take a database cursor, so the node's
Postgres and a test's DuckDB run the same code: plain SQL with `%s` placeholders, and the counting done here.

`day_values` reads the stored forecast of one source's own sensor (the sensor whose id is the source's name, the
node's point), never another forecast point. `outcome` reads what was measured: for rain the nearest Digital Subak
gauge, else the airport's SYNOP total; for heat the outdoor public stations.

Run as a script, `planetai run forecast warn` prints what Data › Warnings ahead and `GET /warn` show: each hazard's
open heads-ups, its scorecard, the bar it must meet to send, and what other lines would have done. It reads the three
warn tables and writes nothing.
"""
from __future__ import annotations

import math
import os
import statistics
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

if __name__ == "__main__":
    # `planetai run` starts a script with its own folder first on sys.path, and this file is named like app/warn.py:
    # left there it would import itself in place of the app's module. The node's folder (the working directory in
    # the container) takes its place.
    import sys
    _here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [os.getcwd() if os.path.abspath(p or ".") == _here else p for p in sys.path]

import packs
from issues.engine import apparent
from warn import DAY_STARTS, day_of

GAUGE_HOURS = 20                    # a gauge holding fewer of the day's 24 hourly buckets did not measure the day
GAUGE_KM = 10                       # a Digital Subak gauge farther from the node than this is not the node's rain
SYNOP_SOURCE = "bmkg-synop"
SYNOP_WITHIN = timedelta(hours=3)   # a SYNOP total reported farther than this from 06:00 is another day's
SYNOP_WHERE = "ngurah-rai-synop (window approximate)"
DEFAULT_WIND = 1.0                  # m/s, when nothing measured or forecast the wind
LAST_STEP = timedelta(hours=3)      # the widest step of a forecast source (BMKG's): a rain day whose last stored step is
#                                     earlier than the day's end less this is cut short, and its sum would be understated
MIN_STATIONS = 2                    # a felt hour needs this many outdoor stations


def _span(days: list[date], tz: ZoneInfo) -> tuple[float, float]:
    """Epoch seconds from the start of the first day to the end of the last."""
    start = datetime.combine(min(days), time(DAY_STARTS), tzinfo=tz)
    end = datetime.combine(max(days) + timedelta(days=1), time(DAY_STARTS), tzinfo=tz)
    return start.timestamp(), end.timestamp()


def _query(cur, sql: str, params: tuple) -> list[dict]:
    cur.execute(sql, params)
    return cur.fetchall()


def day_values(cur, hazard: str, source: str, days: list[date], tz: ZoneInfo) -> dict[date, tuple[float, int | None]]:
    """{day: (value, local peak hour)} for the days the source's own sensor has readings for.

    rain: the sum of `fc_rain`, peak hour the local hour of the largest single step (the earliest on a tie). A day
    gets no value when the source's last stored step of it is earlier than the day's end (06:00 the next morning)
    less LAST_STEP, 3 hours, BMKG's step: the forecast stops partway through the night, so the sum would be short and a
    heavy day could look light. The two sources are fetched on their own clocks and trimmed at 72 hours, so this
    happens to the last day. Heat is a highest value, so a day cut short still says what it says.
    heat: the highest hourly felt temperature, `apparent` of temperature, humidity and wind (km/h over 3.6) at each
    stored step as it is, no interpolation; a step with no wind counts DEFAULT_WIND, a step with no temperature or
    no humidity is left out. Peak hour is the hour of that step."""
    if not days or hazard not in ("rain", "heat"):
        return {}
    lo, hi = _span(days, tz)
    metrics = ("fc_rain",) if hazard == "rain" else ("fc_temp", "fc_humidity", "fc_wind_speed")
    rows = _query(cur, "SELECT extract(epoch FROM r.ts) AS t, r.metric, r.value FROM readings r "
                       f"WHERE r.sensor_id = %s AND r.metric IN ({', '.join(['%s'] * len(metrics))}) "
                       "AND r.ts >= to_timestamp(%s) AND r.ts < to_timestamp(%s) ORDER BY r.ts",
                  (source, *metrics, lo, hi))
    wanted = set(days)
    steps: dict[float, dict[str, float]] = {}
    for r in rows:
        steps.setdefault(float(r["t"]), {})[r["metric"]] = float(r["value"])
    out: dict[date, tuple[float, int | None]] = {}
    sums: dict[date, list[float]] = {}
    best: dict[date, tuple[float, int]] = {}
    last: dict[date, float] = {}
    for t in sorted(steps):
        at = datetime.fromtimestamp(t, tz)
        d = day_of(at, tz)
        if d not in wanted:
            continue
        s = steps[t]
        if hazard == "rain":
            v = s.get("fc_rain")
            if v is None:
                continue
            sums.setdefault(d, []).append(v)
            last[d] = t
        else:
            if s.get("fc_temp") is None or s.get("fc_humidity") is None:
                continue
            ws = s.get("fc_wind_speed")
            v = apparent(s["fc_temp"], s["fc_humidity"], DEFAULT_WIND if ws is None else ws / 3.6)
        if d not in best or v > best[d][0]:
            best[d] = (v, at.hour)
    for d, (v, hour) in best.items():
        if hazard == "rain":
            end = datetime.combine(d + timedelta(days=1), time(DAY_STARTS), tzinfo=tz).timestamp()
            if last[d] < end - LAST_STEP.total_seconds():
                continue
        out[d] = (round(math.fsum(sums[d]) if hazard == "rain" else v, 1), hour)
    return out


def outcome(cur, hazard: str, day: date, tz: ZoneInfo) -> tuple[float, str] | None:
    """(value, where it came from) for a day that has closed, or None when nothing measured it.

    rain: the nearest Digital Subak gauge within GAUGE_KM that holds at least GAUGE_HOURS of the day's hourly buckets
    (a nearer gauge that missed hours is skipped, the next is tried); else the airport's SYNOP 24 h total, taken from
    a report whose time (the observation's, not the fetch's) is within SYNOP_WITHIN of 06:00 the next morning.
    heat: the fallback wind comes from public portals only, on purpose: a private source's wind never enters a number
    that is kept and may be shown."""
    if hazard == "rain":
        return _rain_outcome(cur, day, tz)
    if hazard == "heat":
        return _heat_outcome(cur, day, tz)
    return None


def _node_point() -> tuple[float, float] | None:
    try:
        return float(os.getenv("NODE_LAT") or "x"), float(os.getenv("NODE_LON") or "x")
    except ValueError:
        return None


def _km(a: tuple[float, float], lat, lon) -> float:
    if a[0] is None or a[1] is None or lat is None or lon is None:
        return math.inf
    p1, p2 = math.radians(a[0]), math.radians(float(lat))
    dl = math.radians(float(lon) - a[1])
    h = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def _rain_outcome(cur, day: date, tz: ZoneInfo) -> tuple[float, str] | None:
    lo, hi = _span([day], tz)
    point = _node_point()
    if point:
        gauges = _query(cur, "SELECT sensor_id, lat, lon FROM sensors WHERE source = 'digital-subak'", ())
        near = sorted((_km(point, g["lat"], g["lon"]), g["sensor_id"]) for g in gauges)
        for km, sid in near:
            if km > GAUGE_KM:
                break
            got = _query(cur, "SELECT extract(epoch FROM h.bucket) AS t, h.mean FROM readings_1h h WHERE h.sensor_id = %s AND h.metric = 'rainfall_1h' "
                              "AND h.bucket >= to_timestamp(%s) AND h.bucket < to_timestamp(%s)", (sid, lo, hi))
            if len({float(r["t"]) for r in got}) >= GAUGE_HOURS:      # a gauge that missed hours is not the day's total
                return round(math.fsum(float(r["mean"]) for r in got), 1), f"digital-subak ({sid})"
    # No gauge close enough: the airport's own 24 h total, reported nearest 06:00 the next morning.
    target = hi
    got = _query(cur, "SELECT extract(epoch FROM r.ts) AS t, r.value FROM readings r "
                      "WHERE r.sensor_id = %s AND r.metric = 'rainfall_24h' "
                      "AND r.ts >= to_timestamp(%s) AND r.ts <= to_timestamp(%s)",
                 (SYNOP_SOURCE, target - SYNOP_WITHIN.total_seconds(), target + SYNOP_WITHIN.total_seconds()))
    if not got:
        return None
    nearest = min(got, key=lambda r: (abs(float(r["t"]) - target), float(r["t"])))
    return round(float(nearest["value"]), 1), SYNOP_WHERE


def _heat_outcome(cur, day: date, tz: ZoneInfo) -> tuple[float, str] | None:
    lo, hi = _span([day], tz)
    win = "h.bucket >= to_timestamp(%s) AND h.bucket < to_timestamp(%s)"
    rows = _query(cur, "SELECT extract(epoch FROM h.bucket) AS t, h.sensor_id, h.metric, h.mean AS v, s.lat, s.lon "
                       "FROM readings_1h h JOIN sensors s ON s.sensor_id = h.sensor_id "
                       "WHERE s.kind = 'sensor' AND NOT s.indoor AND h.metric IN ('temp', 'humidity', 'wind_speed') "
                       f"AND {win} AND {packs.public_sql('h')}", (lo, hi))
    hours: dict[float, dict[str, dict]] = {}
    for r in rows:
        hours.setdefault(float(r["t"]), {}).setdefault(r["sensor_id"], {"at": (r["lat"], r["lon"])})[r["metric"]] = float(r["v"])
    if not any(len([s for s in h.values() if "temp" in s and "humidity" in s]) >= MIN_STATIONS for h in hours.values()):
        return None
    portals = _query(cur, "SELECT extract(epoch FROM h.bucket) AS t, h.sensor_id, h.mean AS v, s.lat, s.lon "
                          "FROM readings_1h h JOIN sensors s ON s.sensor_id = h.sensor_id "
                          "WHERE s.kind = 'portal' AND h.metric = 'wind_speed' "
                          f"AND {win} AND {packs.public_sql('h')}", (lo, hi))
    by_hour: dict[float, list[dict]] = {}
    for p in portals:
        by_hour.setdefault(float(p["t"]), []).append(p)
    best: tuple[float, int, int] | None = None
    for t in sorted(hours):
        felt = []
        for sid, s in hours[t].items():
            if "temp" not in s or "humidity" not in s:
                continue
            if "wind_speed" in s:
                ws = s["wind_speed"] / 3.6
            else:
                near = min(by_hour.get(t, []), key=lambda p: _km(s["at"], p["lat"], p["lon"]), default=None)
                ws = DEFAULT_WIND if near is None else float(near["v"]) / 3.6
            felt.append(apparent(s["temp"], s["humidity"], ws))
        if len(felt) < MIN_STATIONS:
            continue
        v = statistics.median(felt)
        if best is None or v > best[0]:
            best = (v, len(felt), datetime.fromtimestamp(t, tz).hour)
    if best is None:
        return None
    return round(best[0], 1), f"median of {best[1]} outdoor stations at {best[2]:02d}:00"


if __name__ == "__main__":
    import sys

    import placewords
    import warn
    import warn_pg
    from db import db

    if placewords.is_house():
        sys.exit("warnings ahead: a private node keeps no record of them.")
    with db() as con, con.cursor() as cur:
        text = warn.as_text(warn_pg.keeper_view(cur))
    print(text or "warnings ahead: no pack on this node declares a hazard to warn about.", end="")
