"""A day's rain as this node measured it, and what neighbours answered when asked whether water stood somewhere.

`rain_days` holds one row for a finished local day: the millimetres a rain gauge or a station measured, which one, and
what the forecast had said. `water_answers` holds one yes or no per person per day. A person is `who(chat)`: "keeper"
for the node's own Telegram chat, otherwise a salted hash of the chat id, never the id itself. The table is closed to
the read-only role, nothing here logs a chat, and `forget` cuts the link when a subscriber stops.
"""
from __future__ import annotations

import hashlib
import math
import os
import secrets
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from psycopg.types.json import Jsonb

import placewords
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


def note_day(cur, day: date, at: datetime | None = None) -> dict | None:
    """Write (or refresh) the row of a finished local day. None when nothing measured it. `asked_at` is left alone;
    `noted_at` is when this was measured (`at`, else now)."""
    got = measured(cur, day)
    if got is None:
        return None
    mm, source = got
    fc = _forecast_mm(cur, day)
    cur.execute("INSERT INTO rain_days (day, mm, source, fc_mm, noted_at) VALUES (%s, %s, %s, %s, coalesce(%s, now())) "
                "ON CONFLICT (day) DO UPDATE SET mm = EXCLUDED.mm, source = EXCLUDED.source, fc_mm = EXCLUDED.fc_mm, "
                "noted_at = EXCLUDED.noted_at", (day, mm, source, fc, at))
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


def _low_points() -> list[dict]:
    """The low points `GET /terrain/low` would show: the terrain pack's own result for this place and radius, none when
    the pack is off, nothing was fetched, the file is for another point or DEM, or an operator's own DEM has no licence
    typed for showing it."""
    try:
        import packs  # noqa: PLC0415
        mod = packs.module("terrain")
        r = mod.result() if mod else {}
        if not r or (r.get("dem") or {}).get("kind") == "file" and not os.getenv("TERRAIN_DEM_LICENCE"):
            return []
        return [p for p in r.get("low_points") or [] if isinstance(p, dict) and "id" in p]
    except Exception:  # noqa: BLE001 — no points means the where step is skipped, never an error
        return []


def _low_ids() -> set[str]:
    return {str(p["id"]) for p in _low_points()}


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


LINE_DAYS, NO_ABOVE_MAX = 3, 1     # Yes days a line needs; No days above it that a line can bear


def no_days(cur) -> dict[date, set[str]]:
    """Per asked day on which two different people, or the keeper, said no: the low points that day was a Yes day for.
    The day is a No day for every other low point."""
    cur.execute("""SELECT w.day FROM water_answers w JOIN rain_days d USING (day)
                   WHERE NOT w.answer AND d.asked_at IS NOT NULL
                   GROUP BY w.day HAVING count(DISTINCT w.who) >= 2 OR bool_or(w.who = 'keeper')""")
    days = {r["day"] for r in cur.fetchall()}
    out: dict[date, set[str]] = {d: set() for d in days}
    for point, ds in yes_days(cur).items():
        for d in ds:
            if point is not None and d in out:
                out[d].add(point)
    return out


def line_mm(yes_mm: list[float], no_mm: list[float]) -> float | None:
    """The smallest rain of the Yes days once there are LINE_DAYS of them, unless more than NO_ABOVE_MAX No days had
    more rain than that."""
    if len(yes_mm) < LINE_DAYS:
        return None
    line = min(yes_mm)
    return None if sum(1 for m in no_mm if m > line) > NO_ABOVE_MAX else line


def _tenth(x: float | None) -> float | None:
    """A line in mm kept to one decimal, the way the rain feed's readings store it."""
    return None if x is None else round(x, 1)


def lines(cur) -> dict[str, dict]:
    """For every low point on the node: its Yes days that have a measured day (`yes_days`), `needed`, the line in mm
    to one decimal (None until there is one), and `no_above`, the No days with more rain than the smallest Yes day
    (0 when the point has no Yes day yet)."""
    cur.execute("SELECT day, mm FROM rain_days")
    mm = {r["day"]: float(r["mm"]) for r in cur.fetchall()}
    yes, no = yes_days(cur), no_days(cur)
    out: dict[str, dict] = {}
    for p in _low_points():
        pid = str(p["id"])
        ym = [mm[d] for d in yes.get(pid, []) if d in mm]
        nm = [mm[d] for d, at_points in no.items() if pid not in at_points and d in mm]
        out[pid] = {"yes_days": len(ym), "needed": LINE_DAYS, "line_mm": _tenth(line_mm(ym, nm)),
                    "no_above": sum(1 for m in nm if ym and m > min(ym))}
    return out


