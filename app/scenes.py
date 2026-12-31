"""The scenes of the Wall, in the order the page shows them: each a title, one figure, the word for how it was got,
a sentence, its source, the layers it belongs to and, where the node has them, the further figures the page draws it from,
in English, Indonesian and Spanish. `scenes(...)` is handed
everything, so it reads no database, file or setting; app/wall.py gathers it.

The sheets of the place come first, then how it feels, the day, the kilometre, tomorrow, the line and the dust, then
the Wall's other scenes, then one for each issue or pack section nothing above has drawn. A scene with nothing to
show is left out, except the sheets; and when no figure of the node is current, the sheets are all there is.

The id and es strings below are ASSISTANT-WRITTEN and have not been read by a native speaker.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

import placewords

LOCS = ("en", "id", "es")
# The scenes written for one issue of one pack, by the issue's key. A node without that issue has no such scene, and
# an issue that is not here gets the general scene below.
HEAT, AIR, LAND, ENERGY, WATER, COAST = "heat", "air", "land", "energy", "water", "coast"
HUES = ("air", "biota", "energy", "ground", "heat", "light", "noise", "sea", "water", "wind")
PROVS = ("live", "partial", "model", "cached", "example")
DISTANCES = ("room", "yard", "ring", "region")
PLACES = ("room", "yard")
WHO = {"room": {"en": "the house", "id": "rumah", "es": "la casa"},
       "yard": {"en": "the street", "id": "jalan", "es": "la calle"}}
AT = {**WHO, "ring": {"en": "around", "id": "sekitar", "es": "alrededor"},
      "region": {"en": "the region", "id": "wilayah", "es": "la región"}}
LONG = 190                                # the most letters a pack's own scene says
MOST = 4                                  # the most further figures one scene shows
COMPASS = {"en": ("north", "north-east", "east", "south-east", "south", "south-west", "west", "north-west"),
           "id": ("utara", "timur laut", "timur", "tenggara", "selatan", "barat daya", "barat", "barat laut"),
           "es": ("norte", "noreste", "este", "sureste", "sur", "suroeste", "oeste", "noroeste")}


def _t(en: str, id_: str, es: str, /, **kw) -> dict:
    return {"en": en.format(**kw), "id": id_.format(**kw), "es": es.format(**kw)}


def _join(*parts: dict | None) -> dict:
    return {loc: " ".join(p[loc] for p in parts if p) for loc in LOCS}


def _same(text) -> dict:
    """A string the node or a pack wrote: its own translation where it has one, English where it has not."""
    d = text if isinstance(text, dict) else {"en": text}
    en = str(d.get("en") or next((v for v in d.values() if v), "") or "")
    return {loc: str(d.get(loc) or en) for loc in LOCS}


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _round(v, dp: int = 0):
    """As the page rounds: halves go up, and no decimals is a whole number."""
    x = math.floor(v * 10 ** dp + 0.5) / 10 ** dp
    return int(x) if dp == 0 else x


def _n(v, dp: int = 0) -> str:
    return f"{v:.{dp}f}"


def _part(value, unit: str, label: dict) -> dict | None:
    """One further figure of a scene, or nothing when the node has no such figure."""
    return None if value is None or value == "" else {"figure": {"value": value, "unit": unit}, "label": label}


def _parts(*parts) -> dict | None:
    got = [p for p in parts if p]
    return {"shape": "parts", "parts": got} if got else None


def _first(text) -> dict | None:
    """The first sentence of what a pack wrote about its own reading, or None when it wrote nothing."""
    if not text:
        return None
    first = {loc: re.split(r"(?<=\.)\s+(?=[A-ZÁÉÍÓÚÑ¿¡])", t.strip())[0] for loc, t in _same(text).items()}
    return first if all(first.values()) else None


def _told(title: dict, name: dict, about) -> dict:
    """What a pack's own scene says. The name stands in the title already, so the pack's words about it come
    in its place; a longer title is kept and the words follow it. Whatever is too long for the wall is left out."""
    more = _first(about)
    says = {loc: _cap(title[loc] if len(title[loc]) <= 90 else name[loc]).rstrip(".") + "." for loc in LOCS}
    if not more:
        return says
    if all(says[loc].rstrip(".").lower() == name[loc].rstrip(".").lower() for loc in LOCS):
        said = more
    else:
        said = _join(says, more)
    return said if max(map(len, said.values())) <= LONG else says


def _last(values) -> float | None:
    return next((v for v in reversed(values or []) if _num(v)), None)


def _zone(name) -> ZoneInfo:
    try:
        return ZoneInfo(name or "UTC")
    except (KeyError, ValueError):
        return ZoneInfo("UTC")


def _word(provenance) -> str:
    return provenance if provenance in PROVS else "model"


def _stale(x: dict) -> bool:
    return ((x.get("time") or {}).get("status") or x.get("status")) in ("history", "none")


def _current(issues: list) -> bool:
    for x in issues:
        if x.get("section"):
            if any(_num(r.get("value")) and not _stale(r) for r in x.get("readouts") or []):
                return True
        elif not _stale(x) and (any(_num((s or {}).get("value")) for s in (x.get("stack") or {}).values())
                                or any(_num(r.get("value")) for r in x.get("readouts") or [])):
            return True
    return False


def _sheet(layer: dict) -> dict:
    return {"key": layer["key"], "figure": layer.get("figure"), "state": layer.get("state"),
            "at": (layer.get("time") or {}).get("at"), "when": (layer.get("time") or {}).get("word")}


NO_SOURCE = dict.fromkeys(LOCS, "")       # a pack's own scene: its name is the title, and no other source is known


def _reading(r: dict) -> tuple:
    """What makes two readouts the same reading: an equal figure from another source, or in another unit, is another."""
    return r.get("metric"), r.get("value"), r.get("unit"), r.get("source")


class _Wall:
    def __init__(self, wall: dict, layers: list, issues: list, now: datetime):
        self.w, self.layers, self.now = wall, layers, now
        self.issues = {i["key"]: i for i in issues if not i.get("section") and not _stale(i)}
        self.sections = [s for s in issues if s.get("section") and s.get("wall")]
        self.out: list[dict] = []
        self.used: set[str] = set()      # the issues a scene above has drawn
        self.told: set = set()           # the readings a drawn scene tells, each by _reading()
        self.taken: set = set()          # what the scene being made has read so far: told once it is drawn

    def add(self, k, hue, title, value, unit, word, says, src, issue=None, at=None, data=None):
        mine = [_sheet(x) for x in self.layers if issue and x.get("issue") == issue]
        it = self.issues.get(issue) or {}
        self.used.update([issue] if issue else [])
        self.told |= self.taken
        self.out.append({"k": k, "hue": f"--d-{hue}", "title": title, "figure": {"value": value, "unit": unit},
                         "word": word, "says": says, "src": src,
                         "at": at or (it.get("time") or {}).get("at"), "layers": mine, "data": data})

    def readout(self, key, metric):
        rows = (self.issues.get(key) or {}).get("readouts") or []
        r = next((r for r in rows if r.get("metric") == metric), None)
        if not r or not _num(r.get("value")):
            return None
        self.taken.add(_reading(r))
        return r

    def cell(self, key, place):
        s = ((self.issues.get(key) or {}).get("stack") or {}).get(place)
        return s if s and _num(s.get("value")) else None

    def line(self, key):
        v = (self.issues.get(key) or {}).get("line")
        v = v.get("value") if isinstance(v, dict) else v
        return v if _num(v) else None

    def node_src(self) -> dict:
        return _t("this node's sensors and model", "sensor dan model node ini", "los sensores y el modelo de este nodo")

    # ------------------------------------------------------------ the first scenes

    def sheets(self):
        dated = [a for a in ((x.get("time") or {}).get("at") for x in self.layers) if a]
        self.out.append({
            "k": "sheets", "hue": "--d-ground", "title": _t("The sheets", "Lembaran", "Las láminas"),
            "figure": {"value": len(self.layers), "unit": ""},
            "word": "live" if any(x.get("state") == "live" for x in self.layers) else "cached",
            "says": _t("This is the kilometre around the house.", "Inilah satu kilometer di sekitar rumah.",
                       "Este es el kilómetro alrededor de la casa."),
            "src": _t("each sheet keeps its own source", "tiap lembaran punya sumbernya sendiri",
                      "cada lámina tiene su propia fuente"),
            "at": max(dated, default=None), "layers": [_sheet(x) for x in self.layers], "data": None})

    def feels(self):
        place = next((p for p in DISTANCES if self.cell(HEAT, p)), None)
        if not place:
            return
        it, s, line = self.issues[HEAT], self.cell(HEAT, place), self.line(HEAT)
        if it.get("title"):
            said = _same(it["title"])
            says = {loc: said[loc].rstrip(".") + "." for loc in LOCS}
        else:
            says = _t("It feels like {v}°.", "Terasa seperti {v}°.", "Se siente como {v}°.",
                      v=_n(s["value"], it.get("dp", 1)))
        if line is not None:
            says = _join(says, _t("Too hot starts at {l}°.", "Terlalu panas mulai dari {l}°.",
                                  "El calor de más empieza en {l}°.", l=_n(line)))
        self.add("feels", "heat", _t("How it feels now", "Rasanya sekarang", "Cómo se siente ahora"),
                 _round(s["value"], it.get("dp", 1)), it.get("unit") or "", _word(s.get("provenance")), says,
                 self.node_src(), HEAT)

    def _day_series(self):
        it, line = self.issues.get(HEAT) or {}, self.line(HEAT)
        got = {p: [v for v in (it.get("series") or {}).get(p) or [] if _num(v)] for p in PLACES}
        return line, {p: v for p, v in got.items() if v}

    def _word_of(self, place):
        return _word((self.cell(HEAT, place) or {}).get("provenance"))

    def day(self):
        line, got = self._day_series()
        if line is None or not got:
            return
        under = {p: sum(v <= line for v in vs) for p, vs in got.items()}
        over = {p: sum(v > line for v in vs) for p, vs in got.items()}
        first = next(iter(got))
        kw = dict(l=_n(line), u=under[first], n=len(got[first]))
        if len(got) == 2:
            says = _t("The house stayed under {l}° for {u} of the last {n} hours, the street went past it for {o}.",
                      "Rumah tetap di bawah {l}° selama {u} dari {n} jam terakhir, jalan melewatinya selama {o} jam.",
                      "La casa se mantuvo bajo {l}° en {u} de las últimas {n} horas, la calle los pasó durante {o}.",
                      o=over["yard"], **kw)
        else:
            says = _t("{w_en} stayed under {l}° for {u} of the last {n} hours.",
                      "{w_id} tetap di bawah {l}° selama {u} dari {n} jam terakhir.",
                      "{w_es} se mantuvo bajo {l}° en {u} de las últimas {n} horas.",
                      w_en=_cap(WHO[first]["en"]), w_id=_cap(WHO[first]["id"]), w_es=_cap(WHO[first]["es"]), **kw)
        self.add("day", "heat", _t("The day", "Seharian", "El día"), under[first], "h", self._word_of(first), says,
                 self.node_src(), HEAT, data=self._hours(line, got))

    def _hours(self, line, got) -> dict | None:
        """The last day hour by hour, each hour by the node's clock."""
        it = self.issues[HEAT]
        buckets, series = it.get("buckets") or [], it.get("series") or {}
        if not buckets or any(len(series[p]) != len(buckets) for p in got):
            return None
        times = [datetime.fromisoformat(str(b)) for b in buckets]
        tz = (it.get("week") or {}).get("tz")
        return {"shape": "hours", "line": line, "unit": it.get("unit") or "",
                "hours": [(t.astimezone(_zone(tz)) if tz else t).hour for t in times],
                "places": [{"key": p, "label": AT[p], "values": [_round(v, 1) if _num(v) else None for v in series[p]]}
                           for p in got]}

    def tomorrow(self):
        it, line = self.issues.get(HEAT) or {}, self.line(HEAT)
        week = it.get("week") or {}
        if line is None or not week:
            return
        tz = _zone(week.get("tz"))
        usually = {}                     # place -> the usual figure of each hour of the day
        hours = {}                       # place -> the hours of tomorrow the usual hour is over the line
        for p in PLACES:
            by_hour: dict[int, list] = {}
            for b, v in zip(week.get("buckets") or [], (week.get("series") or {}).get(p) or []):
                if _num(v):
                    by_hour.setdefault(datetime.fromisoformat(str(b)).astimezone(tz).hour, []).append(v)
            usual = {h: median(vs) for h, vs in by_hour.items() if len(vs) >= 3}       # a usual hour needs three days
            if len(usual) >= 20:
                hours[p] = sorted(h for h, v in usual.items() if v > line)
                usually[p] = [_round(usual[h], 1) if h in usual else None for h in range(24)]
        if not hours:
            return
        room, yard = hours.get("room"), hours.get("yard")
        lead = "yard" if yard else "room" if room else None
        if lead is None:
            both = len(hours) == 2
            one = WHO[next(iter(hours))]
            says = (_t("If tomorrow goes like this week, the house and the street both stay under {l}°.",
                       "Kalau besok seperti minggu ini, rumah dan jalan tetap di bawah {l}°.",
                       "Si mañana es como esta semana, la casa y la calle se quedan bajo {l}°.", l=_n(line)) if both else
                    _t("If tomorrow goes like this week, {en} stays under {l}°.", "Kalau besok seperti minggu ini, {id} tetap di bawah {l}°.",
                       "Si mañana es como esta semana, {es} se queda bajo {l}°.", l=_n(line), **one))
        else:
            h = hours[lead]
            says = _t("If tomorrow goes like this week, {en} is past {l}° for {n} hours, between {a:02d}:00 and {b:02d}:00",
                      "Kalau besok seperti minggu ini, {id} melewati {l}° selama {n} jam, antara {a:02d}:00 dan {b:02d}:00",
                      "Si mañana es como esta semana, {es} pasa de {l}° durante {n} horas, entre las {a:02d}:00 y las {b:02d}:00",
                      l=_n(line), n=len(h), a=h[0], b=h[-1] + 1, **WHO[lead])
            if len(h) == 24:
                says = _t("If tomorrow goes like this week, {en} is past {l}° all day", "Kalau besok seperti minggu ini, {id} melewati {l}° sepanjang hari",
                          "Si mañana es como esta semana, {es} pasa de {l}° todo el día", l=_n(line), **WHO[lead])
            tail = None
            if lead == "yard" and room:
                tail = _t("and the house for {m}.", "dan rumah selama {m} jam.", "y la casa durante {m}.", m=len(room))
            elif lead == "yard" and room is not None:
                tail = _t("while the house stays under it.", "sementara rumah tetap di bawahnya.",
                          "mientras la casa se queda por debajo.")
            says = {loc: f"{says[loc]}, {tail[loc]}" if tail else says[loc] + "." for loc in LOCS}
        # Now's tomorrow comes from the forecast and may differ, so the sentence opens with what this one goes by
        self.add("tomorrow", "heat", _t("Tomorrow", "Besok", "Mañana"), len(hours[lead]) if lead else 0, "h", "model",
                 says, _t("the usual hour of the last seven days, laid over tomorrow",
                          "jam yang biasa dalam tujuh hari terakhir, diterapkan ke besok",
                          "la hora habitual de los últimos siete días, puesta sobre mañana"), HEAT,
                 data={"shape": "rings", "line": line, "unit": it.get("unit") or "",
                       "date": (self.now.astimezone(tz) + timedelta(days=1)).date().isoformat(),
                       "places": [{"key": p, "label": AT[p], "values": v} for p, v in usually.items()]})

    def over_line(self):
        """The hours past the line in the last seven days, and in the last day on a node with no week kept."""
        it, line = self.issues.get(HEAT) or {}, self.line(HEAT)
        week = ((it.get("week") or {}).get("series")) or {}
        series = week if any(_num(v) for p in PLACES for v in week.get(p) or []) else it.get("series") or {}
        flags = {p: [v > line if _num(v) else None for v in series.get(p) or []] for p in PLACES} if line is not None else {}
        places = [{"key": p, "label": AT[p], "over": f, "n": sum(v is True for v in f),
                   "of": sum(v is not None for v in f)} for p, f in flags.items() if any(v is not None for v in f)]
        if not places:
            return
        first = places[0]
        who = WHO[first["key"]]
        says = _t("{w_en} felt hotter than {l}° for {x} of the last {h} hours.",
                  "{w_id} terasa lebih panas dari {l}° selama {x} dari {h} jam terakhir.",
                  "{w_es} se sintió a más de {l}° en {x} de las últimas {h} horas.",
                  w_en=_cap(who["en"]), w_id=_cap(who["id"]), w_es=_cap(who["es"]),
                  l=_n(line), x=first["n"], h=first["of"])
        if len(places) == 2:
            says = _join(says, _t("The street did for {y}.", "Jalan selama {y} jam.", "La calle, durante {y}.",
                                  y=places[1]["n"]))
        self.add("line", "heat", _t("Past the line", "Melewati batas", "Por encima de la línea"), first["n"], "h",
                 self._word_of(first["key"]),
                 _join(says, _t("{l}° is the line set here.", "{l}° adalah batas yang dipakai di sini.",
                                "{l}° es la línea fijada aquí.", l=_n(line))), self.node_src(), HEAT,
                 data={"shape": "week", "places": places, "line": line, "unit": it.get("unit") or ""})

    def dust(self):
        s = self.cell(AIR, "room")
        if not s:
            return
        it, line = self.issues[AIR], self.line(AIR)
        unit, yard = it.get("unit") or "", (self.cell(AIR, "yard") or {}).get("n")
        says = _t("Fine dust in the house.", "Debu halus di dalam rumah.", "Polvo fino en casa.")
        if line is not None:
            src_line = str((it.get("line") or {}).get("source") or "") if isinstance(it.get("line"), dict) else "WHO"
            who = {"en": "the WHO line", "id": "batas WHO", "es": "la línea de la OMS"} if src_line.startswith("WHO") \
                else {"en": "the line", "id": "batas", "es": "la línea"}
            says = _t("Fine dust in the house, against {w} of {l} {u}. The house's cell turns red in any hour over it.",
                      "Debu halus di dalam rumah, dibandingkan {i} {l} {u}. Sel rumah menjadi merah pada jam "
                      "mana pun yang melewatinya.",
                      "Polvo fino en casa, frente a {e} de {l} {u}. La celda de la casa se pone roja en cualquier "
                      "hora que la pase.", w=who["en"], i=who["id"], e=who["es"], l=_n(line), u=unit)
        n = s.get("n") or ""
        src = _t("{n} sensors in the house", "{n} sensor di dalam rumah", "{n} sensores en casa", n=n)
        if yard:
            src = {loc: src[loc] + " · " + _t("{y} outside", "{y} di luar", "{y} fuera", y=yard)[loc] for loc in LOCS}
        places = [{"key": p, "label": AT[p], "value": _round(self.cell(AIR, p)["value"], 1)}
                  for p in ("room", "yard", "ring") if self.cell(AIR, p)]
        self.add("dust", "air", _t("Fine dust", "Debu halus", "Polvo fino"), _round(s["value"], 1), unit,
                 _word(s.get("provenance")), says, src, AIR,
                 data={"shape": "fill", "places": places, "line": line, "unit": unit})

    # ------------------------------------------------------------ the Wall's other scenes

    def built(self):
        roofs, built = self.w.get("roofs"), self.readout(LAND, "built_frac")
        if not (roofs and built):
            return
        self.add("built", "ground", _t("Buildings", "Bangunan", "Edificios"), _round(built["value"]), "%",
                 _word(built.get("provenance")),
                 _t("OpenStreetMap has {r} roofs within {m} m of the middle of this cell, and {b} % of the ground here "
                    "is built on.",
                    "OpenStreetMap mencatat {r} atap dalam {m} m dari tengah sel ini, dan {b} % tanah di sini sudah "
                    "dibangun.",
                    "OpenStreetMap tiene {r} tejados a menos de {m} m del centro de esta celda, y el {b} % del suelo "
                    "aquí está construido.",
                    r=roofs["osm_in_cells"], m=_round(roofs["mapped_radius_m"] / 100) * 100, b=_n(built["value"])),
                 _same("OpenStreetMap · built share, Earth Engine"), LAND)

    def sun(self):
        s = ((self.w.get("grid") or {}).get("sun")) or {}
        if not (self.w.get("roofs") and _num(s.get("kwh_m2"))):
            return
        x = _n(s["kwh_m2"], 1)
        says = _t("The sun puts {x} kWh on each square metre here today.",
                  "Hari ini matahari memberi {x} kWh pada tiap meter persegi di sini.",
                  "Hoy el sol deja {x} kWh en cada metro cuadrado de aquí.", x=x)
        if _num(s.get("panel_kw")) and _num(s.get("roof_kwh")):
            says = _join(says, _t("A {k} kW panel on one of these roofs would make about {r} kWh.",
                                  "Panel {k} kW di salah satu atap ini akan menghasilkan sekitar {r} kWh.",
                                  "Un panel de {k} kW en uno de estos tejados daría unos {r} kWh.",
                                  k=_n(s["panel_kw"], 1), r=_n(s["roof_kwh"], 1)))
        panel = _n(s["panel_kw"], 1) if _num(s.get("panel_kw")) else None
        self.add("sun", "energy", _t("Sun today", "Matahari hari ini", "El sol de hoy"), _round(s["kwh_m2"], 1),
                 "kWh/m²", "model", says, _same("Open-Meteo"), ENERGY, data=_parts(
                     _part(_round(s["kwh_m2"], 1), "kWh", _t("on each square metre today", "di tiap meter persegi hari ini",
                                                             "en cada metro cuadrado hoy")),
                     _part(_round(s["roof_kwh"], 1) if panel and _num(s.get("roof_kwh")) else None, "kWh",
                           _t("from a {k} kW panel on a roof", "dari panel {k} kW di atap",
                              "de un panel de {k} kW en un tejado", k=panel)),
                     _part(self.w["roofs"].get("osm_in_cells"), "", _t("roofs mapped around", "atap terpetakan di sekitar",
                                                                       "tejados en el mapa alrededor"))))

    def ground(self):
        lst = self.readout(HEAT, "lst")
        if not lst:
            return
        dl, ln = self.readout(HEAT, "lst_delta"), self.readout(HEAT, "lst_night")
        if dl:
            d, cool = _n(abs(dl["value"]), 1), dl["value"] < 0
            says = _t("The ground in this cell was {d} °C {w} than the land 1 to 3 km around, the last time Landsat "
                      "saw it clearly.",
                      "Tanah di sel ini {d} °C lebih {i} daripada lahan 1 sampai 3 km di sekitarnya, saat terakhir "
                      "Landsat melihatnya dengan jelas.",
                      "El suelo de esta celda estaba {d} °C más {e} que el terreno a 1 a 3 km, la última vez que "
                      "Landsat lo vio con claridad.", d=d, w="cooler" if cool else "hotter",
                      i="sejuk" if cool else "panas", e="fresco" if cool else "caliente")
        else:
            says = _t("How hot the ground in this cell was, the last time Landsat saw it clearly.",
                      "Seberapa panas tanah di sel ini, saat terakhir Landsat melihatnya dengan jelas.",
                      "Lo caliente que estaba el suelo de esta celda, la última vez que Landsat lo vio con claridad.")
        src = "Landsat" + (f" · MODIS {_n(ln['value'], 1)} °C" if ln else "")
        warmer = _t("hotter than the land around", "lebih panas dari lahan sekitar", "más caliente que alrededor") \
            if dl and dl["value"] >= 0 else _t("cooler than the land around", "lebih sejuk dari lahan sekitar",
                                               "más fresco que alrededor")
        self.add("ground", "heat", _t("Ground heat", "Panas tanah", "Calor del suelo"), _round(lst["value"], 1), "°C",
                 _word(lst.get("provenance")), says, _same(src), HEAT, data=_parts(
                     _part(_round(lst["value"], 1), "°C", _t("the ground in this cell", "tanah di sel ini",
                                                             "el suelo de esta celda")),
                     _part(_round(abs(dl["value"]), 1) if dl else None, "°C", warmer),
                     _part(_round(ln["value"], 1) if ln else None, "°C", _t("at night", "pada malam hari", "de noche"))))

    def rain(self):
        rain = self.readout(WATER, "rain_24h_mm")
        if not rain:
            return
        up, river = self.readout(WATER, "terrain_upslope_ha"), self.w.get("river")
        says = _t("{x} mm of rain is forecast for the next 24 hours.",
                  "Diperkirakan hujan {x} mm dalam 24 jam ke depan.",
                  "Se prevén {x} mm de lluvia en las próximas 24 horas.", x=_n(rain["value"], 1))
        if up:
            says = _join(says, _t("The water from {h} ha of ground runs down through this cell.",
                                  "Air dari {h} ha tanah mengalir turun lewat sel ini.",
                                  "El agua de {h} ha de terreno baja por esta celda.", h=_n(up["value"], 1)))
        if river:
            says = _join(says, _t("The nearest river is {k} km away.", "Sungai terdekat berjarak {k} km.",
                                  "El río más cercano está a {k} km.", k=river["nearest_km"]))
        self.add("rain", "water", _t("Rain", "Hujan", "Lluvia"), _round(rain["value"], 1), "mm",
                 _word(rain.get("provenance")), says, _t("Copernicus DEM 30 m · forecast", "Copernicus DEM 30 m · prakiraan",
                    "Copernicus DEM 30 m · pronóstico"), WATER, data=_parts(
                     _part(_round(rain["value"], 1), "mm", _t("forecast, next 24 hours", "prakiraan 24 jam ke depan",
                                                              "previsto en 24 horas")),
                     _part(_round(up["value"], 1) if up else None, "ha", _t("drains through here", "mengalir lewat sini",
                                                                            "desagua por aquí")),
                     _part(river["nearest_km"] if river else None, "km", _t("to the nearest river",
                                                                            "ke sungai terdekat", "al río más cercano"))))

    def around(self):
        ring, stations = self.cell(AIR, "ring"), self.w.get("stations") or []
        if not (ring and stations):
            return
        # the ring's source is one sensor's own name when only one is fresh, so only a count is passed on
        counted = re.fullmatch(r"(\d+) sensors?", str(ring.get("source") or ""))
        # the figure is from the sensors heard in the last two hours, the dots are every station with a figure
        src = _t("the figure is from {n} sensors", "angkanya dari {n} sensor", "la cifra es de {n} sensores",
                 n=counted[1]) if counted else \
            _t("stations around", "stasiun di sekitar", "estaciones de alrededor")
        data = self._dots([(_last(x.get("pm25")), False) for x in stations])
        drawn = len(data["dots"]) if data else len(stations)
        says = _t("Each dot is one of the {n} stations around the house, red in any hour it reads over the line.",
                  "Tiap titik adalah satu dari {n} stasiun di sekitar rumah, merah pada jam ketika bacaannya "
                  "melewati batas.",
                  "Cada punto es una de las {n} estaciones alrededor de la casa, roja en la hora en que marca por "
                  "encima de la línea.", n=drawn)
        if drawn < len(stations):
            says = _join(says, _t("Another {n} sent no figure.", "{n} lainnya tidak mengirim angka.",
                                  "Otras {n} no mandaron ninguna cifra.", n=len(stations) - drawn))
        self.add("around", "air", _t("Air around", "Udara di sekitar", "El aire de alrededor"),
                 _round(ring["value"], 1), self.issues[AIR].get("unit") or "", _word(ring.get("provenance")),
                 says, src, AIR, data=data)

    def _dots(self, got) -> dict | None:
        """One dot a station, red where its last figure is over the line. No name and no point goes with it."""
        line = self.line(AIR)
        dots = [{"value": _round(v, 1), "over": line is not None and v > line, "ringed": ringed}
                for v, ringed in got if _num(v)]
        return {"shape": "dots", "dots": dots, "line": line} if dots else None

    def smoke(self):
        sm = self.w.get("smoke")
        if not sm:
            return
        kw = dict(a=sm["from"], b=sm["to"])
        self.add("smoke", "wind", _t("Smoke", "Asap", "Humo"), f"{sm['from']}–{sm['to']}", "km", "model",
                 _t("Smoke to the {en}, {a} to {b} km. The wind is bringing it this way.",
                    "Asap di arah {id}, {a} sampai {b} km. Angin membawanya ke sini.",
                    "Humo hacia el {es}, de {a} a {b} km. El viento lo trae hacia aquí.",
                    **{loc: COMPASS[loc][sm["sector"]] for loc in LOCS}, **kw),
                 _t("public stations around", "stasiun publik di sekitar", "estaciones públicas de alrededor"),
                 data={"shape": "rose", "sector": sm["sector"], "parts": [_part(
                     f"{sm['from']}–{sm['to']}", "km", _t("smoke to the {en}", "asap di arah {id}", "humo hacia el {es}",
                                                         **{loc: COMPASS[loc][sm["sector"]] for loc in LOCS}))]})

    def change(self):
        c = self.w.get("change")
        if not (c and _num(c.get("ha"))):
            return
        self.add("change", "ground", _t("Land that changed", "Lahan yang berubah", "Terreno que cambió"),
                 _round(c["ha"]), "ha", "model",
                 _t("Ground that looked different in {b} than in {a}. The satellite sees that it changed. Somebody "
                    "walking there can tell what happened.",
                    "Tanah yang tampak berbeda pada {b} dibanding {a}. Satelit melihat bahwa ia berubah. Orang yang "
                    "berjalan ke sana bisa menceritakan apa yang terjadi.",
                    "Suelo que en {b} se veía distinto que en {a}. El satélite ve que cambió. Quien camine hasta "
                    "allí puede contar qué pasó.", a=c["a"], b=c["b"]), _same("AlphaEarth"), LAND, data=_parts(
                     _part(_round(c["ha"]), "ha", _t("changed from {a} to {b}", "berubah dari {a} ke {b}",
                                                     "cambió de {a} a {b}", a=c["a"], b=c["b"]))))

    def lab(self):
        lab = self.w.get("lab")
        if not lab:
            return
        self.add("lab", "light", _t("The lab", "Lab", "El laboratorio"), lab["km"], "km", "partial",
                 _t("{n} is the nearest fab lab, {k} km from the house. A lab like this one could run a community node "
                    "here.",
                    "{n} adalah fab lab terdekat, {k} km dari rumah. Lab seperti ini bisa menjalankan node komunitas "
                    "di sini.",
                    "{n} es el fab lab más cercano, a {k} km de la casa. Un laboratorio así podría llevar aquí un "
                    "nodo comunitario.", n=lab["name"], k=lab["km"]),
                 _t("the node's record of the lab", "catatan node tentang lab itu",
                    "la ficha del laboratorio en el nodo"),
                 data=_parts(_part(lab["km"], "km", _same(lab["name"]))))

    def rivers(self):
        r = self.w.get("river")
        if not (self.w.get("rivers") and r):
            return
        self.add("rivers", "water", _t("Rivers", "Sungai", "Ríos"), r["nearest_km"], "km", "model",
                 _t("The nearest river is {k} km from the house and carries {q} m³/s on average.",
                    "Sungai terdekat berjarak {k} km dari rumah dan rata-rata mengalirkan {q} m³/s.",
                    "El río más cercano está a {k} km de la casa y lleva {q} m³/s de media.",
                    k=r["nearest_km"], q=_n(r["nearest_m3s"], 2)), _same("HydroATLAS, CC BY 4.0"), data=_parts(
                     _part(r["nearest_km"], "km", _t("to the nearest river", "ke sungai terdekat", "al río más cercano")),
                     _part(r["nearest_m3s"], "m³/s", _t("it carries on average", "alirannya rata-rata", "lleva de media")),
                     _part(r.get("largest_km"), "km", _t("to the largest nearby", "ke sungai terbesar di dekat sini",
                                                         "al mayor de la zona")),
                     _part(r.get("largest_m3s"), "m³/s", _t("the largest carries", "sungai terbesar mengalirkan",
                                                            "el mayor lleva"))))

    def grid(self):
        g = self.w.get("grid") or {}
        if not _num(g.get("fossil_low_pct")):
            return
        says = _t("At least {x} % of the power here comes from burning fuel.",
                  "Setidaknya {x} % listrik di sini berasal dari pembakaran bahan bakar.",
                  "Al menos el {x} % de la electricidad de aquí viene de quemar combustible.", x=g["fossil_low_pct"])
        plant = next((p for p in g.get("plants") or [] if p.get("large")), None)
        if plant:
            says = _join(says, _t("The nearest large plant is {n}, {k} km away, running on {f}.",
                                  "Pembangkit besar terdekat adalah {n}, {k} km dari sini, berbahan bakar {f}.",
                                  "La gran central más cercana es {n}, a {k} km, y funciona con {f}.",
                                  n=_plant(plant), k=plant["km"], f=plant["fuel"]))
        # the map can hold one plant as several shapes: its nearest is enough
        large = [p for p in g.get("plants") or [] if p.get("large")]
        near = [p for i, p in enumerate(large)
                if (_plant(p), p["fuel"]) not in {(_plant(q), q["fuel"]) for q in large[:i]}][:2]
        self.add("grid", "energy", _t("Fossil power", "Listrik fosil", "Electricidad fósil"), g["fossil_low_pct"],
                 "%", "model", says, _same("PLN Bali system · OpenStreetMap"), ENERGY, data=_parts(
                     _part(g["fossil_low_pct"], "%", _t("at least, from burning fuel", "setidaknya, dari bahan bakar",
                                                        "como mínimo, de combustible")),
                     _part(g.get("substation_km"), "km", _t("to the nearest substation", "ke gardu induk terdekat",
                                                            "a la subestación más cercana")),
                     *[_part(p["km"], "km", _same(f"{_plant(p)}, {p['fuel']}")) for p in near]))

    def basin(self):
        b = self.w.get("basin")
        if not b:
            return
        p = b.get("properties") or {}
        area = p.get("up_area") if p.get("up_area") is not None else p.get("sub_area")
        if not _num(area):
            return
        says = _t("All the ground that drains to the sea with this house.",
                  "Seluruh tanah yang airnya mengalir ke laut bersama rumah ini.",
                  "Todo el terreno que desagua al mar junto con esta casa.")
        r = self.w.get("river")
        if r:
            says = _join(says, _t("The largest river nearby carries {q} m³/s, {k} km from the house.",
                                  "Sungai terbesar di dekat sini mengalirkan {q} m³/s, {k} km dari rumah.",
                                  "El río más grande de la zona lleva {q} m³/s, a {k} km de la casa.",
                                  q=_n(r["largest_m3s"], 1), k=r["largest_km"]))
        self.add("basin", "water", _t("The basin", "Daerah aliran", "La cuenca"), area, "km²", "model", says,
                 _same("HydroBASINS level 12"), data=_parts(
                     _part(p.get("sub_area"), "km²", _t("this basin", "daerah aliran ini", "esta cuenca")),
                     _part(p.get("up_area") if p.get("up_area") != p.get("sub_area") else None, "km²", _t("with all the ground upstream", "beserta semua lahan di hulu",
                                                       "con todo el terreno aguas arriba")),
                     _part(r["largest_m3s"] if r else None, "m³/s", _t("the largest river carries",
                                                                       "sungai terbesar mengalirkan",
                                                                       "el río más grande lleva"))))

    def sea(self):
        swell = self.readout(COAST, "swell_height_m")
        if not swell:
            return
        period, sst = self.readout(COAST, "wave_period_s"), self.readout(COAST, "sea_surface_temp")
        frm = ((self.w.get("hours") or {}).get("wave_from") or [])[-1:]
        frm = frm[0] if frm and _num(frm[0]) else None
        parts = {loc: [] for loc in LOCS}
        if frm is not None:
            d = _round(frm / 45) % 8
            parts["en"].append(f"waves from the {COMPASS['en'][d]}")
            parts["id"].append(f"ombak dari {COMPASS['id'][d]}")
            parts["es"].append(f"olas del {COMPASS['es'][d]}")
        if period:
            s = _n(period["value"])
            parts["en"].append(f"a crest every {s} s")
            parts["id"].append(f"satu puncak tiap {s} detik")
            parts["es"].append(f"una cresta cada {s} s")
        tail = {"en": "and the lines on the water move with them", "id": "dan garis di air bergerak bersamanya",
                "es": "y las líneas sobre el agua se mueven con ellas"}
        says = {loc: _cap(", ".join(parts[loc] + [tail[loc]])) + "." for loc in LOCS} if parts["en"] else \
            _t("The lines on the water move with the swell.", "Garis di air bergerak bersama alun.",
               "Las líneas sobre el agua se mueven con el oleaje.")
        if sst:
            says = _join(says, _t("The sea is at {t} °C.", "Suhu laut {t} °C.", "El mar está a {t} °C.",
                                  t=_n(sst["value"], 1)))
        parts = [_part(_round(swell["value"], 1), "m", _t("swell", "alun", "oleaje")),
                 _part(_round(period["value"]) if period else None, "s", _t("between crests", "antar puncak",
                                                                            "entre crestas")),
                 _part(_round(sst["value"], 1) if sst else None, "°C", _t("the sea", "suhu laut", "el mar"))]
        data = _parts(*parts)
        if frm is not None:             # with a direction, the figures stand round the side the waves come from
            data = {"shape": "rose", "sector": _round(frm / 45) % 8, "parts": data["parts"]}
        self.add("sea", "sea", _t("Swell", "Alun", "Oleaje"), _round(swell["value"], 1), "m",
                 _word(swell.get("provenance")), says, _same("Open-Meteo Marine"), COAST, data=data)

    def island(self):
        items = (self.w.get("island") or {}).get("items") or []
        off = next((i for i in items if i.get("official") and _num(i.get("pm25"))), None)
        if not off:
            return
        place = str(off.get("place") or "").split(" ")[-1]
        data = self._dots([(i.get("pm25"), bool(i.get("official"))) for i in items])
        self.add("island", "air", _t("City air", "Udara kota", "El aire de la ciudad"), _round(off["pm25"], 1),
                 "µg/m³", "partial",
                 _t("{n} stations across the island. The ringed one at {p} is the government's, and its figure is "
                    "worked back from its air index. The rest belong to people and businesses.",
                    "{n} stasiun di seluruh pulau. Yang dilingkari di {p} milik pemerintah, angkanya dihitung balik "
                    "dari indeks udaranya. Sisanya milik warga dan usaha.",
                    "{n} estaciones por toda la isla. La marcada en {p} es del gobierno, y su cifra se calcula hacia "
                    "atrás desde su índice de aire. Las demás son de vecinos y negocios.", n=len(data["dots"]), p=place),
                 _same("Bali Air Dispatch"), at=off.get("at"), data=data)

    def kilometre(self):
        k = self.w.get("kilometre")
        if not (k and k.get("patches") and (k["roofs"] or k["green"])):
            return
        at = k.get("at")
        date = str(at or "")[:10]
        self.add("kilometre", "ground", _t("The kilometre", "Satu kilometer", "El kilómetro"), k["roofs"], "", "cached",
                 _t("Within {m} m of the middle of this cell, roofs cover more ground than green in {r} of {n} "
                    "patches, and green more than roofs in {g}.",
                    "Dalam {m} m dari tengah sel ini, atap menutupi lebih banyak tanah daripada hijau di {r} dari {n} "
                    "petak, dan hijau lebih banyak daripada atap di {g}.",
                    "A menos de {m} m del centro de esta celda, los tejados cubren más suelo que el verde en {r} de "
                    "{n} parcelas, y el verde más que los tejados en {g}.",
                    m=k["radius_m"], r=k["roofs"], n=k["patches"], g=k["green"]),
                 _same(f"© OpenStreetMap contributors · {date}" if date else "© OpenStreetMap contributors"), at=at)

    # ------------------------------------------------------------ one for each issue and section not drawn above

    def issue_scenes(self):
        for key, it in self.issues.items():
            if key in self.used:
                continue
            place = next((p for p in DISTANCES if self.cell(key, p)), None)
            if place:
                s = self.cell(key, place)
                value, unit, dp, prov = s["value"], it.get("unit"), it.get("dp", 0), s.get("provenance")
            else:
                r = next((r for r in it.get("readouts") or [] if _num(r.get("value"))), None)
                if not r:
                    continue
                value, unit, dp, prov = r["value"], r.get("unit"), r.get("dp", it.get("dp", 0)), r.get("provenance")
            name = _same(it.get("name") or key)
            title = _same(it.get("title")) if it.get("title") else name
            layer = next((x for x in self.layers if x.get("issue") == key), {})
            hue = layer.get("colour") if layer.get("colour") in HUES else "ground"
            at_each = [_part(_round(c["value"], it.get("dp", 0)), it.get("unit") or "", AT[d])
                       for d in DISTANCES if (c := self.cell(key, d))]
            others = [_part(_round(x["value"], x.get("dp", 0)), x.get("unit") or "", _same(x.get("label") or name))
                      for x in it.get("readouts") or [] if _num(x.get("value"))]
            if not at_each:
                drawn = [x for x in it.get("readouts") or [] if _num(x.get("value"))][:MOST]
                self.taken = {_reading(x) for x in drawn}
            self.add(f"issue-{key}", hue, name, _round(value, dp), unit or "",
                     "example" if it.get("example") else prov if prov in PROVS else "partial",
                     _told(title, name, it.get("about")), dict(NO_SOURCE), key,
                     data=_parts(*(at_each or others)[:MOST]))

    def section_scenes(self):
        for sec in self.sections:
            # a pack can put one reading on an issue and in a section of its own: one scene tells it
            rows = [r for r in sec.get("readouts") or []
                    if _num(r.get("value")) and not _stale(r) and _reading(r) not in self.told]
            r = next(iter(rows), None)
            if not r:
                continue
            title, label = _same(sec.get("title") or sec.get("id")), _same(r.get("label") or r.get("metric"))
            self.add(f"section-{sec['id']}", "ground", title, _round(r["value"], r.get("dp", 0)), r.get("unit") or "",
                     "partial", _told(label, label, sec.get("note")), dict(NO_SOURCE), at=r.get("at"),
                     data=_parts(*[_part(_round(x["value"], x.get("dp", 0)), x.get("unit") or "",
                                         _same(x.get("label") or title)) for x in rows[:MOST]]))


