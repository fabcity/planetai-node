"""The report a node writes on demand: its place, layer by layer, in words and figures.

One report for each kind of node. A home node writes about a house and can name its rooms when the household asks;
a community node writes about a place and never names one. The node works out every figure and sentence here and a
page only draws them. `write` is pure: it is handed what the node has read and gives back the report, and `plain` gives
the same report as text. The answer carries no coordinate, no cell id and no sensor id.

`POST /report/write`, at the bottom, reads what `write` is handed. It sends nothing and keeps no copy.
"""

import copy
import logging
import os
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Request

import could
import reading
from issues import LABEL_WORDS

log = logging.getLogger("written")

PARTS = ("title", "where", "now", "do", "layers", "around", "hours", "ideas", "missing", "figures")
OLD_DAYS = 400                  # a figure older than this is said to be old
TYPED = re.compile(r"\bplanetai \w|\b[A-Z]{2,}_[A-Z_]+\b")      # a command, or a setting somebody types
TRENDS = {"rising": "up", "falling": "down", "steady": "steady"}
MONTHS = {"en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
                 "November", "December"),
          "id": ("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober",
                 "November", "Desember")}

_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
# What looks like a number and is not a figure: a clock, a date, the name of a pollutant or a unit, a fixed span.
_NOT_FIGURES = [re.compile(p) for p in (
    r"\b\d{1,2}:\d{2}\b",
    rf"\b\d{{1,2}} (?:{'|'.join(MONTHS['en'] + MONTHS['id'])}) \d{{4}}\b",
    r"\d{4}-\d{2}-\d{2}",
    r"\b\d{1,2} (?:Jan|Feb|Mar|Apr|May|Mei|Jun|Jul|Aug|Agu|Sep|Oct|Okt|Nov|Dec|Des)\b(?: \d{4})?",
    rf"\b(?:Jan|Feb|Mar|Apr|May|Mei|Jun|Jul|Aug|Agu|Sep|Oct|Okt|Nov|Dec|Des|{'|'.join(MONTHS['en'] + MONTHS['id'])}) \d{{4}}\b",
    r"\b(?:the year|tahun) \d{4}\b",
    r"PM ?2\.5", r"PM ?10", r"CO2", r"km2", r"km²", r"m³",
    r"\b24 (?:hours|jam)\b", r"\b30 (?:days|hari)\b", r"\b7 cells\b", r"\b7 sel\b")]


def _w(en: str, ind: str) -> dict:
    return {"en": en, "id": ind}


