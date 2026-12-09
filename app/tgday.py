"""Today on the community bot's page: for each feed a person picked, the figure now, 48 hours from local midnight
(measured, then the forecast) and a line on what is ahead.

What is measured comes through the weekly message's own filters (`feeds._OUT`: outdoor, a station or a child that
signs; `packs.public_sql`: no private channel), so nothing indoor, nothing from a room and nothing private reaches a
stranger. The forecast is the node's own forecast points by their exact ids, never a neighbouring cell, in the order
packs/forecast/days.py reads them: Open-Meteo, then BMKG.
"""
from __future__ import annotations

import logging
import math
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import packs
from issues.engine import apparent

log = logging.getLogger("planetai")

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
    """As `measured`, for a figure no station holds (the sea's model point): any of the node's own public sensors that
    is not indoor, never a peer's or a child's."""
    cur.execute(
        "SELECT r.bucket, percentile_cont(0.5) WITHIN GROUP (ORDER BY r.mean) AS v FROM readings_1h r "
        "JOIN sensors s USING (sensor_id) WHERE r.metric = %s AND NOT s.indoor AND s.kind <> 'peer' "
        "AND position('/' in s.sensor_id) = 0 "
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


def fresh(cur, sensor_id: str, now: datetime) -> bool:
    """False when the point's newest issue (a row's time less its `fc_lead_hours`) is more than 26 hours before `now`:
    a forecast pack that stopped leaves its last hours stored, and they are not today's. A point that stores no lead
    hours is taken as it is."""
    cur.execute(
        "SELECT max(r.ts - make_interval(secs => r.value * 3600)) AS issued FROM readings r "
        "WHERE r.sensor_id = %s AND r.metric = 'fc_lead_hours' AND r.ts > %s",
        (sensor_id, now - timedelta(days=5)))
    got = cur.fetchone()
    return got is None or got["issued"] is None or got["issued"] >= now - timedelta(hours=26)


def latest(cur, sensor_id: str, metrics: list[str], now: datetime) -> dict[str, float]:
    """The newest value of each metric of one sensor within 26 hours before `now`; a metric with none is left out."""
    cur.execute(
        "SELECT DISTINCT ON (r.metric) r.metric, r.value FROM readings r "
        f"WHERE r.sensor_id = %s AND r.metric = ANY(%s) AND r.ts <= %s AND r.ts > %s AND {packs.public_sql('r')} "
        "ORDER BY r.metric, r.ts DESC",
        (sensor_id, list(metrics), now, now - timedelta(hours=26)))
    return {r["metric"]: float(r["value"]) for r in cur.fetchall()}


# ---- the words: a row's figure now (`head`) and its line on what is ahead (`text`) ----
WORDS = {
    "en": {
        "ug": "{v}\u00a0µg/m³", "feels": "feels {v}\u00a0°C", "metres": "{v}\u00a0m", "dry_so_far": "dry so far",
        "rain_so_far": "{v}\u00a0mm so far", "hour": "{h:02d}:00", "today": "today", "tomorrow": "tomorrow",
        "air_today": "The highest for the rest of today is {v}, at {t}.", "air_tomorrow": "Tomorrow, {v} at {t}.",
        "heat_air": "{v}\u00a0°C in the air.", "heat_top": "Hottest from {a} to {b}, feeling like {v}\u00a0°C.",
        "heat_top_when": "Hottest from {a} to {b}.",
        "heat_tomorrow": "Tomorrow it feels up to {v}\u00a0°C.",
        "uv": "UV\u00a0{v} around {t}.", "uv_tomorrow": "UV\u00a0{v} tomorrow around {t}.",
        "rain_today": "Rain likely from {a} to {b}, {mm}.", "rain_none_today": "No rain likely for the rest of today.",
        "rain_tomorrow": "Tomorrow from {a} to {b}, {mm}.", "rain_none_tomorrow": "Tomorrow looks dry.",
        "mm": "about {v}\u00a0mm", "under_mm": "under 1 mm", "gust": "Gusts to {v}\u00a0km/h around {t}.",
        "sea_period": "{v}\u00a0s period.", "sea_same": "About the same through tomorrow.", "sea_up": "Up to {v}\u00a0m {day} at {t}.",
        "fire_head_none": "none", "fire_one": "1 fire", "fire_many": "{n} fires",
        "fire_none": "No fires near here in the last 24 hours.", "fire_near": "The nearest is {km}\u00a0km away.",
        "fire_wind": "The wind comes from the {dir}.",
        "compass": ["north", "northeast", "east", "southeast", "south", "southwest", "west", "northwest"],
    },
    "id": {
        "ug": "{v}\u00a0µg/m³", "feels": "terasa {v}\u00a0°C", "metres": "{v}\u00a0m", "dry_so_far": "belum hujan",
        "rain_so_far": "{v}\u00a0mm sejauh ini", "hour": "{h:02d}.00", "today": "hari ini", "tomorrow": "besok",
        "air_today": "Debu halus paling tinggi sisa hari ini {v}, pukul {t}.", "air_tomorrow": "Besok {v}, pukul {t}.",
        "heat_air": "Suhu udara {v}\u00a0°C.", "heat_top": "Paling panas pukul {a} sampai {b}, terasa {v}\u00a0°C.",
        "heat_top_when": "Paling panas pukul {a} sampai {b}.",
        "heat_tomorrow": "Besok terasa sampai {v}\u00a0°C.",
        "uv": "UV\u00a0{v} sekitar pukul {t}.", "uv_tomorrow": "UV\u00a0{v} besok sekitar pukul {t}.",
        "rain_today": "Kemungkinan hujan pukul {a} sampai {b}, {mm}.", "rain_none_today": "Sisa hari ini kemungkinan tidak hujan.",
        "rain_tomorrow": "Besok pukul {a} sampai {b}, {mm}.", "rain_none_tomorrow": "Besok kemungkinan kering.",
        "mm": "sekitar {v}\u00a0mm", "under_mm": "kurang dari 1 mm", "gust": "Angin kencang sampai {v}\u00a0km/jam sekitar pukul {t}.",
        "sea_period": "Periode {v}\u00a0detik.", "sea_same": "Kurang lebih sama sampai besok.", "sea_up": "Sampai {v}\u00a0m {day} pukul {t}.",
        "fire_head_none": "tidak ada", "fire_one": "1 titik api", "fire_many": "{n} titik api",
        "fire_none": "Tidak ada titik api di sekitar sini dalam 24 jam terakhir.", "fire_near": "Yang terdekat {km}\u00a0km.",
        "fire_wind": "Angin bertiup dari arah {dir}.",
        "compass": ["utara", "timur laut", "timur", "tenggara", "selatan", "barat daya", "barat", "barat laut"],
    },
}


def _w(lang: str) -> dict:
    return WORDS.get(lang, WORDS["en"])


def _round(x: float) -> int:
    """Half up: 2.5 is 3, as people round, not Python's half to even."""
    return int(math.floor(x + 0.5))


def _dec(x: float, lang: str) -> str:
    out = f"{x:.1f}"
    return out.replace(".", ",") if lang == "id" else out


def _hh(i: int, lang: str) -> str:
    return _w(lang)["hour"].format(h=i % 24)


def _ok(v) -> bool:
    return v is not None and math.isfinite(v)


def _last(vals: list, upto: int):
    """The index of the last value before slot `upto`, or None."""
    return next((i for i in range(min(upto, len(vals)) - 1, -1, -1) if _ok(vals[i])), None)


def _now_slot(vals: list, past: int, now: float):
    """The newest measured slot when it is within the last three hours, else None: a station quiet since the night
    has no figure now."""
    j = _last(vals, past) if past else None
    return j if j is not None and j >= math.ceil(now) - 3 else None


def _peak(vals: list, lo: int, hi: int):
    """(slot, value) of the highest value in [lo, hi), the earliest on a tie, or None."""
    got = [(i, vals[i]) for i in range(max(lo, 0), min(hi, len(vals))) if _ok(vals[i])]
    return max(got, key=lambda iv: (iv[1], -iv[0])) if got else None


def _merge(meas: list, fc: list, now: float) -> tuple[list, int]:
    """The 48 bars and how many of them are measured. Up to the current hour the stations' own (a gap stays a gap),
    after it the forecast; with no measurement at all, the forecast all through and nothing drawn as measured."""
    past = min(N, math.ceil(now))
    if not any(_ok(v) for v in meas[:past]):
        past = 0
    bars = [(round(meas[i], 1) if _ok(meas[i]) else None) if i < past else (round(fc[i], 1) if _ok(fc[i]) else None)
            for i in range(N)]
    return bars, past


def _figure(head, bars, past, scale, line, text) -> dict:
    return {"head": head, "bars": bars, "past": past, "scale": scale, "line": line, "text": text}


def air(pm: list, fc: list, line: float | None, now: float, lang: str) -> dict | None:
    """Fine dust: the stations' median now, then CAMS. The line is the air issue's, for the page to mark hours over it."""
    W, bars, past = _w(lang), *_merge(pm, fc, now)
    if not any(_ok(v) for v in bars):
        return None
    j = _now_slot(pm, past, now)
    head = W["ug"].format(v=_round(pm[j])) if j is not None else None
    said = []
    if p := _peak(fc, math.ceil(now), 24):
        said.append(W["air_today"].format(v=_round(p[1]), t=_hh(p[0], lang)))
    if p := _peak(fc, 24, N):
        said.append(W["air_tomorrow"].format(v=_round(p[1]), t=_hh(p[0], lang)))
    top = max(v for v in bars if _ok(v))
    return _figure(head, bars, past, [0, max(40, line or 0, math.ceil(top))], line, " ".join(said))


def heat(t: list, rh: list, fc_t: list, fc_rh: list, uv: list, now: float, lang: str) -> dict | None:
    """Felt temperature (`apparent`, as the heat issue reads it): the stations now, then the forecast; the hottest
    stretch left today (the hours within 1 °C of its top), tomorrow's top, and the UV peak.

    The stretch is the forecast's, so it is weighed against the forecast's own hour now, never the stations': it is
    named only while the forecast still warms by half a degree or more, so after the day's peak the evening is not
    called the hottest. Street stations read warmer than a forecast point, so its figure is left out when it is under
    the one now and the line gives the hours alone."""
    W = _w(lang)

    def felt(a, b):
        return [apparent(a[i], b[i]) if _ok(a[i]) and _ok(b[i]) else None for i in range(N)]
    meas, fc = felt(t, rh), felt(fc_t, fc_rh)
    bars, past = _merge(meas, fc, now)
    if not any(_ok(v) for v in bars):
        return None
    j = _now_slot(meas, past, now)
    head = W["feels"].format(v=_round(meas[j])) if j is not None else None
    said = [W["heat_air"].format(v=_round(t[j]))] if j is not None else []
    here = next((fc[i] for i in range(math.floor(now), N) if _ok(fc[i])), None)
    if (p := _peak(fc, math.ceil(now), 24)) and here is not None and p[1] >= here + 0.5:
        a = b = p[0]
        while a - 1 >= math.ceil(now) and _ok(fc[a - 1]) and fc[a - 1] >= p[1] - 1:
            a -= 1
        while b + 1 < 24 and _ok(fc[b + 1]) and fc[b + 1] >= p[1] - 1:
            b += 1
        hours = dict(a=_hh(a, lang), b=_hh(b + 1, lang))
        if j is not None and _round(p[1]) < _round(meas[j]):
            said.append(W["heat_top_when"].format(**hours))
        else:
            said.append(W["heat_top"].format(v=_round(p[1]), **hours))
    if p := _peak(fc, 24, N):
        said.append(W["heat_tomorrow"].format(v=_round(p[1])))
    p = _peak(uv, math.ceil(now), 24)
    if p and p[1] >= 3:
        said.append(W["uv"].format(v=_round(p[1]), t=_hh(p[0], lang)))
    elif (p := _peak(uv, 24, N)) and p[1] >= 3:
        said.append(W["uv_tomorrow"].format(v=_round(p[1]), t=_hh(p[0], lang)))
    top = max(v for v in bars if _ok(v))
    low = min(v for v in bars if _ok(v))
    return _figure(head, bars, past, [min(24, math.floor(low) - 2), max(42, math.ceil(top))], None, " ".join(said))


def rain(mm: list, prob: list, gust: list, now: float, lang: str, meas: list | None = None) -> dict | None:
    """Rain: the node's own outdoor gauges up to now when it has any (`meas`), else the forecast all through; the
    wettest stretch left today and tomorrow (the hours with 0.1 mm or more and a chance of 50 % or more), and the
    strongest gust left today. `strength` is the chance, 0 to 1, for the page to draw an unlikely hour fainter; a
    source with no chance gives 1."""
    W = _w(lang)
    meas = meas or [None] * N
    if not any(_ok(v) for v in mm) and not any(_ok(v) for v in meas):
        return None
    bars, past = _merge(meas, mm, now)
    strength = [min(1.0, max(0.0, prob[i] / 100)) if _ok(prob[i]) else (1.0 if _ok(mm[i]) else None) for i in range(N)]

    def stretch(lo, hi):
        best, run = None, []
        for i in range(lo, hi + 1):
            wet = i < hi and _ok(mm[i]) and mm[i] >= 0.1 and (not _ok(prob[i]) or prob[i] >= 50)
            if wet:
                run.append(i)
            elif run:
                total = sum(mm[k] for k in run)
                if best is None or total > best[2]:
                    best = (run[0], run[-1], total)
                run = []
        return best

    def amount(x):
        return W["under_mm"] if x < 1 else W["mm"].format(v=_round(x))
    so_far = sum(v for v in (meas[:past] if past else mm[:math.floor(now)]) if _ok(v))
    head = W["dry_so_far"] if so_far < 0.5 else W["rain_so_far"].format(v=_round(so_far))
    said = []
    if not any(_ok(v) for v in mm[math.ceil(now):]):   # no forecast ahead: nothing to say about it
        out = _figure(head, bars, past, [0, max(2, math.ceil(max([v for v in bars if _ok(v)] + [0])))], None, "")
        out["strength"] = strength
        return out
    s = stretch(math.ceil(now), 24)
    said.append(W["rain_today"].format(a=_hh(s[0], lang), b=_hh(s[1] + 1, lang), mm=amount(s[2])) if s else W["rain_none_today"])
    s = stretch(24, N)
    said.append(W["rain_tomorrow"].format(a=_hh(s[0], lang), b=_hh(s[1] + 1, lang), mm=amount(s[2])) if s else W["rain_none_tomorrow"])
    p = _peak(gust, math.ceil(now), 24)
    if p and p[1] >= 20:
        said.append(W["gust"].format(v=_round(p[1]), t=_hh(p[0], lang)))
    top = max([v for v in bars if _ok(v)] + [0])
    out = _figure(head, bars, past, [0, max(2, math.ceil(top))], None, " ".join(said))
    out["strength"] = strength
    return out


def sea(swell: list, period: float | None, fc: list, now: float, lang: str) -> dict | None:
    """The swell: the marine model's recorded hours, then its forecast; the period, and the highest ahead when it is
    0.3 m or more above now."""
    W, bars, past = _w(lang), *_merge(swell, fc, now)
    if not any(_ok(v) for v in bars):
        return None
    j = _now_slot(swell, past, now)
    head = W["metres"].format(v=_dec(swell[j], lang)) if j is not None else None
    said = [W["sea_period"].format(v=_round(period))] if _ok(period) else []
    here = swell[j] if j is not None else next((v for v in bars[math.floor(now):] if _ok(v)), None)
    p = _peak(fc, math.ceil(now), N)
    if p and here is not None:
        if p[1] - here >= 0.3:
            said.append(W["sea_up"].format(v=_dec(p[1], lang), day=W["today" if p[0] < 24 else "tomorrow"], t=_hh(p[0], lang)))
        else:
            said.append(W["sea_same"])
    top = max(v for v in bars if _ok(v))
    return _figure(head, bars, past, [0, max(2, math.ceil(top))], None, " ".join(said))


def fire(n24: float | None, km: float | None, wind_from: float | None, lang: str) -> dict | None:
    """Fires the satellites saw near here in the last 24 hours, the nearest, and where the wind comes from."""
    W = _w(lang)
    if not _ok(n24) and not _ok(km):
        return None
    n = int(n24) if _ok(n24) else 0
    if n <= 0:
        return _figure(W["fire_head_none"], None, 0, None, None, W["fire_none"])
    said = [W["fire_near"].format(km=_round(km))] if _ok(km) else []
    if _ok(wind_from):
        said.append(W["fire_wind"].format(dir=W["compass"][_round(wind_from / 45) % 8]))
    return _figure(W["fire_one"] if n == 1 else W["fire_many"].format(n=n), None, 0, None, None, " ".join(said))


OM, BMKG, CAMS, MARINE, FIRMS = "forecast-om", "forecast-bmkg", "forecast-cams", "forecast-marine", "firms-fires"
CREDIT = {BMKG: "BMKG", OM: "Open-Meteo (CC-BY 4.0)", MARINE: "Open-Meteo (CC-BY 4.0)", CAMS: "Copernicus Atmosphere Monitoring Service via Open-Meteo (CC-BY 4.0)"}
FEEDS = ("air", "heat", "rain", "waves", "fire")


def _air_line() -> float | None:
    """The air issue's line, or None when the issue is off or the issues do not load."""
    try:
        from issues import load  # noqa: PLC0415 — the engine's own loader, as packs/forecast/routes.py reads it
        line = (load().get("air") or {}).get("line") or {}
        return float(line["value"]) if "value" in line else None
    except Exception as e:  # noqa: BLE001
        log.warning("tg today: the issues did not load (%s); Air has no line", type(e).__name__)
        return None


def figures(cur, picks: list[str], lang: str, now: datetime | None = None) -> dict:
    """{"hours": {"start", "now"}, "figures": {feed: figure}, "sources": [credit]} for the picked feeds that have a
    figure here. `sources` names only the forecasts a figure used."""
    try:
        tz = ZoneInfo(os.getenv("NODE_TZ", "").strip() or "UTC")
    except Exception:  # noqa: BLE001
        tz = ZoneInfo("UTC")
    now = now or datetime.now(tz)
    start, h = frame(now, tz)
    used, out = set(), {}

    fresh_ = {}

    def ok_point(sid):
        if sid not in fresh_:
            fresh_[sid] = fresh(cur, sid, now)
        return fresh_[sid]

    def fc(sid, metric):
        got = ahead(cur, sid, metric, start) if ok_point(sid) else [None] * N
        if any(_ok(v) for v in got):
            used.add(sid)
        return got

    def first(metrics):
        """The same metrics from Open-Meteo, or from BMKG when Open-Meteo has none of the first."""
        for sid in (OM, BMKG):
            if not ok_point(sid):
                continue
            got = [ahead(cur, sid, m, start) for m in metrics]
            if any(_ok(v) for v in got[0]):
                used.add(sid)
                return got
        return [[None] * N for _ in metrics]
    def build_air():
        return air(measured(cur, "pm25", start, now), fc(CAMS, "fc_pm25"), _air_line(), h, lang)

    def build_heat():
        ft, frh = first(["fc_temp", "fc_humidity"])
        uv = fc(CAMS, "fc_uv")
        return heat(measured(cur, "temp", start, now), measured(cur, "humidity", start, now), ft, frh, uv, h, lang)

    def build_rain():
        mm, prob, gust = first(["fc_rain", "fc_rain_prob", "fc_wind_gusts"])
        gauge = measured(cur, "rain", start, now)
        if not any(_ok(v) for v in gauge):
            gauge = measured(cur, "precipitation", start, now)
        return rain(mm, prob, gust, h, lang, meas=gauge)

    def build_waves():
        per = recorded(cur, "swell_period_s", start, now)
        j = _last(per, N)
        return sea(recorded(cur, "swell_height_m", start, now), per[j] if j is not None else None,
                   fc(MARINE, "fc_swell_m"), h, lang)

    def build_fire():
        got = latest(cur, FIRMS, ["fires_local_24h", "fires_nearest_km", "fire_wind_from_deg"], now)
        return fire(got.get("fires_local_24h"), got.get("fires_nearest_km"), got.get("fire_wind_from_deg"), lang)
    build = {"air": build_air, "heat": build_heat, "rain": build_rain, "waves": build_waves, "fire": build_fire}
    for f in FEEDS:   # one row failing leaves the others, and credits nothing
        if f in picks:
            before = set(used)
            try:
                out[f] = build[f]()
            except Exception as e:  # noqa: BLE001
                log.warning("tg today: the %s row failed (%s)", f, type(e).__name__)
                used.intersection_update(before)
    names = []
    for sid in (BMKG, OM, MARINE, CAMS):
        if sid in used and CREDIT[sid] not in names:
            names.append(CREDIT[sid])
    return {"hours": {"start": start.isoformat(), "now": round(h, 2)},
            "figures": {k: v for k, v in out.items() if v}, "sources": names}
