"""Shapes cut to the node's cells before anything is drawn, so that no file made from them holds what lies outside.

The cut is made in the database: what comes back is geometry alone, never a name, a tag or an id. Every number in an
answer is metres from the middle of the node's own cell, east then north, never from the house. Cells held together
are one frame, so a road across two of them is one road, and the empty middle of a ring of cells stays empty.

`cut` answers None when the source is not there or was never fetched (`missing` says what to run), and empty lists
when it was fetched and nothing of it falls in the cells.

`svg` and `png` draw what `cut` answered over the box round the cells, a margin, and under it the sources' credits.
`picture` paints the satellite over that box alone, at one size for every place. None of the three holds anything
outside the cells: the picture's pixels out there are painted over, not masked. For cells on both sides of the 180°
meridian nothing is cut yet.

The node's own page draws on a whole sheet, so a frame made with `half` cuts to a square round the middle of the home
cell in place of the cells. The household reads it on the page and nothing is saved from it: `svg` and `png` refuse it.

The sources carry the house in them. The place pack fetches a circle round it, so a cell takes part only when the
fetch covers it wholly. Up to December 2026 it also stored the satellite's footprints cut along the house's parallel
and meridian, and a node holds those until its next monthly fetch, so the pieces are joined again here.

The routes at the end are the household's alone. A database error or a damaged file can carry the place in its own
text, so what fails answers one plain sentence, and the log gets the kind of error and nothing of what it said.
"""
from __future__ import annotations

import json
import logging
import math
import os
import sqlite3
import threading
from io import BytesIO
from pathlib import Path
from urllib.parse import quote
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from PIL import Image, ImageChops, ImageDraw, ImageFont

import basemap
import cells
import ground
import packs

SHAPES = ("buildings", "green", "roads", "water", "contours", "streams", "picture")
EARTH_M = 6371007.2
HOUSE = 7                # more cells than this is a community: its shapes are thinned
THIN_M = 2.0
FETCH_REACH = 0.98          # what a fetch round a point brings ends up to 1 % and 4 m short of the radius asked
SLACK_M = 2                 # how far past the box round the cells a cut point may round to
SHEET_M = 600               # half the side of the square the node's own page draws on: it holds any one cell whole
PICTURE_PX = 1600           # the longer side of the satellite picture handed out, everywhere
JOIN_DEG = 0.000009      # about 1 m: two pieces of one footprint are no farther apart than this
STRAIGHT_M = 1.0         # a point this close to the line between its neighbours is not a corner
OSM = "© OpenStreetMap contributors (ODbL)"
FOOTPRINTS = "Google Open Buildings (CC BY 4.0)"
NOTE = {"en": "Somebody who knows these streets can still recognise this drawing.",
        "id": "Orang yang mengenal jalan-jalan ini masih bisa mengenali gambar ini.",
        "es": "Quien conoce estas calles todavía puede reconocer este dibujo."}
MISSING = {
    "buildings": "No buildings are kept for the whole of this node's cell yet: run `planetai run place refresh`.",
    "green": "No green areas are kept for the whole of this node's cell yet: run `planetai run place refresh`.",
    "roads": "No roads are kept for the whole of this node's cell yet: run `planetai run place refresh`.",
    "water": "No rivers are kept for this node yet: run `planetai run hydro fetch`.",
    "contours": "No contour lines are drawn for these cells yet: run `planetai run terrain fetch`.",
    "streams": "No streams are drawn for these cells yet: run `planetai run terrain fetch`.",
    "picture": "No satellite picture covers these cells yet: run `planetai run earth-engine basemap`.",
}
for _shape in ("contours", "streams"):
    MISSING[_shape] += (" If that is done, TERRAIN_RADIUS_M may have to be raised to reach the node's cells, and a height"
                        " file of your own needs its licence set in TERRAIN_DEM_LICENCE.")
PARTLY = {"en": "There are shapes for {n} of the {m} cells.",
          "id": "Bentuk hanya tersedia untuk {n} dari {m} sel.",
          "es": "Hay formas para {n} de las {m} celdas."}
# in the words under a drawing, where the shape's own name does not read
CALLED = {"green": "green areas", "contours": "contour lines"}
FAILED = "This drawing could not be made. Try once more, and if it fails again run `planetai doctor`."
# The footprints near the cells, the pieces of one building put together again: the same confidence and touching, the
# hair's gap a cut may leave closed over.
PIECES = """
WITH fr AS (SELECT ST_SetSRID(ST_GeomFromGeoJSON(%(frame)s), 4326) AS f),
held AS ({footprints}),
near AS (SELECT s.confidence, ST_CollectionExtract(ST_MakeValid(s.geom), 3) AS g,
                ST_ClusterDBSCAN(s.geom, %(join)s, 1) OVER (PARTITION BY s.confidence) AS n
         FROM held s)
SELECT ST_AsGeoJSON(CASE WHEN count(*) = 1 THEN ST_Union(g) ELSE
           ST_Buffer(ST_Buffer(ST_Union(g), %(out)s, 'join=mitre'), %(back)s, 'join=mitre') END, 12) AS g
FROM near GROUP BY confidence, n
"""
HELD = "SELECT s.confidence, s.geom FROM {table} s, fr WHERE s.source = 'open_buildings_v3' AND s.geom && ST_Expand(fr.f, 0.01)"
# the place pack keeps the circle round the node in one table and each cell the node covers in another
MAP_TABLES = ("place_features", "place_cell_features")
SEEN_TABLES = ("place_buildings_sat", "place_cell_buildings_sat")
SATELLITE = """SELECT s.geom, 'sat' AS src
               FROM (SELECT ST_Normalize(ST_SetSRID(ST_GeomFromGeoJSON(g), 4326)) AS geom
                     FROM unnest(%(footprints)s::text[]) g) s WHERE true"""