def speaks(lines: dict[str, dict]) -> str | None:
    """The low point whose line speaks: the lowest line, then the most Yes days, then the smallest id. None when no
    point has a line."""
    have = [(v["line_mm"], -v["yes_days"], k) for k, v in lines.items() if v.get("line_mm") is not None]
    return min(have)[2] if have else None


# ---------------------------------------------------------------- the question

ASK_FROM_HOUR = 7
# The node's own wording in each language.
WORDS = {
    "en": {"ask": "It rained {mm} mm yesterday. Did water stand or run near you?", "yes": "Yes", "no": "No",
           "where": "Where? The nearest of these, or somewhere else.", "else": "Somewhere else",
           "thanks": "Thank you.", "thanks_n": "Thank you. {n} neighbours have answered for {day}.",
           "closed": "This question has closed.",
           "sectors": ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"),
           "months": ("January", "February", "March", "April", "May", "June", "July", "August", "September",
                      "October", "November", "December")},
    "id": {"ask": "Kemarin hujan {mm} mm. Apakah air menggenang atau mengalir di dekat Anda?", "yes": "Ya",
           "no": "Tidak", "where": "Di mana? Yang terdekat dari ini, atau tempat lain.", "else": "Tempat lain",
           "thanks": "Terima kasih.", "thanks_n": "Terima kasih. {n} tetangga sudah menjawab untuk {day}.",
           "closed": "Pertanyaan ini sudah ditutup.",
           "sectors": ("utara", "timur laut", "timur", "tenggara", "selatan", "barat daya", "barat", "barat laut"),
           "months": ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
                      "Oktober", "November", "Desember")},
    "es": {"ask": "Ayer llovieron {mm} mm. ¿Se estancó o corrió agua cerca de ti?", "yes": "Sí", "no": "No",
           "where": "¿Dónde? El más cercano de estos, u otro lugar.", "else": "Otro lugar",
           "thanks": "Gracias.", "thanks_n": "Gracias. {n} vecinos han respondido para el {day}.",
           "closed": "Esta pregunta ya se cerró.",
           "sectors": ("norte", "noreste", "este", "sureste", "sur", "suroeste", "oeste", "noroeste"),
           "months": ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
                      "octubre", "noviembre", "diciembre")},
}
LOCALES = tuple(WORDS)
THANKS_FROM = 3      # a count under this is never shown


def _w(lang: str) -> dict:
    return WORDS.get(lang) or WORDS["en"]


def closed_text(lang: str = "en") -> str:
    return _w(lang)["closed"]


def _ymd(day: date) -> str:
    return day.strftime("%Y%m%d")


def _ask_keyboard(day: date, lang: str) -> list[list[dict]]:
    w = _w(lang)
    return [[{"text": w["yes"], "callback_data": f"wa:{_ymd(day)}:y"},
             {"text": w["no"], "callback_data": f"wa:{_ymd(day)}:n"}]]


_TRIED: dict[date, date] = {}     # a day nothing measured: the local date it was last tried, so a pass tries once a day


def record_day(cur, now: datetime, day: date) -> dict | None:
    """The row for a finished local day, measured once after local midnight: a row noted since then is read as it is,
    and a day nothing measured is tried once a local day. None when there is no row."""
    cur.execute("SELECT mm, asked_at, noted_at FROM rain_days WHERE day = %s", (day,))
    r = cur.fetchone()
    if r and r["noted_at"] is not None and r["noted_at"] >= _span(now.date())[0]:
        return r
    if not r and _TRIED.get(day) == now.date():
        return None
    got = note_day(cur, day, now)
    if got is None:
        _TRIED[day] = now.date()
        for k in [k for k in _TRIED if k < day]:
            del _TRIED[k]
        return r
    cur.execute("SELECT mm, asked_at, noted_at FROM rain_days WHERE day = %s", (day,))
    return cur.fetchone()


