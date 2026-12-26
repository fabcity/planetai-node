"""The node's kilometre in small cells: what each one holds, how it stands among the others, and its drawing to take.

The cells are h3 size 9 (small) or 10 (street), every one that touches the circle of PLACE_RADIUS_M round the middle of
the node's own 497 m cell. A cell is known by its number, counted from the middle outwards. No answer holds a cell id
or a coordinate: outlines are metres from that middle, the frame app/frame.py uses.

The figures come from what the place pack keeps. A building counts in the cell its middle falls in, so the cells add
up. Roof, water, road and green are measured by area, in that order where two lie on each other, and what is left is
open. The routes are the household's alone.
"""
from __future__ import annotations

import bisect
import json
import logging
import math
import os
import re
import threading
import time
import types
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse

import cells
import frame
import ground
import packs
import settings

SIZES = {"small": 9, "street": 10}
ROAD_M = 6.0                # the ground a road takes, side to side; footways and tracks take none
HALF = 50                   # a cell this much inside the circle, in percent, is ranked
KEPT_S = 600
SHARES = ("roof", "green", "road", "water", "open")


def _words(en: str, id_: str, es: str) -> dict:
    return {"en": en, "id": id_, "es": es}


KINDS = {
    "outside": _words("Mostly outside the circle", "Sebagian besar di luar lingkaran", "Casi toda fuera del círculo"),
    "part": _words("Part of it is not fetched yet", "Sebagian belum diambil datanya", "Falta traer una parte"),
    "water": _words("Mostly water", "Sebagian besar air", "Casi todo agua"),
    "built": _words("Close-built", "Bangunan rapat", "Muy construida"),
    "houses": _words("Houses among green", "Rumah di antara pepohonan", "Casas entre verde"),
    "mixed": _words("Houses and open ground", "Rumah dan lahan terbuka", "Casas y terreno abierto"),
    "green": _words("Mostly green", "Sebagian besar hijau", "Casi todo verde"),
    "open": _words("Open or unmapped ground", "Lahan terbuka atau belum dipetakan", "Terreno abierto o sin mapear"),
}
# what the place pack calls a use, and what the answer calls its group
CATEGORIES = {"food": "eating", "market": "market", "retail": "shops", "education": "school", "health": "health",
              "worship": "worship", "services": "services", "lodging": "staying", "other": "other"}
GROUPS = {
    "eating": _words("Eating", "Tempat makan", "Comer"),
    "market": _words("Markets", "Pasar", "Mercados"),
    "shops": _words("Shops", "Toko", "Tiendas"),
    "school": _words("Schools", "Sekolah", "Escuelas"),
    "health": _words("Health", "Kesehatan", "Salud"),
    "worship": _words("Worship", "Tempat ibadah", "Culto"),
    "services": _words("Services", "Layanan", "Servicios"),
    "staying": _words("Staying", "Penginapan", "Alojamiento"),
    "other": _words("Other places", "Tempat lain", "Otros lugares"),
}
# one of a group, for saying the map has none
ONE = {
    "eating": _words("place to eat", "tempat makan", "sitio para comer"),
    "market": _words("market", "pasar", "mercado"),
    "shops": _words("shop", "toko", "tienda"),
    "school": _words("school", "sekolah", "escuela"),
    "health": _words("clinic", "klinik", "consultorio"),
    "worship": _words("place of worship", "tempat ibadah", "lugar de culto"),
    "services": _words("office or service", "kantor atau layanan", "oficina o servicio"),
    "staying": _words("place to stay", "penginapan", "alojamiento"),
}