UNMAPPED = """ AND NOT EXISTS (SELECT 1 FROM {table} p
                               WHERE p.kind = 'building' AND ST_DWithin(p.geom, s.geom, 0.00003){newest})"""
# one thing on the map is its type and its id, whichever fetches brought it, and the newest of them says what it is
MAPPED = ("SELECT geom, 'osm' AS src FROM (SELECT DISTINCT ON (osm_type, osm_id) geom, kind FROM ({rows}) a "
          "ORDER BY osm_type, osm_id, fetched_at DESC) m WHERE kind = %(kind)s")
ROWS = "SELECT m.osm_type, m.osm_id, m.kind, m.geom, m.fetched_at FROM {table} m, fr WHERE m.geom && fr.f{newest}"
# a row is stale once any table holds a newer one for the same thing, wherever that newer shape lies
NEWEST = (" AND NOT EXISTS (SELECT 1 FROM {table} q WHERE q.osm_id = {row}.osm_id AND q.osm_type = {row}.osm_type "
          "AND q.fetched_at > {row}.fetched_at)")
GIVEN = "SELECT ST_SetSRID(ST_GeomFromGeoJSON(g), 4326) AS geom, 'file' AS src FROM unnest(%(geoms)s::text[]) g"
# A bad shape is repaired before it is cut, and only what still has an area (or a length) afterwards is kept.
CUT = """
WITH fr AS (SELECT ST_SetSRID(ST_GeomFromGeoJSON(%(frame)s), 4326) AS f),
src AS ({source}),
fixed AS (SELECT src, ST_CollectionExtract(ST_MakeValid(geom), %(type)s) AS g FROM src),
parts AS (SELECT src, (ST_Dump(ST_Intersection({shape}, fr.f))).geom AS part FROM fixed, fr WHERE NOT ST_IsEmpty(g))
"""
LINES = CUT + """
SELECT src, ST_AsGeoJSON(part, 9) AS line FROM parts
WHERE ST_Dimension(part) = 1 AND ST_Length(part::geography) > 1
"""
# One ring to a polygon. A polygon with a hole is sliced into strips by a line through each hole, so the hole becomes
# part of an outer edge and filling a ring never fills it.
POLYGONS = CUT + """,
areas AS (SELECT row_number() OVER () AS n, src, part FROM parts
          WHERE ST_Dimension(part) = 2 AND ST_Area(part::geography) > 1),
edges AS (SELECT n, ST_XMin(part) AS x FROM areas
          UNION SELECT n, ST_XMax(part) FROM areas
          UNION SELECT n, ST_X(ST_PointOnSurface(ST_MakePolygon(ST_InteriorRingN(part, i))))
                FROM areas, generate_series(1, ST_NumInteriorRings(part)) i),
strips AS (SELECT n, x AS west, lead(x) OVER (PARTITION BY n ORDER BY x) AS east FROM edges),
pieces AS (SELECT src, (ST_Dump(ST_Intersection(part,
               ST_MakeEnvelope(west, ST_YMin(part), east, ST_YMax(part), 4326)))).geom AS piece
           FROM areas JOIN strips USING (n) WHERE east IS NOT NULL)
SELECT src, ST_AsGeoJSON(ST_ExteriorRing(piece), 9) AS line FROM pieces
WHERE ST_Dimension(piece) = 2 AND ST_Area(piece::geography) > 1
"""
PAPER, INK = "#F9F5F2", "#171717"
WATER = "#4C7FAE"
# What is drawn, from below: (shape, fill, stroke, the stroke's width, its dashes). Widths and dashes are thousandths
# of the drawing's longer side, so one cell and nineteen print with the same pen.
STYLES = (("green", "#C9D9B4", None, 0, None),
          ("water", None, WATER, 9, None),
          ("contours", None, "#B89C80", 1.4, None),
          ("streams", None, WATER, 2.6, (9, 6)),
          ("roads", None, "#8C847D", 4.5, None),
          ("buildings", "#45403C", None, 0, None))
OVER = {"contours": "#6E4420"}       # over the picture the contours' own colour is that of the ground
OUTLINE = 2.5
BARS = (10, 20, 50, 100, 200, 500)     # the lengths a scale bar can have, in metres
LETTERS = 19             # the words' size, in the same thousandths
FONT = Path(__file__).parent / "static" / "fonts" / "Figtree-VariableFont_wght.ttf"
SHARP = 2                # the PNG is drawn this many times larger, then reduced, for smooth lines
WASH = 0.4               # how far the picture is washed towards the paper, so the lines on it can be read