W = {
    "h_title": _w("A report of this place", "Laporan tentang tempat ini"),
    "h_where": _w("Where this is", "Di mana tempat ini"),
    "h_now": _w("Now and over the last day", "Sekarang dan sehari terakhir"),
    "h_do": _w("One thing to do today", "Satu hal untuk dilakukan hari ini"),
    "h_layers": _w("The layers, from the sky to the ground", "Lapisan demi lapisan, dari langit sampai tanah"),
    "h_around": _w("The place around", "Tempat di sekelilingnya"),
    "h_hours": _w("The last day, hour by hour", "Sehari terakhir, jam demi jam"),
    "h_ideas": _w("Ideas for this place", "Gagasan untuk tempat ini"),
    "h_missing": _w("What the node does not hold yet", "Yang belum disimpan node ini"),
    "h_figures": _w("Every figure used here", "Semua angka yang dipakai di sini"),

    "title_home": _w("A home report, {day} at {at}", "Laporan rumah, {day} pukul {at}"),
    "title_community": _w("A community report, {day} at {at}", "Laporan komunitas, {day} pukul {at}"),

    "where_none": _w("The node does not hold its cells yet.", "Node ini belum menyimpan selnya."),
    "where_one": _w("This report covers one cell of the map.", "Laporan ini mencakup satu sel peta."),
    "where_cells": _w("This report covers {n} cells of the map.", "Laporan ini mencakup {n} sel peta."),
    "where_reached": _w("The public map reaches {n} of them.", "Peta publik menjangkau {n} di antaranya."),

    "outside": _w("{name} outside: {said}.", "{name} di luar: {said}."),
    "at_own": _w("{value} at this node's own sensors", "{value} di sensor milik node ini"),
    "at_ring": _w("{value} at the stations around", "{value} di stasiun sekitar"),
    "and": _w("{a} and {b}", "{a} dan {b}"),
    "line_is": _w("The line is {line}.", "Garis batasnya {line}."),
    "no_now": _w("The node has no reading for this yet.", "Node ini belum punya bacaan untuk ini."),

    "over": _w("{name} outside, {where}, was over its line of {line} for {n} of these 24 hours, highest at {at} with {value}.",
               "{name} di luar, {where}, melewati garis batas {line} selama {n} dari 24 jam ini, tertinggi pukul {at} dengan {value}."),
    "under": _w("{name} outside, {where}, stayed under its line of {line} for these 24 hours.",
                "{name} di luar, {where}, tetap di bawah garis batas {line} selama 24 jam ini."),
    "opened": _w("{name} passed {line} {places} at {at} and got to {peak}.",
                 "{name} melewati {line} {places} pukul {at} dan naik sampai {peak}."),
    "opened_bare": _w("{name}: the node opened something {places} at {at}.",
                      "{name}: node membuka sesuatu {places} pukul {at}."),
    "still": _w("The node still has it open.", "Node masih mencatatnya terbuka."),
    "still_answered": _w("The node still has it open, and somebody in the house has answered it.",
                         "Node masih mencatatnya terbuka, dan seseorang di rumah sudah menjawabnya."),
    "closed": _w("It came back to normal at {at}.", "Sudah kembali normal pukul {at}."),
    "nothing_opened": _w("The node opened nothing in these 24 hours.",
                         "Node tidak membuka apa pun dalam 24 jam ini."),
    "sent_one": _w("It sent one message about these.", "Ia mengirim satu pesan tentang ini."),
    "sent": _w("It sent {n} messages about these.", "Ia mengirim {n} pesan tentang ini."),
    "sent_none": _w("It sent no message about these.", "Ia tidak mengirim pesan tentang ini."),
    "outdoors": _w("on the street", "di jalan"),
    "in_rooms": _w("in {rooms}", "di {rooms}"),
    "indoors": _w("in the house", "di dalam rumah"),
    "none_24": _w("The node has nothing from the last 24 hours yet.", "Node ini belum punya apa pun dari 24 jam terakhir."),

    "quiet_one": _w("One of this node's own outdoor sensors has gone quiet. Go and look at the power first, then at the network.",
                    "Satu sensor luar milik node ini berhenti mengirim. Periksa listriknya dulu, lalu jaringannya."),
    "quiet_many": _w("{n} of this node's own outdoor sensors have gone quiet. Go and look at the power first, then at the network.",
                     "{n} sensor luar milik node ini berhenti mengirim. Periksa listriknya dulu, lalu jaringannya."),
    "still_open": _w("Something is still open on the node. The Now page shows what it is.",
                     "Masih ada yang terbuka di node. Halaman Sekarang menunjukkan apa itu."),
    "over_now": _w("{name} outside, {where}, is over its line right now.",
                   "{name} di luar, {where}, sedang di atas garis batasnya."),
    "where_yard": _w("at this node's own sensors", "di sensor milik node ini"),
    "where_ring": _w("at the stations around", "di stasiun sekitar"),
    "over_more": _w("Its layer further down says what could be done.",
                    "Lapisannya di bawah mengatakan apa yang bisa dilakukan."),
    "nothing": _w("Nothing today. Nothing outside needs a hand.", "Tidak ada hari ini. Di luar tidak ada yang perlu dikerjakan."),
    "ask_open": _w("Ask one family in a cell nobody measures yet to keep a sensor for a month. Place shows which cells are open.",
                   "Minta satu keluarga di sel yang belum diukur siapa pun untuk memelihara sensor selama sebulan. Halaman Place menunjukkan sel mana yang masih kosong."),
    "ask_held": _w("Ask one neighbour to read this report and say what it gets wrong about the street.",
                   "Minta satu tetangga membaca laporan ini dan mengatakan apa yang keliru soal jalannya."),

    "usable_usable": _w("usable", "bisa dipakai"),
    "usable_with_care": _w("use with care", "pakai dengan hati-hati"),
    "usable_not_yet": _w("not yet usable", "belum bisa dipakai"),
    "no_suggestion": _w("This layer has nothing to suggest yet.", "Lapisan ini belum punya usulan."),

    "area_latest": _w("{name} now, all the cells", "{name} sekarang, semua sel"),
    "area_mean": _w("{name} over the last 24 hours, all the cells", "{name} dalam 24 jam terakhir, semua sel"),
    "area_line": _w("{name} across all the cells this node holds: {latest} now, {mean} on average over the last 24 hours.",
                    "{name} di semua sel yang dipegang node ini: {latest} sekarang, rata-rata {mean} dalam 24 jam terakhir."),

    "h_hours_none": _w("The node has no hourly reading to draw yet.", "Node ini belum punya bacaan per jam untuk digambar."),
    "hours_row": _w("{title} ({unit}): {values}", "{title} ({unit}): {values}"),

    "missing": _w("The node does not hold {what} yet.", "Node ini belum menyimpan {what}."),
    "missing_how": _w("To add it: {how}.", "Untuk menambahkannya: {how}."),
    "not_here": _w("The node does not have this yet.", "Node ini belum memilikinya."),
    "who_can": _w("Whoever looks after the node can add it.", "Orang yang mengurus node ini bisa menambahkannya."),
    "first_step_who": _w("Whoever looks after the node can add it. Then write this report again.",
                         "Orang yang mengurus node ini bisa menambahkannya. Lalu buat laporan ini lagi."),
    "missing_who": _w("Whoever looks after the node can add the rest.", "Sisanya bisa ditambahkan oleh orang yang mengurus node ini."),

    "unread_all": _w("Nobody here has read these suggestions yet.", "Belum ada seorang pun di sini yang membaca usulan-usulan ini."),
    "unread_some": _w("Nobody here has read some of these suggestions yet.", "Sebagian usulan ini belum dibaca siapa pun di sini."),

    "cells_figure": _w("cells covered", "sel yang dicakup"),
    "reached_figure": _w("cells the public map reaches", "sel yang dijangkau peta publik"),
    "roof_figure": _w("ground under roofs, all the cells the map reaches", "tanah di bawah atap, semua sel yang dijangkau peta"),
    "green_figure": _w("ground mapped as green, all the cells the map reaches", "tanah yang dipetakan hijau, semua sel yang dijangkau peta"),
    "cell_waiting": _w("The map of this cell is still being fetched.", "Peta sel ini masih diambil."),
    "quiet_figure": _w("outdoor sensors that have gone quiet", "sensor luar yang berhenti mengirim"),
    "sent_figure": _w("messages sent in the last 24 hours", "pesan terkirim dalam 24 jam terakhir"),
    "over_figure": _w("{name}, hours over the line in the last 24 hours", "{name}, jam di atas garis batas dalam 24 jam terakhir"),
    "line_figure": _w("{name}, the line", "{name}, garis batas"),
    "peak_figure": _w("{name}, highest", "{name}, tertinggi"),
    "own_figure": _w("{name} at this node's own sensors", "{name} di sensor milik node ini"),
    "ring_figure": _w("{name} at the stations around", "{name} di stasiun sekitar"),
    "hour_figure": _w("{name} at {at}", "{name} pukul {at}"),
    "hour_unknown_figure": _w("{name}, one of the last 24 hours", "{name}, satu dari 24 jam terakhir"),
    "in_words": _w("{name}, a figure in its sentence", "{name}, angka dalam kalimatnya"),
}

