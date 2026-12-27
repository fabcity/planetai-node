"""When a figure is on time, what its date reads as, and whether it can be used.

No database and no settings here: the caller hands in the reading's moment, `now` and the node's time zone. A beat is
the ISO 8601 duration a source comes at (PT5M, P1D, P1Y), or "once" for one fetched a single time. A datetime without
a zone is read as UTC.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

FLOOR = 20 * 60          # the shortest beat counted, so a quick sensor still has an hour to be on time
ON_TIME, DUE = 3, 6      # how many beats old a figure may be
AHEAD = 5 * 60           # seconds a clock may run ahead before the date is not trusted
HOUR = 60 * 60
WEEK_HOURS = 168
COVERAGE_FLOOR = 60        # per cent of a week's hours, the floor trust/coverage_low in config/rules.yml speaks under
AGREE_HOURS, AGREE = 48, 0.6   # shared hours needed, and the correlation that counts as agreeing

# A month counts 30 days and a year 365.
_BEAT = re.compile(r"P(?:([0-9]+)Y)?(?:([0-9]+)M)?(?:([0-9]+)W)?(?:([0-9]+)D)?"
                   r"(?:T(?=[0-9])(?:([0-9]+)H)?(?:([0-9]+)M)?(?:([0-9]+)S)?)?")
_SECONDS = (365 * 86400, 30 * 86400, 7 * 86400, 86400, HOUR, 60, 1)

# Written out here so the words never depend on the machine's locale.
_MONTHS = {"en": "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(),
           "id": "Jan Feb Mar Apr Mei Jun Jul Agu Sep Okt Nov Des".split(),
           "es": "ene feb mar abr may jun jul ago sep oct nov dic".split()}
_TODAY = {"en": "today", "id": "hari ini", "es": "hoy"}
_YEAR = {"en": "the year {}", "id": "tahun {}", "es": "el año {}"}
_ONCE = {"en": "read once", "id": "dibaca sekali", "es": "leído una vez"}


def beat_seconds(beat: str | None) -> int | None:
    """The beat in seconds. None for no beat, "once" or a text that is not a duration in whole numbers."""
    m = _BEAT.fullmatch(beat) if isinstance(beat, str) else None
    if not m or not any(m.groups()):
        return None
    return sum(int(n) * s for n, s in zip(m.groups(), _SECONDS) if n)


def _utc(at: datetime) -> datetime:
    """In UTC, where a sum or a difference is time that passed: in a named zone Python moves the wall clock instead."""
    return at.astimezone(timezone.utc) if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _zone(tz: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz or "UTC")
    except Exception:  # noqa: BLE001 — an unknown zone name is UTC
        return ZoneInfo("UTC")


def _age(at: datetime, now: datetime) -> float:
    return (_utc(now) - _utc(at)).total_seconds()


def _every(seconds: float) -> float:
    """The beat a figure is judged on, in seconds: its own, and never under FLOOR."""
    return max(seconds, FLOOR)


def due_at(at: datetime, beat: timedelta) -> datetime:
    """The last moment a reading is on time, ON_TIME beats after it was read."""
    return _utc(at) + timedelta(seconds=ON_TIME * _every(beat.total_seconds()))


def due(at: datetime | None, beat: str | None, status: str) -> datetime | None:
    """`due_at` for a source's beat as written. None with no date to trust, for a figure read once, and for a beat
    so long that the moment cannot be written as a date. `status` is what `timing` said."""
    if at is None or status in ("none", "once"):
        return None
    try:
        return due_at(at, timedelta(seconds=beat_seconds(beat) or 0))
    except OverflowError:
        return None


def timing(at: datetime | None, beat: str | None, now: datetime) -> str:
    """on_time, due, history, once or none. none means there is no date anyone can trust."""
    if at is None or _age(at, now) < -AHEAD:
        return "none"
    if beat == "once":
        return "once"
    every = _every(beat_seconds(beat) or 0)
    age = _age(at, now)
    if age <= ON_TIME * every:
        return "on_time"
    return "due" if age <= DUE * every else "history"


def this_hour(at: datetime | None, now: datetime) -> bool:
    return at is not None and -AHEAD <= _age(at, now) <= HOUR


def grain_of(beat: str | None) -> str:
    """The grain a date is read at: hour, day, month, year or once. A beat nobody can read is read by the hour."""
    if beat == "once":
        return "once"
    days = (beat_seconds(beat) or 0) / 86400
    return "year" if days >= 365 else "month" if days >= 28 else "day" if days >= 1 else "hour"


def time_word(at: datetime | None, grain: str, now: datetime, tz: str) -> dict | None:
    """The date as a reader sees it, in the node's zone. grain: hour, day, month, year or once."""
    if at is None:
        return None
    if grain == "once":
        return dict(_ONCE)
    zone = _zone(tz)
    if -AHEAD <= _age(at, now) < 0:                   # a sensor's clock running ahead: the day has not turned yet
        at = now
    day = _utc(at).astimezone(zone).date()
    if grain == "year":
        return {k: v.format(day.year) for k, v in _YEAR.items()}
    if grain == "month":
        return {k: f"{m[day.month - 1]} {day.year}" for k, m in _MONTHS.items()}
    today = _utc(now).astimezone(zone).date()
    if day == today:
        return dict(_TODAY)
    year = "" if day.year == today.year else f" {day.year}"     # so an old day is not read as this year's
    return {k: f"{day.day} {m[day.month - 1]}{year}" for k, m in _MONTHS.items()}


def span(at: datetime | None, grain: str, tz: str) -> tuple[datetime | None, datetime | None]:
    """For a yearly figure, the first moment of its year and of the next one. (None, None) for any other grain."""
    if at is None or grain != "year":
        return (None, None)
    zone = _zone(tz)
    year = _utc(at).astimezone(zone).year
    return (datetime(year, 1, 1, tzinfo=zone), datetime(year + 1, 1, 1, tzinfo=zone))


def verdict(at: datetime | None, status: str, free: bool, whole: bool | None, agrees: bool | None) -> dict:
    """usable, with_care or not_yet, with what it was worked out from. `status` is what `timing` said.
    `whole` and `agrees` stay None when nobody knows."""
    dated = at is not None and status != "none"
    on_time = status in ("on_time", "once")
    if not dated:
        word = "not_yet"
    elif on_time and free and (whole is True or agrees is True):
        word = "usable"
    else:
        word = "with_care"
    return {"word": word, "dated": dated, "on_time": on_time, "free": free, "whole": whole, "agrees": agrees}


def whole_week(coverage: float | None, frozen: int, floor: float) -> bool | None:
    """Whether the last week is all there: no channel frozen and `coverage`, in per cent, at or over `floor`.
    None when there is no coverage to judge and nothing is frozen."""
    if frozen:
        return False
    return None if coverage is None else coverage >= floor


def agreement(rows: list[dict]) -> bool | None:
    """Whether two series move together, from hourly pairs {here, other}. None under AGREE_HOURS shared hours, and
    when one side never moves."""
    pairs = [(float(r["here"]), float(r["other"])) for r in rows
             if r.get("here") is not None and r.get("other") is not None]
    if len(pairs) < AGREE_HOURS:
        return None
    xs, ys = zip(*pairs)
    if min(xs) == max(xs) or min(ys) == max(ys):
        return None
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    xy = sum((x - mx) * (y - my) for x, y in pairs)
    spread = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
    return xy / spread >= AGREE - 1e-9      # the hair keeps an exact 0.6 from falling under it by rounding