class Frame:
    """The cells a node holds, ready to cut with. Its repr says how many and nothing of where. With `half` the cut is
    to the square that many metres each way from the middle of the home cell, and `outline` is still the cells."""

    def __init__(self, home: tuple[float, float], cells: list[str], half: int | None = None):
        import h3
        middle = ground.middle(*home)
        self._project = ground._projector(*middle)
        self.home = h3.latlng_to_cell(*middle, 8)
        self.cells = sorted(set(cells))
        self.half = half
        self.outline = [[self.point(lng, lat) for lng, lat in ground._ring(c)] for c in self.cells]
        for ring in self.outline:
            if ring[0] != ring[-1]:
                ring.append(ring[0])
        self.geojson = json.dumps(h3.cells_to_geo(self.cells))
        self.corners = [p for c in self.cells for p in ground._ring(c)]         # of what is cut to, (lng, lat)
        longitudes = [lng for lng, _ in self.corners]
        # Such cells come out of h3 as a shape that goes round the world, and so would a stored line that crosses there.
        self.across = max(longitudes) - min(longitudes) > 180
        xs, ys = zip(*(p for ring in self.outline for p in ring))
        self.box = (min(xs), min(ys), max(xs), max(ys))                         # round what is cut to, in metres
        if half:
            up = math.degrees(half / EARTH_M)
            side = up / math.cos(math.radians(middle[0]))
            self.corners = [(middle[1] + x * side, middle[0] + y * up) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
            self.geojson = json.dumps({"type": "Polygon", "coordinates": [self.corners + self.corners[:1]]})
            self.across = self.across or max(abs(lng) for lng, _ in self.corners) > 180
            self.box = (-half, -half, half, half)

    def metres(self, lng: float, lat: float) -> tuple[float, float]:
        x, y = self._project(lng, lat)
        return x * EARTH_M, y * EARTH_M

    def point(self, lng: float, lat: float) -> list[int]:
        return [round(v) for v in self.metres(lng, lat)]

    def __repr__(self) -> str:
        return f"Frame({len(self.cells)} cell{'' if len(self.cells) == 1 else 's'})"


def frame(home: tuple[float, float], cells: list[str], half: int | None = None) -> Frame:
    """`home` is the node's point, used only to find its cell; `cells` as app/cells.py gives them. `half` is for the
    node's own page alone: the square of SHEET_M, never for anything that is saved."""
    return Frame(home, cells, half)


def missing(shape: str, fr: Frame | None = None) -> str:
    """What to say when `cut` answers None; give the frame it was asked about, when there is one."""
    if fr is not None and fr.across:
        return "The node's cells lie on both sides of the 180° meridian, and nothing can be cut there yet."
    return MISSING[shape]


def inside(fr: Frame, x: float, y: float, slack: float = 1.0) -> bool:
    """Is the point in one of the cells held, or within `slack` metres of its edge (the rounding to a metre)?"""
    for ring in fr.outline:
        odd = False
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            dx, dy = x2 - x1, y2 - y1
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / ((dx * dx + dy * dy) or 1)))
            if math.hypot(x - x1 - t * dx, y - y1 - t * dy) <= slack:
                return True
            if (y1 > y) != (y2 > y) and x < dx * (y - y1) / dy + x1:
                odd = not odd
        if odd:
            return True
    return False


def cut(cur, fr: Frame, shape: str) -> dict | None:
    """One shape of SHAPES, cut to the cells, or to the square when the frame has one: then None also when what the
    node keeps ends inside it. The picture's answer carries its credit and no lines: it is pixels."""
    if fr.across:
        return None
    if shape == "picture":
        kept = _picture(fr)
        return None if kept is None else _answer(fr, shape, [], [], [kept[0]])
    if shape in ("water", "contours", "streams"):
        got = _water(fr) if shape == "water" else _drawn(fr, shape)
        if got is None:
            return None
        geoms, credit = got
        _, lines = _run(cur, fr, LINES, GIVEN, 2, geoms=[json.dumps(g) for g in geoms])
        return _answer(fr, shape, [], lines, [credit])
    # a cell's own fetch ends at its outline, so it fills no square: that is cut from the circle's tables alone
    maps, sats = (MAP_TABLES[:1], SEEN_TABLES[:1]) if fr.half else (MAP_TABLES, SEEN_TABLES)
    mapped = [t for t in maps if _filled(cur, t)]
    seen = [t for t in sats if _filled(cur, t)] if shape == "buildings" else []
    if not (mapped or seen):
        return None
    # a cell is covered when the circle's fetch holds it wholly, or when its own fetch came in whole
    round_node = [t for t in (MAP_TABLES[0], SEEN_TABLES[0]) if t in mapped + seen]
    covered = set.intersection(*(_covered(cur, fr, t) for t in round_node)) if round_node else set()
    if not fr.half:
        covered |= _fetched(cur, fr)
    if fr.home not in covered:
        return None
    cells = None if fr.half else [c for c in fr.cells if c in covered]
    found, shapes, lines = set(), [], shape == "roads"
    if fr.half or cells:
        sources, params = [], {"kind": {"buildings": "building", "roads": "road", "green": "green"}[shape]}
        if mapped:
            newest = "".join(NEWEST.format(table=t, row="m") for t in mapped)
            sources.append(MAPPED.format(rows=" UNION ALL ".join(ROWS.format(table=t, newest=newest) for t in mapped)))
        if seen:
            newest = "".join(NEWEST.format(table=t, row="p") for t in mapped)
            sources.append(SATELLITE + "".join(UNMAPPED.format(table=t, newest=newest) for t in maps if _exists(cur, t)))
            params["footprints"] = _footprints(cur, fr, seen)
        found, shapes = _run(cur, fr, LINES if lines else POLYGONS, " UNION ALL ".join(sources), 2 if lines else 3,
                             cells, **params)
    credits = ([OSM] if mapped else []) + ([FOOTPRINTS] if "sat" in found else [])
    ans = _answer(fr, shape, [] if lines else shapes, shapes if lines else [], credits,
                  None if fr.half else len(cells))
    if not fr.half:
        ans.held_at = [i for i, c in enumerate(fr.cells) if c in covered]
    return ans


class _Cut(dict):
    """An answer. `reached` is how many of the cells have shapes, when not all of them do: beside the answer, for the
    words under a drawing, and not in it."""
    reached: int | None = None
    held_at: list | None = None      # which of the cells those are, as places in the outline's order, and no more


def _answer(fr: Frame, shape: str, polygons: list, lines: list, credits: list[str], reached: int | None = None) -> dict:
    """`reached` is how many of the cells held there are shapes for: fewer than all is said, so that blank ground is
    not read as empty ground."""
    note = dict(NOTE)
    partly = reached is not None and reached < len(fr.cells)
    if partly:
        said = {k: v.format(n=reached, m=len(fr.cells)) for k, v in PARTLY.items()}
        note = {k: f"{v} {said[k]}" for k, v in note.items()}
    ans = _Cut(schema="frame-v0", shape=shape, unit="m", cells=len(fr.cells), outline=fr.outline,
               polygons=polygons, lines=lines, note=note, credit=" · ".join(c for c in credits if c))
    if fr.half:
        ans["half"] = fr.half
    if partly:
        ans.reached = reached
        ans["partly"] = said
    return ans