# Each figure of the reading of the place, as the report's list of figures names it, with its unit.
FACTS = {key: {**_w(en, ind), "unit": unit} for key, unit, en, ind in (
    ("buildings", "", "buildings on OpenStreetMap", "bangunan di OpenStreetMap"),
    ("sat_buildings", "", "buildings counted from satellite", "bangunan yang dihitung dari satelit"),
    ("osm_coverage", "%", "buildings on OpenStreetMap, out of those the satellite counts", "bangunan di OpenStreetMap, dari yang dihitung satelit"),
    ("built_share", "%", "ground under buildings", "tanah di bawah bangunan"),
    ("green_share", "%", "ground mapped as green", "tanah yang dipetakan hijau"),
    ("commercial_share", "%", "buildings mapped as commercial", "bangunan yang dipetakan komersial"),
    ("businesses_km2", "per km²", "businesses", "usaha"),
    ("roads_km", "km", "length of the roads", "panjang jalan"),
    ("poi_food", "", "places to eat and drink", "tempat makan dan minum"),
    ("poi_retail", "", "shops", "toko"),
    ("poi_education", "", "schools and other places to learn", "sekolah dan tempat belajar lain"),
    ("poi_health", "", "clinics, pharmacies and other health services", "klinik, apotek, dan layanan kesehatan lain"),
    ("poi_worship", "", "places of worship", "tempat ibadah"),
    ("poi_lodging", "", "places to stay", "penginapan"),
    ("poi_services", "", "banks, post offices and other services", "bank, kantor pos, dan layanan lain"),
    ("school_km", "km", "distance to the nearest school", "jarak ke sekolah terdekat"),
    ("clinic_km", "km", "distance to the nearest health service", "jarak ke layanan kesehatan terdekat"),
    ("market_km", "km", "distance to the nearest market", "jarak ke pasar terdekat"),
    ("heat_delta_c", "°C", "surface heat, against the land around", "panas permukaan, dibanding lahan sekitarnya"),
    ("upslope_ha", "ha", "higher ground that drains past here", "tanah lebih tinggi yang airnya lewat di sini"),
    ("tree_share", "%", "land under trees", "lahan di bawah pepohonan"),
    ("crop_share", "%", "land that is farmed", "lahan yang ditanami"),
    ("place_radius_km", "km", "how far round the node things are counted", "sejauh mana hal di sekitar node dihitung"),
    ("buildings_then", "", "buildings in the first year counted", "bangunan pada tahun pertama yang dihitung"),
    ("buildings_then_year", "", "the first year counted", "tahun pertama yang dihitung"),
    ("buildings_now", "", "buildings in the last year counted", "bangunan pada tahun terakhir yang dihitung"),
    ("buildings_now_year", "", "the last year counted", "tahun terakhir yang dihitung"),
    ("river_km", "km", "distance to the nearest river", "jarak ke sungai terdekat"),
    ("basin_km2", "km²", "area of the river basin", "luas daerah aliran sungai"),
    ("bioregion_km2", "km²", "area of the bioregion", "luas bioregion"),
    ("fossil_low_pct", "%", "power made by burning fuel, at least", "listrik dari pembakaran bahan bakar, paling sedikit"),
    ("fossil_high_pct", "%", "power made by burning fuel, at most", "listrik dari pembakaran bahan bakar, paling banyak"),
    ("index_measured", "", "cells measured on the Fab City Index", "sel yang diukur di Fab City Index"),
    ("index_cells", "", "cells on the Fab City Index", "sel di Fab City Index"),
    ("labs_near", "", "fab labs near", "fab lab di sekitar"),
    ("labs_radius_km", "km", "how far fab labs are looked for", "sejauh mana fab lab dicari"),
    ("lab_km", "km", "distance to the nearest fab lab", "jarak ke fab lab terdekat"),
    ("air_days_over", "", "days with the air outside over the WHO guideline", "hari dengan udara luar di atas pedoman WHO"),
    ("air_days", "", "days with the air outside measured", "hari dengan udara luar diukur"),
    ("homes_air", "", "homes sending the air outside their doors", "rumah yang mengirim udara di luar pintunya"),
    ("homes_days", "", "days three or more homes measured together", "hari yang diukur bersama oleh tiga rumah atau lebih"),
    ("homes_days_over", "", "days more than half of those homes were over the WHO guideline", "hari ketika lebih dari separuh rumah itu melewati pedoman WHO"),
    ("cells_held", "", "cells the node measures in", "sel tempat node mengukur"),
    ("cells_total", "", "cells the node has", "sel milik node"),
    ("supply_origin_km", "km", "distance to the works the water comes from", "jarak ke instalasi asal air"),
)}


def heading(part: str, lang: str) -> str:
    return W["h_" + part][lang]


def _say(key: str, lang: str, **slots) -> str:
    return W[key][lang].format(**slots)


def _loc(words, lang: str) -> str:
    """The words in the report's language, or in English where a pack has none."""
    if isinstance(words, str):
        return words
    words = words or {}
    return str(words.get(lang) or words.get("en") or "")


def _num(value, dp: int = 0) -> float:
    return round(float(value), max(0, int(dp)))


def _shown(value: float, dp: int = 0) -> str:
    dp = max(0, int(dp))
    text = f"{value:,.{dp}f}" if abs(value) >= 10000 else f"{value:.{dp}f}"
    return "0" if text == "-0" else text


def _with_unit(value: float, dp: int, unit: str) -> str:
    text = _shown(value, dp)
    if not unit:
        return text
    return f"{text}{unit}" if unit.startswith(("%", "°")) else f"{text} {unit}"


def _numbers(text: str) -> list[float]:
    for pattern in _NOT_FIGURES:
        text = pattern.sub(" ", text)
    return [float(n.replace(",", "")) for n in _NUMBER.findall(text)]


def _moment(stamp) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


class _Figures:
    """Every number the report says, with what it is, when it is from and whether it was modelled."""

    def __init__(self, lang: str):
        self.lang = lang
        self.rows: list[dict] = []
        self.held: set = set()

    def add(self, name: str, value, unit: str = "", at: str = "", state: str = "live", model: bool = False) -> None:
        value = float(value)
        mark = (name, value, unit)
        if mark in self.held:
            return
        self.held.add(mark)
        self.rows.append({"name": name, "value": value, "unit": unit, "at": _seconds(at), "state": state,
                          "model": bool(model)})

    def cover(self, sentences, name: str, at: str = "", state: str = "live", model: bool = False) -> None:
        """A number inside a sentence that came with the reading is a figure too, under the name of what says it."""
        known = {row["value"] for row in self.rows}
        for text in sentences:
            for n in _numbers(text):
                if n not in known:
                    known.add(n)
                    self.add(_say("in_words", self.lang, name=name), n, "", at, state, model)


def _seconds(stamp: str) -> str:
    """A time to the second. A day, a month or a year is left as it is."""
    at = _moment(stamp) if "T" in stamp else None
    return at.replace(microsecond=0).isoformat() if at else stamp


def _ended(sentence: str) -> str:
    """A title has no full stop of its own, and it is read next to another sentence."""
    return sentence if sentence.endswith((".", "!", "?", "\u2026")) else sentence + "."


def _zone(tz: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz)
    except (KeyError, ValueError):
        return ZoneInfo("UTC")


def _clock(at: datetime, zone: ZoneInfo) -> str:
    return at.astimezone(zone).strftime("%H:%M")


