"""The smoke-day record's store: wind by the hour, one row a local day in smoke_days, and the rows back out.

wind_rows reads the raw readings (a mean of degrees is wrong across north, so the direction is the circular mean of
each hour's readings): the node's own wind kit and portal stations when the hour has one, else the BMKG forecast for
that hour. Wind speed is stored in km/h like every wind_speed on the node, and is handed on in m/s.
write walks the days a window at a time through engine.outdoor and smoke_core.days_of and upserts what they return.
Direction is kept as one of eight sectors, calm, mixed or none, never as a bearing.
"""
import os
import sys
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, "/app")                    # in the container the app is /app, and `planetai run` replaces sys.path[0]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "app"))      # a checkout
import smoke_core  # noqa: E402
from issues import engine  # noqa: E402

WINDOW_DAYS = 60                       # days written per window; the usual_days before them are read with it
EXTRA_DAYS = smoke_core.RULE["usual_days"] + 1       # one more than the usual needs, so a clock change cannot shorten it
UTC = timezone.utc

_DIR = ("degrees(atan2(avg(sin(radians(r.value))), avg(cos(radians(r.value))))) AS deg")
MEASURED_SQL = ("SELECT date_trunc('hour', r.ts) AS h, r.metric, " + _DIR + ", avg(r.value) AS mean "
                "FROM readings r JOIN sensors s USING (sensor_id) "
                "WHERE ((s.kind = 'sensor' AND s.local) OR s.kind = 'portal') AND r.metric IN ('wind_direction', 'wind_speed') "
                "AND r.ts >= %s AND r.ts < %s GROUP BY 1, 2")
FORECAST_SQL = ("SELECT date_trunc('hour', r.ts) AS h, r.metric, " + _DIR + ", avg(r.value) AS mean "
                "FROM readings r JOIN sensors s USING (sensor_id) "
                "WHERE s.source = 'forecast-bmkg' AND r.metric IN ('fc_wind_direction', 'fc_wind_speed') "
                "AND r.ts >= %s AND r.ts < %s AND r.ts <= now() GROUP BY 1, 2")


class ByInstant(dict):
    """{bucket: value} where a bucket is found by the instant it names, not by its wall-clock reading.

    Only get, item set/read and `in` convert their key; this is not a general dict.

    Two tz-aware datetimes of one zone that read the same compare equal whatever their fold, so on the day clocks go
    back the repeated hour would be one key. Keys are held in UTC; a local bucket asks and is converted.
    """
    @staticmethod
    def _k(b):
        return b.astimezone(UTC)

    def __setitem__(self, b, v):
        super().__setitem__(self._k(b), v)

    def __getitem__(self, b):
        return super().__getitem__(self._k(b))

    def __contains__(self, b):
        return super().__contains__(self._k(b))

    def get(self, b, default=None):
        return super().get(self._k(b), default)


def _read(cur, sql, t0, t1):
    cur.execute(sql, (t0, t1))
    out = {}
    for r in cur.fetchall():
        d = out.setdefault(r["h"].astimezone(UTC), {})
        d["deg" if r["metric"].endswith("direction") else "speed"] = r["deg"] if r["metric"].endswith("direction") else r["mean"]
    return out


def wind_rows(cur, t0: datetime, t1: datetime) -> dict:
    """{hour: (degrees from, speed in m/s (stored as km/h), "measured" | "forecast")} for the hours from t0 up to t1.

    Open-Meteo is never read. An hour with neither a direction and speed of ours nor of the BMKG forecast is absent.
    """
    own = _read(cur, MEASURED_SQL, t0, t1)
    fc = _read(cur, FORECAST_SQL, t0, t1)
    out = ByInstant()
    for h in sorted(set(own) | set(fc)):
        if "deg" in own.get(h, {}) and "speed" in own[h]:
            out[h] = (own[h]["deg"] % 360, own[h]["speed"] / 3.6, "measured")
        elif "deg" in fc.get(h, {}) and "speed" in fc[h]:
            out[h] = (fc[h]["deg"] % 360, fc[h]["speed"] / 3.6, "forecast")
    return out


def _zone(cur):
    cur.execute("SELECT current_setting('TimeZone') AS tz")
    try:
        return ZoneInfo(cur.fetchone()["tz"])
    except (ZoneInfoNotFoundError, ValueError):
        return UTC


def _midnight(d: date, tz) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=tz).astimezone(UTC)


UPSERT = ("INSERT INTO smoke_days (day, smoke_hours, judged_hours, high_hours, peak, first_hour, hour_mask, sector, wind,"
          " stations, distance, rule, made_at) VALUES (%(day)s, %(smoke_hours)s, %(judged_hours)s, %(high_hours)s, %(peak)s,"
          " %(first_hour)s, %(hour_mask)s, %(sector)s, %(wind)s, %(stations)s, %(distance)s, %(rule)s, now())"
          " ON CONFLICT (day) DO UPDATE SET smoke_hours = EXCLUDED.smoke_hours, judged_hours = EXCLUDED.judged_hours,"
          " high_hours = EXCLUDED.high_hours, peak = EXCLUDED.peak, first_hour = EXCLUDED.first_hour,"
          " hour_mask = EXCLUDED.hour_mask, sector = EXCLUDED.sector, wind = EXCLUDED.wind, stations = EXCLUDED.stations,"
          " distance = EXCLUDED.distance, rule = EXCLUDED.rule, made_at = EXCLUDED.made_at")