_SHAPES = """
WITH cell AS MATERIALIZED (SELECT n, ST_GeomFromText(w) AS g FROM unnest(%(cells)s::text[]) WITH ORDINALITY u(w, n)),
shape AS MATERIALIZED (SELECT k, ST_MakeValid(ST_GeomFromText(w)) AS g FROM unnest(%(kinds)s::text[], %(shapes)s::text[]) u(k, w)),
roof AS MATERIALIZED (SELECT g FROM shape WHERE k = 'roof'),
water AS MATERIALIZED (
  SELECT coalesce(ST_Difference(w.g, coalesce((SELECT ST_Union(r.g) FROM roof r WHERE r.g && w.g), 'POLYGON EMPTY'::geometry)),
                  'POLYGON EMPTY'::geometry) AS g
  FROM (SELECT coalesce(ST_Union(g), 'POLYGON EMPTY'::geometry) AS g FROM shape WHERE k = 'water') w),
road AS MATERIALIZED (
  SELECT ST_Difference(ST_Difference(b.g, coalesce((SELECT ST_Union(r.g) FROM roof r WHERE r.g && b.g), 'POLYGON EMPTY'::geometry)),
                       water.g) AS g
  FROM (SELECT coalesce(ST_Buffer(ST_Union(g), %(half)s, 'endcap=flat'), 'POLYGON EMPTY'::geometry) AS g
        FROM shape WHERE k = 'road') b, water),
green AS MATERIALIZED (
  SELECT ST_Difference(ST_Difference(ST_Difference(x.g,
           coalesce((SELECT ST_Union(r.g) FROM roof r WHERE r.g && x.g), 'POLYGON EMPTY'::geometry)), water.g), road.g) AS g
  FROM (SELECT coalesce(ST_Union(g), 'POLYGON EMPTY'::geometry) AS g FROM shape WHERE k = 'green') x, water, road)
SELECT c.n, ST_Area(c.g) AS area,
       ST_Area(ST_Intersection(c.g, ST_Buffer(ST_MakePoint(0, 0), %(radius)s, 64))) AS inside,
       (SELECT coalesce(sum(ST_Area(ST_Intersection(r.g, c.g))), 0) FROM roof r WHERE r.g && c.g) AS roof,
       ST_Area(ST_Intersection(green.g, c.g)) AS green,
       ST_Area(ST_Intersection(road.g, c.g)) AS road,
       ST_Area(ST_Intersection(water.g, c.g)) AS water,
       (SELECT coalesce(sum(ST_Length(ST_Intersection(s.g, c.g))), 0) FROM shape s WHERE s.k = 'road' AND s.g && c.g) AS road_m,
       (SELECT coalesce(sum(ST_Length(ST_Intersection(s.g, c.g))), 0) FROM shape s WHERE s.k = 'path' AND s.g && c.g) AS path_m
FROM cell c, water, road, green ORDER BY c.n
"""


# ---------------------------------------------------------------- which cells
def touching(mid: tuple, radius_m: int, res: int) -> list[str]:
    """Every cell of size `res` that touches the circle round `mid` (lat, lon), from the middle outwards. The h3 ids are
    for the node's own use: what is sent is each one's place in this list."""
    import h3
    first = h3.latlng_to_cell(*mid, res)
    raw = ground._projector(*mid)

    def metres(lat, lon):
        x, y = raw(lon, lat)
        return x * frame.EARTH_M, y * frame.EARTH_M

    def near(cell):
        ring = [metres(*p) for p in h3.cell_to_boundary(cell)]
        least, odd = math.inf, False
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            dx, dy = x2 - x1, y2 - y1
            t = max(0.0, min(1.0, -(x1 * dx + y1 * dy) / ((dx * dx + dy * dy) or 1)))
            least = min(least, math.hypot(x1 + t * dx, y1 + t * dy))
            if (y1 > 0) != (y2 > 0) and 0 < x1 - dx * y1 / dy:
                odd = not odd
        return 0.0 if odd else least

    k = int(radius_m / h3.average_hexagon_edge_length(res, unit="m")) + 3
    held = [c for c in h3.grid_disk(first, k) if near(c) <= radius_m]

    def place(cell):
        x, y = metres(*h3.cell_to_latlng(cell))
        return round(math.hypot(x, y)), math.atan2(x, y)

    return sorted(held, key=place)


# ---------------------------------------------------------------- what each holds
def hundred(parts: list) -> list[int]:
    """Whole numbers in the proportions of `parts` that add up to 100: the largest remainders get the last ones."""
    total = sum(parts) or 1
    exact = [100 * p / total for p in parts]
    out = [int(v) for v in exact]
    for i in sorted(range(len(out)), key=lambda i: (out[i] - exact[i], i))[:100 - sum(out)]:
        out[i] += 1
    return out


def kind(row: dict) -> str:
    """One word for a cell, a key of KINDS."""
    share = row["share"]
    if row["inside"] < HALF:
        return "outside"
    if not row.get("held", True):
        return "part"
    if share["water"] >= 40:
        return "water"
    if share["roof"] >= 35:
        return "built"
    if share["roof"] >= 10:
        return "houses" if share["green"] >= 30 else "mixed"
    return "green" if share["green"] >= 50 else "open"