def _ring_area(ring: list) -> float:
    """Shoelace, in the unit of the points squared; the sign says which way round the ring goes."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2


def _inside(ring: list, cell: list) -> list:
    """The part of a ring inside a convex one (Sutherland and Hodgman's clip)."""
    turn = 1 if _ring_area(cell) >= 0 else -1
    for a, b in zip(cell, cell[1:] + cell[:1]):
        if a == b:
            continue
        side = [turn * ((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) for p in ring]
        kept = []
        for i, p in enumerate(ring):
            q, here, before = ring[i - 1], side[i], side[i - 1]
            if (here >= 0) != (before >= 0):
                t = before / (before - here)
                kept.append([q[0] + (p[0] - q[0]) * t, q[1] + (p[1] - q[1]) * t])
            if here >= 0:
                kept.append(p)
        ring = kept
        if not ring:
            break
    return ring


def _covered_by(polygons: list, cells: list, held: set, step: int = 1000) -> list[float]:
    """For each cell, the ground of it that the polygons cover. A square grid says which cells a polygon can touch."""
    def squares(ring):
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        return [(x, y) for x in range(int(min(xs) // step), int(max(xs) // step) + 1)
                for y in range(int(min(ys) // step), int(max(ys) // step) + 1)]

    grid: dict = {}
    for i in held:
        for square in squares(cells[i]):
            grid.setdefault(square, []).append(i)
    out = [0.0] * len(cells)
    for ring in polygons:
        for i in {i for square in squares(ring) for i in grid.get(square, ())}:
            out[i] += abs(_ring_area(_inside(ring, cells[i])))
    return out


def _parts(covered: float, ground: float) -> int:
    """In parts of a hundred, to one decimal. Something on the ground never reads as none, and two green areas of the map
    can lie over one another, so it stops at the whole."""
    if not covered or not ground:
        return 0
    return min(100, max(0.1, round(100 * covered / ground, 1)))


def once(credits: list[str]) -> list[str]:
    """Each source named one time, in the words it asks for. A line may join several with " · ", and a short credit
    that stands whole inside a longer one is already given by it."""
    parts = list(dict.fromkeys(p.strip() for line in credits for p in line.split(" · ") if p.strip()))
    return [p for p in parts if not any(p != q and re.search(rf"(?<!\w){re.escape(p)}(?!\w)", q) for q in parts)]


class _Writer:
    def __init__(self, kind, lang, rooms, layers, issues, doc, cuts, kept, now):
        self.kind, self.lang = kind, lang if lang in ("en", "id") else "en"
        self.rooms = bool(rooms) and kind == "home"
        self.tz = str(layers.get("tz") or "UTC")
        self.zone = _zone(self.tz)
        self.now = now
        self.layers = layers.get("layers") or []
        self.issues = issues.get("issues") or {}
        self.order = [k for k in (issues.get("order") or list(self.issues)) if k in self.issues]
        self.events = issues.get("events") or {}
        self.stations = issues.get("stations") or []
        self.silent = (issues.get("stations_silent") or {}).get("stations") or []
        self.doc, self.cuts, self.kept = doc, cuts or {}, kept or {}
        self.figures = _Figures(self.lang)
        self.stamp = now.astimezone(timezone.utc).replace(microsecond=0).isoformat()

    # ------------------------------------------------------------ small pieces
    def say(self, key, **slots):
        return _say(key, self.lang, **slots)

    def name_of(self, issue: dict) -> str:
        return _loc(issue.get("name"), self.lang)

    def distance(self, issue: dict) -> str | None:
        """Whose value leads: the reading's own pick, and never the inside one for a report without rooms."""
        stack = issue.get("stack") or {}
        pick = issue.get("headline")
        if pick == "room" and not self.rooms:
            pick = next((d for d in ("yard", "ring", "region") if (stack.get(d) or {}).get("value") is not None), None)
        return pick

    def series(self, issue: dict, *distances) -> tuple[str | None, list]:
        held = issue.get("series") or {}
        for d in distances:
            values = held.get(d)
            if values and any(v is not None for v in values):
                return d, list(values)
        return None, []

    # ------------------------------------------------------------ the parts
    def title(self) -> str:
        local = self.now.astimezone(self.zone)
        day = f"{local.day} {MONTHS[self.lang][local.month - 1]} {local.year}"
        return self.say("title_" + ("home" if self.kind == "home" else "community"), day=day, at=local.strftime("%H:%M"))

    def where(self) -> dict:
        held = int((self.doc.get("where") or {}).get("cells") or 0)
        reached = [c.reached for c in self.cuts.values() if getattr(c, "reached", None) is not None]
        reached = min(reached) if reached else held
        outline = next((c.get("outline") for c in self.cuts.values() if c.get("outline")), [])
        if not held:
            text = [self.say("where_none")]
        else:
            self.figures.add(self.say("cells_figure"), held, "", self.stamp)
            text = [self.say("where_one") if held == 1 else self.say("where_cells", n=held)]
            if reached < held:
                self.figures.add(self.say("reached_figure"), reached, "", self.stamp)
                text.append(self.say("where_reached", n=reached))
        drawing = {"cuts": {k: dict(c) for k, c in self.cuts.items()}} if self.cuts else {}
        out = {"cells": held, "reached": reached, "outline": outline, "drawing": drawing, "text": text}
        if self.kind == "community":
            out["places"], out["ground"] = self.per_cell(outline)
        return out

    def per_cell(self, outline: list) -> tuple[list, dict]:
        """What the map says of each cell, in the order of the outline, and of all of them together. A share is of that
        ground alone, in parts of a hundred, and the whole's is its own sum over its own ground, never the mean of the
        cells. Nothing here comes from a sensor: one in one cell would be one household's."""
        shapes = {name: (self.cuts[cut], set(self.cuts[cut].held_at)) for name, cut in (("roof", "buildings"), ("green", "green"))
                  if getattr(self.cuts.get(cut), "held_at", None) is not None}
        if not shapes or not outline:
            return [], {}
        ground = [abs(_ring_area(r)) for r in outline]
        places: list[dict] = [{} for _ in outline]
        whole: dict = {}
        for name, (cut, held) in shapes.items():
            covered = _covered_by(cut["polygons"], outline, held)
            for i in held:
                places[i][name] = _parts(covered[i], ground[i])
            if held:
                whole[name] = _parts(sum(covered[i] for i in held), sum(ground[i] for i in held))
        model = "roof" in shapes and "Google Open Buildings" in str(shapes["roof"][0].get("credit"))
        for name, value in whole.items():
            self.figures.add(self.say(f"{name}_figure"), value, "%", self.stamp, "cached", model and name == "roof")
        out = []
        for p in places:
            if not p:
                out.append({"state": "waiting", "text": self.say("cell_waiting")})
                continue
            out.append({"state": "map", **p, **({"model": True} if model and "roof" in p else {})})
        return out, {**whole, **({"model": True} if model and "roof" in whole else {})}

    def current(self) -> list[str]:
        out = []
        for key in self.order:
            issue = self.issues[key]
            line = (issue.get("line") or {}).get("value")
            if issue.get("state") in (None, "none", "context") or line is None:
                continue
            name, unit, dp = self.name_of(issue), issue.get("unit") or "", issue.get("dp") or 0
            if self.rooms and issue.get("sentence"):
                said = _loc(issue["sentence"], self.lang)
                out.append(said)
                self.figures.cover([said], name, self.stamp)
                continue
            parts = []
            for distance, words, figure in (("yard", "at_own", "own_figure"), ("ring", "at_ring", "ring_figure")):
                value = ((issue.get("stack") or {}).get(distance) or {}).get("value")
                if value is not None:
                    value = _num(value, dp)
                    self.figures.add(self.say(figure, name=name), value, unit, self.stamp)
                    parts.append(self.say(words, value=_with_unit(value, dp, unit)))
            if not parts:
                continue
            self.figures.add(self.say("line_figure", name=name), line, unit, self.stamp)
            said = parts[0] if len(parts) == 1 else self.say("and", a=parts[0], b=parts[1])
            out.append(self.say("outside", name=name, said=said) + " "
                       + self.say("line_is", line=_with_unit(float(line), 0 if float(line).is_integer() else 1, unit)))
        return out or [self.say("no_now")]

    def outside(self) -> list[str]:
        """What the sensors outside said over the last day, one sentence for each thing that has a line."""
        out = []
        for key in self.order:
            issue = self.issues[key]
            line = (issue.get("line") or {}).get("value")
            buckets = issue.get("buckets") or []
            near, values = self.series(issue, "yard", "ring")
            seen = [(v, b) for v, b in zip(values, buckets) if v is not None and _moment(b)]
            if line is None or not seen:
                continue
            name, unit, dp = self.name_of(issue), issue.get("unit") or "", issue.get("dp") or 0
            where = self.say("where_" + near)
            shown_line = _with_unit(float(line), 0 if float(line).is_integer() else 1, unit)
            self.figures.add(self.say("line_figure", name=name), line, unit, self.stamp)
            over = [(v, b) for v, b in seen if v > line]
            if not over:
                out.append(self.say("under", name=name, where=where, line=shown_line))
                continue
            peak, at = max(over, key=lambda x: x[0])
            peak = _num(peak, dp)
            when = _moment(at)
            self.figures.add(self.say("over_figure", name=name), len(over), "", self.stamp)
            self.figures.add(self.say("peak_figure", name=name), peak, unit, when.astimezone(timezone.utc).isoformat())
            out.append(self.say("over", name=name, where=where, line=shown_line, n=len(over),
                                at=_clock(when, self.zone), value=_with_unit(peak, dp, unit)))
        return out

    def recent_events(self) -> list[dict]:
        rows = list(self.events.get("open") or []) + list(self.events.get("recent") or [])
        since = self.now - timedelta(hours=24)
        out = []
        for e in rows:
            cleared = _moment(e.get("cleared_at")) if e.get("cleared_at") else None
            if e.get("issue") in self.issues and (cleared is None or cleared >= since):
                out.append(e)
        return sorted(out, key=lambda e: str(e.get("opened_at")))

    def places(self, event: dict) -> str:
        """Where an event was, by the rooms' own names. A sensor with no name of its own is never written out."""
        ids = {s.get("sensor_id") for s in self.stations}
        named = {s.get("name") for s in self.stations if s.get("local") and s.get("indoor") and s.get("name") not in ids}
        rooms = [r for r in event.get("rooms") or [] if r in named]
        if rooms:
            text = rooms[0] if len(rooms) == 1 else self.say("and", a=", ".join(rooms[:-1]), b=rooms[-1])
            return self.say("in_rooms", rooms=text)
        if event.get("rooms"):
            return self.say("indoors")
        return self.say("outdoors")

    def house(self) -> list[str]:
        """What the node opened in the house over the last day."""
        events = self.recent_events()
        out, rooms = [], set()
        for e in events:
            issue = self.issues[e["issue"]]
            name, unit, dp = self.name_of(issue), issue.get("unit") or "", issue.get("dp") or 0
            opened = _moment(e.get("opened_at"))
            if opened is None:
                continue
            places, at = self.places(e), _clock(opened, self.zone)
            rooms.update(e.get("rooms") or [])
            line, peak = e.get("line"), e.get("peak")
            if line is not None and peak is not None:
                line_value, peak = float(line), _num(peak, dp)
                stamp = opened.astimezone(timezone.utc).isoformat()
                self.figures.add(self.say("line_figure", name=name), line_value, unit, stamp)
                self.figures.add(self.say("peak_figure", name=name), peak, unit, stamp)
                said = self.say("opened", name=name, line=_with_unit(line_value, 0 if line_value.is_integer() else 1, unit),
                                places=places, at=at, peak=_with_unit(peak, dp, unit))
            else:
                said = self.say("opened_bare", name=name, places=places, at=at)
            cleared = _moment(e.get("cleared_at")) if e.get("cleared_at") else None
            if cleared:
                said += " " + self.say("closed", at=_clock(cleared, self.zone))
            else:
                said += " " + self.say("still_answered" if e.get("answer") else "still")
            self.figures.cover([said], name, self.stamp)
            out.append(said)
        if not events:
            return [self.say("nothing_opened")]
        since = self.now - timedelta(hours=24)
        sent = sum(1 for e in events if (e.get("message") or {}).get("sent")
                   and (_moment((e.get("message") or {}).get("ts")) or self.now) >= since)
        if sent:
            self.figures.add(self.say("sent_figure"), sent, "", self.stamp)
        out.append(self.say("sent_none") if not sent else self.say("sent_one") if sent == 1 else self.say("sent", n=sent))
        return out

    def last_day(self) -> list[str]:
        out = (self.house() if self.rooms and self.issues else []) + self.outside()
        return out or [self.say("none_24")]

    def quiet(self) -> list:
        """This node's own outdoor sensors that stopped."""
        return [s for s in self.silent if s.get("local") and not s.get("indoor")]

    def private_names(self) -> set[str]:
        """Every name of a room or a sensor the node knows, so a sentence that says one is not passed on."""
        names = {s.get(k) for s in self.stations + self.silent for k in ("name", "sensor_id")}
        events = self.events
        for event in (events.get("open") or []) + (events.get("recent") or []):
            names.update(event.get("rooms") or [])
        return {str(n).lower() for n in names if n and len(str(n)) > 2}

    def layer_of(self, issue: str) -> str | None:
        return next((x["key"] for x in self.layers if x.get("issue") == issue), None)

    def open_issue(self) -> str | None:
        """The first issue with something still open: asked of the house, or for a community, which is asked
        nothing, an open event or alert."""
        events = self.events.get("open") or []
        for key in self.order:
            issue = self.issues[key]
            if issue.get("asking"):
                return key
            if self.kind == "community" and (any(e.get("issue") == key for e in events)
                                             or any(a.get("current") for a in issue.get("open_asks") or [])):
                return key
        return None

    def over_now(self) -> tuple[str, str] | None:
        """The first issue whose value outside is over its line as the report is written, and whose value that is:
        this node's own sensors before the stations around."""
        for key in self.order:
            issue = self.issues[key]
            line = (issue.get("line") or {}).get("value")
            if issue.get("state") in (None, "none", "context") or line is None:
                continue
            stack = issue.get("stack") or {}
            for near in ("yard", "ring"):
                value = (stack.get(near) or {}).get("value")
                if value is not None and value > line:
                    return key, near
        return None

    def do(self) -> dict:
        """The node's own action for what it is asking, the most serious first. /issues says only when a thing was
        asked, so the words come from the event. An open alert has none, and the report says something is open."""
        names = set() if self.rooms else self.private_names()
        for event in self.events.get("open") or []:
            key = event.get("issue")
            said = " ".join(str((event.get("action") or {}).get("text") or "").split())
            if not event.get("asking") or not said or key not in self.issues:
                continue
            # Without the rooms, an action raised on a room, or one that names a room or a sensor, stays in the house.
            if not self.rooms and (event.get("rooms") or self.issues[key].get("headline") == "room"
                                   or any(n in said.lower() for n in names)):
                continue
            self.figures.cover([said], self.name_of(self.issues[key]), self.stamp)
            return {"text": said, "layer": self.layer_of(key)}
        key = self.open_issue()
        if key is not None:
            return {"text": self.say("still_open"), "layer": self.layer_of(key)}
        over = self.over_now()
        if over is not None:
            key, near = over
            said = self.say("over_now", name=self.name_of(self.issues[key]), where=self.say("where_" + near))
            layer = self.layer_of(key)
            return {"text": said + " " + self.say("over_more") if layer else said, "layer": layer}
        quiet = len(self.quiet())
        if quiet == 1:
            return {"text": self.say("quiet_one"), "layer": None}
        if quiet:
            self.figures.add(self.say("quiet_figure"), quiet, "", self.stamp)
            return {"text": self.say("quiet_many", n=quiet), "layer": None}
        return {"text": self.say("nothing"), "layer": None}

    def ask(self) -> dict | None:
        if self.kind != "home":
            return None
        held = int((self.doc.get("where") or {}).get("cells") or 0)
        layer = next((x["key"] for x in self.layers if x.get("issue") == "air"), None)
        return {"text": self.say("ask_held" if held >= 7 else "ask_open"), "layer": layer}

    def figure_of(self, layer: dict, issue: dict | None) -> tuple[dict | None, list[str], str | None]:
        """The layer's figure, its lines and the trend a suggestion is chosen by."""
        theirs = layer.get("figure")
        lines = [_loc(x, self.lang) for x in layer.get("lines") or []]
        figure = None
        if theirs:
            figure = {"value": theirs["value"], "unit": theirs.get("unit") or "", "dp": theirs.get("dp") or 0,
                      "model": bool(theirs.get("model")), "label": _loc(theirs.get("label"), self.lang)}
        trend = TRENDS.get((issue or {}).get("trend"))
        if issue and not self.rooms:
            # The reading's title and tagline can speak of the house, and so can its trend.
            if issue.get("headline") == "room":
                distance = self.distance(issue)
                value = ((issue.get("stack") or {}).get(distance) or {}).get("value") if distance else None
                figure = None if value is None else {
                    "value": value, "unit": issue.get("unit") or "", "dp": issue.get("dp") or 0,
                    "model": ((issue["stack"][distance]).get("provenance") == "model"),
                    "label": LABEL_WORDS[self.lang][distance]}
                lines, trend = [], None
        if figure and self.kind == "community" and theirs and figure["label"] == LABEL_WORDS[self.lang].get("room"):
            figure["label"] = LABEL_WORDS[self.lang]["yard"]
        return figure, lines, trend

    def layer(self, layer: dict) -> dict:
        key = layer["key"]
        issue = self.issues.get(layer.get("issue"))
        figure, lines, trend = self.figure_of(layer, issue)
        name = _loc(layer.get("name"), self.lang) or key
        time = dict(layer.get("time") or {})
        time["word"] = _loc(time.get("word"), self.lang) or None
        for when in ("at", "from", "to", "due"):
            if isinstance(time.get(when), str):
                time[when] = _seconds(time[when])
        at = time.get("at") or ""
        state = layer.get("state") or "absent"
        verdict = dict(layer.get("usable") or {})
        if verdict.get("word") in ("usable", "with_care", "not_yet"):
            verdict["said"] = self.say("usable_" + verdict["word"])
        sentences = could.merged(key, layer.get("could") or [], self.kept)
        chosen = could.choose(sentences, figure["value"] if figure else None, self.now.astimezone(self.zone).hour, trend)
        idea = None
        if chosen:
            idea = {"id": chosen["id"], "text": _loc(chosen["say"], self.lang), "read": could.is_read(key, chosen, self.kept)}
        reason = _loc(layer.get("reason"), self.lang) or None
        if not idea and not reason:
            reason = self.say("no_suggestion")
        line = " ".join(_ended(x) for x in lines if x)
        if figure:
            self.figures.add(f"{name}, {figure['label']}" if figure["label"] else name,
                             _num(figure["value"], figure["dp"]), figure["unit"], at, state, figure["model"])
        self.figures.cover([name, line, reason or "", (idea or {}).get("text", "")], name, at, state,
                           bool(figure and figure["model"]))
        drawing = dict(layer.get("drawing") or {})
        drawing.pop("href", None)
        return {"key": key, "name": name, "colour": layer.get("colour"), "state": state, "time": time, "usable": verdict, "figure": figure,
                "line": line, "reason": reason, "could": idea, "drawing": drawing}

    def around(self) -> list[dict]:
        have = {x["key"] for x in self.layers}
        said = reading.rules(self.doc, have=have, least=6, lang=self.lang)["sections"]
        out = [{"id": "behaviour" if s["id"] == "system" else s["id"], "title": s["heading"], "text": list(s["lines"])}
               for s in said]
        self.held_facts()
        for part in out:
            self.figures.cover(part["text"], part["title"], str(self.doc.get("at") or ""), "held")
        metrics = (self.doc.get("area") or {}).get("metrics") or {}
        if self.kind == "community" and metrics:
            behaviour = next(p for p in out if p["id"] == "behaviour")
            for key, issue in ((k, self.issues[k]) for k in self.order):
                total = metrics.get((issue.get("line") or {}).get("metric") or issue.get("metric"))
                if not total or total.get("latest") is None or total.get("mean_24h") is None:
                    continue
                name, unit, dp = self.name_of(issue), issue.get("unit") or "", issue.get("dp") or 0
                latest, mean = _num(total["latest"], dp), _num(total["mean_24h"], dp)
                at = str(total.get("latest_at") or self.stamp)
                self.figures.add(self.say("area_latest", name=name), latest, unit, at)
                self.figures.add(self.say("area_mean", name=name), mean, unit, at)
                behaviour["text"].append(self.say("area_line", name=name, latest=_with_unit(latest, dp, unit),
                                                  mean=_with_unit(mean, dp, unit)))
        return out

    def held_facts(self) -> None:
        """The figures the reading of the place rests on, as it writes them, each with the day it is from."""
        today = self.now.astimezone(self.zone).date()
        for key, fact in (self.doc.get("facts") or {}).items():
            if not fact or reading.FORM.get(key) in (None, "s"):
                continue
            text = reading.say(key, fact["v"])
            numbers = _numbers(text)
            if not numbers:
                continue
            day = str(fact.get("at") or "")
            try:
                old = (today - datetime.fromisoformat(day).date()).days > OLD_DAYS
            except ValueError:
                old = False
            value = -numbers[0] if fact["v"] < 0 else numbers[0]
            self.figures.add(FACTS[key][self.lang], value, FACTS[key]["unit"], day, "old" if old else "held")

    def hours(self) -> list[dict]:
        out = []
        for key in self.order:
            issue = self.issues[key]
            if (issue.get("line") or {}).get("value") is None:
                continue
            where, values = self.series(issue, *(("room", "yard", "ring") if self.rooms else ("yard", "ring")))
            if not values:
                continue
            dp, unit, name = issue.get("dp") or 0, issue.get("unit") or "", self.name_of(issue)
            values = [None if v is None else _num(v, dp) for v in values[-24:]]
            hours = [_moment(b) for b in (issue.get("buckets") or [])[-24:]]
            if len(hours) != len(values):
                hours = [None] * len(values)
            for v, at in zip(values, hours):
                if v is None:
                    continue
                if at:
                    self.figures.add(self.say("hour_figure", name=name, at=_clock(at, self.zone)), v, unit, at.isoformat())
                else:
                    self.figures.add(self.say("hour_unknown_figure", name=name), v, unit, self.stamp)
            out.append({"key": key, "title": f"{name} · {LABEL_WORDS[self.lang][where]}", "unit": unit, "values": values})
        return out or [{"key": "none", "title": self.say("h_hours"), "unit": "", "values": [],
                        "reason": self.say("h_hours_none")}]

    def ideas(self) -> list[dict]:
        have = {x["key"] for x in self.layers}
        out = []
        for idea in could.ideas_from(self.doc, have):
            said = {"title": _loc(idea["title"], self.lang), "why": _loc(idea["why"], self.lang),
                    "first_step": _loc(idea["first_step"], self.lang)}
            if TYPED.search(said["first_step"]):
                said["first_step"] = self.say("first_step_who")
            self.figures.cover(said.values(), said["title"], str(self.doc.get("at") or ""), "held")
            out.append({**said, "layer": idea["layer"], "read": bool(could.idea_read(idea, self.kept))})
        return out

    def printed(self, x):
        """Every sentence still holding a command, said without it. A printed page is read away from the machine, and
        what has to be typed is for whoever keeps it."""
        if isinstance(x, dict):
            return {k: self.printed(v) for k, v in x.items()}
        if isinstance(x, list):
            return [self.printed(v) for v in x]
        if not isinstance(x, str) or not TYPED.search(x):
            return x
        head, colon, _ = x.partition(":")
        said = head if colon and len(head.split()) > 3 and not TYPED.search(head) else self.say("not_here")
        return f"{_ended(said)} {self.say('who_can')}"

    def missing(self) -> list[str]:
        blind = reading.rules(self.doc, have={x["key"] for x in self.layers}, least=6, lang=self.lang)["blind"]
        out, typed = [], False
        for gap in blind:
            how = str(gap.get("command") or "").rstrip(".")
            said = self.say("missing", what=gap["what"])
            if TYPED.search(how):               # a printed page carries no command: it is for whoever keeps the machine
                typed, how = True, ""
            out.append(f"{said} {self.say('missing_how', how=how)}" if how else said)
        if typed:
            out.append(self.say("missing_who"))
        self.figures.cover(out, self.say("h_missing"), str(self.doc.get("at") or ""), "held")
        return out

    def credits(self, layers: list[dict]) -> list[str]:
        out = [str(x) for x in self.doc.get("credits") or []]
        with_figure = {x["key"] for x in layers if x["figure"]}
        out += [str((x.get("licence") or {}).get("credit") or "") for x in self.layers if x["key"] in with_figure]
        out += [str(c.get("credit") or "") for c in self.cuts.values()]
        return once(out)

    # ------------------------------------------------------------ the report
    def report(self) -> dict:
        where = self.where()
        now = self.current()
        last24 = self.last_day()
        do, ask = self.do(), self.ask()
        layers = [self.layer(x) for x in self.layers]
        around = self.around()
        hours = self.hours()
        ideas = self.ideas()
        missing = self.missing()
        shown = [x["could"] for x in layers if x["could"]] + ideas
        unread = sum(1 for x in shown if not x["read"])
        unread_text = None
        if unread:
            unread_text = self.say("unread_all" if unread == len(shown) else "unread_some")
        out = {"schema": "report-v1", "kind": self.kind, "lang": self.lang, "rooms": self.rooms,
               "written_at": self.stamp, "tz": self.tz, "title": self.title(), "where": where, "now": now,
               "last24": last24, "do": do, "ask": ask, "layers": layers, "around": around, "hours": hours,
               "ideas": ideas, "missing": missing, "figures": self.figures.rows, "credits": self.credits(layers),
               "unread": unread, "unread_text": unread_text}
        out = self.printed(out)
        out["text"] = plain(out)
        return out


def write(kind: str, lang: str, rooms: bool, layers: dict, issues: dict, doc: dict, cuts: dict, kept: dict,
          now: datetime) -> dict:
    """The report, from what the node has read. Pure: nothing is fetched, stored or sent, and no argument is changed.

    `kind` is "home" or "community", `rooms` counts only in a house. `layers` is the answer of /layers with each
    layer's `could` set to the sentences its pack declares, `issues` the answer of /issues, `doc` the reading's facts
    with `where.cells`, `credits` and, for a community, `area`; `cuts` the shapes of the place by name."""
    return _Writer(kind, lang, rooms, layers, copy.copy(issues), doc, cuts, kept, now).report()


def plain(report: dict) -> str:
    """The whole report as text, from the same strings a page shows."""
    lang = report["lang"]
    out: list[str] = []

    def part(name: str, lines) -> None:
        out.append("")
        out.append(heading(name, lang))
        out.extend(x for x in lines if x)

    part("title", [report["title"], report["unread_text"]])
    part("where", report["where"]["text"])
    part("now", report["now"] + report["last24"])
    part("do", [report["do"]["text"], (report["ask"] or {}).get("text")])
    layers = []
    for x in report["layers"]:
        figure = x["figure"]
        said = f"{figure['label']}: {_with_unit(figure['value'], figure['dp'], figure['unit'])}" if figure else ""
        layers.append(" · ".join(s for s in (x["name"], said, x["time"].get("word")) if s))
        layers.extend("  " + s for s in (x["line"], x["reason"], (x["could"] or {}).get("text")) if s)
    part("layers", layers)
    part("around", [s for p in report["around"] for s in [p["title"], *("  " + t for t in p["text"])]])
    part("hours", [x["reason"] if not x["values"] else _say(
        "hours_row", lang, title=x["title"], unit=x["unit"],
        values=" ".join("-" if v is None else f"{v:g}" for v in x["values"])) for x in report["hours"]])
    part("ideas", [s for x in report["ideas"] for s in (x["title"], "  " + x["why"], "  " + x["first_step"])])
    part("missing", report["missing"])
    rows = []
    for f in report["figures"]:
        rows.append(f"{f['name']}: {f['value']:g}{' ' + f['unit'] if f['unit'] else ''}")
    part("figures", rows + report["credits"])
    return "\n".join(out).strip() + "\n"


# ---------------------------------------------------------------- POST /report/write
# The household's alone at every SHARE_LEVEL: on no share list in app/auth.py, and its own token check.
router = APIRouter()


def _household(request: Request, authorization: str = Header("")):
    from auth import ACT_TOKEN, _bearer_ok, _is_local  # noqa: PLC0415
    if not (_is_local(request) or _bearer_ok(authorization, os.getenv("ADMIN_TOKEN", "").strip(), ACT_TOKEN())):
        raise HTTPException(401, "The report needs the household's token.")


def _cuts(con, cur, held: set[str]) -> dict:
    """The shapes of the place cut to the cells held, on a node that has the module that cuts them. A shape that
    cannot be cut is left out, and the report goes on without it."""
    try:
        import frame  # noqa: PLC0415
    except ImportError:
        return {}
    import settings  # noqa: PLC0415
    if not held:
        return {}
    out = {}
    try:
        home = (float(settings.get("NODE_LAT", 0) or 0), float(settings.get("NODE_LON", 0) or 0))
        fr = frame.frame(home, sorted(held))
    except Exception as e:  # noqa: BLE001
        log.warning("report: the place could not be framed (%s)", type(e).__name__)
        return {}
    for shape in frame.SHAPES:
        try:
            with con.transaction():                       # one shape that fails costs that shape and no other
                got = frame.cut(cur, fr, shape)
        except Exception as e:  # noqa: BLE001
            log.warning("report: the %s of the place could not be cut (%s)", shape, type(e).__name__)
            continue
        if got is not None:
            out[shape] = got
    return out


def _area(cur, held: set[str]) -> dict:
    """What a community's own sensors read over its cells in the last day: outdoor sensors, no private channel."""
    import area  # noqa: PLC0415
    import packs  # noqa: PLC0415
    cur.execute("SELECT sensor_id, kind, custody, lat, lon FROM sensors WHERE custody AND NOT COALESCE(indoor, false)")
    sensors = [dict(r) for r in cur.fetchall()]
    cur.execute(f"{area._READINGS} AND {packs.public_sql('r')}", ([s["sensor_id"] for s in sensors],))
    got = area.own(sensors, [dict(r) for r in cur.fetchall()], held, held)
    got.pop("cells", None)                                # cell ids stay here
    return got


@router.post("/report/write", dependencies=[Depends(_household)])
def report_write(request: Request, body: dict | None = Body(None)):
    """The report of this place, written now from what the node holds. Nothing is sent and no copy is kept.

    Body, every key optional: {"rooms": true, "lang": "en" | "id", "kind": "home" | "community"}. A node writes the
    report of its own kind and no other. Without the rooms nothing is read from an indoor sensor."""
    import layers as layers_mod  # noqa: PLC0415
    import main  # noqa: PLC0415 — main imports the routers
    import packs  # noqa: PLC0415
    import placewords  # noqa: PLC0415
    import settings  # noqa: PLC0415
    from issues.api import nameless, now_in  # noqa: PLC0415

    body = body or {}
    kind = "home" if placewords.is_house() else "community"
    if body.get("kind") not in (None, kind):
        raise HTTPException(409, f"This node writes a {'house' if kind == 'home' else 'community'}'s report, and no other.")
    lang = body.get("lang") or settings.get("ALERT_LOCALE", "en")
    lang = lang if lang in ("en", "id") else "en"
    rooms = kind == "home" and body.get("rooms", True) is True

    manifests = packs.manifests()
    declared = layers_mod.load(manifests)
    # who answered an alert stays out of it, and a report without the rooms can be passed on: it is read the way a
    # stranger reads the page, from the middle of the cell and with the public square's satellite figures
    issues = nameless(now_in(request, lang=lang, indoor=rooms, outward=not rooms))
    found, held = layers_mod.answer(issues, rooms, declared, manifests)
    sentences = {x["key"]: x.get("could") for x in declared}
    for layer in found["layers"]:
        layer["could"] = copy.deepcopy(sentences.get(layer["key"]))

    with main.db() as con, con.transaction(), con.cursor() as cur:
        doc = reading.facts(cur)
        doc["where"] = {"cells": len(held)}
        doc["credits"] = reading.owed(doc, manifests)
    with main.db() as con, con.cursor() as cur:       # apart from the reading: a pack read that failed stays there
        if kind == "community":
            doc["area"] = _area(cur, held)
        cuts = _cuts(con, cur, held)
    return write(kind, lang, rooms, found, issues, doc, cuts, could.load(), datetime.now(timezone.utc))
