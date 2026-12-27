"""app/frame.py without a database: the frame, what is inside it, the drawn lines' guards, the picture's tiles, and
the picture and the two files made from them.

The place is made up, in the open sea. No assert prints a coordinate or a cell id.
Run: PYTHONPATH=app PACKS_DIR=packs python3 tests/test_frame.py
"""
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
import time
import struct
import xml.etree.ElementTree as ET
import zlib
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, PngImagePlugin

LAT, LON = -21.53719, 80.26341
os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_NAME="test-node", PACK_OUT=tempfile.mkdtemp(),
                  PACKS_DIR="packs")
os.environ.pop("TERRAIN_RADIUS_M", None)
os.environ.pop("TERRAIN_DEM_PATH", None)
os.environ.pop("TERRAIN_DEM_LICENCE", None)
os.environ.setdefault("DATABASE_URL", "postgresql://x:x@127.0.0.1:1/x")
sys.path.insert(0, "app")

import h3                  # noqa: E402
import settings            # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {}}
import basemap             # noqa: E402
import frame               # noqa: E402
import packs               # noqa: E402

HOME = h3.latlng_to_cell(LAT, LON, 8)
MID = h3.cell_to_latlng(HOME)


def middle_of(ring):
    return sum(p[0] for p in ring[:-1]) / (len(ring) - 1), sum(p[1] for p in ring[:-1]) / (len(ring) - 1)


# ---------------------------------------------------------------- the frame
one = frame.frame((LAT, LON), [HOME])
assert len(one.outline) == 1 and one.outline[0][0] == one.outline[0][-1], "one closed ring for one cell"
assert all(isinstance(n, int) and abs(n) < 700 for p in one.outline[0] for n in p), "whole metres, never degrees"
assert all(abs(c) <= 2 for c in middle_of(one.outline[0])), "measured from the middle of the cell, not from the house"
corner = h3.cell_to_boundary(HOME)[0]
other = frame.frame((LAT * 0.5 + corner[0] * 0.5, LON * 0.5 + corner[1] * 0.5), [HOME])
assert other.outline == one.outline, "a house anywhere in the cell gives the same frame"
assert repr(one) == "Frame(1 cell)", "a frame's repr holds no place"
assert repr(frame.frame((LAT, LON), sorted(h3.grid_disk(HOME, 1)))) == "Frame(7 cells)"

assert frame.inside(one, 0, 0) and not frame.inside(one, 900, 0) and not frame.inside(one, 0, -900)
x, y = one.outline[0][0]
r = math.hypot(x, y)
assert frame.inside(one, x * (1 + 0.5 / r), y * (1 + 0.5 / r)), "a metre of slack, for the rounding"
assert not frame.inside(one, x * (1 + 3 / r), y * (1 + 3 / r)), "and no more"
assert frame.inside(one, x * (1 + 3 / r), y * (1 + 3 / r), slack=5.0)

six = frame.frame((LAT, LON), sorted(set(h3.grid_disk(HOME, 1)) - {HOME}))
assert len(six.outline) == 6 and not frame.inside(six, 0, 0), "the cell in the middle of a ring is not held"

# ---------------------------------------------------------------- the drawn lines and their guards
TERRAIN = Path(os.environ["PACK_OUT"]) / "terrain" / "test-node"
TERRAIN.mkdir(parents=True)
WHEN = "2026-10-23T08:00:00+00:00"
LINE = {"type": "Feature", "properties": {"m": 4},
        "geometry": {"type": "LineString", "coordinates": [[MID[1], MID[0]], [MID[1] + 0.001, MID[0]]]}}
KEPT = {"lat": LAT, "lon": LON, "radius_m": 5000, "computed_at": WHEN, "publish": True,
        "dem": {"kind": "glo30"}, "attribution": "made-up heights"}
DRAWN = {"computed_at": WHEN, "cells": [HOME], "step_m": 2,
         "contours": {"type": "FeatureCollection", "features": [LINE]},
         "streams": {"type": "FeatureCollection", "features": []}}


def put(kept=None, drawn=None):
    for name, body, base in (("terrain.json", kept, KEPT), ("drawing.json", drawn, DRAWN)):
        (TERRAIN / name).write_text(json.dumps({**base, **(body or {})}))


put()
lines, credit = frame._drawn(one, "contours")
assert len(lines) == 1 and credit == "made-up heights"
assert frame._drawn(one, "streams")[0] == [], "fetched and nothing there is an empty list, not no data"
put(kept={"publish": False})
assert frame._drawn(one, "contours") is None, "a height file without a licence is not drawn"
put(kept={"dem": {"kind": "file", "path": "/x.tif"}})
assert frame._drawn(one, "contours") is None, "nor a file this node no longer names"
os.environ["TERRAIN_DEM_PATH"] = "/x.tif"
assert frame._drawn(one, "contours") is None, "nor one whose licence has been blanked since"
os.environ["TERRAIN_DEM_LICENCE"] = "made-up licence"
assert frame._drawn(one, "contours") is not None
del os.environ["TERRAIN_DEM_PATH"], os.environ["TERRAIN_DEM_LICENCE"]
put(kept={"radius_m": 4000})
assert frame._drawn(one, "contours") is None, "a result the terrain pack itself refuses"
put(drawn={"computed_at": "2026-10-22T08:00:00+00:00"})
assert frame._drawn(one, "contours") is None, "a drawing from another run"
put()
assert frame._drawn(frame.frame((LAT, LON), sorted(h3.grid_disk(HOME, 1))), "contours") is None, \
    "a cell it was not drawn for"
