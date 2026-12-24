"""Shapes cut to the node's cells before anything is drawn, so that no file made from them holds what lies outside.

The cut is made in the database: what comes back is geometry alone, never a name, a tag or an id. Every number in an
answer is metres from the middle of the node's own cell, east then north, never from the house. Cells held together
are one frame, so a road across two of them is one road, and the empty middle of a ring of cells stays empty.

`cut` answers None when the source is not there or was never fetched (`missing` says what to run), and empty lists
when it was fetched and nothing of it falls in the cells.

The sources carry the house in them: the place pack fetches a circle round it, and stores the satellite's footprints
cut along its parallel and its meridian. So the footprints are joined again here, and a cell takes part only when the
fetch covers it wholly.
"""
from __future__ import annotations

import json
import math
import os
import sqlite3

import basemap
import ground
import packs

SHAPES = ("buildings", "green", "roads", "water", "contours", "streams", "picture")
EARTH_M = 6371007.2
HOUSE = 7                # more cells than this is a community: its shapes are thinned
THIN_M = 2.0
JOIN_DEG = 0.000009      # about 1 m: two pieces of one footprint are no farther apart than this
STRAIGHT_M = 1.0         # a point this close to the line between its neighbours is not a corner
OSM = "© OpenStreetMap contributors (ODbL)"
FOOTPRINTS = "Google Open Buildings (CC BY 4.0)"
NOTE = {"en": "Somebody who knows these streets can still recognise this drawing.",
        "id": "Orang yang mengenal jalan-jalan ini masih bisa mengenali gambar ini.",
        "es": "Quien conoce estas calles todavía puede reconocer este dibujo."}
MISSING = {
    "buildings": "No buildings are kept on this node yet: run `planetai run place refresh`.",
    "green": "No green areas are kept on this node yet: run `planetai run place refresh`.",
    "roads": "No roads are kept on this node yet: run `planetai run place refresh`.",
    "water": "No rivers are kept for this node yet: run `planetai run hydro fetch`.",
    "contours": "No contour lines are drawn for these cells yet: run `planetai run terrain fetch`.",
    "streams": "No streams are drawn for these cells yet: run `planetai run terrain fetch`.",
    "picture": "No satellite picture covers these cells yet: run `planetai run earth-engine basemap`.",
}
for _shape in ("buildings", "green", "roads"):
    MISSING[_shape] += " If that is done, PLACE_RADIUS_M may have to be raised to reach the whole of the node's cell."
PARTLY = {"en": "There are shapes for {n} of the {m} cells.",
          "id": "Bentuk hanya tersedia untuk {n} dari {m} sel.",
          "es": "Hay formas para {n} de las {m} celdas."}
# The footprints near the cells, the pieces of one building put together again: the same confidence and touching, the
# hair's gap a cut may leave closed over.
PIECES = """
WITH fr AS (SELECT ST_SetSRID(ST_GeomFromGeoJSON(%(frame)s), 4326) AS f),
near AS (SELECT s.confidence, ST_CollectionExtract(ST_MakeValid(s.geom), 3) AS g,
                ST_ClusterDBSCAN(s.geom, %(join)s, 1) OVER (PARTITION BY s.confidence) AS n
         FROM place_buildings_sat s, fr
         WHERE s.source = 'open_buildings_v3' AND s.geom && ST_Expand(fr.f, 0.01))
SELECT ST_AsGeoJSON(CASE WHEN count(*) = 1 THEN ST_Union(g) ELSE
           ST_Buffer(ST_Buffer(ST_Union(g), %(out)s, 'join=mitre'), %(back)s, 'join=mitre') END, 12) AS g
FROM near GROUP BY confidence, n
"""
SATELLITE = """SELECT s.geom, 'sat' AS src
               FROM (SELECT ST_Normalize(ST_SetSRID(ST_GeomFromGeoJSON(g), 4326)) AS geom
                     FROM unnest(%(footprints)s::text[]) g) s WHERE true"""