def _to_fill(fr: Frame) -> float:
    """How many metres a circle has to reach to hold the whole square from any point of the home cell."""
    import h3
    lat, lon, round_cell = ground.centre(*h3.cell_to_latlng(fr.home))
    return max(h3.great_circle_distance((lat, lon), (y, x), unit="m") for x, y in fr.corners) + round_cell


def _covered(cur, fr: Frame, table: str) -> set[str]:
    """The cells the fetch behind `table`'s rows covers wholly, so that the end of its circle is in none of them. The
    home cell when the circle holds it; any other when it would be covered from anywhere in the home cell, so that
    which cells take part does not follow the house. For the square, the home cell alone, and only when the circle
    holds the whole square and would from anywhere in that cell."""
    import h3
    if not _exists(cur, "place_runs"):
        return set()
    # a fetch that found nothing leaves the table empty, and the newest run is then the one behind it
    cur.execute(f"SELECT * FROM place_runs WHERE run_at <= coalesce((SELECT max(fetched_at) FROM {table}), 'infinity') "
                "ORDER BY run_at DESC LIMIT 1")
    run = cur.fetchone()
    if not run or run.get("lat") is None or run.get("lon") is None:
        return set()
    lat, lon, round_cell = ground.centre(*h3.cell_to_latlng(fr.home))

    def farthest(a, points):
        return max(h3.great_circle_distance(a, v, unit="m") for v in points)

    def far(a, cell):
        return farthest(a, h3.cell_to_boundary(cell))

    point, reach = (run["lat"], run["lon"]), run["radius_m"] * FETCH_REACH
    if fr.half:
        held = max(farthest(point, [(y, x) for x, y in fr.corners]), _to_fill(fr)) <= reach
        return {fr.home} if held else set()
    return {c for c in {fr.home, *fr.cells}
            if far(point, c) <= reach and (c == fr.home or far((lat, lon), c) + round_cell <= reach)}


def _fetched(cur, fr: Frame) -> set[str]:
    """The cells whose own map the node holds in whole (node_cells.fetched_at, written by the place pack). It is kept by
    497 m cell, so a smaller cell is asked for through the one it lies in."""
    import h3
    cur.execute("SELECT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = to_regclass('node_cells') AND attname = 'fetched_at') AS ok")
    if not cur.fetchone()["ok"]:
        return set()
    kept = {c: h3.cell_to_parent(c, 8) if h3.get_resolution(c) > 8 else c for c in {*fr.cells, fr.home}}
    cur.execute("SELECT cell FROM node_cells WHERE cell = ANY(%s) AND fetched_at IS NOT NULL", (sorted(set(kept.values())),))
    got = {r["cell"] for r in cur.fetchall()}
    return {c for c, whole in kept.items() if whole in got}


def _footprints(cur, fr: Frame, tables: list[str]) -> list[str]:
    """The satellite's footprints as whole buildings, GeoJSON, with no point left on a wall where a cut was."""
    held = " UNION ".join(HELD.format(table=t) for t in tables)    # UNION: two fetches bring the same footprint once
    cur.execute(PIECES.format(footprints=held), {"frame": fr.geojson, "join": JOIN_DEG, "out": JOIN_DEG / 2, "back": -JOIN_DEG / 2})
    out = []
    for row in cur.fetchall():
        g = json.loads(row["g"])
        for rings in (g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]):
            rings = [_cornered(fr, r) for r in rings if r]
            if rings and len(rings[0]) > 3:
                out.append(json.dumps({"type": "Polygon", "coordinates": [r for r in rings if len(r) > 3]}))
    return out


def _cornered(fr: Frame, ring: list) -> list:
    """The ring with only its corners, the point it starts at judged like any other."""
    pts = [(*fr.metres(*p), p) for p in ring[:-1]]

    def off(i):
        (ax, ay, _), (x, y, _), (bx, by, _) = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / ((dx * dx + dy * dy) or 1)))
        return math.hypot(x - ax - t * dx, y - ay - t * dy)

    while len(pts) > 3:
        i = min(range(len(pts)), key=off)
        if off(i) > STRAIGHT_M:
            break
        del pts[i]
    return [p for _, _, p in pts + pts[:1]]


def _exists(cur, table: str) -> bool:
    """Asked first: a query on a missing table would leave the caller's transaction aborted."""
    cur.execute("SELECT to_regclass(%s) IS NOT NULL AS ok", (table,))
    return cur.fetchone()["ok"]


def _filled(cur, table: str) -> bool:
    if not _exists(cur, table):
        return False
    cur.execute(f"SELECT EXISTS (SELECT 1 FROM {table}) AS ok")
    return cur.fetchone()["ok"]