def ask_pass(cur, now: datetime) -> bool:
    """From 07:00 local, keep yesterday's row (on every node, whether or not the node asks), then queue the question
    about it at most once for that day. The question is behind `WATER_ASK` (off until switched on), never on a house
    node and never under ASK_MM. True when a line was queued. The `rain` feed carries it, as a line with buttons."""
    if now.hour < ASK_FROM_HOUR:
        return False
    day = now.date() - timedelta(days=1)
    row = record_day(cur, now, day)
    if settings.get("WATER_ASK", "0") != "1" or placewords.is_house() or row is None or row["asked_at"] is not None:
        return False
    if row["mm"] < ASK_MM:
        return False
    cur.execute("UPDATE rain_days SET asked_at = %s WHERE day = %s AND asked_at IS NULL RETURNING day", (now, day))
    if not cur.fetchone():
        return False
    mm = f"{row['mm']:.0f}"
    texts = {k: v["ask"].format(mm=mm) for k, v in WORDS.items()}
    keyboard = {k: _ask_keyboard(day, k) for k in WORDS}
    cur.execute("INSERT INTO feed_queue (feed, rule_id, texts, urgent, keyboard) VALUES (%s, %s, %s, %s, %s)",
                ("rain", "water/ask", Jsonb(texts), False, Jsonb(keyboard)))
    return True


def _bearing_m(lat: float, lon: float) -> tuple[float, float] | None:
    """(bearing in degrees, distance in metres) from the middle of the node's res-8 cell to a point."""
    try:
        a, b = float(os.getenv("NODE_LAT") or "x"), float(os.getenv("NODE_LON") or "x")
    except ValueError:
        return None
    try:
        import ground  # noqa: PLC0415 — h3 may be missing in an image that never asks
        a, b = ground.middle(a, b)
    except Exception:  # noqa: BLE001
        pass
    dy = math.radians(lat - a) * 6371000.0
    dx = math.radians(lon - b) * 6371000.0 * math.cos(math.radians(a))
    return (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0, math.hypot(dx, dy)


def where(p: dict) -> tuple[int, int] | None:
    """(sector 0 to 7 from north, metres in whole hundreds and at least 100) from the cell's middle to a low point, or
    None when the point has no coordinates or the node has no place."""
    got = _bearing_m(float(p["lat"]), float(p["lon"])) if p.get("lat") is not None and p.get("lon") is not None else None
    if got is None:
        return None
    deg, m = got
    return int(((deg + 22.5) % 360) // 45), max(100, int(round(m / 100.0)) * 100)


def _label(p: dict, lang: str) -> str:
    """"south-west, 300 m": the sector and whole hundreds of metres from the cell's middle, never a coordinate."""
    got = where(p)
    if got is None:
        return str(p["id"])
    return f"{_w(lang)['sectors'][got[0]]}, {got[1]} m"


def card(cur, chat: str, day: date, step: str, lang: str) -> dict:
    """The message for one step of the question: "ask" (the question), "where" (the low points, when there are any)
    or "thanks". {"text", "keyboard"}; the keyboard is None on the last step. The chat is not read or kept here."""
    w = _w(lang)
    if step == "ask":
        cur.execute("SELECT mm FROM rain_days WHERE day = %s", (day,))
        r = cur.fetchone()
        return {"text": w["ask"].format(mm=f"{r['mm']:.0f}" if r else "?"), "keyboard": _ask_keyboard(day, lang)}
    if step == "where":
        rows = [[{"text": _label(p, lang), "callback_data": f"wp:{_ymd(day)}:{p['id']}"}] for p in _low_points()]
        rows.append([{"text": w["else"], "callback_data": f"wp:{_ymd(day)}:x"}])
        return {"text": w["where"], "keyboard": rows}
    cur.execute("SELECT count(*) AS n FROM water_answers WHERE day = %s", (day,))
    n = int(cur.fetchone()["n"])
    if n < THANKS_FROM:
        return {"text": w["thanks"], "keyboard": None}
    return {"text": w["thanks_n"].format(n=n, day=f"{day.day} {w['months'][day.month - 1]}"), "keyboard": None}


def tap(cur, chat: str, data: str, lang: str, now: datetime) -> dict | None:
    """One tap on the question. `wa:<YYYYMMDD>:y|n` or `wp:<YYYYMMDD>:<low point id>|x`. Stores the answer and returns
    the next card, {"text": closed} when the window is over, or None for a chat that is not a subscriber or a tap
    that does not parse (nothing is stored)."""
    parts = str(data).split(":", 2)
    if len(parts) != 3 or parts[0] not in ("wa", "wp") or not parts[2]:
        return None
    try:
        day = datetime.strptime(parts[1], "%Y%m%d").date()
    except ValueError:
        return None
    kind, pick = parts[0], parts[2]
    if kind == "wa" and pick not in ("y", "n"):
        return None
    yes = pick != "n"
    low = None if kind == "wa" or pick == "x" else pick
    got = answer(cur, chat, day, yes, low, now)
    if got == "unknown":
        return None
    if got == "closed":
        return {"text": closed_text(lang)}
    step = "where" if kind == "wa" and yes and _low_points() else "thanks"
    return card(cur, chat, day, step, lang)
