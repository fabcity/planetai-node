"""A day's rain as this node measured it, and what neighbours answered when asked whether water stood somewhere.

`rain_days` holds one row for a finished local day: the millimetres a rain gauge or a station measured, which one, and
what the forecast had said. `water_answers` holds one yes or no per person per day. A person is `who(chat)`: "keeper"
for the node's own Telegram chat, otherwise a salted hash of the chat id, never the id itself. The table is closed to
the read-only role, nothing here logs a chat, and `forget` cuts the link when a subscriber stops.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import secrets
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import settings

ASK_MM, OPEN_HOURS = 20.0, 48
FC_SOURCES = ("forecast-bmkg", "forecast-om")   # one only, in this order (packs/terrain/adapter.py SOURCES)
GAUGE_METRICS = ["rain", "precipitation"]
STATION_DAY, STATION_24H = "rainfall_day", "rainfall_24h"
SALT_KEY = "WATER_SALT"


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(os.getenv("NODE_TZ", "").strip() or "UTC")
    except Exception:  # noqa: BLE001 — an unknown zone name is UTC, as db.py
        return ZoneInfo("UTC")


def _span(day: date) -> tuple[datetime, datetime]:
    """The local day's start and the next one's."""
    tz = _tz()
    return (datetime.combine(day, time(0), tzinfo=tz), datetime.combine(day + timedelta(days=1), time(0), tzinfo=tz))


# ---------------------------------------------------------------- the day's rain

def measured(cur, day: date) -> tuple[float, str] | None:
    """(mm, the sensor that measured it) for a local day, or None. A local outdoor sensor's `rain` or `precipitation`
    (the hourly means summed) is first; else the nearest other station's `rainfall_day`, or its largest `rainfall_24h`
    stamped in the day. A model's precipitation and `fc_rain` are not measured, and two sources are never added."""
    a, b = _span(day)
    cur.execute("""SELECT sensor_id::text AS sensor_id, sum(m) AS mm FROM (
                     SELECT r.sensor_id, avg(r.value) AS m FROM readings r JOIN sensors s USING (sensor_id)
                     WHERE s.local AND NOT s.indoor AND s.kind = 'sensor' AND r.metric = ANY(%s)
                       AND r.ts >= %s AND r.ts < %s GROUP BY r.sensor_id, date_trunc('hour', r.ts)) h
                   GROUP BY sensor_id ORDER BY count(*) DESC, sensor_id LIMIT 1""", (GAUGE_METRICS, a, b))
    row = cur.fetchone()
    if row and row["mm"] is not None:
        return float(row["mm"]), row["sensor_id"]
    lat, lon = os.getenv("NODE_LAT", ""), os.getenv("NODE_LON", "")
    near = "0" if not (lat and lon) else ("(coalesce(s.lat, 0) - %s) ^ 2 + ((coalesce(s.lon, 0) - %s) * %s) ^ 2")
    args = [] if not (lat and lon) else [float(lat), float(lon), math.cos(math.radians(float(lat)))]
    cur.execute(f"""SELECT r.sensor_id::text AS sensor_id, max(r.value) AS mm FROM readings r JOIN sensors s USING (sensor_id)
                    WHERE NOT s.local AND NOT s.indoor AND s.kind = 'sensor'
                      AND ((r.metric = '{STATION_DAY}') OR (r.metric = '{STATION_24H}'))
                      AND r.ts >= %s AND r.ts < %s
                    GROUP BY r.sensor_id, s.lat, s.lon
                    ORDER BY {near}, r.sensor_id LIMIT 1""", [a, b] + args)
    row = cur.fetchone()
    if row and row["mm"] is not None:
        return float(row["mm"]), row["sensor_id"]
    return None


def _forecast_mm(cur, day: date) -> float | None:
    a, b = _span(day)
    cur.execute("SELECT sensor_id, sum(value) AS mm FROM readings WHERE metric = 'fc_rain' AND sensor_id = ANY(%s) "
                "AND ts >= %s AND ts < %s GROUP BY sensor_id", (list(FC_SOURCES), a, b))
    by = {r["sensor_id"]: r["mm"] for r in cur.fetchall() if r["mm"] is not None}
    sid = next((s for s in FC_SOURCES if s in by), None)
    return None if sid is None else float(by[sid])