UNMAPPED = """ AND NOT EXISTS (SELECT 1 FROM place_features p
                               WHERE p.kind = 'building' AND ST_DWithin(p.geom, s.geom, 0.00003))"""
MAPPED = "SELECT geom, 'osm' AS src FROM place_features, fr WHERE kind = %(kind)s AND geom && fr.f"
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


class Frame:
    """The cells a node holds, ready to cut with. Its repr says how many and nothing of where."""

    def __init__(self, home: tuple[float, float], cells: list[str]):
        import h3
        middle = ground.middle(*home)
        self._project = ground._projector(*middle)
        self.home = h3.latlng_to_cell(*middle, 8)
        self.cells = sorted(set(cells))
        self.outline = [[self.point(lng, lat) for lng, lat in ground._ring(c)] for c in self.cells]
        for ring in self.outline:
            if ring[0] != ring[-1]:
                ring.append(ring[0])
        self.geojson = json.dumps(h3.cells_to_geo(self.cells))

    def metres(self, lng: float, lat: float) -> tuple[float, float]:
        x, y = self._project(lng, lat)
        return x * EARTH_M, y * EARTH_M

    def point(self, lng: float, lat: float) -> list[int]:
        return [round(v) for v in self.metres(lng, lat)]

    def __repr__(self) -> str:
        return f"Frame({len(self.cells)} cell{'' if len(self.cells) == 1 else 's'})"


def frame(home: tuple[float, float], cells: list[str]) -> Frame:
    """`home` is the node's point, used only to find its cell; `cells` as app/cells.py gives them."""
    return Frame(home, cells)


def missing(shape: str) -> str:
    """What to say when `cut` answers None."""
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
    """One shape of SHAPES, cut to the cells. The picture's answer carries its credit and no lines: it is pixels."""
    if shape == "picture":
        credit = _picture(fr)
        return None if credit is None else _answer(fr, shape, [], [], [credit])
    if shape in ("water", "contours", "streams"):
        got = _water(fr) if shape == "water" else _drawn(fr, shape)
        if got is None:
            return None
        geoms, credit = got
        _, lines = _run(cur, fr, LINES, GIVEN, 2, geoms=[json.dumps(g) for g in geoms])
        return _answer(fr, shape, [], lines, [credit])
    mapped = _filled(cur, "place_features")
    seen = shape == "buildings" and _filled(cur, "place_buildings_sat")
    if not (mapped or seen):
        return None
    tables = ["place_features"] * mapped + ["place_buildings_sat"] * seen
    covered = set.intersection(*(_covered(cur, fr, t) for t in tables))
    if fr.home not in covered:
        return None
    cells = [c for c in fr.cells if c in covered]
    found, shapes, lines = set(), [], shape == "roads"
    if cells:
        sources, params = [MAPPED] if mapped else [], {"kind": {"buildings": "building", "roads": "road", "green": "green"}[shape]}
        if seen:
            sources.append(SATELLITE + (UNMAPPED if _exists(cur, "place_features") else ""))
            params["footprints"] = _footprints(cur, fr)
        found, shapes = _run(cur, fr, LINES if lines else POLYGONS, " UNION ALL ".join(sources), 2 if lines else 3,
                             cells, **params)
    credits = ([OSM] if mapped else []) + ([FOOTPRINTS] if "sat" in found else [])
    return _answer(fr, shape, [] if lines else shapes, shapes if lines else [], credits, len(cells))


def _answer(fr: Frame, shape: str, polygons: list, lines: list, credits: list[str], reached: int | None = None) -> dict:
    """`reached` is how many of the cells held there are shapes for: fewer than all is said, so that blank ground is
    not read as empty ground."""
    note = dict(NOTE)
    if reached is not None and reached < len(fr.cells):
        note = {k: f"{v} {PARTLY[k].format(n=reached, m=len(fr.cells))}" for k, v in note.items()}
    return {"schema": "frame-v0", "shape": shape, "unit": "m", "cells": len(fr.cells), "outline": fr.outline,
            "polygons": polygons, "lines": lines, "note": note, "credit": " · ".join(c for c in credits if c)}