def rank(rows: list[dict]) -> dict[str, list]:
    """Give every row `less`: how many of the other ranked cells have less than it. A cell is ranked when at least half
    of it is inside the circle and the node holds it in whole; the others get None. Returns, for each figure, what the
    ranked cells hold from least to most, so that a row's `less` is also its place in that line."""
    figures = {"map": lambda r: r["map"], "only_satellite": lambda r: r["only_satellite"], "road_m": lambda r: r["road_m"],
               "path_m": lambda r: r["path_m"], "names": lambda r: len(r["names"]),
               "roof": lambda r: r["share"]["roof"], "green": lambda r: r["share"]["green"]}
    if any(r["only_satellite"] is None for r in rows):          # no satellite count: nothing to line up
        del figures["only_satellite"]
    ranked = [r for r in rows if r["inside"] >= HALF and r.get("held", True)]
    sorted_ = {k: sorted(of(r) for r in ranked) for k, of in figures.items()}
    for row in rows:
        row["less"] = None
    for row in ranked:
        row["less"] = {k: bisect.bisect_left(sorted_[k], of(row)) for k, of in figures.items()}
    return sorted_


def tally(rows: list[dict]) -> list[dict]:
    """How many cells are of each kind, in the order of KINDS; a kind no cell is of is left out."""
    keys = [r["kind"]["key"] for r in rows]
    return [{"key": k, **words, "n": keys.count(k)} for k, words in KINDS.items() if k in keys]


def _lines(geometry: dict):
    """The line strings of a GeoJSON line."""
    if geometry["type"] == "LineString":
        yield geometry["coordinates"]
    elif geometry["type"] == "MultiLineString":
        yield from geometry["coordinates"]


def _polygons(geometry: dict):
    if geometry["type"] == "Polygon":
        yield geometry["coordinates"]
    elif geometry["type"] == "MultiPolygon":
        yield from geometry["coordinates"]


def _middle(geometry: dict) -> tuple[float, float]:
    """(lon, lat) of the middle of a shape: a polygon's centre of area (its largest part), else the mean of its points."""
    rings = [p[0] for p in _polygons(geometry) if p and len(p[0]) > 3]
    if not rings:
        flat = geometry["coordinates"]
        while isinstance(flat[0][0] if isinstance(flat[0], list) else None, list):
            flat = [p for part in flat for p in part]
        points = flat if isinstance(flat[0], list) else [flat]
        return sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)

    def centre(ring):
        x0, y0 = ring[0]
        area = sx = sy = 0.0
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            x1, y1, x2, y2 = x1 - x0, y1 - y0, x2 - x0, y2 - y0
            w = x1 * y2 - x2 * y1
            area, sx, sy = area + w, sx + (x1 + x2) * w, sy + (y1 + y2) * w
        if not area:
            return 0.0, (x0, y0)
        return abs(area), (x0 + sx / (3 * area), y0 + sy / (3 * area))

    return max(centre(r) for r in rings)[1]


def _map(cur, fr) -> list[dict]:
    """What is on the map over the frame: each thing once, as the newest fetch has it."""
    tables = [t for t in frame.MAP_TABLES if frame._filled(cur, t)]
    if not tables:
        return []
    rows = " UNION ALL ".join(
        f"SELECT osm_type, osm_id, kind, category, name, tags, geom, fetched_at FROM {t} "
        "WHERE geom && ST_Expand(ST_SetSRID(ST_GeomFromGeoJSON(%(frame)s), 4326), 0.003)" for t in tables)
    cur.execute("SELECT DISTINCT ON (osm_type, osm_id) kind, category, name, tags, ST_AsGeoJSON(geom, 9) AS g "
                f"FROM ({rows}) a ORDER BY osm_type, osm_id, fetched_at DESC", {"frame": fr.geojson})
    return [r | {"g": json.loads(r["g"]), "tags": r["tags"] or {}} for r in cur.fetchall()]


def _satellite(cur, fr) -> tuple[list, list] | None:
    """The satellite's buildings over the frame, and those of them the map lacks. None with no satellite count."""
    tables = [t for t in frame.SEEN_TABLES if frame._filled(cur, t)]
    if not tables:
        return None
    every = frame._footprints(cur, fr, tables)
    lacking = frame.SATELLITE + "".join(frame.UNMAPPED.format(table=t, newest="")
                                        for t in frame.MAP_TABLES if frame._exists(cur, t))
    cur.execute(f"SELECT ST_AsGeoJSON(geom, 9) AS g FROM ({lacking}) x", {"footprints": every})
    return [json.loads(g) for g in every], [json.loads(r["g"]) for r in cur.fetchall()]


