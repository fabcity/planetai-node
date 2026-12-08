"""What the coast pack gives warnings ahead for swell: each wave model's value for a day. Nothing on the node measures
the sea, so a day has no outcome.

A day runs from 06:00 to 06:00 local time (`warn.day_of`). Both functions take a database cursor, so the node's
Postgres and a test's DuckDB run the same code: plain SQL with `%s` placeholders, and the counting done here.

`day_values` reads the stored forecast of one source's own sensor (the sensor whose id is the source's name, the
node's sea point: `forecast-marine`, and `forecast-gfswave` for the second wave model), never another sensor.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import warn
from warn import DAY_STARTS, day_of

PERIOD_SETTING = {"setting": "WARN_SWELL_S", "default": 12}


def _span(days: list[date], tz: ZoneInfo) -> tuple[float, float]:
    """Epoch seconds from the start of the first day to the end of the last."""
    start = datetime.combine(min(days), time(DAY_STARTS), tzinfo=tz)
    end = datetime.combine(max(days) + timedelta(days=1), time(DAY_STARTS), tzinfo=tz)
    return start.timestamp(), end.timestamp()


def day_values(cur, hazard: str, source: str, days: list[date], tz: ZoneInfo, get=None) -> dict[date, tuple[float, int | None]]:
    """{day: (value, local peak hour)} for the days the source's own sensor has readings for.

    swell: the highest `fc_swell_m` among the day's hours whose `fc_swell_s` is at or above the period setting
    (`WARN_SWELL_S`, 12 s). An hour with no period is left out. A day with readings and no hour that long is
    (0.0, None). Peak hour is the local hour of that highest height, the earliest on a tie.
    `get(key, default)` reads a setting; it is `settings.get` unless a caller passes another."""
    if not days or hazard != "swell":
        return {}
    if get is None:
        import settings
        get = settings.get
    floor = warn._number(PERIOD_SETTING, get)
    lo, hi = _span(days, tz)
    cur.execute("SELECT extract(epoch FROM r.ts) AS t, r.metric, r.value FROM readings r "
                "WHERE r.sensor_id = %s AND r.metric IN ('fc_swell_m', 'fc_swell_s') "
                "AND r.ts >= to_timestamp(%s) AND r.ts < to_timestamp(%s) ORDER BY r.ts", (source, lo, hi))
    steps: dict[float, dict[str, float]] = {}
    for r in cur.fetchall():
        steps.setdefault(float(r["t"]), {})[r["metric"]] = float(r["value"])
    wanted = set(days)
    best: dict[date, tuple[float, int]] = {}
    for t in sorted(steps):
        at = datetime.fromtimestamp(t, tz)
        d = day_of(at, tz)
        if d not in wanted:
            continue
        best.setdefault(d, (0.0, -1))
        s = steps[t]
        if s.get("fc_swell_m") is None or s.get("fc_swell_s") is None or s["fc_swell_s"] < floor:
            continue
        if s["fc_swell_m"] > best[d][0]:
            best[d] = (s["fc_swell_m"], at.hour)
    return {d: (round(v, 1), hour) if hour >= 0 else (0.0, None) for d, (v, hour) in best.items()}


def outcome(cur, hazard: str, day: date, tz: ZoneInfo) -> tuple[float, str] | None:
    """Always None: nothing on the node measures the sea, so a swell day has no outcome to score against."""
    return None
