"""Today on the community bot's page: for each feed a person picked, the figure now, 48 hours from local midnight
(measured, then the forecast) and a line on what is ahead.

What is measured comes through the weekly message's own filters (`feeds._OUT`: outdoor, a station or a child that
signs; `packs.public_sql`: no private channel), so nothing indoor, nothing from a room and nothing private reaches a
stranger. The forecast is the node's own forecast points by their exact ids, never a neighbouring cell, in the order
packs/forecast/days.py reads them: Open-Meteo, then BMKG.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import packs

N = 48   # hours: local midnight today to local midnight the day after tomorrow


def frame(now: datetime, tz: ZoneInfo) -> tuple[datetime, float]:
    """Local midnight today, and now as hours since it (9.5 at 09:30)."""
    local = now.astimezone(tz)
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return start, (local - start).total_seconds() / 3600


def _slots(rows, start: datetime, key: str = "bucket") -> list[float | None]:
    out: list[float | None] = [None] * N
    for r in rows:
        i = int((r[key] - start).total_seconds() // 3600)
        if 0 <= i < N and r["v"] is not None:
            out[i] = float(r["v"])
    return out


def measured(cur, metric: str, start: datetime, now: datetime) -> list[float | None]:
    """Per hour from `start` to `now`, the median of the outdoor public stations' hourly means; None elsewhere."""
    import feeds  # noqa: PLC0415 — feeds imports this module
    cur.execute(
        "SELECT r.bucket, percentile_cont(0.5) WITHIN GROUP (ORDER BY r.mean) AS v FROM readings_1h r "
        f"JOIN sensors s USING (sensor_id) WHERE r.metric = %s AND {feeds._OUT} AND {packs.public_sql('r')} GROUP BY 1",
        (metric, start, now))
    return _slots(cur.fetchall(), start)


def recorded(cur, metric: str, start: datetime, now: datetime) -> list[float | None]:
    """As `measured`, for a figure no station holds (the sea's model point): any public sensor that is not indoor and
    not a peer."""
    cur.execute(
        "SELECT r.bucket, percentile_cont(0.5) WITHIN GROUP (ORDER BY r.mean) AS v FROM readings_1h r "
        "JOIN sensors s USING (sensor_id) WHERE r.metric = %s AND NOT s.indoor AND s.kind <> 'peer' "
        f"AND r.mean IS NOT NULL AND r.bucket >= %s AND r.bucket < %s AND {packs.public_sql('r')} GROUP BY 1",
        (metric, start, now))
    return _slots(cur.fetchall(), start)


def ahead(cur, sensor_id: str, metric: str, start: datetime) -> list[float | None]:
    """The stored forecast of one point, hourly, over the 48 hours. Past hours are what it last said about them."""
    cur.execute(
        "SELECT date_trunc('hour', r.ts) AS bucket, avg(r.value) AS v FROM readings r "
        f"WHERE r.sensor_id = %s AND r.metric = %s AND r.ts >= %s AND r.ts < %s AND {packs.public_sql('r')} GROUP BY 1",
        (sensor_id, metric, start, start + timedelta(hours=N)))
    return _slots(cur.fetchall(), start)


def latest(cur, sensor_id: str, metrics: list[str], now: datetime) -> dict[str, float]:
    """The newest value of each metric of one sensor within 26 hours before `now`; a metric with none is left out."""
    cur.execute(
        "SELECT DISTINCT ON (r.metric) r.metric, r.value FROM readings r "
        f"WHERE r.sensor_id = %s AND r.metric = ANY(%s) AND r.ts <= %s AND r.ts > %s AND {packs.public_sql('r')} "
        "ORDER BY r.metric, r.ts DESC",
        (sensor_id, list(metrics), now, now - timedelta(hours=26)))
    return {r["metric"]: float(r["value"]) for r in cur.fetchall()}