def _held(cur, ids: list[str]) -> list[bool]:
    """For each cell, whether what the node fetched reaches all of it: the circle round the node, or the fetch of the
    497 m cell it lies in."""
    import h3
    parents = sorted({h3.cell_to_parent(c, 8) for c in ids})
    own = frame._fetched(cur, types.SimpleNamespace(cells=parents))
    run = None
    if frame._exists(cur, "place_runs"):
        cur.execute("SELECT lat, lon, radius_m FROM place_runs ORDER BY run_at DESC LIMIT 1")
        run = cur.fetchone()

    def reached(cell):
        if not run or run["lat"] is None or run["lon"] is None:
            return False
        return max(h3.great_circle_distance((run["lat"], run["lon"]), p, unit="m")
                   for p in h3.cell_to_boundary(cell)) <= run["radius_m"] * frame.FETCH_REACH

    return [h3.cell_to_parent(c, 8) in own or reached(c) for c in ids]


def facts(cur, ids: list[str], mid: tuple, radius_m: int) -> list[dict]:
    """A row for each cell of `ids`, in that order and numbered from 1. `mid` is the middle of the node's 497 m cell."""
    import h3
    fr = frame.frame(mid, ids)
    res = h3.get_resolution(ids[0])
    rings = [[(lng, lat) for lng, lat in ground._ring(c)] for c in ids]
    at = {c: i for i, c in enumerate(ids)}
    road_exclude = packs.module("place", on_only=False).ROAD_EXCLUDE
    seen = _satellite(cur, fr)
    rows = [{"n": i + 1, "outline": [fr.point(*p) for p in ring + ring[:1]], "map": 0,
             "satellite": None if seen is None else 0, "only_satellite": None if seen is None else 0, "names": []}
            for i, ring in enumerate(rings)]

    def count(geometry: dict, key: str) -> dict | None:
        lng, lat = _middle(geometry)
        i = at.get(h3.latlng_to_cell(lat, lng, res))
        if i is None:
            return None
        if key:
            rows[i][key] += 1
        return rows[i]

    def text(points: list) -> str:
        return ",".join(f"{x:.2f} {y:.2f}" for x, y in (fr.metres(*p) for p in points))

    kinds, shapes = [], []

    def area(k: str, geometry: dict):
        for polygon in _polygons(geometry):
            kinds.append(k)
            shapes.append(f"POLYGON({','.join(f'({text(r)})' for r in polygon if len(r) > 3)})")

    for thing in _map(cur, fr):
        what, geometry, tags = thing["kind"], thing["g"], thing["tags"]
        if what == "building":
            count(geometry, "map")
            area("roof", geometry)
        elif what == "green":
            area("green", geometry)
        elif what == "road":
            k = "path" if tags.get("highway") in road_exclude else "road"
            for points in _lines(geometry):
                kinds.append(k)
                shapes.append(f"LINESTRING({text(points)})")
        if tags.get("natural") == "water":
            area("water", geometry)
        # a named place: every point of interest, and a building that says what it is used for
        group = CATEGORIES.get(thing["category"] or "other", "other")
        if thing["name"] and (what == "poi" or (what != "road" and group != "other")):
            row = count(geometry, "")
            if row is not None:
                row["names"].append({"name": thing["name"], "group": group})
    if seen is not None:
        for geometry in seen[0]:
            count(geometry, "satellite")
        for geometry in seen[1]:
            count(geometry, "only_satellite")
            area("roof", geometry)

    cur.execute(_SHAPES, {"cells": [f"POLYGON(({text(r + r[:1])}))" for r in rings], "kinds": kinds, "shapes": shapes,
                          "half": ROAD_M / 2, "radius": radius_m})
    for row, got, held in zip(rows, cur.fetchall(), _held(cur, ids)):
        taken = [got[k] for k in ("roof", "green", "road", "water")]
        row.update(inside=round(100 * got["inside"] / got["area"]), road_m=round(got["road_m"]),
                   path_m=round(got["path_m"]), held=held,
                   share=dict(zip(SHARES, hundred(taken + [max(0.0, got["area"] - sum(taken))]))))
        row["names"].sort(key=lambda n: (list(GROUPS).index(n["group"]), n["name"]))
    return rows


def _has(cur, fr, ids: list[str]) -> set[str]:
    """The groups with at least one place in the cells, named or not."""
    import h3
    held, res = set(ids), h3.get_resolution(ids[0])

    def inside(geometry):
        lng, lat = _middle(geometry)
        return h3.latlng_to_cell(lat, lng, res) in held

    return {CATEGORIES.get(t["category"], "other") for t in _map(cur, fr)
            if t["kind"] != "road" and t["category"] and inside(t["g"])}


