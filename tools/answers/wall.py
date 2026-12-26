"""GET /wall for tools/next_serve.py: made-up scenes, one of every kind the node sends, and one the page has no drawing
for. No figure here was measured anywhere. The <b> in one sentence is there to show that the page escapes it."""
from __future__ import annotations

AT = "2026-10-06T08:55:00+08:00"


def _t(en: str) -> dict:
    return {"en": en, "id": en, "es": en}


def _scene(k, hue, title, value, unit, says, layers=(), word="live", at=None, src="made up for the browser check"):
    return {"k": k, "hue": f"--d-{hue}", "title": _t(title), "figure": {"value": value, "unit": unit}, "word": word,
            "says": _t(says), "src": _t(src), "at": at,
            "layers": [{"key": key, "figure": fig, "state": state, "at": AT} for key, fig, state in layers]}


def _f(value, unit="", dp=0):
    return {"value": value, "unit": unit, "dp": dp}


SHEETS = [("satellite", _f(9), "partial"), ("heat", _f(29.3, "°C", 1), "live"), ("air", _f(16, "µg/m³"), "live"),
          ("built", _f(2714), "partial"), ("green", None, "absent"), ("water", None, "absent"),
          ("land", _f(1.3, "%", 1), "partial"), ("sea", _f(1.7, "m", 1), "partial"), ("ground", None, "absent"),
          ("energy", None, "absent"), ("sky", None, "absent")]


def _scenes() -> list[dict]:
    heat, air, built = [("heat", _f(29.3, "°C", 1), "live")], [("air", _f(16, "µg/m³"), "live")], [("built", _f(2714), "partial")]
    return [
        _scene("sheets", "ground", "The sheets", len(SHEETS), "", "Eleven layers of this place, one at a time.", SHEETS, ""),
        _scene("feels", "heat", "Feels like now", 34, "°", "It feels like 34° in the street and 31° in the house.", heat),
        _scene("day", "heat", "The last day", 9, "h", "The street was over 32° for 9 of the last 24 hours.", heat),
        _scene("tomorrow", "heat", "Tomorrow", 6, "h", "Tomorrow the street is likely past 32° for 6 hours, between 11:00 and 17:00.", heat, "model"),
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


ROUTES = {"/wall": lambda q: {"scenes": _scenes()}}
