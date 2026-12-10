"""Smoke arriving at the cell from the stations around it, as pure functions (standard library only).

The cell cannot tell a fire coming towards it from one burning over it: a station upwind that has only just
crossed its own line while the cell is still clean is the difference. The answer names the cause, the compass
sector the risen stations point to and the distance band of the nearest of them -- never a bearing.
"""
from smoke_core import RULE, judge, usual_at, sector

BANDS = ((0, 2), (2, 5), (5, 10), (10, 25))


def band(km: float) -> tuple[int, int] | None:
    """The distance band holding `km`, or None from 25 km outwards."""
    for lo, hi in BANDS:
        if lo <= km < hi:
            return (lo, hi)
    return None


def rising(series: list, n: int = 2) -> bool:
    """True when the last n+1 values are all numbers and each one is higher than the one before it."""
    tail = series[-(n + 1):]
    if len(tail) != n + 1 or any(not isinstance(v, (int, float)) for v in tail):
        return False
    return all(hi > lo for lo, hi in zip(tail, tail[1:]))


def _rose(st: dict, buckets: list, rule) -> bool:
    """True when the station's newest hour is its first: the last flag True and the one before it not True."""
    flags = judge(st["series"], [rule["stations"]] * len(st["series"]), buckets, rule)
    return len(flags) > 1 and flags[-1] is True and flags[-2] is not True


def _towards(rose: list, wind_from, upwind) -> list:
    """The risen stations the wind would carry to the cell; none at all when the wind is unknown."""
    if wind_from is None:
        return []
    return [st for st in rose if upwind(st["bearing"], wind_from)]


def _nearest(stations: list):
    """The station closest to the cell, or None when there is none."""
    return min(stations, key=lambda st: st["km"]) if stations else None


def _sector_of(rose: list, towards: list):
    """The sector the risen stations point to: the fullest one when two agree and none ties, else the upwind one."""
    tally = {}
    for st in rose:
        sec = sector(st["bearing"])
        tally[sec] = tally.get(sec, 0) + 1
    top = max(tally.values(), default=0)
    leaders = [sec for sec, n in tally.items() if n == top]
    if top >= 2 and len(leaders) == 1:
        return leaders[0]
    near = _nearest(towards)
    return sector(near["bearing"]) if near else None


def _band_of(sec, rose: list):
    """The band of the nearest risen station in `sec`, or None when there is no such sector or station."""
    if sec is None:
        return None
    same = [st for st in rose if sector(st["bearing"]) == sec]
    near = _nearest(same)
    return band(near["km"]) if near else None


def _high_enough(cell: dict, buckets: list, rule) -> bool:
    """True when the cell's newest value is at the line or over it and at least `ratio` times its usual.

    A rise over the usual that stays under the line is not smoke worth a message: clean air at 17 can be 1.5 times
    a usual of 11.
    """
    usual = usual_at(cell["series"], buckets, len(buckets) - 1, rule)
    v = cell["series"][-1]
    return usual is not None and v is not None and v >= rule["line"] and v >= rule["ratio"] * usual


def _pm25(cell: dict):
    """The cell's newest reading in whole micrograms, or None when it has none."""
    v = cell["series"][-1] if cell["series"] else None
    return None if v is None else int(round(v))


def _answer(cause: str, rose: list, sec, cell: dict) -> dict:
    """The result: the cause, the sector and its band, how many stations rose, and the cell's newest value."""
    return {"cause": cause, "sector": sec, "band": _band_of(sec, rose),
            "stations": len(rose), "pm25": _pm25(cell)}


def decide(cell: dict, stations: list[dict], wind_from: float | None, buckets: list, upwind, rule=RULE) -> dict | None:
    """Why smoke may be arriving now: an upwind station that just rose, or the cell itself rising over its usual."""
    flags = judge(cell["series"], cell["counts"], buckets, rule)
    newest = flags[-1] if flags else None
    rose = [st for st in stations if band(st["km"]) is not None and _rose(st, buckets, rule)]
    towards = _towards(rose, wind_from, upwind)
    if newest is not True and towards:
        return _answer("upwind", rose, _sector_of(rose, towards), cell)
    if rising(cell["series"]) and _high_enough(cell, buckets, rule):
        return _answer("rising", rose, _sector_of(rose, towards), cell)
    return None