def _stamp(cur) -> tuple:
    """What changes when the map or the satellite is fetched again, and each one's date."""
    out = []
    for table in (*frame.MAP_TABLES, *frame.SEEN_TABLES):
        if frame._exists(cur, table):
            cur.execute(f"SELECT count(*) AS n, max(fetched_at) AS at FROM {table}")
            got = cur.fetchone()
            out.append((table, got["n"], got["at"]))
    if frame._exists(cur, "place_runs"):
        cur.execute("SELECT run_at, radius_m, lat, lon FROM place_runs ORDER BY run_at DESC LIMIT 1")
        out.append(("place_runs", *((cur.fetchone() or {}).values())))
    return tuple(out)


def _date(stamp: tuple, tables: tuple) -> str | None:
    at = [row[2] for row in stamp if row[0] in tables and row[2] is not None]
    return max(at).date().isoformat() if at else None


def _radius() -> int:
    return int(settings.get("PLACE_RADIUS_M", "1000") or 1000)


def answer(cur, home: tuple, size: str, radius_m: int, stamp: tuple) -> dict:
    """The whole answer. `home` is the node's point, used to find its cell and nothing else."""
    import h3
    res, mid = SIZES[size], ground.middle(*home)
    out = {"as_of": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cells": size,
           "edge_m": ground._edge_m(h3.latlng_to_cell(*mid, res)),
           "sides": {k: ground._edge_m(h3.latlng_to_cell(*mid, r)) for k, r in SIZES.items()}, "radius_m": radius_m,
           "map_at": _date(stamp, frame.MAP_TABLES), "satellite_at": _date(stamp, frame.SEEN_TABLES),
           "whole": dict.fromkeys(("map", "satellite", "only_satellite", "road_m", "path_m", "mapped_of_hundred")),
           "list": [], "names": [], "empty": [], "kinds": [], "sorted": {}}
    ids = touching(mid, radius_m, res)
    fr = frame.frame(home, ids)
    # a map fetched round another cell, or none at all, is not this kilometre's
    held = frame._fetched(cur, types.SimpleNamespace(cells=[fr.home]))
    held |= set().union(*(frame._covered(cur, fr, t) for t in frame.MAP_TABLES[:1] if frame._filled(cur, t)))
    if fr.across or fr.home not in held:
        return out | {"map_at": None}
    rows = facts(cur, ids, mid, radius_m)
    out["sorted"] = rank(rows)
    for key in list(out["whole"])[:-1]:
        figures = [r[key] for r in rows]
        out["whole"][key] = None if None in figures else sum(figures)
    seen, lacked = out["whole"]["satellite"], out["whole"]["only_satellite"]
    # of every hundred buildings the satellite counts, how many are on the map too
    out["whole"]["mapped_of_hundred"] = round(100 * (seen - lacked) / seen) if seen else None
    order = ("n", "kind", "inside", "outline", "map", "satellite", "only_satellite", "road_m", "path_m", "names",
             "share", "less")
    for row in rows:
        row["kind"] = {"key": kind(row), **KINDS[kind(row)]}
    out["list"] = [{k: row[k] for k in order} for row in rows]
    out["kinds"] = tally(rows)
    for group, word in GROUPS.items():
        places = [{"name": p["name"], "cell": r["n"]} for r in rows for p in r["names"] if p["group"] == group]
        if places:
            out["names"].append({"group": group, "word": word, "n": len(places), "places": places})
    has = _has(cur, fr, ids)
    out["empty"] = [{"group": g, "word": word} for g, word in ONE.items() if g not in has]
    return out


# ---------------------------------------------------------------- read once, kept a while
_KEPT: dict = {}
_LOCK = threading.Lock()


def forget() -> None:
    _KEPT.clear()


def _home() -> tuple[float, float]:
    cells._home()           # says what to do when the node has no place yet
    return float(os.environ["NODE_LAT"]), float(os.environ["NODE_LON"])


def _read(cur, size: str) -> dict:
    home, radius = _home(), _radius()
    stamp = _stamp(cur)
    key, now = (size, radius, home, stamp), time.monotonic()
    with _LOCK:
        kept = _KEPT.get(size)
        if kept and kept[0] == key and now - kept[1] < KEPT_S:
            return kept[2]
        out = answer(cur, home, size, radius, stamp)
        _KEPT[size] = (key, now, out)
    return out