def _plant(p: dict) -> str:
    return re.sub(r"^PLT\w+ ", "", str(p["name"]))


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


ORDER = ("feels", "day", "kilometre", "tomorrow", "over_line", "dust", "built", "sun", "ground", "rain", "around",
         "smoke", "change", "lab", "rivers", "grid", "basin", "sea", "island", "issue_scenes", "section_scenes")


def scenes(wall: dict, layers: list, issues: list, now: datetime, kind: str) -> list[dict]:
    """The Wall's scenes. `wall` is GET /wall's answer, with `kilometre` beside it when the ground is mapped; `layers`
    GET /layers' list; `issues` GET /issues' entries in its order, each with its `key` (the heat one with its seven
    days as `week`), then the packs' sections, each with `section: True`; `kind` the node's (NODE_KIND)."""
    s = _Wall(wall, layers, issues, now)
    s.sheets()
    if _current(issues):
        for name in ORDER:
            s.taken = set()
            getattr(s, name)()
    if not placewords.is_house(kind):
        for scene in s.out:
            for field in ("title", "says", "src"):
                scene[field] = {loc: placewords.swap(text, loc, labels=True) for loc, text in scene[field].items()}
            for row in [r for key in ("places", "parts") for r in (scene["data"] or {}).get(key) or []]:
                row["label"] = {loc: placewords.swap(text, loc, labels=True) for loc, text in row["label"].items()}
    return s.out