def _covered(cur, fr: Frame, table: str) -> set[str]:
    """The cells the fetch behind `table`'s rows covers wholly, so that the end of its circle is in none of them. The
    home cell when the circle holds it; any other when it would be covered from anywhere in the home cell, so that
    which cells take part does not follow the house."""
    import h3
    if not _exists(cur, "place_runs"):
        return set()
    cur.execute(f"SELECT * FROM place_runs WHERE run_at <= (SELECT max(fetched_at) FROM {table}) "
                "ORDER BY run_at DESC LIMIT 1")
    run = cur.fetchone()
    if not run or run.get("lat") is None or run.get("lon") is None:
        return set()
    lat, lon, round_cell = ground.centre(*h3.cell_to_latlng(fr.home))

    def far(a, cell):
        return max(h3.great_circle_distance(a, v, unit="m") for v in h3.cell_to_boundary(cell))

    point, reach = (run["lat"], run["lon"]), run["radius_m"]
    return {c for c in {fr.home, *fr.cells}
            if far(point, c) <= reach and (c == fr.home or far((lat, lon), c) + round_cell <= reach)}


def _footprints(cur, fr: Frame) -> list[str]:
    """The satellite's footprints as whole buildings, GeoJSON, with no point left on a wall where a cut was."""
    cur.execute(PIECES, {"frame": fr.geojson, "join": JOIN_DEG, "out": JOIN_DEG / 2, "back": -JOIN_DEG / 2})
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
    if len(fr.cells) > HOUSE:
        shape, params["thin"] = "ST_SimplifyPreserveTopology(g, %(thin)s)", THIN_M / 111320.0
    cut_to = json.dumps(h3.cells_to_geo(within)) if within else fr.geojson
    cur.execute(sql.format(source=source, shape=shape), {"frame": cut_to, "type": kind_of, **params})
    found, out, least = set(), [], 3 if kind_of == 3 else 2
    for row in cur.fetchall():
        line: list = []
        for lng, lat in json.loads(row["line"])["coordinates"]:
            p = fr.point(lng, lat)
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
    own nearness rule would make their presence depend on where in the cell the house is."""
    import h3
    hydro = packs.module("hydro")
    r = hydro.result(near=False) if hydro else None
    if not r or h3.latlng_to_cell(r["lat"], r["lon"], 8) != fr.home:
        return None
    geoms = [f.get("geometry") for f in (r.get("rivers") or {}).get("features") or []]
    return [g for g in geoms if g and len(g.get("coordinates") or []) > 1], r.get("attribution") or ""


def _drawn(fr: Frame, shape: str) -> tuple[list, str] | None:
    """The terrain pack's contours or streams and its credit, only when its result may be published, the drawing is
    from the same run, and it was drawn for every cell held."""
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
    if d.get("computed_at") != r.get("computed_at") or not set(fr.cells) <= set(d.get("cells") or []):
        return None
    return [f["geometry"] for f in d[shape]["features"]], r.get("attribution") or ""


def _picture(fr: Frame) -> str | None:
    """The satellite tiles' credit, or None unless the finest tiles kept cover every one the cells touch."""
    path = basemap.ground_dir() / "imagery.mbtiles"
    if not path.is_file():
        return None
    corners = [p for c in fr.cells for p in ground._ring(c)]
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            z = db.execute("SELECT max(zoom_level) FROM tiles").fetchone()[0]
            if z is None:
                return None
            n = 2 ** z
            xs = [int((lng + 180) / 360 * n) for lng, _ in corners]
            rows = [n - 1 - int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n) for _, lat in corners]
            want = (max(xs) - min(xs) + 1) * (max(rows) - min(rows) + 1)
            have = db.execute("SELECT count(*) FROM tiles WHERE zoom_level = ? AND tile_column BETWEEN ? AND ? "
                              "AND tile_row BETWEEN ? AND ?", (z, min(xs), max(xs), min(rows), max(rows))).fetchone()[0]
            if have < want:
                return None
            credit = db.execute("SELECT value FROM metadata WHERE name = 'attribution'").fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        return None
    return credit[0] if credit else ""