# ---------------------------------------------------------------- the routes, the household's alone
router = APIRouter(dependencies=[Depends(cells._household)], route_class=frame._Alone)
log = logging.getLogger("planetai")
FAILED = "The kilometre could not be read. Try once more, and if it fails again run `planetai doctor`."


def _asked(work):
    """Run `work(cur)`. What fails answers one plain sentence and the log gets the kind of error alone: a database
    error can carry the place in its own text."""
    try:
        with cells._db() as con, con.transaction(), con.cursor() as cur:
            cur.execute("SET LOCAL jit = off")
            return work(cur)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        log.warning("kilometre: %s", type(e).__name__)
        raise HTTPException(503, FAILED) from None


@router.get("/place/kilometre")
def read(size: Literal["small", "street"] = Query("small", alias="cells")):
    """What each small cell of the node's kilometre holds: `cells` is small or street."""
    return JSONResponse(_asked(lambda cur: _read(cur, size)), headers={"Cache-Control": "no-store"})


# ---------------------------------------------------------------- one cell to take
NO_CELL = "There is no such cell. GET /place/kilometre lists the cells and their numbers."
NOTHING = "Nothing the node keeps covers this cell. Run `planetai place fetch`, then try again."
_KEY = re.compile(r"[a-z0-9_-]+")
_ASK = """# {name}
curl -X POST "$NODE_URL/area" \\
  -H "Authorization: Bearer $PLANETAI_TOKEN" \\
  -H "Content-Type: application/json" \\
  -d '{{"cells":["{{cell}}"]}}'"""


def request(pack: str, layer: str) -> str:
    """The call a program would make for a layer in one cell, with `{cell}` where the cell's id goes. `pack` is empty
    for a layer of the node's own. The answer is POST /area's, read over the 497 m cell round the one given."""
    if not (_KEY.fullmatch(layer) and (not pack or _KEY.fullmatch(pack))):
        raise ValueError("A pack and a layer are named by their keys.")
    return _ASK.format(name=f"{pack}/{layer}" if pack else layer)


def _taken(size: str, n: int, shapes: tuple) -> tuple:
    """(cuts, frame, side in metres) for cell `n` alone, numbered as GET /place/kilometre numbers them."""
    def work(cur):
        import h3
        home = _home()
        mid = ground.middle(*home)
        ids = touching(mid, _radius(), SIZES[size])
        if not 1 <= n <= len(ids):
            raise HTTPException(404, NO_CELL)
        fr = frame.frame(home, [ids[n - 1]])
        # a shape the fetch did not reach is left out, and the file says it is not in the drawing
        cuts = [c for c in (frame.cut(cur, fr, shape) for shape in shapes) if c is not None and c.reached != 0]
        if not cuts:
            raise HTTPException(404, NOTHING)
        return cuts, fr, ground._edge_m(h3.latlng_to_cell(*mid, SIZES[size]))
    return _asked(work)


def _cell_id(size: str, n: int) -> str:
    def work(cur):
        ids = touching(ground.middle(*_home()), _radius(), SIZES[size])
        if not 1 <= n <= len(ids):
            raise HTTPException(404, NO_CELL)
        return ids[n - 1]
    return _asked(work)


@router.get("/place/kilometre/{size}/{n}/request")
def cell_request(size: Literal["small", "street"], n: int, layer: str = Query(pattern=f"^{_KEY.pattern}$"),
                 pack: str = Query("", pattern=f"^({_KEY.pattern})?$")):
    """`request()` for one cell, the id filled in. The text names the cell, so it is never kept or logged."""
    text = request(pack, layer).replace("{cell}", _cell_id(size, n))
    return JSONResponse({"text": text}, headers={"Cache-Control": "no-store"})


@router.get("/place/kilometre/{size}/{n}.svg")
def cell_svg(size: Literal["small", "street"], n: int):
    """One small cell as a drawing to save, with a scale bar and the credits."""
    cuts, fr, side = _taken(size, n, frame.SHAPES[:-1])
    return frame._file(f"cell-{n}-{side}m.svg", "image/svg+xml", frame.svg(cuts, fr, bar=True))


@router.get("/place/kilometre/{size}/{n}.png")
def cell_png(size: Literal["small", "street"], n: int):
    """The same drawing as a picture, over the satellite when the node has one."""
    cuts, fr, side = _taken(size, n, frame.SHAPES)
    with frame._ONE:
        return frame._file(f"cell-{n}-{side}m.png", "image/png", frame.png(cuts, fr, bar=True))
