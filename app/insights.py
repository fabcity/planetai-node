"""GET /insights: short sentences the node works out from its own record, each with its figure and where it came from.

Seven are the node's own, one function each. Every one of them has a least amount of record it needs (`NEEDS`), and
with less than that it is left out of the answer. Each also sends the numbers its picture is drawn from (`draw`), the
same ones the sentence was made from: an hour nobody heard is null there and is counted nowhere.

A pack adds one with `insights:` beside its layers in layers.yml: a SELECT and a sentence, held to what a pack's rule
is held to. It is read only, it has two seconds, and one that fails is left out with a warning in the log. It reads
the readings anybody may see: none marked private, none from inside the house, none for an hour still to come.

What is read inside the house goes to a trusted reader only, and never on a community node. What a household did about
an ask is said on a home only, whoever is reading. Nothing here raises an alert.
`build` does the arithmetic and touches no database, so tests/test_insights.py works each figure out by hand.

The id and es strings below are ASSISTANT-WRITTEN and have not been read by a native speaker.
"""
from __future__ import annotations

import logging
import math
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from fastapi import APIRouter, Request

import index
import issues
import layers
import packs
import placewords
import usable

log = logging.getLogger("planetai.insights")
router = APIRouter()

# The least each one needs, in its own unit: hours heard, days, afternoons, asks, acts.
NEEDS = {"over-the-line": 100, "street-against-house": 3, "cooler-inside": 3, "asks-answered": 3,
         "windows-worked": 3, "dust-by-hour": 14}
NIGHT = (18, 6)                 # from the first hour up to the second, by the node's clock
AFTERNOON = (12, 17)
ASKS_DAYS, ACTS_DAYS = 30, 365
ROOFS_BEAT = "P30D"              # the place pack asks the satellite's roofs again about once a month
WINDOWS = "air-quality/inside_worse_ventilate"     # the one ask that is answered by opening the windows
AT = "ahead"                    # the part of Now where these are drawn
OPENS = {"over-the-line": ("data", "week/air"), "dust-by-hour": ("data", "week/air"),
         "street-against-house": ("data", "week/heat"), "cooler-inside": ("data", "week/heat"),
         "asks-answered": ("data", "ledger"), "windows-worked": ("data", "ledger"), "roofs-missing": ("place", "lacks")}
MAX_PER_PACK = 4
QUERY_SECONDS = 2

WORDS = {"week": {"en": "this week", "id": "minggu ini", "es": "esta semana"},
         "month": {"en": f"the last {ASKS_DAYS} days", "id": f"{ASKS_DAYS} hari terakhir",
                   "es": f"los últimos {ASKS_DAYS} días"},
         "year": {"en": "the last 12 months", "id": "12 bulan terakhir", "es": "los últimos 12 meses"},
         "record": {"en": "over {} days", "id": "selama {} hari", "es": "en {} días"}}