small = h3.cell_to_children(HOME, 9)
assert frame._drawn(frame.frame((LAT, LON), [small[0]]), "contours"), "a small cell inside one it was drawn for"
beside = next(c for c in h3.grid_disk(HOME, 1) if c != HOME)
assert frame._drawn(frame.frame((LAT, LON), [h3.cell_to_children(beside, 9)[0]]), "contours") is None, "and not one beside it"
(TERRAIN / "drawing.json").write_text("{")
assert frame._drawn(one, "contours") is None
for said, body in (("a list", [DRAWN]), ("a shape short", {k: v for k, v in DRAWN.items() if k != "contours"}),
                   ("a shape that is a list", {**DRAWN, "contours": [LINE]}),
                   ("a feature without a geometry", {**DRAWN, "contours": {"features": [{"type": "Feature"}]}}),
                   ("an empty geometry", {**DRAWN, "contours": {"features": [{**LINE, "geometry": None}]}}),
                   ("cells that are a number", {**DRAWN, "cells": 1})):
    (TERRAIN / "drawing.json").write_text(json.dumps(body))
    try:
        assert frame._drawn(one, "contours") is None, f"{said}: no data"
    except (AttributeError, KeyError, TypeError) as e:
        raise AssertionError(f"{said}: {type(e).__name__}, not no data") from None
(TERRAIN / "drawing.json").unlink()
assert frame._drawn(one, "contours") is None and frame.cut(None, one, "contours") is None
put()
settings._cache["rows"] = {"PACKS_ENABLED": "place"}
assert packs.module("terrain") is None and frame.cut(None, one, "contours") is None, "the pack off: no data"
settings._cache["rows"] = {}

# ---------------------------------------------------------------- what to run
for shape, command in (("buildings", "planetai run place refresh"), ("green", "planetai run place refresh"),
                       ("roads", "planetai run place refresh"), ("water", "planetai run hydro fetch"),
                       ("contours", "planetai run terrain fetch"), ("streams", "planetai run terrain fetch"),
                       ("picture", "planetai run earth-engine basemap")):
    said = frame.missing(shape)
    assert command in said and said.endswith(".") and "\n" not in said, shape
    assert frame.missing(shape, one) == said, "a frame elsewhere changes nothing"
for shape in ("contours", "streams"):
    assert "TERRAIN_RADIUS_M" in frame.missing(shape) and "TERRAIN_DEM_LICENCE" in frame.missing(shape), shape
assert set(frame.SHAPES) == {"buildings", "green", "roads", "water", "contours", "streams", "picture"}

# ---------------------------------------------------------------- the picture's tiles
assert frame.cut(None, one, "picture") is None, "no tile file, no picture"
basemap.ground_dir().mkdir(parents=True, exist_ok=True)
TILES = basemap.ground_dir() / "imagery.mbtiles"


def tiles(at: tuple[float, float], z: int = 12):
    TILES.unlink(missing_ok=True)
    db = sqlite3.connect(TILES)
    db.executescript("CREATE TABLE metadata (name TEXT, value TEXT);"
                     "CREATE TABLE tiles (zoom_level INTEGER, tile_column INTEGER, tile_row INTEGER, tile_data BLOB);")
    db.execute("INSERT INTO metadata VALUES ('attribution', 'made-up satellite')")
    n = 2 ** z
    tx = int((at[1] + 180) / 360 * n)
    ty = int((1 - math.asinh(math.tan(math.radians(at[0]))) / math.pi) / 2 * n)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            db.execute("INSERT INTO tiles VALUES (?, ?, ?, x'00')", (z, tx + dx, n - 1 - (ty + dy)))
    db.commit()
    db.close()


tiles(MID)
got = frame.cut(None, one, "picture")
assert got["polygons"] == [] and got["lines"] == [] and got["credit"] == "made-up satellite" and got["shape"] == "picture"
assert got["schema"] == "frame-v0" and got["unit"] == "m" and got["cells"] == 1 and got["outline"] == one.outline
assert set(got["note"]) == {"en", "id", "es"} and all(got["note"].values())
tiles((MID[0] + 3, MID[1]))
assert frame.cut(None, one, "picture") is None, "tiles elsewhere are no picture of here"
TILES.write_bytes(b"not a database")
assert frame.cut(None, one, "picture") is None

# ---------------------------------------------------------------- cells on both sides of the 180th meridian
ACROSS_AT = (-35.1234, 179.9999)                                  # made up, open sea
ACROSS_CELL = h3.latlng_to_cell(*ACROSS_AT, 8)
lngs = [lng for _, lng in h3.cell_to_boundary(ACROSS_CELL)]
assert max(lngs) - min(lngs) > 180, "the made-up cell does cross"
across_it = frame.frame(ACROSS_AT, [ACROSS_CELL])
TILES.unlink(missing_ok=True)
db = sqlite3.connect(TILES)
db.executescript("CREATE TABLE metadata (name TEXT, value TEXT);"
                 "CREATE TABLE tiles (zoom_level INTEGER, tile_column INTEGER, tile_row INTEGER, tile_data BLOB);")
raw = BytesIO()
Image.new("RGB", (256, 256), (255, 0, 0)).save(raw, "PNG")
db.execute("INSERT INTO tiles VALUES (0, 0, 0, ?)", (raw.getvalue(),))      # one tile, the whole world
db.commit()
db.close()
for shape in frame.SHAPES:
    assert frame.cut(None, across_it, shape) is None, f"{shape}: nothing is cut there, and nothing is asked"
    said = frame.missing(shape, across_it)
    assert "180° meridian" in said and said.endswith(".") and "\n" not in said and "planetai run" not in said, shape
assert frame.picture(across_it) is None
drawn_there = ET.fromstring(frame.svg([], across_it))
there = [(int(x), -int(y)) for el in drawn_there if el.tag.endswith("path")
         for x, y in re.findall(r"(-?\d+),(-?\d+)", el.attrib["d"])]
