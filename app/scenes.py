"""The scenes of the Wall, in the order the page shows them: each a title, one figure, the word for how it was got,
a sentence, its source and the layers it belongs to, in English, Indonesian and Spanish. `scenes(...)` is handed
everything, so it reads no database, file or setting; app/wall.py gathers it.

The sheets of the place come first, then how it feels, the day, the kilometre, tomorrow, the line and the dust, then
the Wall's other scenes, then one for each issue or pack section nothing above has drawn. A scene with nothing to
show is left out, except the sheets; and when no figure of the node is current, the sheets are all there is.

The id and es strings below are ASSISTANT-WRITTEN and have not been read by a native speaker.
"""
from __future__ import annotations

import math
import re
from datetime import datetime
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
            "at": (layer.get("time") or {}).get("at")}


class _Wall:
    def __init__(self, wall: dict, layers: list, issues: list, now: datetime):
        self.w, self.layers, self.now = wall, layers, now
        self.issues = {i["key"]: i for i in issues if not i.get("section") and not _stale(i)}
        self.sections = [s for s in issues if s.get("section") and s.get("wall")]
        self.out: list[dict] = []
        self.used: set[str] = set()      # the issues a scene above has drawn

    def add(self, k, hue, title, value, unit, word, says, src, issue=None, at=None):
        mine = [_sheet(x) for x in self.layers if issue and x.get("issue") == issue]
        it = self.issues.get(issue) or {}
        self.used.update([issue] if issue else [])
        self.out.append({"k": k, "hue": f"--d-{hue}", "title": title, "figure": {"value": value, "unit": unit},
                         "word": word, "says": says, "src": src,
                         "at": at or (it.get("time") or {}).get("at"), "layers": mine})

    def readout(self, key, metric):
        rows = (self.issues.get(key) or {}).get("readouts") or []
        r = next((r for r in rows if r.get("metric") == metric), None)
        return r if r and _num(r.get("value")) else None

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
            "at": max(dated, default=None), "layers": [_sheet(x) for x in self.layers]})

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
                 self.node_src(), HEAT)

    def tomorrow(self):
        it, line = self.issues.get(HEAT) or {}, self.line(HEAT)
        week = it.get("week") or {}
        if line is None or not week:
            return
        try:
            tz = ZoneInfo(week.get("tz") or "UTC")
        except (KeyError, ValueError):
            tz = ZoneInfo("UTC")
        hours = {}                       # place -> the hours of tomorrow the usual hour is over the line
        for p in PLACES:
            by_hour: dict[int, list] = {}
            for b, v in zip(week.get("buckets") or [], (week.get("series") or {}).get(p) or []):
                if _num(v):
                    by_hour.setdefault(datetime.fromisoformat(str(b)).astimezone(tz).hour, []).append(v)
            usual = {h: median(vs) for h, vs in by_hour.items() if len(vs) >= 3}       # a usual hour needs three days
            if len(usual) >= 20:
                hours[p] = sorted(h for h, v in usual.items() if v > line)
        if not hours:
            return
        room, yard = hours.get("room"), hours.get("yard")
        lead = "yard" if yard else "room" if room else None
        if lead is None:
            both = len(hours) == 2
            one = WHO[next(iter(hours))]
            says = (_t("Tomorrow the house and the street should both stay under {l}°.",
                       "Besok rumah dan jalan diperkirakan tetap di bawah {l}°.",
                       "Mañana la casa y la calle deberían quedar bajo {l}°.", l=_n(line)) if both else
                    _t("Tomorrow {en} should stay under {l}°.", "Besok {id} diperkirakan tetap di bawah {l}°.",
                       "Mañana {es} debería quedar bajo {l}°.", l=_n(line), **one))
        else:
            h = hours[lead]
            says = _t("Tomorrow {en} is likely past {l}° for {n} hours, between {a:02d}:00 and {b:02d}:00",
                      "Besok {id} kemungkinan melewati {l}° selama {n} jam, antara {a:02d}:00 dan {b:02d}:00",
                      "Mañana {es} probablemente pase de {l}° durante {n} horas, entre las {a:02d}:00 y las {b:02d}:00",
                      l=_n(line), n=len(h), a=h[0], b=h[-1] + 1, **WHO[lead])
            if len(h) == 24:
                says = _t("Tomorrow {en} is likely past {l}° all day", "Besok {id} kemungkinan melewati {l}° sepanjang hari",
                          "Mañana {es} probablemente pase de {l}° todo el día", l=_n(line), **WHO[lead])
            tail = None
            if lead == "yard" and room:
                tail = _t("and the house for {m}.", "dan rumah selama {m} jam.", "y la casa durante {m}.", m=len(room))
            elif lead == "yard" and room is not None:
                tail = _t("while the house stays under it.", "sementara rumah tetap di bawahnya.",
                          "mientras la casa se queda por debajo.")
            says = {loc: f"{says[loc]}, {tail[loc]}" if tail else says[loc] + "." for loc in LOCS}
        self.add("tomorrow", "heat", _t("Tomorrow", "Besok", "Mañana"), len(hours[lead]) if lead else 0, "h", "model",
                 says, _t("the usual hour of the last seven days, laid over tomorrow",
                          "jam yang biasa dalam tujuh hari terakhir, diterapkan ke besok",
                          "la hora habitual de los últimos siete días, puesta sobre mañana"), HEAT)

    def over_line(self):
        line, got = self._day_series()
        if line is None or not got:
            return
        over = {p: sum(v > line for v in vs) for p, vs in got.items()}
        first = next(iter(got))
        says = _t("{w_en} felt hotter than {l}° for {x} of the last {h} hours.",
                  "{w_id} terasa lebih panas dari {l}° selama {x} dari {h} jam terakhir.",
                  "{w_es} se sintió a más de {l}° en {x} de las últimas {h} horas.",
                  w_en=_cap(WHO[first]["en"]), w_id=_cap(WHO[first]["id"]), w_es=_cap(WHO[first]["es"]),
                  l=_n(line), x=over[first], h=len(got[first]))
        if len(got) == 2:
            says = _join(says, _t("The street did for {y}.", "Jalan selama {y} jam.", "La calle, durante {y}.",
                                  y=over["yard"]))
        self.add("line", "heat", _t("Past the line", "Melewati batas", "Por encima de la línea"), over[first], "h",
                 self._word_of(first),
                 _join(says, _t("{l}° is the line set here.", "{l}° adalah batas yang dipakai di sini.",
                                "{l}° es la línea fijada aquí.", l=_n(line))), self.node_src(), HEAT)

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
        self.add("dust", "air", _t("Fine dust", "Debu halus", "Polvo fino"), _round(s["value"], 1), unit,
                 _word(s.get("provenance")), says, src, AIR)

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
        self.add("sun", "energy", _t("Sun today", "Matahari hari ini", "El sol de hoy"), _round(s["kwh_m2"], 1),
                 "kWh/m²", "model", says, _same("Open-Meteo"), ENERGY)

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
        self.add("ground", "heat", _t("Ground heat", "Panas tanah", "Calor del suelo"), _round(lst["value"], 1), "°C",
                 _word(lst.get("provenance")), says, _same(src), HEAT)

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
                    "Copernicus DEM 30 m · pronóstico"), WATER)

    def around(self):
        ring, stations = self.cell(AIR, "ring"), self.w.get("stations") or []
        if not (ring and stations):
            return
        # the ring's source is one sensor's own name when only one is fresh, so only a count is passed on
        counted = re.fullmatch(r"(\d+) sensors?", str(ring.get("source") or ""))
        src = _t("{n} sensors", "{n} sensor", "{n} sensores", n=counted[1]) if counted else \
            _t("stations around", "stasiun di sekitar", "estaciones de alrededor")
        self.add("around", "air", _t("Air around", "Udara di sekitar", "El aire de alrededor"),
                 _round(ring["value"], 1), self.issues[AIR].get("unit") or "", _word(ring.get("provenance")),
                 _t("Each dot is one of the {n} stations around the house, red in any hour it reads over the line.",
                    "Tiap titik adalah satu dari {n} stasiun di sekitar rumah, merah pada jam ketika bacaannya "
                    "melewati batas.",
                    "Cada punto es una de las {n} estaciones alrededor de la casa, roja en la hora en que marca por "
                    "encima de la línea.", n=len(stations)), src, AIR)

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
                 _t("public stations around", "stasiun publik di sekitar", "estaciones públicas de alrededor"))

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
                    "allí puede contar qué pasó.", a=c["a"], b=c["b"]), _same("AlphaEarth"), LAND)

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
                    "la ficha del laboratorio en el nodo"))

    def rivers(self):
        r = self.w.get("river")
        if not (self.w.get("rivers") and r):
            return
        self.add("rivers", "water", _t("Rivers", "Sungai", "Ríos"), r["nearest_km"], "km", "model",
                 _t("The nearest river is {k} km from the house and carries {q} m³/s on average.",
                    "Sungai terdekat berjarak {k} km dari rumah dan rata-rata mengalirkan {q} m³/s.",
                    "El río más cercano está a {k} km de la casa y lleva {q} m³/s de media.",
                    k=r["nearest_km"], q=_n(r["nearest_m3s"], 2)), _same("HydroATLAS, CC BY 4.0"))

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
                                  n=re.sub(r"^PLT\w+ ", "", str(plant["name"])), k=plant["km"], f=plant["fuel"]))
        self.add("grid", "energy", _t("Fossil power", "Listrik fosil", "Electricidad fósil"), g["fossil_low_pct"],
                 "%", "model", says, _same("PLN Bali system · OpenStreetMap"), ENERGY)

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
                 _same("HydroBASINS level 12"))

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
        self.add("sea", "sea", _t("Swell", "Alun", "Oleaje"), _round(swell["value"], 1), "m",
                 _word(swell.get("provenance")), says, _same("Open-Meteo Marine"), COAST)

    def island(self):
        items = (self.w.get("island") or {}).get("items") or []
        off = next((i for i in items if i.get("official") and _num(i.get("pm25"))), None)
        if not off:
            return
        place = str(off.get("place") or "").split(" ")[-1]
        self.add("island", "air", _t("City air", "Udara kota", "El aire de la ciudad"), _round(off["pm25"], 1),
                 "µg/m³", "partial",
                 _t("{n} stations across the island. The ringed one at {p} is the government's, and its figure is "
                    "worked back from its air index. The rest belong to people and businesses.",
                    "{n} stasiun di seluruh pulau. Yang dilingkari di {p} milik pemerintah, angkanya dihitung balik "
                    "dari indeks udaranya. Sisanya milik warga dan usaha.",
                    "{n} estaciones por toda la isla. La marcada en {p} es del gobierno, y su cifra se calcula hacia "
                    "atrás desde su índice de aire. Las demás son de vecinos y negocios.", n=len(items), p=place),
                 _same("Bali Air Dispatch"), at=off.get("at"))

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
            says = {loc: (title[loc] if len(title[loc]) <= 90 else name[loc]).rstrip(".") + "." for loc in LOCS}
            layer = next((x for x in self.layers if x.get("issue") == key), {})
            hue = layer.get("colour") if layer.get("colour") in HUES else "ground"
            self.add(f"issue-{key}", hue, name, _round(value, dp), unit or "",
                     "example" if it.get("example") else prov if prov in PROVS else "partial", says, name, key)

    def section_scenes(self):
        for sec in self.sections:
            r = next((r for r in sec.get("readouts") or [] if _num(r.get("value")) and not _stale(r)), None)
            if not r:
                continue
            title, label = _same(sec.get("title") or sec.get("id")), _same(r.get("label") or r.get("metric"))
            self.add(f"section-{sec['id']}", "ground", title, _round(r["value"], r.get("dp", 0)), r.get("unit") or "",
                     "partial", {loc: _cap(label[loc]).rstrip(".") + "." for loc in LOCS}, title, at=r.get("at"))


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
            getattr(s, name)()
    if not placewords.is_house(kind):
        for scene in s.out:
            for field in ("title", "says", "src"):
                scene[field] = {loc: placewords.swap(text, loc, labels=True) for loc, text in scene[field].items()}
    return s.out
