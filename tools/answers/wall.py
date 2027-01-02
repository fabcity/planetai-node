"""GET /wall for tools/next_serve.py: made-up scenes, one of every kind the node sends, and one the page has no drawing
for, with the cell, the wind by the hour and the air stations the Map draws. No figure here was measured anywhere. The <b> in one sentence is there to show that the page escapes it."""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import h3

SEA = (-21.5, 80.3)                               # where tools/answers/map.py puts its map
AT = "2026-10-06T08:55:00+08:00"


def _t(en: str) -> dict:
    return {"en": en, "id": en, "es": en}


def _scene(k, hue, title, value, unit, says, layers=(), word="live", at=None, src="made up for the browser check", data=None):
    return {"k": k, "hue": f"--d-{hue}", "title": _t(title), "figure": {"value": value, "unit": unit}, "word": word,
            "says": _t(says), "src": _t(src), "at": at, "data": data,
            "layers": [{"key": key, "figure": fig, "state": state, "at": AT, "when": _t("today") if fig else None}
                       for key, fig, state in layers]}


def _f(value, unit="", dp=0):
    return {"value": value, "unit": unit, "dp": dp}


SHEETS = [("satellite", _f(9), "partial"), ("heat", _f(29.3, "°C", 1), "live"), ("air", _f(16, "µg/m³"), "live"),
          ("built", _f(2714), "partial"), ("green", None, "absent"), ("water", None, "absent"),
          ("land", _f(1.3, "%", 1), "partial"), ("sea", _f(1.7, "m", 1), "partial"), ("ground", None, "absent"),
          ("energy", None, "absent"), ("sky", None, "absent")]


def _wave(low, high, peak=14):
    return [round(low + (high - low) * (0.5 + 0.5 * math.cos((h - peak) * math.pi / 12)), 1) for h in range(24)]


HOURS = [(20 + i) % 24 for i in range(24)]
ROOM, YARD = {"key": "room", "label": _t("in the house")}, {"key": "yard", "label": _t("in the street")}
RING = {"key": "ring", "label": _t("around")}


def _at(values, hours=HOURS):
    return [values[h] for h in hours]


def _over(n, of=168):
    return {"over": [True] * n + [False] * (of - n) + [None] * (168 - of), "n": n, "of": of}


def _part(value, unit, label):
    return {"figure": {"value": value, "unit": unit}, "label": _t(label)}


def _parts(*parts):
    return {"shape": "parts", "parts": list(parts)}


def _dots(values, line=15, ringed=()):
    return {"shape": "dots", "line": line, "dots": [{"value": v, "over": v > line, "ringed": i in ringed} for i, v in enumerate(values)]}


STREET, HOUSE = _wave(26, 36), _wave(28, 32.5, 16)
DATA = {
    "day": {"shape": "hours", "line": 32, "unit": "°C", "hours": HOURS,
            "places": [{**ROOM, "values": _at(HOUSE)}, {**YARD, "values": _at(STREET)}]},
    "tomorrow": {"shape": "rings", "line": 32, "unit": "°C", "date": "2026-10-07",
                 "places": [{**ROOM, "values": HOUSE}, {**YARD, "values": STREET}]},
    "line": {"shape": "week", "line": 32, "unit": "°C", "places": [{**ROOM, **_over(9)}, {**YARD, **_over(41)}]},
    "dust": {"shape": "fill", "line": 15, "unit": "µg/m³",
             "places": [{**ROOM, "value": 16}, {**YARD, "value": 11}, {**RING, "value": 14}]},
    "around": _dots([14, 9, 22, 12, 7, 18, 11]),
    "island": _dots([8, 14, 21, 6, 33, 12, 17, 9, 11, 26, 13, 15, 7], ringed=(0, 4)),
    "smoke": {"shape": "rose", "sector": 1, "parts": [_part("3–6", "km", "smoke to the north-east")]},
    "sea": {"shape": "rose", "sector": 5, "parts": [_part(1.7, "m", "swell"), _part(11, "s", "between crests"), _part(28.4, "°C", "sea")]},
    "ground": _parts(_part(31.4, "°C", "the ground in this cell"), _part(1.2, "°C", "hotter than the land around"), _part(24.1, "°C", "at night")),
    "rain": _parts(_part(12.5, "mm", "forecast, next 24 hours"), _part(310, "ha", "drains through here"), _part(1.4, "km", "to the nearest river")),
    "sun": _parts(_part(5.2, "kWh", "on each square metre today"), _part(4.8, "kWh", "from a 1.2 kW panel on a roof"), _part(2714, "", "roofs mapped around")),
    "change": _parts(_part(4.2, "ha", "changed from March to September")),
    "lab": _parts(_part(7, "km", "A fab lab with a <b> in its name")),
    "rivers": _parts(_part(1.4, "km", "to the nearest river"), _part(2.1, "m³/s", "in the nearest one"), _part(6, "km", "to the largest river"), _part(18, "m³/s", "in the largest")),
    "grid": _parts(_part(61, "%", "at least, from burning fuel"), _part(2, "km", "to a substation"), _part(380, "MW", "Celukan Bawang, coal")),
    "basin": _parts(_part(420, "km²", "the basin here"), _part(1210, "km²", "of land upstream"), _part(18, "m³/s", "in the largest river")),
    "section-try": _parts(_part(17, "species", "heard today"), _part(240, "", "calls")),
}