MONTHS = {"en": "January February March April May June July August September October November December".split(),
          "id": "Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split(),
          "es": "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()}
_said: set = set()


def _warn_once(msg: str, *args) -> None:
    """The packs are read on every request, and a warning on every one would bury the log."""
    if (msg, args) not in _said:
        _said.add((msg, args))
        log.warning(msg, *args)


def _num(v: float, dp: int, lang: str = "en") -> str:
    s = f"{v:.{dp}f}"
    return s.replace(".", ",") if lang == "id" else s


def _hour(h: int) -> str:
    return f"{h:02d}:00"


def _between(h: int, span: tuple[int, int]) -> bool:
    a, b = span
    return a <= h < b if a < b else h >= a or h < b


def _day(at: datetime, f: dict) -> str:
    return at.astimezone(f["zone"]).date().isoformat()


def _hours(f: dict, values: list) -> list[datetime]:
    """The hour each value belongs to, by the node's clock. Stepped in UTC, for the night the clocks change."""
    first = f["start"].astimezone(timezone.utc)
    return [(first + timedelta(hours=i)).astimezone(f["zone"]) for i in range(len(values))]


def _week(f: dict, at: list[datetime], values: list) -> dict:
    last = max(t for t, v in zip(at, values) if v is not None)
    return {"since": _day(at[0], f), "to": _day(at[-1], f), "status": usable.timing(last, "PT1H", f["now"]),
            "word": WORDS["week"]}


def _back(f: dict, days: int, word: str) -> dict:
    """What the node writes down itself as it happens is never late."""
    return {"since": _day(f["now"] - timedelta(days=days), f), "to": _day(f["now"], f), "status": "on_time",
            "word": WORDS[word]}


def _own(key: str, value, unit: str, dp: int, says: dict, from_: dict, shape: str, series: dict, *,
         of: int | None = None, model: bool = False, line: float | None = None, start: str | None = None) -> dict:
    door, at = OPENS[key]
    figure = {"value": value, "unit": unit, "dp": dp, "model": model}
    if of is not None:
        figure["of"] = of
    return {"key": key, "pack": None, "at": AT, "figure": figure, "says": says, "from": from_,
            "opens": {"door": door, "at": at}, "draw": {"shape": shape, "line": line, "start": start, "series": series}}


# ── the node's own seven ────────────────────────────────────────────────────────
def over_the_line(f: dict) -> dict | None:
    dust, line = f.get("dust") or [], f.get("line")
    heard = sum(v is not None for v in dust)
    if line is None or heard < NEEDS["over-the-line"]:
        return None
    at = _hours(f, dust)
    past = [t for t, v in zip(at, dust) if v is not None and v > line]
    n, dark = len(past), sum(_between(t.hour, NIGHT) for t in past)
    if not n:
        says = {"en": f"Dust never passed the line in the {heard} hours heard this week.",
                "id": f"Debu tidak pernah melewati batas dalam {heard} jam yang terbaca minggu ini.",
                "es": f"El polvo no pasó la línea en ninguna de las {heard} horas escuchadas esta semana."}
    else:
        if n == 1:
            when = (("at night", "pada malam hari", "de noche") if dark else ("by day", "pada siang hari", "de día"))
        elif dark == n:
            when = ("all of them at night", "semuanya pada malam hari", "todas de noche")
        elif not dark:
            when = ("none of them at night", "tidak satu pun pada malam hari", "ninguna de noche")
        else:
            when = (f"{dark} of them at night", f"{dark} di antaranya pada malam hari", f"{dark} de ellas de noche")
        says = {"en": f"Dust passed the line for {n} hour{'' if n == 1 else 's'} this week, {when[0]}.",
                "id": f"Debu melewati batas selama {n} jam minggu ini, {when[1]}.",
                "es": f"El polvo pasó la línea durante {n} hora{'' if n == 1 else 's'} esta semana, {when[2]}."}
    return _own("over-the-line", n, "h", 0, says, _week(f, at, dust), "over", {"dust": dust},
                line=line, start=at[0].isoformat())


def _in_and_out(f: dict) -> tuple[list, list, list, list[int]] | None:
    """The week inside and outside, and which hours both were heard in. None unless this reader may have both."""
    street, house = f.get("street"), f.get("house")
    if f["kind"] != "home" or not street or not house:
        return None
    return _hours(f, street), street, house, [i for i, (s, h) in enumerate(zip(street, house)) if None not in (s, h)]


def street_against_house(f: dict) -> dict | None:
    week = _in_and_out(f)
    if not week:
        return None
    at, street, house, both = week
    if len({at[i].date() for i in both}) < NEEDS["street-against-house"]:
        return None
    top = max(both, key=lambda i: street[i])
    t, out, in_ = at[top], round(street[top], 1), round(house[top], 1)
    say = {k: (_num(out, 1, k), _num(in_, 1, k), MONTHS[k][t.month - 1]) for k in MONTHS}
    says = {"en": f"The street was hottest at {_hour(t.hour)} on {t.day} {say['en'][2]}, at {say['en'][0]}°. "
                  f"The house had {say['en'][1]}° in that hour.",
            "id": f"Jalan paling panas pada pukul {_hour(t.hour)} tanggal {t.day} {say['id'][2]}, {say['id'][0]}°. "
                  f"Di dalam rumah {say['id'][1]}° pada jam itu.",
            "es": f"La calle tuvo su hora más caliente a las {_hour(t.hour)} del {t.day} de {say['es'][2]}, con "
                  f"{say['es'][0]}°. La casa tenía {say['es'][1]}° a esa hora."}
    return _own("street-against-house", out, "°C", 1, says, _week(f, at, [street[i] if i in set(both) else None
                for i in range(len(street))]), "lag", {"street": street, "house": house}, start=at[0].isoformat())


def cooler_inside(f: dict) -> dict | None:
    week = _in_and_out(f)
    if not week:
        return None
    at, street, house, both = week
    noon = {i for i in both if _between(at[i].hour, AFTERNOON)}
    if len({at[i].date() for i in noon}) < NEEDS["cooler-inside"]:
        return None
    street, house = ([v if i in noon else None for i, v in enumerate(side)] for side in (street, house))
    by = round(sum(street[i] - house[i] for i in noon) / len(noon), 1) + 0.0         # + 0.0 turns -0.0 into 0.0
    if by == 0:
        says = {"en": "The house was as warm as the street in the afternoons this week.",
                "id": "Rumah sama hangatnya dengan jalan pada siang dan sore hari minggu ini.",
                "es": "La casa estuvo tan caliente como la calle por las tardes esta semana."}
    else:
        en, id_, es = ("cooler", "lebih sejuk", "más fresca") if by > 0 else ("warmer", "lebih hangat", "más caliente")
        says = {"en": f"The house was {_num(abs(by), 1)}° {en} than the street in the afternoons this week.",
                "id": f"Rumah {_num(abs(by), 1, 'id')}° {id_} daripada jalan pada siang dan sore hari minggu ini.",
                "es": f"La casa estuvo {_num(abs(by), 1)}° {es} que la calle por las tardes esta semana."}
    return _own("cooler-inside", by, "°C", 1, says, _week(f, at, street), "cool",
                {"street": street, "house": house}, start=at[0].isoformat())


def asks_answered(f: dict) -> dict | None:
    if f["kind"] != "home":
        return None
    asks = f.get("asks") or {}
    asked, done = asks.get("asked") or 0, asks.get("answered") or 0
    if asked < NEEDS["asks-answered"]:
        return None
    says = {"en": f"{done} of {asked} asks were answered in the house within a day.",
            "id": f"{done} dari {asked} permintaan dijawab di rumah dalam sehari.",
            "es": f"{done} de {asked} peticiones se respondieron en la casa en menos de un día."}
    return _own("asks-answered", done, "", 0, says, _back(f, ASKS_DAYS, "month"), "acts",
                {"asked": [asked], "answered": [done]}, of=asked)


def windows_worked(f: dict) -> dict | None:
    if f["kind"] != "home":
        return None
    w = f.get("windows") or {}
    acts, quiet = w.get("acts") or 0, w.get("quiet") or 0
    if acts < NEEDS["windows-worked"]:
        return None
    says = {"en": f"After opening the windows, the alert stayed quiet for two days {quiet} "
                  f"time{'' if quiet == 1 else 's'} out of {acts}.",
            "id": f"Setelah jendela dibuka, peringatan tetap tenang selama dua hari dalam {quiet} dari {acts} kali.",
            "es": f"Después de abrir las ventanas, la alerta siguió en calma dos días en {quiet} de {acts} veces."}
    return _own("windows-worked", quiet, "", 0, says, _back(f, ACTS_DAYS, "year"), "air",
                {"acts": [acts], "quiet": [quiet]}, of=acts)


def roofs_missing(f: dict) -> dict | None:
    r = f.get("roofs") or {}
    seen, gone, at = r.get("seen"), r.get("missing"), r.get("at")
    if not seen or gone is None or at is None:
        return None
    if not gone:
        left = ("all of them are on the map", "semuanya ada di peta", "todos están en el mapa")
    elif gone == 1:
        left = ("1 of them is not on the map", "1 di antaranya belum ada di peta", "1 de ellos no está en el mapa")
    else:
        left = (f"{gone} of them are not on the map", f"{gone} di antaranya belum ada di peta",
                f"{gone} de ellos no están en el mapa")
    says = {"en": f"The satellite sees {seen} roofs around here, and {left[0]}.",
            "id": f"Satelit melihat {seen} atap di sekitar sini, dan {left[1]}.",
            "es": f"El satélite ve {seen} techos por aquí, y {left[2]}."}
    beat, tz = r.get("beat"), f["tz"]
    from_ = {"since": _day(at, f), "to": _day(at, f), "status": usable.timing(at, beat, f["now"]),
             "word": usable.time_word(at, usable.grain_of(beat), f["now"], tz)}
    return _own("roofs-missing", gone, "", 0, says, from_, "roofs", {"satellite": [seen], "map": [seen - gone]},
                of=seen, model=True)        # a model finds the roofs in the satellite's picture


def dust_by_hour(f: dict) -> dict | None:
    d = f.get("day") or {}
    dust, days = d.get("dust") or [], d.get("days") or 0
    if days < NEEDS["dust-by-hour"] or not any(v is not None for v in dust):
        return None
    top = max((h for h, v in enumerate(dust) if v is not None), key=lambda h: dust[h])
    says = {"en": f"Over {days} days, the dustiest hour is {_hour(top)}, with {_num(dust[top], 0)} µg/m³ on average.",
            "id": f"Selama {days} hari, jam paling berdebu adalah {_hour(top)}, rata-rata {_num(dust[top], 0)} µg/m³.",
            "es": f"En {days} días, la hora con más polvo es las {_hour(top)}, con {_num(dust[top], 0)} µg/m³ de media."}
    from_ = {"since": _day(d["first"], f), "to": _day(d["last"], f), "status": usable.timing(d["last"], "PT1H", f["now"]),
             "word": {k: v.format(days) for k, v in WORDS["record"].items()}}
    return _own("dust-by-hour", top, ":00", 0, says, from_, "dust", {"dust": dust}, line=f.get("line"))


OWN = {"over-the-line": over_the_line, "street-against-house": street_against_house, "cooler-inside": cooler_inside,
       "asks-answered": asks_answered, "windows-worked": windows_worked, "roofs-missing": roofs_missing,
       "dust-by-hour": dust_by_hour}


# ── a pack's own ────────────────────────────────────────────────────────────────
# A pack's SELECT names these tables and gets them without the rows a stranger may not have: the names are taken over
# by a WITH in front of its query. The second word is the column that says which hour a row is about.
OPEN_TABLES = {"readings": "ts", "readings_1h": "bucket", "readings_1h_done": "bucket", "recent_15m": "bucket",
               "stats": None, "observations": None, "usual_by_hour": None}
_OUTSIDE = "NOT EXISTS (SELECT 1 FROM public.sensors ins WHERE ins.sensor_id = r.sensor_id AND ins.indoor)"
# What else a query may name: the sensors outside, without a name or a place, and which channels are private. Any other
# table is not found, so no query can publish where the house is or count what was said inside it.
_FIRST = ("sensors AS (SELECT sensor_id, source, kind, scale, cadence, local FROM public.sensors WHERE indoor IS NOT TRUE), "
          "channel_roles AS (SELECT source, metric, role FROM public.channel_roles), ")
# The ways round those names: a schema in front of one, the catalogue (it keeps values from every column, a latitude
# among them), a setting, and the built-ins that run a query written as text. A name can only be spelled out, or with U&.
_CLOSED = re.compile(r"\b(public|topology|information_schema)\b|\bU&|pg_|_to_xml|ts_stat|ts_rewrite|set_config|current_setting",
                     re.I)
_HOLES = re.compile(r"\{(?:value|n)\}")


def _problem(d: dict) -> str | None:
    """What is wrong with an entry, in words its author can act on. None when nothing is."""
    if not (isinstance(d.get("key"), str) and layers._KEY.fullmatch(d["key"])):
        return "key: small letters, digits and hyphens"
    if d["key"] in OWN:
        return "key: one of the node's own has it"
    query = d.get("query")
    if not isinstance(query, str) or not re.match(r"\s*(SELECT|WITH)\b", query, re.I) or ";" in query.strip().rstrip(";"):
        return "query: one SELECT giving value, at and n"
    if _CLOSED.search(query):
        return "query: only the tables a pack may read, by their plain names"
    if type(d.get("at_least")) is not int or d["at_least"] < 1:
        return "at_least: a whole number, 1 or more"
    fig = d.get("figure")
    if not (isinstance(fig, dict) and isinstance(fig.get("unit"), str) and layers._whole_number(fig.get("dp"), 3)
            and type(fig.get("model", False)) is bool):
        return "figure: a unit, dp from 0 to 3, and model: true when a model worked it out"
    if not layers._three(d.get("says")):
        return "says: en, id and es"
    if any(re.search(r"[{}]", _HOLES.sub("", s)) for s in d["says"].values()):
        return "says: {value} and {n} are the only holes"
    if d.get("beat", "P1D") != "once" and usable.beat_seconds(d.get("beat", "P1D")) is None:
        return "beat: how often it is read, a duration like PT1H or P1D, or once"
    return None


def load(manifests: list[dict]) -> list[dict]:
    """What the packs add, checked. The node's packs come before ones from outside, then by folder name, and the first
    to take a key keeps it. A wrong entry is left out alone, and the log says why."""
    out, taken = [], set()
    for m in sorted(manifests, key=lambda m: ((Path(m["path"]) / ".wild").is_file(), layers._folder(m))):
        name, file = layers._folder(m), Path(m["path"]) / "layers.yml"
        if not file.is_file():
            continue
        try:
            entries = layers._map(packs.read_yaml(file)).get("insights") or []
        except Exception as e:  # noqa: BLE001 — a file nobody can read stops nothing else
            _warn_once("pack %s: layers.yml cannot be read, so it adds no insight (%s)", name, type(e).__name__)
            continue
        if not isinstance(entries, list):
            _warn_once("pack %s: insights: is not a list", name)
            continue
        kept = 0
        for d in entries:
            d = layers._map(d)
            why = _problem(d) or ("key: already taken" if d["key"] in taken else None)
            if not why and kept == MAX_PER_PACK:
                why = f"a pack adds {MAX_PER_PACK} at most"
            if why:
                _warn_once("pack %s: insight %s is left out (%s)", name, d.get("key"), why)
                continue
            taken.add(d["key"])
            kept += 1
            out.append({"pack": name, "key": d["key"], "query": d["query"].strip().rstrip(";"),
                        "at_least": d["at_least"], "beat": d.get("beat", "P1D"), "says": d["says"],
                        "figure": {"unit": d["figure"]["unit"], "dp": d["figure"]["dp"],
                                   "model": d["figure"].get("model", False)}})
    return out


def _open_sql(query: str) -> str:
    tables = ", ".join(f"{t} AS (SELECT r.* FROM public.{t} r WHERE {packs.public_sql('r')} AND {_OUTSIDE}"
                       + (f" AND r.{col} <= now())" if col else ")") for t, col in OPEN_TABLES.items())
    return f"WITH {_FIRST}{tables} SELECT x.value, x.at, x.n FROM (\n{query}\n) AS x LIMIT 1"


def ask(cur, entry: dict) -> dict | None:
    """One pack's figure, or None when its query fails or finds nothing. The transaction is always undone, so the
    settings end with it."""
    name, key = entry["pack"], entry["key"]
    try:
        with cur.connection.transaction(force_rollback=True):
            cur.execute(f"SET LOCAL statement_timeout = '{QUERY_SECONDS}s'")
            cur.execute("SET LOCAL transaction_read_only = on")
            cur.execute("SET LOCAL search_path = pg_catalog")       # only the tables _open_sql names are found
            rows = index.run_ro(cur, _open_sql(entry["query"]))
    except Exception as e:  # noqa: BLE001 — one pack's fault never takes the others with it
        _warn_once("pack %s: insight %s is left out, its query failed (%s)", name, key, type(e).__name__)
        return None
    if not rows or rows[0]["value"] is None or rows[0]["at"] is None or rows[0]["n"] is None:
        return None
    try:
        value, n, at = float(rows[0]["value"]), int(rows[0]["n"]), rows[0]["at"]
        if not math.isfinite(value) or not isinstance(at, datetime) or at.tzinfo is None:
            raise ValueError("value and n are numbers, at is a time with its zone")
    except (TypeError, ValueError):
        _warn_once("pack %s: insight %s is left out, it needs value and n as numbers and at as a timestamptz", name, key)
        return None
    return {**entry, "value": value, "n": n, "when": at}


def _of_pack(row: dict, f: dict) -> dict | None:
    status = usable.timing(row["when"], row["beat"], f["now"])
    if row["n"] < row["at_least"] or status == "none":          # none: a time still to come is a forecast's
        return None
    fig, v = row["figure"], row["value"]
    v = int(v) if fig["dp"] == 0 and float(v).is_integer() else round(v, 3)
    says = {k: s.replace("{value}", _num(v, fig["dp"], k)).replace("{n}", str(row["n"])) for k, s in row["says"].items()}
    word = usable.time_word(row["when"], usable.grain_of(row["beat"]), f["now"], f["tz"])
    day = _day(row["when"], f)
    return {"key": row["key"], "pack": row["pack"], "at": AT, "figure": {"value": v, **fig}, "says": says,
            "from": {"since": day, "to": day, "status": status, "word": word},
            "opens": {"door": "data", "at": f"pack/{row['pack']}"}}


# ── the answer ──────────────────────────────────────────────────────────────────
def build(facts: dict, kind: str, now: datetime, tz: str) -> list[dict]:
    """The sentences there is enough to say, the node's own first. `kind` is home or community."""
    f = {**facts, "kind": kind, "now": now, "tz": tz, "zone": usable._zone(tz)}
    own = [say(f) for say in OWN.values()]
    return [x for x in own + [_of_pack(row, f) for row in f.get("packs") or []] if x]


def _roofs(cur) -> dict | None:
    cur.execute("SELECT to_regclass('place_buildings_sat') AS sat, to_regclass('place_runs') AS runs")
    if None in cur.fetchone().values():
        return None
    # The pack stores shapes past PLACE_RADIUS_M and counts only those inside it. A node that has updated and not fetched
    # yet has no such column, and everything it holds is inside.
    cur.execute("""SELECT count(*) AS n FROM pg_attribute WHERE attname = 'counted' AND NOT attisdropped
                   AND attrelid IN (to_regclass('place_buildings_sat'), to_regclass('place_features'))""")
    inside = "counted" if cur.fetchone()["n"] == 2 else "TRUE"
    # The same distance the place pack uses to say that a roof is already on the map (packs/place/gaps.py).
    cur.execute(f"""SELECT count(*) AS seen,
                          count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM (SELECT * FROM place_features WHERE {inside}) f
                                                             WHERE f.kind = 'building' AND ST_DWithin(f.geom, s.geom, 0.00003))) AS missing,
                          (SELECT max(run_at) FROM place_runs) AS at,
                          EXISTS (SELECT 1 FROM place_features WHERE {inside} AND kind = 'building') AS mapped
                   FROM (SELECT * FROM place_buildings_sat WHERE {inside}) s WHERE s.source = 'open_buildings_v3'""")
    r = cur.fetchone()
    # both counts or nothing: with no map at all, every roof would be "missing"
    return {"seen": r["seen"], "missing": r["missing"], "at": r["at"], "beat": ROOFS_BEAT} if r["mapped"] else None


def _dust_by_hour(cur, series, now: datetime, zone) -> dict | None:
    """The whole record by the hour of the day, from the same series the week is read from."""
    cur.execute("SELECT min(bucket) AS first FROM readings_1h WHERE metric = 'pm25'")
    first = cur.fetchone()["first"]
    if first is None or first > now:
        return None
    s = series("pm25", int((now - first).total_seconds() // 3600) + 2)
    heard = [(t.astimezone(zone), float(v)) for t, v in zip(s["buckets"], s["outdoor"]) if v is not None]
    if not heard:
        return None
    by: list[list[float]] = [[] for _ in range(24)]
    for t, v in heard:
        by[t.hour].append(v)
    return {"dust": [round(sum(h) / len(h), 1) if h else None for h in by], "days": len({t.date() for t, _ in heard}),
            "first": heard[0][0], "last": heard[-1][0]}


def facts(cur, trusted: bool, now: datetime, entries: list[dict] | None = None) -> dict:
    """Everything the sentences are made from, read by the functions behind /series, /effect and /rho. What is read
    inside the house is only ever put in for a trusted reader of a home."""
    import main  # noqa: PLC0415 — main imports this file

    who = SimpleNamespace(state=SimpleNamespace(share_trusted=trusted), headers={}, client=None)
    zone = usable._zone(os.getenv("NODE_TZ", "").strip() or "UTC")

    def series(metric: str, hours: int) -> dict:
        s = main.series(who, metric=metric, hours=hours, authorization="")       # no admin token: nothing private
        return {**s, "buckets": [datetime.fromisoformat(t) for t in s["buckets"]]}

    def tenth(values: list) -> list:
        return [None if v is None else round(float(v), 1) for v in values]

    air, heat = series("pm25", usable.WEEK_HOURS), series("temp", usable.WEEK_HOURS)
    out = {"start": air["buckets"][0], "dust": tenth(air["outdoor"]), "street": tenth(heat["outdoor"]),
           "line": ((issues.load().get("air") or {}).get("line") or {}).get("value")}
    if trusted and placewords.is_house():
        out["house"] = tenth(heat["indoor"])
    rho = index.rho(cur)
    out["asks"] = {"asked": rho["alerts_act"], "answered": rho["acted"]}
    acts = next((r for r in main.effect(who, days=ACTS_DAYS)["rules"] if r["rule_id"] == WINDOWS), None)
    out["windows"] = {"acts": acts["acted"], "quiet": acts["cleared"]} if acts else None
    out["roofs"] = _roofs(cur)
    out["day"] = _dust_by_hour(cur, series, now, zone)
    out["packs"] = [row for row in (ask(cur, e) for e in entries or []) if row]
    return out


@router.get("/insights")
def insights(request: Request = None):
    """What the numbers say, read together. Without a token nothing read inside the house is in it, and nothing says so."""
    import main  # noqa: PLC0415

    trusted = request is not None and bool(getattr(request.state, "share_trusted", False))
    now, tz = datetime.now(timezone.utc), os.getenv("NODE_TZ", "").strip() or "UTC"
    entries = load(packs.manifests())
    with main.db() as con, con.cursor() as cur:
        f = facts(cur, trusted, now, entries)
    return {"schema": "insights-v0", "as_of": now.isoformat(),
            "insights": build(f, "home" if placewords.is_house() else "community", now, tz)}
