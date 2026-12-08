"""What the fire pack gives warnings ahead for smoke: each source's value for a day, and what the day turned out to be.

A day runs from 06:00 to 06:00 local time (`warn.day_of`). Both functions take a database cursor, so the node's
Postgres and a test's DuckDB run the same code: plain SQL with `%s` placeholders, and the counting done here.

`day_values` gives, per source:
  forecast-cams   the highest hourly CAMS PM2.5 forecast at the node's own point (sensor `forecast-cams`).
  firms-upwind    the burning places this pack's own file (`PACK_OUT/fire/state.json`) holds for the 24 hours before its
                  last good look (`ok`: the last poll a satellite answered, not the last attempt), inside the regional
                  ring, that lie within the pack's upwind angle of the day's forecast wind direction. A good look older
                  than 12 hours, or none, gives nothing, not 0.
  calm-morning    recorded beside them, never compared: 1.0 when the forecast wind stays under 3.6 km/h at every hour of
                  the morning and the three days before had under 1 mm of measured rain, else 0.0.
`outcome` reads the smoke-day record: a day with at least two smoke hours is 1.0.
"""
from __future__ import annotations

import logging
import math
import os
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import ground
import packs
from warn import DAY_STARTS, day_of

log = logging.getLogger("planetai.warn")

LOOK_MAX = timedelta(hours=12)      # a look at the fires older than this says nothing
WIND_SOURCES = ("forecast-bmkg", "forecast-om")     # the node's own points, BMKG first
MORNING = (4, 10)                   # local hours [04:00, 10:00) of the calendar day a calm morning is judged over
CALM_KMH = 3.6                      # one metre a second
DRY_MM = 1.0                        # a day with less measured rain than this was dry
DRY_DAYS = 3
SMOKE_HOURS = 2                     # a day with at least this many smoke hours is a smoke day


def _at(day: date, hour: int, tz: ZoneInfo) -> float:
    return datetime.combine(day, time(hour), tzinfo=tz).timestamp()


def _query(cur, sql: str, params: tuple) -> list[dict]:
    cur.execute(sql, params)
    return cur.fetchall()


def _series(cur, sensors: tuple[str, ...], metric: str, lo: float, hi: float) -> dict[str, list[tuple[float, float]]]:
    """{sensor: [(epoch, value)]} for the sensors' own readings of a metric from lo up to hi."""
    rows = _query(cur, "SELECT extract(epoch FROM r.ts) AS t, r.sensor_id, r.value FROM readings r "
                       f"WHERE r.sensor_id IN ({', '.join(['%s'] * len(sensors))}) AND r.metric = %s "
                       "AND r.ts >= to_timestamp(%s) AND r.ts < to_timestamp(%s) ORDER BY r.ts",
                  (*sensors, metric, lo, hi))
    out: dict[str, list[tuple[float, float]]] = {s: [] for s in sensors}
    for r in rows:
        out[r["sensor_id"]].append((float(r["t"]), float(r["value"])))
    return out


def _forecast_in(by_sensor: dict, lo: float, hi: float) -> list[float]:
    """The values within [lo, hi) of the first source in WIND_SOURCES that has any: BMKG, else Open-Meteo."""
    for s in WIND_SOURCES:
        vals = [v for t, v in by_sensor.get(s, []) if lo <= t < hi]
        if vals:
            return vals
    return []


def _node_point() -> tuple[float, float] | None:
    try:
        return float(os.getenv("NODE_LAT") or "x"), float(os.getenv("NODE_LON") or "x")
    except ValueError:
        return None


def day_values(cur, hazard: str, source: str, days: list[date], tz: ZoneInfo,
               now: datetime | None = None) -> dict[date, tuple[float, int | None]]:
    """{day: (value, local peak hour)} for the days the source has a value for.

    forecast-cams: the highest `fc_pm25`, at full precision; peak hour is the local hour of it (the earliest on a tie).
    A day with no reading has no value.
    firms-upwind: see the module's top. 0 when there is a look and no wind forecast for the day; no value when there
    is no good look within 12 hours of `now` (the real clock when None), or the fire pack is off. Peak hour is None.
    calm-morning: 1.0 or 0.0, peak hour None; no value for a day with no wind forecast for the morning. A dry day with
    no measured rain behind it counts as not dry."""
    if not days or hazard != "smoke":
        return {}
    if source == "forecast-cams":
        return _cams(cur, days, tz)
    if source == "firms-upwind":
        return _fires(cur, days, tz, now or datetime.now(timezone.utc))
    if source == "calm-morning":
        return _calm(cur, days, tz)
    return {}


def _cams(cur, days: list[date], tz: ZoneInfo) -> dict[date, tuple[float, int | None]]:
    lo, hi = _at(min(days), DAY_STARTS, tz), _at(max(days) + timedelta(days=1), DAY_STARTS, tz)
    wanted = set(days)
    best: dict[date, tuple[float, int]] = {}
    for t, v in _series(cur, ("forecast-cams",), "fc_pm25", lo, hi)["forecast-cams"]:
        at = datetime.fromtimestamp(t, tz)
        d = day_of(at, tz)
        if d in wanted and (d not in best or v > best[d][0]):
            best[d] = (v, at.hour)
    return {d: (v, hour) for d, (v, hour) in best.items()}