assert there and all(abs(x) < 700 and abs(y) < 700 for x, y in there), "the outline still, in its own metres"
empty = Image.open(BytesIO(frame.png([], across_it)))
assert empty.width == 1600 and any(sum(c) < 300 for _, c in empty.getcolors(empty.width * empty.height))

# ---------------------------------------------------------------- the last guard on what is handed out


class Rows:
    """A cursor that answers one line, whatever it is asked."""

    def __init__(self, pts):
        east = 111195.0 * math.cos(math.radians(MID[0]))
        self.line = json.dumps({"coordinates": [[MID[1] + x / east, MID[0] + y / 111195.0] for x, y in pts]})

    def execute(self, *a):
        pass

    def fetchall(self):
        return [{"src": "osm", "line": self.line}]


xs = [x for r in one.outline for x, _ in r]
ys = [y for r in one.outline for _, y in r]
for x, y in ((max(xs) + 1, 0), (min(xs) - 1, 0), (0, max(ys) + 1), (0, min(ys) - 1)):
    assert frame._run(Rows([(0, 0), (x, y)]), one, frame.LINES, frame.GIVEN, 2)[1], "a metre out is the rounding"
for x, y in ((max(xs) + 6, 0), (min(xs) - 6, 0), (0, max(ys) + 6), (0, min(ys) - 6), (40000, 0)):
    try:
        frame._run(Rows([(0, 0), (x, y)]), one, frame.LINES, frame.GIVEN, 2)
    except ValueError as e:
        assert not re.search(r"\d", str(e)) and str(e).endswith("."), "a plain sentence, no number and no place"
    else:
        raise AssertionError("a point outside the box round the cells is not handed out")

# ---------------------------------------------------------------- the picture, pixel by pixel
RED, FIELD, PAPER = (255, 0, 0), (40, 90, 40), (249, 245, 242)