def note_day(cur, day: date) -> dict | None:
    """Write (or refresh) the row of a finished local day. None when nothing measured it. `asked_at` is left alone."""
    got = measured(cur, day)
    if got is None:
        return None
    mm, source = got
    fc = _forecast_mm(cur, day)
    cur.execute("INSERT INTO rain_days (day, mm, source, fc_mm) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (day) DO UPDATE SET mm = EXCLUDED.mm, source = EXCLUDED.source, fc_mm = EXCLUDED.fc_mm",
                (day, mm, source, fc))
    return {"day": day, "mm": mm, "source": source, "fc_mm": fc}


# ---------------------------------------------------------------- who answered

def _keepers() -> set[str]:
    return {c for c in settings.get("TELEGRAM_CHAT_IDS", "").replace(" ", "").split(",") if c}


def _salt(make: bool = True) -> str:
    """The node's own random value, made once and kept as a private setting (a row no screen lists). With make=False
    a node that never made one answers ""."""
    s = settings.get(SALT_KEY, "")
    if s or not make:
        return s
    import psycopg
    with psycopg.connect(settings.DB, autocommit=True) as con:
        con.execute("INSERT INTO settings (key, value) VALUES (%s, %s) ON CONFLICT (key) DO NOTHING",
                    (SALT_KEY, secrets.token_hex(32)))
        s = con.execute("SELECT value FROM settings WHERE key = %s", (SALT_KEY,)).fetchone()[0]
    settings._cache["at"] = 0.0
    return s


def who(chat: str) -> str:
    """"keeper" for the node's own chat, else the sha256 of the salt and the chat id, in hex."""
    chat = str(chat)
    if chat in _keepers():
        return "keeper"
    return hashlib.sha256((_salt() + chat).encode()).hexdigest()


def _low_ids() -> set[str]:
    try:
        f = Path(os.getenv("PACK_OUT", "/app/out")) / "terrain" / (os.getenv("NODE_NAME") or "node") / "terrain.json"
        return {str(p["id"]) for p in json.loads(f.read_text()).get("low_points") or []}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def answer(cur, chat: str, day: date, yes: bool, low_point: str | None, now: datetime) -> str:
    """Store one person's answer for a day: "stored", "closed" (the answer window is over, or nobody was asked about
    that day) or "unknown" (not a subscriber nor the keeper, or a place the node does not have). A second answer from
    the same person replaces the first."""
    chat = str(chat)
    if chat not in _keepers():
        cur.execute("SELECT 1 FROM subscribers WHERE chat_id = %s", (chat,))
        if not cur.fetchone():
            return "unknown"
    if low_point is not None and low_point not in _low_ids():
        return "unknown"
    end = _span(day)[1]
    cur.execute("SELECT 1 FROM rain_days WHERE day = %s AND asked_at IS NOT NULL", (day,))
    if now > end + timedelta(hours=OPEN_HOURS) or not cur.fetchone():
        return "closed"
    cur.execute("INSERT INTO water_answers (day, who, answer, low_point, at) VALUES (%s, %s, %s, %s, %s) "
                "ON CONFLICT (day, who) DO UPDATE SET answer = EXCLUDED.answer, low_point = EXCLUDED.low_point, "
                "at = EXCLUDED.at", (day, who(chat), bool(yes), low_point, now))
    return "stored"


def forget(cur, chat: str) -> None:
    """The stop path: the answers stay, the link to this chat goes. The old `who` becomes "gone-<random>"; the chat,
    if it subscribes again, is a new person. The keeper's rows stay the keeper's."""
    if not _salt(make=False) or str(chat) in _keepers():
        return                    # no salt, no hashed rows: there is nothing to unlink
    w = who(chat)
    cur.execute("UPDATE water_answers SET who = %s WHERE who = %s", ("gone-" + secrets.token_hex(8), w))


# ---------------------------------------------------------------- what is confirmed

def yes_days(cur) -> dict[str | None, list[date]]:
    """Per low point (None is somewhere else): the days two different people said yes, or the keeper did."""
    cur.execute("""SELECT low_point, day FROM water_answers WHERE answer
                   GROUP BY low_point, day HAVING count(DISTINCT who) >= 2 OR bool_or(who = 'keeper')
                   ORDER BY low_point NULLS LAST, day""")
    out: dict[str | None, list[date]] = {}
    for r in cur.fetchall():
        out.setdefault(r["low_point"], []).append(r["day"])
    return out


def confirmed(cur) -> dict[str, int]:
    """Low point id to the number of days it was confirmed. The routes read this."""
    return {k: len(v) for k, v in yes_days(cur).items() if k is not None}