def _seen(now: datetime) -> list[float] | None:
    """The bearings, from the middle of the node's cell, of the burning places in the 24 hours before the pack's last good
    look (`ok` in its file: the last poll a satellite answered, not the last attempt) and inside the regional ring.
    None when the pack is off, has no good look in the last 12 hours, or its file or settings do not read."""
    fire = packs.module("fire")
    point = _node_point()
    if fire is None or point is None:
        return None
    try:
        st = fire._load()
        look = float(st["ok"])
        if now.timestamp() - look > LOOK_MAX.total_seconds():
            return None
        lat, lon = ground.middle(*point)
        local_km = float(os.getenv("FIRE_LOCAL_KM") or 25)
        region_km = max(float(os.getenv("FIRE_REGION_KM") or 150), local_km)
        files = st.get("files", {})
        if not isinstance(files, dict):
            raise ValueError("files is not a table of satellites")
        spots = [[float(x) for x in s] for f in files.values() for s in f["spots"]]
        if any(len(s) != 4 for s in spots):
            raise ValueError("a detection is not [time, lat, lon, frp]")
        return [fire.bearing(lat, lon, la, lo)
                for _t, la, lo, _frp in fire.places([s for s in spots if look - 86400 < s[0] <= look])
                if fire.km(lat, lon, la, lo) <= region_km]
    except KeyError as e:
        if e.args == ("ok",):
            return None                    # written before `ok` existed: no good look until the next poll
        log.warning("fire warn: the pack's file does not read (KeyError: %s)", e)
    except (TypeError, ValueError, AttributeError) as e:
        log.warning("fire warn: the pack's file or ring does not read (%s: %s)", type(e).__name__, e)
    return None


def _fires(cur, days: list[date], tz: ZoneInfo, now: datetime) -> dict[date, tuple[float, int | None]]:
    seen = _seen(now)
    if seen is None:
        return {}
    fire = packs.module("fire")
    winds = _series(cur, WIND_SOURCES, "fc_wind_direction", _at(min(days), DAY_STARTS, tz),
                    _at(max(days) + timedelta(days=1), DAY_STARTS, tz))
    out: dict[date, tuple[float, int | None]] = {}
    for d in days:
        deg = _mean_direction(_forecast_in(winds, _at(d, DAY_STARTS, tz), _at(d + timedelta(days=1), DAY_STARTS, tz)))
        out[d] = (0.0 if deg is None else float(sum(1 for b in seen if fire.upwind(b, deg))), None)
    return out


def _mean_direction(degrees: list[float]) -> float | None:
    """The circular mean of compass directions, or None with none or when they cancel out."""
    if not degrees:
        return None
    x = sum(math.sin(math.radians(v)) for v in degrees)
    y = sum(math.cos(math.radians(v)) for v in degrees)
    if math.hypot(x, y) < 1e-6 * len(degrees):
        return None
    return math.degrees(math.atan2(x, y)) % 360


def _calm(cur, days: list[date], tz: ZoneInfo) -> dict[date, tuple[float, int | None]]:
    lo, hi = _at(min(days), MORNING[0], tz), _at(max(days), MORNING[1], tz)
    speeds = _series(cur, WIND_SOURCES, "fc_wind_speed", lo, hi)
    rain = packs.module("forecast", "warn")
    dry: dict[date, bool] = {}

    def was_dry(d: date) -> bool:
        if d not in dry:
            got = rain.outcome(cur, "rain", d, tz) if rain is not None else None
            dry[d] = got is not None and got[0] < DRY_MM
        return dry[d]

    out: dict[date, tuple[float, int | None]] = {}
    for d in days:
        vals = _forecast_in(speeds, _at(d, MORNING[0], tz), _at(d, MORNING[1], tz))
        if not vals:
            continue
        calm = all(v < CALM_KMH for v in vals)
        out[d] = (1.0 if calm and all(was_dry(d - timedelta(days=k)) for k in range(1, DRY_DAYS + 1)) else 0.0, None)
    return out


def outcome(cur, hazard: str, day: date, tz: ZoneInfo) -> tuple[float, str] | None:
    """(1.0 or 0.0, "smoke_days") for a day the smoke-day record holds, else None: no row for the day, or no such table
    on this node (`to_regclass` says whether it exists, so this runs whether or not the record has been added)."""
    if hazard != "smoke":
        return None
    if _query(cur, "SELECT to_regclass('smoke_days') AS t", ())[0]["t"] is None:
        return None
    rows = _query(cur, "SELECT smoke_hours FROM smoke_days WHERE day = %s", (day,))
    if not rows:
        return None
    return (1.0 if rows[0]["smoke_hours"] >= SMOKE_HOURS else 0.0), "smoke_days"