def mercator(lng: float, lat: float, z: int) -> tuple[float, float]:
    n = 256 * 2 ** z
    return (lng + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def in_ring(x: float, y: float, ring: list) -> bool:
    odd = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            odd = not odd
    return odd


def red_tiles(cells: list[str], z: int = 14, skip: int = 0, over=()):
    """A tile file over the cells: every pixel not wholly inside one of them is pure red, and each tile carries words
    and camera data of its own. `skip` leaves that many tiles out, `over` is a list of (lng, lat) the tiles reach too."""
    rings = [[mercator(lng, lat, z) for lat, lng in h3.cell_to_boundary(c)] for c in cells]
    reach = [p for r in rings for p in r] + [mercator(lng, lat, z) for lng, lat in over]
    xs, ys = [int(x // 256) for x, _ in reach], [int(y // 256) for _, y in reach]
    TILES.unlink(missing_ok=True)
    db = sqlite3.connect(TILES)
    db.executescript("CREATE TABLE metadata (name TEXT, value TEXT);"
                     "CREATE TABLE tiles (zoom_level INTEGER, tile_column INTEGER, tile_row INTEGER, tile_data BLOB);")
    db.execute("INSERT INTO metadata VALUES ('attribution', 'made-up satellite')")
    said = PngImagePlugin.PngInfo()
    said.add_text("Comment", "made-up words in a tile")
    said.add_itxt("Where", "more made-up words")
    exif = Image.Exif()
    exif[0x010E] = "made-up camera"
    for tx in range(min(xs), max(xs) + 1):
        for ty in range(min(ys), max(ys) + 1):
            if skip:
                skip -= 1
                continue
            im = Image.new("RGB", (256, 256), RED)
            px = im.load()
            for ring in rings:
                left = max(0, int(min(x for x, _ in ring)) - tx * 256)
                right = min(256, int(max(x for x, _ in ring)) - tx * 256 + 2)
                top = max(0, int(min(y for _, y in ring)) - ty * 256)
                bottom = min(256, int(max(y for _, y in ring)) - ty * 256 + 2)
                for i in range(left, right):
                    for j in range(top, bottom):
                        if all(any(in_ring(tx * 256 + i + a, ty * 256 + j + b, q) for q in rings)
                               for a in (0, 1) for b in (0, 1)):
                            px[i, j] = FIELD
            raw = BytesIO()
            im.save(raw, "PNG", pnginfo=said, exif=exif)
            db.execute("INSERT INTO tiles VALUES (?, ?, ?, ?)", (z, tx, 2 ** z - 1 - ty, raw.getvalue()))
    db.commit()
    db.close()


def red(im) -> int:
    """Pixels with any of the red in them."""
    return sum(n for n, (r, g, b) in im.convert("RGB").getcolors(im.width * im.height) if r - g > 60 and r - b > 60)


def stray(im) -> int:
    """Pixels that are not on the way from the paper to the field's own colour: anything else came from outside."""
    def on_the_way(c):
        t = (PAPER[1] - c[1]) / (PAPER[1] - FIELD[1])
        return -0.01 <= t <= 1.01 and all(abs(p + t * (f - p) - v) <= 2 for p, f, v in zip(PAPER, FIELD, c))
    return sum(n for n, c in im.convert("RGB").getcolors(im.width * im.height) if not on_the_way(c))


def fields(im) -> tuple:
    """The box round the pixels that are exactly the field's colour."""
    r, g, b = ImageChops.difference(im.convert("RGB"), Image.new("RGB", im.size, FIELD)).split()
    return ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 0 if v else 255).getbbox()


def clean(raw: bytes):
    """The file as an image, once it is shown to hold nothing beside its pixels."""
    im = Image.open(BytesIO(raw))
    assert im.format == "PNG" and im.info == {} and not im.getexif(), "nothing beside the pixels"
    assert not any(chunk in raw for chunk in (b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"iCCP"))
    im.load()
    return im


def metres_of(fr):
    """The box round the outline: west, south, east, north."""
    xs, ys = [x for r in fr.outline for x, _ in r], [y for r in fr.outline for _, y in r]
    return min(xs), min(ys), max(xs), max(ys)


two_cells = [HOME, sorted(set(h3.grid_disk(HOME, 1)) - {HOME})[0]]
pair = frame.frame((LAT, LON), two_cells)
ring6 = sorted(set(h3.grid_disk(HOME, 1)) - {HOME})
apart = [HOME, sorted(set(h3.grid_disk(HOME, 2)) - set(h3.grid_disk(HOME, 1)))[0]]
south_at = (-54.53719, 80.26341)                                  # made up, open sea, the same tiles' zoom
south = [h3.latlng_to_cell(*south_at, 8)]
for held, fr in (([HOME], one), (south, frame.frame(south_at, south)), (two_cells, pair), (ring6, six),
                 (apart, frame.frame((LAT, LON), apart))):
    red_tiles(held)
    im = clean(frame.picture(fr))
    assert red(im) == 0 and stray(im) == 0, "what is outside the cells is painted over, not masked"
    west, low, east, north = metres_of(fr)
    assert max(im.size) == 1600, "one size for every place: the tiles' own pixels would give the latitude away"
    assert abs(im.width / im.height - (east - west) / (north - low)) < 0.005, "the box round the outline, and no more"
    assert im.getpixel((0, 0)) == PAPER, "the corner of the box is outside every cell"
    # every side of the box is reached by a cell, so the cells' own pixels come within a few of the tiles' of it
    seen = fields(im)
    assert seen[0] <= 60 and seen[2] >= im.width - 60 and seen[1] <= 60 and seen[3] >= im.height - 60
    if fr is six:
        assert im.getpixel((im.width // 2, im.height // 2)) == PAPER, "the middle of the ring is painted over too"

# two cells side by side: no line of paper where they meet
red_tiles(two_cells)
im = clean(frame.picture(pair))
west, south, east, north = metres_of(pair)
a, b = ({tuple(p) for p in r} for r in pair.outline)
(x1, y1), (x2, y2) = sorted(a & b)
for t in (0.2, 0.35, 0.5, 0.65, 0.8):
    x, y = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
    at = (x - west) / (east - west) * im.width, (north - y) / (north - south) * im.height
    assert im.getpixel((int(at[0]), int(at[1]))) == FIELD, "no gap between two held cells"

# the same cell, two made-up houses in it: the same files, byte for byte
red_tiles([HOME])
assert frame.picture(one) == frame.picture(other)

# a tile short, no tile file: no picture, as `cut` says
red_tiles([HOME], skip=1)
assert frame.picture(one) is None and frame.cut(None, one, "picture") is None
TILES.unlink()
assert frame.picture(one) is None


# a damaged tile is paper, and the rest of the picture is drawn
def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def checksum(raw: bytes) -> bytes:
    at = raw.index(b"IHDR") + 4 + 13
    return raw[:at] + bytes([raw[at] ^ 255]) + raw[at + 1:]


def short(raw: bytes) -> bytes:
    return raw[:len(raw) // 2]


def wrong_length(raw: bytes) -> bytes:
    at = raw.index(b"IDAT") - 4
    return raw[:at] + struct.pack(">I", 5) + raw[at + 4:]


def short_chunk(raw: bytes) -> bytes:
    return raw[:33] + chunk(b"pHYs", b"\0\0") + raw[33:]


for damage in (checksum, short, wrong_length, short_chunk):
    red_tiles([HOME], z=16)
    whole = clean(frame.picture(one))
    db = sqlite3.connect(TILES)
    middle = mercator(MID[1], MID[0], 16)
    where = (int(middle[0] // 256), 2 ** 16 - 1 - int(middle[1] // 256))
    data = db.execute("SELECT tile_data FROM tiles WHERE tile_column = ? AND tile_row = ?", where).fetchone()[0]
    db.execute("UPDATE tiles SET tile_data = ? WHERE tile_column = ? AND tile_row = ?", (damage(data), *where))
    db.commit()
    db.close()
    try:
        im = clean(frame.picture(one))
    except (SyntaxError, ValueError) as e:
        raise AssertionError(f"{damage.__name__}: {type(e).__name__} instead of a picture") from None
    assert whole.getpixel((whole.width // 2, whole.height // 2)) == FIELD
    assert im.getpixel((im.width // 2, im.height // 2)) == PAPER, f"{damage.__name__}: that tile is paper"
    assert fields(im) and stray(im) == 0, f"{damage.__name__}: the rest is drawn"
TILES.unlink()


# ---------------------------------------------------------------- the square, which only the node's own page reads
HALF = 600
wide = frame.frame((LAT, LON), [HOME], HALF)
assert frame.SHEET_M == HALF and (wide.half, one.half) == (HALF, None)
assert wide.outline == one.outline and wide.cells == one.cells, "the cell is still the cell"
assert wide.geojson == frame.frame((LAT * 0.5 + corner[0] * 0.5, LON * 0.5 + corner[1] * 0.5), [HOME], HALF).geojson, \
    "round the middle of the cell, wherever the house is"
assert wide.geojson == frame.frame((LAT, LON), two_cells, HALF).geojson, "and round the home cell alone"
# how far the shapes have to be fetched: 1,500 m fills the square of any cell on earth, 1,200 m of none
needs = [frame._to_fill(frame.frame(h3.cell_to_latlng(c), [c], HALF)) / frame.FETCH_REACH
         for top in h3.get_res0_cells() for c in (h3.cell_to_center_child(k, 8) for k in h3.cell_to_children(top, 2))]
assert 1200 < min(needs) and 1400 < max(needs) < 1500
assert frame.frame((10.0, 179.998), [h3.latlng_to_cell(10.0, 179.998, 8)], HALF).across, \
    "a square over the 180th meridian is not drawn"
for x, y in ((601, 0), (-601, 0), (0, 601), (0, -601)):
    assert frame._run(Rows([(0, 0), (x, y)]), wide, frame.LINES, frame.GIVEN, 2)[1], "a metre out is the rounding"
for x, y in ((606, 0), (-606, 0), (0, 606), (0, -606)):
    try:
        frame._run(Rows([(0, 0), (x, y)]), wide, frame.LINES, frame.GIVEN, 2)
    except ValueError as e:
        assert not re.search(r"\d", str(e))
    else:
        raise AssertionError("a point outside the square is not handed out")

red_tiles([HOME], z=16, over=wide.corners)
raw = frame.picture(wide)
im = clean(raw)
assert im.size == (1600, 1600), "north up, the same metres both ways"
last = im.width - 1
assert all(im.getpixel(at) == RED for at in ((0, 0), (last, 0), (0, last), (last, last), (last // 2, 0), (0, last // 2))), \
    "drawn to its edges, with nothing painted over"
west, low, east, north = metres_of(one)
for seen, metres in zip(fields(im), (west, -north, east, -low)):
    assert abs(seen - (metres + HALF) / (2 * HALF) * im.width) < 20, "the cell is where its outline says"
assert raw == frame.picture(frame.frame((LAT * 0.5 + corner[0] * 0.5, LON * 0.5 + corner[1] * 0.5), [HOME], HALF))
got = frame.cut(None, wide, "picture")
assert got["shape"] == "picture" and got["half"] == HALF and "half" not in frame.cut(None, one, "picture")

# tiles over the cell and not over the square: the cell's picture is there, the square's is not
red_tiles([HOME], z=18)
assert frame.cut(None, one, "picture") and frame.cut(None, wide, "picture") is None
TILES.unlink()


# ---------------------------------------------------------------- the two files
def made(fr, shape, polygons=(), lines=(), credit="", reached=None):
    return frame._answer(fr, shape, list(polygons), list(lines), [credit], reached)


def square(x, y, side):
    return [[x, y], [x + side, y], [x + side, y + side], [x, y + side], [x, y]]


OSM = "© OpenStreetMap contributors (ODbL)"
AWKWARD = 'made-up <rivers> & "streams" — Señor'
CUTS = [made(one, "buildings", [square(0, 0, 40), square(100, 60, 30)], credit=OSM + " · made-up footprints"),
        made(one, "roads", lines=[[[-300, -100], [0, 20], [250, 40]]], credit=OSM),
        made(one, "green", [square(-200, 100, 150)], credit=OSM),
        made(one, "water", lines=[[[-200, -250], [150, -180]]], credit=AWKWARD),
        made(one, "contours", lines=[[[-250, 200], [250, 220]]], credit="made-up heights " + "and a long tail " * 20),
        made(one, "streams", lines=[[[0, 300], [20, -300]]], credit="made-up heights " + "and a long tail " * 20)]
red_tiles([HOME])
PICTURE = frame.cut(None, one, "picture")

# no file that is saved can be drawn from the square, whoever calls
SHEET = {**CUTS[1], "lines": [[[-600, 0], [600, 0]]], "half": HALF}
for draw in (frame.svg, frame.png):
    for cuts_, fr in (([CUTS[1]], wide), ([CUTS[0], SHEET], one), ([SHEET], wide)):
        try:
            draw(cuts_, fr)
        except ValueError as e:
            assert not re.search(r"\d", str(e)) and str(e).endswith("."), "a plain sentence, no number and no place"
        else:
            raise AssertionError("a file was drawn past the cells")


def read(text: str):
    """The SVG as XML, checked for what it must not hold: (root, its words, its points)."""
    root = ET.fromstring(text)
    ns = "{http://www.w3.org/2000/svg}"
    words, points = [], []
    for el in root.iter():
        assert el.tag in (ns + "svg", ns + "path", ns + "text"), "no clip, mask, metadata, title, image or link"
        assert "id" not in el.attrib and "class" not in el.attrib
        assert not any("href" in k or k.startswith("data-") for k in el.attrib)
        if el.tag == ns + "text":
            words.append(el.text)
        if el.tag == ns + "path":
            d = el.attrib["d"]
            assert re.fullmatch(r"(M-?\d+,-?\d+( -?\d+,-?\d+)+Z?)+", d), "whole metres"
            points += [(int(x), -int(y)) for x, y in re.findall(r"(-?\d+),(-?\d+)", d)]
    assert "url(" not in text and "<!" not in text and "<?" not in text
    return root, words, points


text = frame.svg(CUTS + [PICTURE], one)
root, words, points = read(text)
assert points and all(frame.inside(one, x, y) for x, y in points), "every point is inside"
said = " ".join(words)
for credit in (OSM, "made-up footprints", AWKWARD, "made-up heights"):
    assert said.count(credit) == 1, "each source once"
assert "made-up satellite" not in said, "no picture in the SVG, so no credit for one"
assert "test-node" not in text and not re.search(r"21\.5\d|80\.2\d", text), "no name, no degree of the place"
assert frame.NOTE["en"] not in said and not re.search(r"20\d\d", said), "the credits and nothing else"
assert said.count("and a long tail") == 20 and len(words) > 4, "a long credit is wrapped, not cut"
view = [float(v) for v in root.attrib["viewBox"].split()]
west, south, east, north = metres_of(one)
assert view[0] < west and view[1] < -north and view[0] + view[2] > east and view[1] + view[3] > -south
assert all(-north < float(t.attrib["y"]) <= view[1] + view[3] and float(t.attrib["y"]) > -south
           for t in root if t.tag.endswith("text")), "the words are under the drawing and in the file"
assert read(frame.svg(CUTS, other))[1] == words and frame.svg(CUTS, other) == frame.svg(CUTS, one), \
    "two houses in one cell, one file"

empty = [made(one, s, credit="nothing drawn") for s in frame.SHAPES[:-1]]
_, words, points = read(frame.svg(empty, one))
assert words == [] and len(points) == (len(one.outline[0]) - 1) * 2, \
    "looked for and nothing there: the cell and its outline only, and no source named"

# a shape the node does not have is named, so that blank ground is not read as a place with no buildings
ABSENT = "Not in this drawing: "
for gone, named in ((("buildings", "green", "roads"), "buildings, green areas and roads."), (("contours",), "contour lines."),
                    (("water", "streams"), "water and streams.")):
    kept = [c for c in empty if c["shape"] not in gone]
    assert " ".join(read(frame.svg(kept, one))[1]) == ABSENT + named, gone
    assert frame._words(kept + [PICTURE], True)[-1] == ABSENT + named and frame._words(kept, False) == [ABSENT + named], \
        "in the picture too, and the satellite is not on the list"
assert ABSENT not in " ".join(read(frame.svg(empty, one))[1])

# some cells have no shapes: which shapes, for how many, once for each number and in English
seven = frame.frame((LAT, LON), sorted(h3.grid_disk(HOME, 1)))
short = [made(seven, "buildings", [square(0, 0, 40)], credit=OSM, reached=3),
         made(seven, "green", reached=5), made(seven, "roads", lines=[[[0, 0], [90, 0]]], credit=OSM, reached=3),
         made(seven, "contours", lines=[[[0, 0], [90, 9]]], credit="made-up heights")]
said = " ".join(read(frame.svg(short, seven))[1])
assert said.count("Buildings and roads are drawn for 3 of the 7 cells.") == 1, said
assert said.count("Green areas are drawn for 5 of the 7 cells.") == 1, said
assert said.count(" are drawn for ") == 2 and "Somebody" not in said, said
short = [made(seven, s, credit=OSM, reached=2) for s in ("buildings", "green", "roads")]
said = " ".join(read(frame.svg(short + [made(seven, s) for s in ("water", "contours", "streams")], seven))[1])
assert said == "Buildings, green areas and roads are drawn for 2 of the 7 cells.", said
assert "reached" not in short[0] and json.loads(json.dumps(short[0])) == short[0], "the number is not in the answer"
# the node's own page says it beside the drawing, so the answer has those words alone too, and only when some are missing
assert short[0]["partly"] == {"en": "There are shapes for 2 of the 7 cells.", "id": "Bentuk hanya tersedia untuk 2 dari 7 sel.",
                              "es": "Hay formas para 2 de las 7 celdas."}, short[0].get("partly")
assert all(short[0]["note"][k] == f"{frame.NOTE[k]} {v}" for k, v in short[0]["partly"].items()), "two different words for one thing"
for whole in (made(seven, "green", credit=OSM, reached=7), made(seven, "water", credit=OSM), made(one, "roads", credit=OSM, reached=1)):
    assert "partly" not in whole and whole["note"] == frame.NOTE, ("every cell has its shapes and the answer says otherwise", whole["shape"])


def words_strip(im, fr):
    """The part of the PNG under the box round the cells."""
    west, south, east, north = metres_of(fr)
    margin = 0.03 * max(east - west, north - south)
    top = int(im.width * (margin + north - south) / (east - west + 2 * margin)) + 8
    return im.crop((0, top, im.width, im.height)) if top < im.height else Image.new("RGB", (1, 1), PAPER)


def inked(im) -> int:
    return sum(n for n, c in im.getcolors(im.width * im.height) if sum(c) < 300)


red_tiles([HOME])
raw = frame.png(CUTS + [PICTURE], one)
im = clean(raw)
assert im.width == 1600 and red(im) == 0 and inked(words_strip(im, one)) > 500, "the size, no red, the words"
assert im.getpixel((2, 2)) == PAPER
without = clean(frame.png(CUTS, one))
assert without.width == im.width and without.height < im.height, "no picture, no line of credit for one"
assert red(without) == 0 and without.getpixel((500, 500)) == PAPER and im.getpixel((500, 500)) != PAPER, \
    "the picture is under the drawing"
small = clean(frame.png(CUTS + [PICTURE], one, width=400))
assert small.width == 400 and abs(small.height - im.height / 4) <= 2
for shape_cut in CUTS:
    alone, bare = clean(frame.png([shape_cut], one, width=500)), clean(frame.png([], one, width=500))
    assert alone.crop((0, 0, 500, 400)).tobytes() != bare.crop((0, 0, 500, 400)).tobytes(), shape_cut["shape"]
assert inked(words_strip(clean(frame.png(empty, one)), one)) == 0

# enlarged, as `png` lays it, the picture still stops at the edge: a pixel and a half past each side is paper
red_tiles([HOME])
large = frame._satellite(one, frame._picture(one), (1500, 1700))
corners = [mercator(lng, lat, 14) for lat, lng in h3.cell_to_boundary(HOME)]
west, north = min(x for x, _ in corners), min(y for _, y in corners)
across = large.width / (max(x for x, _ in corners) - west)
down = large.height / (max(y for _, y in corners) - north)
on_it = [((x - west) * across, (y - north) * down) for x, y in corners]
centre = (large.width / 2, large.height / 2)
for (x1, y1), (x2, y2) in zip(on_it, on_it[1:] + on_it[:1]):
    nx, ny = (y2 - y1) / math.hypot(x2 - x1, y2 - y1), (x1 - x2) / math.hypot(x2 - x1, y2 - y1)
    if nx * (x1 - centre[0]) + ny * (y1 - centre[1]) < 0:
        nx, ny = -nx, -ny                               # the side of the line away from the cell
    for i in range(1, 200):
        x, y = x1 + (x2 - x1) * i / 200, y1 + (y2 - y1) * i / 200
        at = (x + 1.5 * nx, y + 1.5 * ny)
        if 0 <= at[0] < large.width and 0 <= at[1] < large.height:
            assert large.getpixel((int(at[0]), int(at[1]))) == PAPER, "nothing of the picture past the edge"
        if 10 < i < 190:                                # and no ragged band of paper inside it either
            assert large.getpixel((int(x - 2 * nx), int(y - 2 * ny))) != PAPER, "the picture reaches the edge"

red_tiles([HOME], skip=1)
gone = clean(frame.png(CUTS + [PICTURE], one))
assert gone.tobytes() == without.tobytes(), "the picture gone since the cut: the drawing still, and no credit for it"
TILES.unlink()

# a contour line is a hair: over the picture it has to be told from the ground at a glance
red_tiles([HOME])
level_line = made(one, "contours", lines=[[[-200, 0], [200, 0]]], credit="made-up heights")
grey = Image.open(BytesIO(frame.png([level_line, PICTURE], one))).convert("L")
column = [grey.getpixel((800, y)) for y in range(300, 1300)]
assert max(column) - min(column) > 40, f"{max(column) - min(column)} levels of grey between a contour and the ground"
TILES.unlink()


# ---------------------------------------------------------------- the routes
os.environ.update(ADMIN_TOKEN="admin-tok", ACT_TOKEN="act-tok")
settings._cache["rows"].update(SHARE_LEVEL="open", BACKUP_TOKEN="backup-tok")

import inspect             # noqa: E402
import logging             # noqa: E402
import threading           # noqa: E402
from urllib.parse import unquote       # noqa: E402

import psycopg             # noqa: E402
from fastapi.testclient import TestClient      # noqa: E402

import cells               # noqa: E402
import main                # noqa: E402

FILES = ("cell.svg", "cell.png")
PLACE = re.compile(r"21\.5\d|80\.2\d|" + HOME)        # what no answer and no line of the log may hold


class Log(logging.Handler):
    """Everything the app logs, with any traceback that came along."""
    said = ""

    def emit(self, record):
        Log.said += logging.Formatter("%(message)s").format(record) + "\n"


logging.getLogger().handlers = [Log()]
logging.getLogger().setLevel(logging.DEBUG)


class Cur:
    """A database with no table in it, or one that fails with a place in the error's text, as PostGIS does."""
    fails = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    transaction = cursor = lambda self: self

    def execute(self, *_):
        if self.fails:
            raise psycopg.errors.InternalError_(f"TopologyException: side location conflict at {LON} {LAT}")

    def fetchone(self):
        return {"ok": False}


db = Cur()
cells._db = lambda: db
cells.load = lambda cur, home_cell: {home_cell}         # the real one is read in tests/test_frame_pg.py
ask = TestClient(main.app)
KEY = {"Authorization": "Bearer act-tok"}


def refused(path: str, status: int) -> str:
    """The plain sentence of an answer that hands nothing out."""
    got = ask.get(path, headers=KEY)
    assert got.status_code == status, (path, got.status_code)
    assert got.headers.get("cache-control") == "no-store", (path, status, "may be kept")
    assert set(got.json()) == {"detail"} and not PLACE.search(got.text), path
    return got.json()["detail"]


# without the household's token there is nothing, whatever the share level; the backup token is not the household's
for level_ in ("off", "open"):
    settings._cache["rows"]["SHARE_LEVEL"] = level_
    for path in [f"/frame/{s}{asked}" for s in frame.SHAPES + FILES for asked in ("", "?sheet=1")]:
        assert ask.get(path).status_code in (401, 403), path
        assert ask.get(path, headers={"Authorization": "Bearer wrong"}).status_code in (401, 403), path
        got = ask.get(path, headers={"Authorization": "Bearer backup-tok"})
        assert got.status_code == 401 and got.headers.get("cache-control") == "no-store", path

# nothing fetched yet: the sentence that says what to run
TILES.unlink(missing_ok=True)
(TERRAIN / "drawing.json").unlink(missing_ok=True)
for shape in frame.SHAPES:
    assert refused(f"/frame/{shape}", 404) == frame.missing(shape)
for name in FILES:
    assert refused(f"/frame/{name}", 404) == frame.missing("buildings"), "no shape at all: no empty file"
said = refused("/frame/houses", 404)
assert all(s in said for s in frame.SHAPES) and "houses" not in said
refused("/frame/cell.gif", 404)

# cells on both sides of the 180th meridian have a sentence of their own
os.environ.update(NODE_LAT="10.0", NODE_LON="180.0")
for path in frame.SHAPES + FILES:
    assert "180° meridian" in refused(f"/frame/{path}", 404), path
os.environ.update(NODE_LAT="", NODE_LON="")
for path in ("roads",) + FILES:
    assert "Set its address" in refused(f"/frame/{path}", 404), "a node with no place"
os.environ.update(NODE_LAT=str(LAT), NODE_LON=str(LON))

# the square is the page's own: asked for by name, for the same reader, and a shape that has none answers the cells
real = frame.cut
bigger = {**CUTS[1], "lines": [[[-600, 0], [600, 0]]], "half": HALF}
frame.cut = lambda cur, fr, shape: (bigger if fr.half else CUTS[1]) if shape == "roads" else \
    None if fr.half else {c["shape"]: c for c in CUTS}.get(shape)
assert ask.get("/frame/roads?sheet=1", headers=KEY).json() == bigger
assert ask.get("/frame/water?sheet=1", headers=KEY).json() == {**CUTS[3], "half": None}
for asked in ("", "?sheet=", "?sheet=0", "?sheet=2", "?sheet=true", "?half=600"):
    got = ask.get(f"/frame/roads{asked}", headers=KEY)
    assert got.status_code == 200 and got.json() == CUTS[1], asked
for name in FILES:
    assert ask.get(f"/frame/{name}?sheet=1", headers=KEY).content == ask.get(f"/frame/{name}", headers=KEY).content, name
frame.cut = real
red_tiles([HOME], z=16, over=wide.corners)
got = ask.get("/frame/picture?sheet=1", headers=KEY)
assert got.content == frame.picture(wide) and got.headers["x-half"] == str(HALF)
assert unquote(got.headers["x-credit"]) == "made-up satellite" and got.headers["cache-control"] == "no-store"
got = ask.get("/frame/picture", headers=KEY)
assert got.content == frame.picture(one) and "x-half" not in got.headers
red_tiles([HOME], z=18)
got = ask.get("/frame/picture?sheet=1", headers=KEY)
assert got.content == frame.picture(one) and "x-half" not in got.headers, "the cell's picture, and it says so"
# a node that holds several cells is always answered with all of them, never with a square round one
real_load, cells.load = cells.load, lambda cur, home_cell: set(two_cells)
red_tiles(two_cells, z=16, over=wide.corners)
got = ask.get("/frame/picture?sheet=1", headers=KEY)
assert got.content == frame.picture(pair) and "x-half" not in got.headers, "all the cells, and no square"
real, frame.cut = frame.cut, lambda cur, fr, shape: bigger if fr.half else CUTS[1]
assert ask.get("/frame/roads?sheet=1", headers=KEY).json() == {**CUTS[1], "half": None}
frame.cut, cells.load = real, real_load
TILES.unlink()
for shape in frame.SHAPES:
    assert refused(f"/frame/{shape}?sheet=1", 404) == frame.missing(shape)

# a shape as it was cut, and the picture as an image with its credit beside it
cut = frame.cut
drawn = {c["shape"]: c for c in CUTS}
frame.cut = lambda cur, fr, shape: cut(cur, fr, shape) if shape == "picture" else drawn.get(shape)
got = ask.get("/frame/roads", headers=KEY)
assert got.status_code == 200 and got.json() == drawn["roads"] and got.headers["cache-control"] == "no-store"
red_tiles([HOME])
got = ask.get("/frame/picture", headers=KEY)
assert got.headers["content-type"] == "image/png" and got.content == frame.picture(one)
assert unquote(got.headers["x-credit"]) == "made-up satellite" and got.headers["cache-control"] == "no-store"

# the two files: every shape there is, under a name that says nothing of the node
for name, kind in zip(FILES, ("image/svg+xml", "image/png")):
    got = ask.get(f"/frame/{name}", headers=KEY)
    assert got.status_code == 200 and got.headers["content-type"].split(";")[0] == kind
    assert got.headers["content-disposition"] == f'attachment; filename="{name}"'
    assert got.headers["cache-control"] == "no-store" and not PLACE.search(str(got.headers) + str(got.url))
    order = [drawn[s] for s in frame.SHAPES if s in drawn]
    assert got.content == (frame.svg(order, one).encode() if name == "cell.svg" else frame.png(order + [PICTURE], one))
for shape in ("buildings", "water", "streams"):         # some shapes were never fetched: the others are drawn
    del drawn[shape]
assert ask.get("/frame/cell.svg", headers=KEY).text == frame.svg([drawn[s] for s in frame.SHAPES if s in drawn], one)
drawn.clear()
assert ask.get("/frame/cell.png", headers=KEY).status_code == 200, "a picture alone is still something to save"
assert refused("/frame/cell.svg", 404) == frame.missing("buildings"), "an SVG holds no picture, so it would be empty"

# one drawing at a time, and never where the node answers everybody else
drawn.update({c["shape"]: c for c in CUTS})
now, most, satellite = [], [], frame._satellite


def slow(*args):
    now.append(1)
    most.append(len(now))
    time.sleep(0.1)
    now.pop()
    return satellite(*args)


frame._satellite = slow
callers = [threading.Thread(target=ask.get, args=(p,), kwargs={"headers": KEY})
           for p in ("/frame/cell.png", "/frame/picture", "/frame/cell.png")]
for c in callers:
    c.start()
for c in callers:
    c.join()
frame._satellite = satellite
assert most == [1, 1, 1], f"{max(most)} drawings at once"
assert not any(inspect.iscoroutinefunction(r.endpoint) for r in frame.router.routes)

# what fails says one plain sentence: nothing of the error in the answer or in the log
Log.said = ""


def fails(*_, **__):
    raise ValueError(f"damaged near {LAT}, {LON}")


for part in ("svg", "png", "picture"):
    kept = getattr(frame, part)
    setattr(frame, part, fails)
    path = "/frame/picture" if part == "picture" else f"/frame/cell.{part}"
    assert refused(path, 503) == frame.FAILED, part
    setattr(frame, part, kept)
frame.cut, db.fails = cut, True
for path in ("buildings", "roads", "green") + FILES:
    assert refused(f"/frame/{path}", 503) == frame.FAILED, path
cells._db = fails                                       # the database is not there at all
assert refused("/frame/roads", 503) == frame.FAILED
os.environ["NODE_LAT"] = "80.2634l"                     # and a place typed wrong
assert refused("/frame/roads", 503) == frame.FAILED
assert "planetai doctor" in frame.FAILED
assert "no drawing, InternalError_" in Log.said and "no drawing, ValueError" in Log.said, "the kind of error is said"
assert not PLACE.search(Log.said) and "Traceback" not in Log.said and "damaged" not in Log.said, "nothing in the log"
TILES.unlink()

print("  ✓ frame: metres from the cell's middle, inside, the drawing's guards, what to run, the picture's tiles, "
      "the picture, the square the page reads, the two files and their routes")