def _run(cur, fr: Frame, sql: str, source: str, kind_of: int, within: list[str] | None = None,
         **params) -> tuple[set[str], list]:
    """(the sources that left something, the rings or lines in metres). `kind_of` is PostGIS's: 2 lines, 3 areas.
    `within` cuts to some of the cells held, not all of them."""
    import h3
    shape = "g"
    if len(fr.cells) > HOUSE and not fr.half:
        shape, params["thin"] = "ST_SimplifyPreserveTopology(g, %(thin)s)", THIN_M / 111320.0
    cut_to = json.dumps(h3.cells_to_geo(within)) if within else fr.geojson
    cur.execute(sql.format(source=source, shape=shape), {"frame": cut_to, "type": kind_of, **params})
    found, out, least = set(), [], 3 if kind_of == 3 else 2
    west, south, east, north = (v + out_by for v, out_by in zip(fr.box, (-SLACK_M, -SLACK_M, SLACK_M, SLACK_M)))
    for row in cur.fetchall():
        line: list = []
        for lng, lat in json.loads(row["line"])["coordinates"]:
            p = fr.point(lng, lat)
            if not (west <= p[0] <= east and south <= p[1] <= north):
                raise ValueError("A shape reaches outside what it was cut to, so nothing of it is handed out.")
            if not line or p != line[-1]:
                line.append(p)
        if len({tuple(p) for p in line}) >= least:      # rounding can fold a small ring or line onto itself
            out.append(_from_least(line) if kind_of == 3 else line)
            found.add(row["src"])
    return found, sorted(out)       # sorted once rounded: the rows come in the order fetched, round the house


def _from_least(ring: list) -> list:
    """A closed ring told one way: anticlockwise, from its least point. Where the database starts it says nothing."""
    pts = ring[:-1]
    if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:])) < 0:
        pts.reverse()
    i = pts.index(min(pts))
    return pts[i:] + pts[:i + 1]


def _water(fr: Frame) -> tuple[list, str] | None:
    """The hydro pack's river lines and its credit. They must have been fetched round this node's cell: the pack's
    own nearness rule would make their presence depend on where in the cell the house is. For the square, only when
    they were asked for far enough out to fill it from anywhere in the cell."""
    import h3
    hydro = packs.module("hydro")
    r = hydro.result(near=False) if hydro else None
    if not r or h3.latlng_to_cell(r["lat"], r["lon"], 8) != fr.home:
        return None
    if fr.half and r["radius_km"] * 1000 < _to_fill(fr):
        return None
    geoms = [f.get("geometry") for f in (r.get("rivers") or {}).get("features") or []]
    return [g for g in geoms if g and len(g.get("coordinates") or []) > 1], r.get("attribution") or ""


def _number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _drawn(fr: Frame, shape: str) -> tuple[list, str] | None:
    """The terrain pack's contours or streams and its credit, only when its result may be published, the drawing is
    from the same run, and it was drawn for every cell held. For the square, when the pack drew that much of the
    ground round this home cell: a claimed cell it could not draw is no matter there."""
    import h3
    terrain = packs.module("terrain")
    r = terrain.result() if terrain else None
    if not r or not r.get("publish"):
        return None
    if (r.get("dem") or {}).get("kind") == "file" and not os.getenv("TERRAIN_DEM_LICENCE"):
        return None
    try:
        d = json.loads((terrain.cache() / "drawing.json").read_text())
    except (OSError, ValueError):
        return None
    try:
        if d["computed_at"] != r.get("computed_at"):
            return None
        if fr.half:
            if fr.home not in d["cells"] or h3.latlng_to_cell(r["lat"], r["lon"], 8) != fr.home:
                return None
            if not _number(d.get("half_m")) or d["half_m"] < fr.half:         # an older drawing does not say
                return None
        elif not {h3.cell_to_parent(c, 8) if h3.get_resolution(c) > 8 else c for c in fr.cells} <= set(d["cells"]):
            return None
        geoms = [f["geometry"] for f in d[shape]["features"]]
    except (KeyError, TypeError):                 # it parses, but it is not what the pack writes
        return None
    if not all(isinstance(g, dict) for g in geoms):
        return None
    return geoms, r.get("attribution") or ""