REREAD_DAYS = 3        # the newest days are read again on every run: their hours may have arrived late
SEARCH_DAYS = 90       # days asked of the outdoor series at a time while looking for the first reading


def _first_day(cur, decl, tz, now):
    """Local date of the first hour the outdoor series has a value, or None. Looks from the oldest reading of any kind
    (nothing outdoor is older) forward in windows, and stops at the first window with one."""
    cur.execute("SELECT min(ts) AS t FROM readings")
    t = cur.fetchone()["t"]
    if t is None:
        return None
    day, last = t.astimezone(tz).date(), now.astimezone(tz).date()
    while day <= last:
        end = min(day + timedelta(days=SEARCH_DAYS - 1), last)
        top = _midnight(end + timedelta(days=1), tz) - timedelta(hours=1)
        out = engine.outdoor(cur, decl, (end - day).days + 1, now=top)
        for b, v in zip(out["buckets"], out["series"]):
            if v is not None:
                return b.date()
        day = end + timedelta(days=1)
    return None


def start(cur, decl: dict | None = None, now: datetime | None = None) -> date | None:
    """The first day the record can begin: 14 days after the outdoor air first had a value. None while it has none."""
    import issues
    now = now or datetime.now(UTC)
    first = _first_day(cur, decl or issues.load(), _zone(cur), now)
    return None if first is None else first + timedelta(days=smoke_core.RULE["usual_days"])


def write(cur, decl: dict, since: date | None = None, now: datetime | None = None) -> int:
    """Write a row for each local day from `since` to yesterday; returns how many rows were upserted.

    The record starts at start(): nothing is written before it. From there a day nothing could be judged on still gets
    a row, with judged_hours 0. `since` defaults to the start when no row was made under the current rule (so a change
    of rule writes the past again), else to three days before the newest such row, so the newest days are read again
    each run. Days are done in windows of at most 60, each read with the days before it that "usual" needs, one window
    at a time. A window the outdoor series has no reading in writes nothing.
    """
    now = now or datetime.now(UTC)
    tz = _zone(cur)
    last = now.astimezone(tz).date() - timedelta(days=1)
    rid = smoke_core.rule_id()
    cur.execute("SELECT max(day) AS d FROM smoke_days WHERE rule = %s", (rid,))
    newest = cur.fetchone()["d"]
    if since is None and newest is not None:
        since = newest - timedelta(days=REREAD_DAYS - 1)
    else:
        begin = start(cur, decl, now)
        if begin is None:
            return 0
        since = begin if since is None else max(since, begin)
    done = 0
    start_day = since
    while start_day <= last:
        end = min(start_day + timedelta(days=WINDOW_DAYS - 1), last)
        # the window's last bucket is the hour before the local midnight that ends `end`
        top = _midnight(end + timedelta(days=1), tz) - timedelta(hours=1)
        out = engine.outdoor(cur, decl, (end - start_day).days + 1 + EXTRA_DAYS, now=top)
        if out["distance"]:
            buckets = out["buckets"]
            w = wind_rows(cur, buckets[0], buckets[-1] + timedelta(hours=1))
            for r in smoke_core.days_of(out["series"], out["counts"], buckets, w):
                if start_day <= r["day"] <= end:
                    cur.execute(UPSERT, {**r, "distance": out["distance"], "rule": rid})
                    done += 1
        start_day = end + timedelta(days=1)
    return done


FRESH = timedelta(hours=1)


def fresh(cur, now: datetime | None = None) -> bool:
    """True when the newest row under the current rule is yesterday's (local) and was made less than an hour ago, so an
    open GET does not walk the days again for every reader."""
    now = now or datetime.now(UTC)
    yesterday = now.astimezone(_zone(cur)).date() - timedelta(days=1)
    cur.execute("SELECT day, made_at FROM smoke_days WHERE rule = %s ORDER BY day DESC LIMIT 1", (smoke_core.rule_id(),))
    r = cur.fetchone()
    return bool(r) and r["day"] == yesterday and r["made_at"] is not None and now - r["made_at"] < FRESH


def rows(cur) -> list[dict]:
    """Every row, oldest first; `day` as YYYY-MM-DD. Nothing in it is a bearing or a place."""
    cur.execute("SELECT day, smoke_hours, judged_hours, high_hours, peak, first_hour, hour_mask, sector, wind, stations,"
                " distance, rule FROM smoke_days ORDER BY day")
    return [{**r, "day": r["day"].isoformat()} for r in cur.fetchall()]