def _scenes() -> list[dict]:
    heat, air, built = [("heat", _f(29.3, "°C", 1), "live")], [("air", _f(16, "µg/m³"), "live")], [("built", _f(2714), "partial")]
    scenes = [
        _scene("sheets", "ground", "The sheets", len(SHEETS), "", "Eleven layers of this place, one at a time.", SHEETS, ""),
        _scene("feels", "heat", "Feels like now", 34.1, "°", "It feels like 34.1° in the street and 29.3° in the house.", heat),
        _scene("day", "heat", "The last day", 9, "h", "The street was over 32° for 9 of the last 24 hours.", heat),
        _scene("tomorrow", "heat", "Tomorrow", 6, "h", "If tomorrow goes like this week, the street is past 32° for 6 hours, between 11:00 and 17:00.", heat, "model"),
        _scene("line", "heat", "Past the line", 9, "h", "The house felt hotter than 32° for 9 of the last 168 hours.", heat),
        _scene("dust", "air", "Fine dust", 16, "µg/m³", "Fine dust in the house, against the WHO line of 15 µg/m³.", air),
        _scene("built", "ground", "Buildings", 38, "%", "OpenStreetMap has 2714 roofs here, and 38 % of the ground is built on.", built, "partial"),
        _scene("sun", "energy", "Sun today", 5.2, "kWh/m²", "The sun puts 5.2 kWh on each square metre here today.", [("energy", None, "absent")], "model"),
        _scene("ground", "heat", "Ground heat", 31.4, "°C", "The ground here was 1.2 °C hotter than the land around.", heat, "model"),
        _scene("rain", "water", "Rain", 12.5, "mm", "12.5 mm of rain is forecast for the next 24 hours.", [("water", None, "absent")], "model"),
        _scene("around", "air", "Air around", 14, "µg/m³", "Each dot is one of the stations around the house.", air),
        _scene("smoke", "wind", "Smoke", "3–6", "km", "Smoke to the north east, 3 to 6 km. The wind is bringing it this way.", [], "model"),
        _scene("change", "ground", "Land that changed", 4.2, "ha", "Ground that looked different. Somebody walking there can tell <b>what</b> happened.", [("land", None, "partial")], "model"),
        _scene("lab", "light", "The lab", 7, "km", "The nearest fab lab is 7 km from the house.", [], "partial"),
        _scene("rivers", "water", "Rivers", 1.4, "km", "The nearest river is 1.4 km from the house.", [], "model"),
        _scene("grid", "energy", "Fossil power", 61, "%", "At least 61 % of the power here comes from burning fuel.", [("energy", None, "absent")], "model"),
        _scene("basin", "water", "The basin", 420, "km²", "All the ground that drains to the sea with this house.", [], "model"),
        _scene("sea", "sea", "The sea", 1.7, "m", "The swell is 1.7 m out at sea.", [("sea", _f(1.7, "m", 1), "partial")], "model"),
        _scene("kilometre", "ground", "One kilometre", 1243, "", "Roofs within one kilometre.", built, "partial"),
        _scene("section-try", "plants", "A pack of your own", 17, "species", "17 kinds of bird were heard today.", [], "live"),
    ]
    for scene in scenes:
        scene["data"] = DATA.get(scene["k"])
    return scenes


def _place() -> dict:
    """The node's cell with the six around it, the last 24 hours of wind, three air stations, one of them upwind,
    and two fires upwind."""
    own = h3.latlng_to_cell(*SEA, 8)
    lat, lon = h3.cell_to_latlng(own)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    hours = range(24)
    return {"centre": [lon, lat],
            "scales": [{"k": "home", "res": 8, "km2": 5.2, "cells": [
                {"id": c, "own": c == own, "ring": [[x, y] for y, x in h3.cell_to_boundary(c)]}
                for c in [own, *sorted(set(h3.grid_disk(own, 1)) - {own})]]}],
            "hours": {"buckets": [(now - timedelta(hours=23 - i)).isoformat() for i in hours],
                      "wind_kmh": [round(12 + 4 * math.sin(i / 4), 1) for i in hours],
                      "wind_from": [round(110 + 15 * math.sin(i / 5)) for i in hours]},
            "stations": [{"lat": lat + y, "lon": lon + x, "pm25": [pm] * 24, "now": pm}
                         for x, y, pm in ((.035, -.012, 21.0), (-.02, .03, 9.0), (.01, .05, 12.0))],
            "fires": {"n": 2, "km": 18, "to": 105}}


ROUTES = {"/wall": lambda q: {**_place(), "scenes": _scenes()}}