def _picture(fr: Frame) -> tuple[str, int, list] | None:
    """(credit, zoom, tiles as (column, row from the south, bytes)) of the satellite kept over the cells, or None
    unless the finest tiles kept cover every one the cells, or the square, touch."""
    path = basemap.ground_dir() / "imagery.mbtiles"
    if fr.across or not path.is_file():
        return None
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            z = db.execute("SELECT max(zoom_level) FROM tiles").fetchone()[0]
            if z is None:
                return None
            n = 2 ** z
            at = [_mercator(lng, lat, z) for lng, lat in fr.corners]
            xs = [int(x // 256) for x, _ in at]
            rows = [n - 1 - int(y // 256) for _, y in at]
            want = (max(xs) - min(xs) + 1) * (max(rows) - min(rows) + 1)
            tiles = db.execute("SELECT tile_column, tile_row, tile_data FROM tiles WHERE zoom_level = ? AND "
                               "tile_column BETWEEN ? AND ? AND tile_row BETWEEN ? AND ?",
                               (z, min(xs), max(xs), min(rows), max(rows))).fetchall()
            if len(tiles) < want:
                return None
            credit = db.execute("SELECT value FROM metadata WHERE name = 'attribution'").fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        return None
    return credit[0] if credit else "", z, tiles


def _mercator(lng: float, lat: float, z: int) -> tuple[float, float]:
    """The point in the pixels of the whole web-mercator map at this zoom, east and south from its corner."""
    n = 256 * 2 ** z
    return (lng + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def picture(fr: Frame) -> bytes | None:
    """The satellite over the cells as a PNG, PICTURE_PX on its longer side and the other in proportion to the
    metres, whatever the size of a tile's pixel there. Its edges are those of the box round `fr.outline`, so it lies
    under the drawing as it is; what is outside the cells is paper. The square's is drawn to its edges, with nothing
    painted over. None when `cut` has no picture."""
    kept = _picture(fr)
    if kept is None:
        return None
    wide, high = fr.box[2] - fr.box[0], fr.box[3] - fr.box[1]
    # one size for every place: the tiles' own pixels against the metres would give away the latitude
    scale = PICTURE_PX / max(wide, high)
    return _png(_satellite(fr, kept, (round(wide * scale), round(high * scale))))


def _satellite(fr: Frame, kept: tuple, size: tuple[int, int]) -> Image.Image:
    """The box round the cells cut out of the tiles at `size`, in a new image that holds
    nothing of the tile file but the pixels inside the cells, or in the square."""
    _, z, tiles = kept
    left = min(c for c, _, _ in tiles)
    top = 2 ** z - 1 - max(r for _, r, _ in tiles)
    mosaic = Image.new("RGB", (256 * (max(c for c, _, _ in tiles) - left + 1),
                               256 * (2 ** z - min(r for _, r, _ in tiles) - top)), PAPER)
    for column, row, data in tiles:
        try:
            tile = Image.open(BytesIO(data)).convert("RGBA")
        except (OSError, SyntaxError, ValueError):     # Pillow raises any of the three for a damaged file
            continue                                    # a tile that cannot be read stays paper
        mosaic.paste(tile, (256 * (column - left), 256 * (2 ** z - 1 - row - top)), tile)

    def pixel(lng: float, lat: float) -> tuple[float, float]:
        x, y = _mercator(lng, lat, z)
        return x - 256 * left, y - 256 * top

    at = [pixel(*p) for p in fr.corners]
    box = (min(x for x, _ in at), min(y for _, y in at), max(x for x, _ in at), max(y for _, y in at))
    if fr.half:
        return mosaic.resize(size, Image.Resampling.BILINEAR, box=box)
    # first in the tiles' own pixels, so that no resampling can carry anything from outside in
    mosaic, kept_at = _painted(fr, mosaic, pixel)
    mosaic = _grown(mosaic, kept_at)
    across, down = size[0] / (box[2] - box[0]), size[1] / (box[3] - box[1])

    def placed(lng: float, lat: float) -> tuple[float, float]:
        x, y = pixel(lng, lat)
        return (x - box[0]) * across, (y - box[1]) * down

    return _painted(fr, mosaic.resize(size, Image.Resampling.BILINEAR, box=box), placed)[0]


def _painted(fr: Frame, im: Image.Image, pixel) -> tuple[Image.Image, Image.Image]:
    """A new image of paper with only those pixels of `im` that lie wholly inside the cells held, and the mask
    of the pixels kept. `pixel` places a longitude and latitude on `im`."""
    mask = Image.new("L", im.size, 0)
    draw = ImageDraw.Draw(mask)
    shape = json.loads(fr.geojson)                      # the cells as one: there is no edge between two of them
    parts = shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]
    edges = []
    for ring in (r for rings in parts for r in rings):
        at = [pixel(*p) for p in ring]
        edges += zip(at, at[1:] + at[:1])
    # Pillow's own polygon is only good to about a pixel, so this one is filled row by row: first the pixels whose
    # middle is in the cells, then every pixel an edge passes through is taken away again.
    for row in range(im.height):
        y = row + 0.5
        across = sorted(x1 + (x2 - x1) * (y - y1) / (y2 - y1) for (x1, y1), (x2, y2) in edges if (y1 > y) != (y2 > y))
        for west, east in zip(across[::2], across[1::2]):
            first, last = math.ceil(west - 0.5), math.floor(east - 0.5)
            if first <= last:
                draw.line((first, row, last, row), fill=255)
    for (x1, y1), (x2, y2) in edges:
        steps = int(4 * max(abs(x2 - x1), abs(y2 - y1))) + 1
        for i in range(steps + 1):
            x, y = x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps
            # a little to every side, so that a corner of a pixel is not stepped over
            draw.rectangle((math.floor(x - 0.2), math.floor(y - 0.2), math.floor(x + 0.2), math.floor(y + 0.2)), fill=0)
    out = Image.new("RGB", im.size, PAPER)
    out.paste(im, mask=mask)
    return out, mask


def _grown(im: Image.Image, mask: Image.Image, by: int = 3) -> Image.Image:
    """The pixels kept, carried a few pixels out into the paper round them, so that enlarging leaves no ragged band
    inside the edge. Only what is already in `im` travels, and `_painted` cuts it to the edge again."""
    for _ in range(by):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            moved = ImageChops.offset(mask, dx, dy)
            im.paste(ImageChops.offset(im, dx, dy), mask=ImageChops.subtract(moved, mask))
            mask = ImageChops.lighter(mask, moved)
    return im


def _png(im: Image.Image) -> bytes:
    out = BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def _words(cuts: list[dict], pictured: bool) -> list[str]:
    """What a file says, one paragraph each: the credit of every source drawn, once, which shapes are drawn for only
    some of the cells, and which are not in the file at all, so that blank ground is not read as ground with nothing on
    it. The picture's credit only where the picture is."""
    def named(shapes: list[str]) -> str:
        names = [CALLED.get(s, s) for s in shapes]
        return " and ".join(filter(None, (", ".join(names[:-1]), names[-1])))

    credits, short = {}, {}
    for c in cuts:
        if c["polygons"] or c["lines"] or (pictured and c["shape"] == "picture"):
            for one in c["credit"].split(" · "):
                one = " ".join("".join(ch if ch.isprintable() else " " for ch in one).split())
                if one:
                    credits[one] = True
        if c.reached is not None:
            short.setdefault((c.reached, c["cells"]), []).append(c["shape"])
    said = [f"{named(shapes)} are drawn for {n} of the {m} cells." for (n, m), shapes in short.items()]
    absent = [s for s in SHAPES[:-1] if s not in {c["shape"] for c in cuts}]
    if absent:
        said.append(f"not in this drawing: {named(absent)}.")
    return list(credits) + [one[0].upper() + one[1:] for one in said]


def _wrapped(text: str, font, width: float) -> list[str]:
    """The text in lines no wider than `width`; a word wider than that by itself is broken."""
    lines, line = [], ""
    for word in text.split():
        joined = f"{line} {word}" if line else word
        if font.getlength(joined) <= width:
            line = joined
            continue
        if line:
            lines.append(line)
        line = word
        while len(line) > 1 and font.getlength(line) > width:
            n = next((i for i in range(1, len(line)) if font.getlength(line[:i + 1]) > width), len(line) - 1)
            lines.append(line[:n])
            line = line[n:]
    return lines + [line] if line else lines


def _font(size: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(FONT), size)
    font.set_variation_by_name("Regular")
    return font


def _page(fr: Frame, cuts: list[dict], pictured: bool, bar: bool = False) -> dict:
    """The one extent of both files, in the metres of the cuts with y southward: the box round the cells, a margin,
    and under it the words. Both files are made to be saved, so neither is ever drawn from the square."""
    if fr.half or any("half" in c for c in cuts):
        raise ValueError("The square is for the node's own page, and no file is made from it.")
    xs, ys = [x for ring in fr.outline for x, _ in ring], [-y for ring in fr.outline for _, y in ring]
    box = (min(xs), min(ys), max(xs), max(ys))
    unit = max(box[2] - box[0], box[3] - box[1]) / 1000
    margin, size = round(30 * unit), round(LETTERS * unit)
    left, top, width = box[0] - margin, box[1] - margin, box[2] - box[0] + 2 * margin
    # a tenth to spare: the SVG is set in whatever plain face the reader's machine has, which may run wider
    lines = [line for text in _words(cuts, pictured) for line in _wrapped(text, _font(size), (width - 2 * margin) * 0.9)]
    step = round(size * 1.4)
    start, scale = box[3] + margin, None
    if bar:
        # the longest round length that takes no more than a third of the drawing
        long = max((n for n in BARS if n <= (box[2] - box[0]) / 3), default=BARS[0])
        thick = max(1, round(6 * unit))
        x, y = round(box[0]), round(start)
        scale = {"ring": [(x, y), (x + long, y), (x + long, y + thick), (x, y + thick)],
                 "label": (x + long + margin, y + size // 2, f"{long} m")}
        start += step
    words = [(box[0], start + size + step * i, line) for i, line in enumerate(lines)]
    bottom = words[-1][1] + margin if words else start + margin
    return {"box": box, "left": left, "top": top, "width": width, "height": bottom - top, "unit": unit,
            "size": size, "words": words, "bar": scale}


def _layers(cuts: list[dict]):
    """(style, rings, lines) from below, rings and lines with y southward."""
    for style in STYLES:
        mine = [c for c in cuts if c["shape"] == style[0]]
        rings = [[(x, -y) for x, y in r] for c in mine for r in c["polygons"]]
        lines = [[(x, -y) for x, y in r] for c in mine for r in c["lines"]]
        if rings or lines:
            yield style, rings, lines


def svg(cuts: list[dict], fr: Frame, bar: bool = False) -> str:
    """The cuts as an SVG: whole metres from the middle of the home cell, north up, the credits underneath. Nothing
    but paths and words, and no picture: that would need a link."""
    page = _page(fr, cuts, False, bar)

    def path(rings: list, closed: bool, **attrs) -> str:
        d = "".join(f"M{' '.join(f'{x},{y}' for x, y in r)}{'Z' if closed else ''}" for r in rings)
        said = " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in attrs.items())
        return f'<path d="{d}" {said}/>'

    def pen(width: float) -> float:
        return round(width * page["unit"], 1)

    outline = [[(x, -y) for x, y in r[:-1]] for r in fr.outline]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{page["left"]} {page["top"]} {page["width"]} '
           f'{page["height"]}" style="background:{PAPER}">', path(outline, True, fill=PAPER)]
    for (_, fill, stroke, width, dashes), rings, lines in _layers(cuts):
        if rings:       # edged in its own colour: the pieces of a polygon sliced open would show a hair between them
            out.append(path(rings, True, fill=fill, stroke=fill, stroke_width=pen(0.6)))
        if lines:
            extra = {"stroke_dasharray": f"{pen(dashes[0])} {pen(dashes[1])}"} if dashes else {}
            out.append(path(lines, False, fill="none", stroke=stroke, stroke_width=pen(width),
                            stroke_linejoin="round", **extra))
    out.append(path(outline, True, fill="none", stroke=INK, stroke_width=pen(OUTLINE), stroke_linejoin="round"))
    words = page["words"]
    if page["bar"]:
        words = [page["bar"]["label"], *words]
    out += [f'<text x="{x}" y="{y}" fill="{INK}" font-family="Helvetica, Arial, sans-serif" '
            f'font-size="{page["size"]}">{escape(line)}</text>' for x, y, line in words]
    if page["bar"]:
        out.append(path([page["bar"]["ring"]], True, fill=INK))
    return "\n".join(out + ["</svg>"])


def png(cuts: list[dict], fr: Frame, width: int = 1600, bar: bool = False) -> bytes:
    """The same drawing as a PNG `width` pixels wide, over the satellite when `cuts` holds a picture."""
    kept = _picture(fr) if any(c["shape"] == "picture" for c in cuts) else None
    page = _page(fr, cuts, kept is not None, bar)
    scale = SHARP * width / page["width"]
    height = round(page["height"] * width / page["width"])
    im = Image.new("RGB", (SHARP * width, SHARP * height), PAPER)
    draw = ImageDraw.Draw(im)

    def at(points: list) -> list:
        return [((x - page["left"]) * scale, (y - page["top"]) * scale) for x, y in points]

    def pen(thousandths: float) -> int:
        return max(1, round(thousandths * page["unit"] * scale))

    if kept:
        (x1, y1), (x2, y2) = at([page["box"][:2], page["box"][2:]])
        photo = _satellite(fr, kept, (round(x2 - x1), round(y2 - y1)))
        im.paste(Image.blend(photo, Image.new("RGB", photo.size, PAPER), WASH), (round(x1), round(y1)))
    for (shape, fill, stroke, wide, dashes), rings, lines in _layers(cuts):
        if rings:
            # over the picture, green lets it through
            cover = Image.new("L", im.size, 0)
            for ring in rings:
                ImageDraw.Draw(cover).polygon(at(ring), fill=150 if kept and shape == "green" else 255)
            im.paste(fill, mask=cover)
        for line in lines:
            for piece in (_dashed(at(line), pen(dashes[0]), pen(dashes[1])) if dashes else [at(line)]):
                draw.line(piece, fill=OVER.get(shape, stroke) if kept else stroke, width=pen(wide), joint="curve")
    for ring in fr.outline:
        points = at([(x, -y) for x, y in ring])
        draw.line(points + points[1:2], fill=INK, width=pen(OUTLINE), joint="curve")
    words = page["words"]
    if page["bar"]:
        draw.polygon(at(page["bar"]["ring"]), fill=INK)
        words = [page["bar"]["label"], *words]
    if words:
        font = _font(round(page["size"] * scale))
        for x, y, line in words:
            draw.text(at([(x, y)])[0], line, font=font, fill=INK, anchor="ls")
    return _png(im.resize((width, height), Image.Resampling.LANCZOS))


def _dashed(points: list, on: float, off: float):
    """The line as its dashes, each a list of points, the pattern running on round the corners."""
    dash, left, drawing = [points[0]], on, True
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        length, done = math.hypot(x2 - x1, y2 - y1), 0.0
        while length - done > left:
            done += left
            p = (x1 + (x2 - x1) * done / length, y1 + (y2 - y1) * done / length)
            if drawing:
                yield dash + [p]
            dash, drawing = [p], not drawing
            left = on if drawing else off
        left -= length - done
        dash.append((x2, y2))
    if drawing and len(dash) > 1:
        yield dash


# ---------------------------------------------------------------- the routes: GET /frame/{shape} and the two files
# The household's alone at every SHARE_LEVEL, as /place/cells is: on no allowlist in app/auth.py, and the router asks
# for the admin or act token itself, because the backup token passes the middleware.
_ALONE = {"Cache-Control": "no-store"}


class _Alone(APIRoute):
    """A route whose refusals are not kept by a browser either, the token's among them."""
    def get_route_handler(self):
        answer = super().get_route_handler()

        async def alone(request):
            try:
                return await answer(request)
            except HTTPException as e:
                e.headers = {**(e.headers or {}), **_ALONE}
                raise
        return alone


router = APIRouter(dependencies=[Depends(cells._household)], route_class=_Alone)
log = logging.getLogger("planetai")
_ONE = threading.Lock()         # a page at its full size takes a quarter of a gigabyte while it is drawn


def _made(shapes: tuple, draw, half: int | None = None) -> Response:
    """Cut these shapes, let the database go, and draw. `draw(cuts, frame)` answers None for nothing to hand out.
    With `half` they are cut to the square, and to the cells when what the node keeps does not fill it. A node that
    holds several cells is always answered with all of them: the square is round the home cell alone."""
    try:
        home_cell, home = cells._home(), (float(os.environ["NODE_LAT"]), float(os.environ["NODE_LON"]))
        with cells._db() as con, con.transaction(), con.cursor() as cur:
            cur.execute("SET LOCAL jit = off")    # compiling these queries takes longer than running them
            held = sorted(cells.load(cur, home_cell))
            for side in (half, None) if half and len(held) == 1 else (None,):
                fr = frame(home, held, side)
                cuts = [c for c in (cut(cur, fr, shape) for shape in shapes) if c is not None]
                if cuts:
                    break
        answer = draw(cuts, fr) if cuts else None
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001 — whatever it is, its text stays here
        log.warning("frame: no drawing, %s", type(e).__name__)
        raise HTTPException(503, FAILED) from None
    if answer is None:
        raise HTTPException(404, missing(shapes[0], fr))
    return answer


def _file(name: str, kind: str, body) -> Response:
    return Response(body, media_type=kind, headers=_ALONE | {"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/frame/cell.svg")
def cell_svg():
    """The node's cells as a drawing to save: every shape the node holds but the satellite, in lines and areas."""
    return _made(SHAPES[:-1], lambda cuts, fr: _file("cell.svg", "image/svg+xml", svg(cuts, fr)))


@router.get("/frame/cell.png")
def cell_png():
    """The same drawing as a picture, over the satellite when the node has one."""
    def draw(cuts, fr):
        with _ONE:
            return _file("cell.png", "image/png", png(cuts, fr))
    return _made(SHAPES, draw)


@router.get("/frame/{shape}")
def one_shape(shape: str, sheet: str = ""):
    """One shape cut to the node's cells, in metres (frame-v0). The satellite answers as a PNG, its credit in the
    header X-Credit, percent-encoded. With sheet=1, which the node's own page asks for, it is cut to the square of
    SHEET_M each way round the middle of the home cell, and `half` (X-Half for the picture) says so: null, or no
    header, when this is the cut to the cells: the node holds more than one, or what it keeps does not fill the
    square."""
    if shape not in SHAPES:
        raise HTTPException(404, f"There is no such shape. The shapes are {', '.join(SHAPES)}.")
    asked = sheet == "1"

    def draw(cuts, fr):
        if shape != "picture":
            return JSONResponse(cuts[0] | {"half": fr.half} if asked else cuts[0], headers=_ALONE)
        with _ONE:
            body = picture(fr)
        said = {"X-Credit": quote(cuts[0]["credit"])} | ({"X-Half": str(fr.half)} if fr.half else {})
        return body and Response(body, media_type="image/png", headers=_ALONE | said)
    return _made((shape,), draw, SHEET_M if asked else None)
