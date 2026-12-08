"""Smoke hours and smoke days, as pure functions (standard library only).

An hour is a smoke hour when the particle reading is at or above a fixed line and well above what that
place usually reads at the same local hour. A day is one row: how many smoke hours it had, when the
first came, and which way the wind blew during them (one of eight sectors, never degrees).

Buckets are tz-aware local datetimes, oldest first. Days are local calendar dates, and "the days before"
are counted by calendar date at the same local hour, so a daylight-saving change does not shift them.
"""
import math
from datetime import timedelta, timezone
from statistics import median, median_low

RULE = {"line": 35.5, "ratio": 1.5, "hours": 2, "stations": 3, "usual_days": 14, "usual_least": 7, "full_day": 18}

SECTORS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def rule_id(rule=RULE):
    """The rule's numbers as one short string, e.g. "35.5/1.5/2/3/14"."""
    return "/".join(f"{rule[k]:g}" if isinstance(rule[k], float) else str(rule[k])
                    for k in ("line", "ratio", "hours", "stations", "usual_days"))


def _index(series, buckets):
    idx = {}
    for v, b in zip(series, buckets):
        if v is not None:
            idx.setdefault((b.date(), b.hour), []).append(v)
    return idx


def _usual(idx, day, hour, rule):
    vals = []
    for n in range(1, rule["usual_days"] + 1):
        vals.extend(idx.get((day - timedelta(days=n), hour), ()))
    return median(vals) if len(vals) >= rule["usual_least"] else None


def usual_at(series, buckets, i, rule=RULE):
    """The median of the series at bucket i's local hour over the days before its day; None with too few values."""
    return _usual(_index(series, buckets), buckets[i].date(), buckets[i].hour, rule)


def judge(series, counts, buckets, rule=RULE):
    """Per bucket: True for a smoke hour, False for a judged clean hour, None when it cannot be judged."""
    idx = _index(series, buckets)
    out = []
    for v, n, b in zip(series, counts, buckets):
        u = None if v is None or n < rule["stations"] else _usual(idx, b.date(), b.hour, rule)
        out.append(None if u is None else (v >= rule["line"] and v >= rule["ratio"] * u))
    return out


def sector(deg):
    """The compass sector of a bearing; 0 is north and each sector is 45 degrees wide, centred on its name."""
    return SECTORS[int(((deg % 360) + 22.5) // 45) % 8]


def wind_of(obs):
    """[(degrees, speed in m/s)] -> (how, sector): ("none"|"calm"|"mixed"|"ok", sector or None)."""
    if not obs:
        return "none", None
    if sum(s for _, s in obs) / len(obs) < 1.0:
        return "calm", None
    degs = sorted(d % 360 for d, _ in obs)
    gaps = [b - a for a, b in zip(degs, degs[1:])] + [degs[0] + 360 - degs[-1]]
    if 360 - max(gaps) > 90:
        return "mixed", None
    x = sum(math.cos(math.radians(d)) for d in degs)
    y = sum(math.sin(math.radians(d)) for d in degs)
    return "ok", sector(math.degrees(math.atan2(y, x)))


def _step(b, hours):
    """An instant `hours` away, walked in UTC so local clock changes do not bend it."""
    return (b.astimezone(timezone.utc) + timedelta(hours=hours)).astimezone(b.tzinfo)


def days_of(series, counts, buckets, wind, rule=RULE):
    """One row per local day wholly inside the buckets with a full window of days before it.

    wind maps a bucket to (degrees, speed, source), source being "measured" or "forecast".
    """
    if not buckets:
        return []
    flags = judge(series, counts, buckets, rule)
    by_day = {}
    for i, b in enumerate(buckets):
        by_day.setdefault(b.date(), []).append(i)
    first_day = buckets[0].date() if _step(buckets[0], -1).date() < buckets[0].date() and buckets[0].hour == 0 \
        else buckets[0].date() + timedelta(days=1)
    rows = []
    for day in sorted(by_day):
        ids = by_day[day]
        if day < first_day + timedelta(days=rule["usual_days"]):
            continue
        if _step(buckets[ids[-1]], 1).date() == day:
            continue
        smoke = [i for i in ids if flags[i] is True]
        judged = [i for i in ids if flags[i] is not None]
        obs = [wind[buckets[i]] for i in smoke if buckets[i] in wind]
        how, sec = wind_of([(d, s) for d, s, _ in obs])
        if how == "ok":
            how = "measured" if any(src == "measured" for _, _, src in obs) else "forecast"
        rows.append({
            "day": day,
            "smoke_hours": len(smoke),
            "judged_hours": len(judged),
            "high_hours": sum(1 for i in judged if series[i] >= rule["line"]),
            "peak": max((series[i] for i in smoke), default=None),
            "first_hour": buckets[smoke[0]].hour if smoke else None,
            "sector": sec,
            "wind": how,
            "stations": median_low([counts[i] for i in smoke]) if smoke else None,
            "hour_mask": sum(1 << h for h in {buckets[i].hour for i in smoke}),
        })
    return rows
