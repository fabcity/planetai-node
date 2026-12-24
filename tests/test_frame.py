"""app/frame.py without a database: the frame, what is inside it, the drawn lines' guards, the picture's tiles.

The place is made up, in the open sea. No assert prints a coordinate or a cell id.
Run: PYTHONPATH=app PACKS_DIR=packs python3 tests/test_frame.py
"""
import json
import math
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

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
(TERRAIN / "drawing.json").write_text("{")
assert frame._drawn(one, "contours") is None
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

print("  ✓ frame: metres from the cell's middle, inside, the drawing's guards, what to run, the picture's tiles")
