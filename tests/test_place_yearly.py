"""The place pack's satellite half: the footprints and the yearly count (packs/place/satellite.py, adapter.py satellite_refresh).

Open Buildings Temporal keeps `building_fractional_count` as a fraction of a building on each 0.5 m pixel, and Earth
Engine's pyramid for it is the mean. Google's own example, "How to compute building count for a given AOI", sums at a
coarser scale and multiplies by (scale × 2)² "to recover sum at original 50cm resolution". Until 18 Nov 2026 yearly()
summed at 4 m and multiplied by nothing: node #1 read 128 buildings in the circle where the footprints count 5994.

The Earth Engine below is a town spread evenly over the ground, reduced the way Earth Engine reduces: a pixel carries
the mean of the 0.5 m pixels under it, and a sum adds one value for each pixel. A mosaic is reduced in EPSG:4326, so
at a scale of s metres a pixel is s metres tall and s × cos(latitude) wide. Nothing here reaches Earth Engine or a
database."""
import contextlib
import io
import json
import math
import os
import runpy
import sys
import types
from datetime import datetime, timezone

sys.path.insert(0, "packs/place")
import adapter as place          # noqa: E402
import satellite as S            # noqa: E402

RADIUS = 1000
AREA = math.pi * RADIUS ** 2
TOWN = {2016: (5530.0, 4.1), 2019: (6820.0, 4.4), 2023: (8172.0, 4.8)}      # year: (buildings in the circle, mean height)
EPOCH = {int(datetime(y, 6, 30, 7, tzinfo=timezone.utc).timestamp()): y for y in TOWN}


class Image:
    """`at(a)` is what one pixel holds when it covers a square metres of ground."""
    def __init__(self, at): self.at = at
    def select(self, band): return Image(lambda a: {band: self.at(a)[band]})
    def _with(self, other, op):
        f = other.at if isinstance(other, Image) else (lambda a: {None: other})
        return Image(lambda a: {k: op(v, next(iter(f(a).values()))) for k, v in self.at(a).items()})
    def multiply(self, other): return self._with(other, lambda a, b: a * b)
    def divide(self, other): return self._with(other, lambda a, b: a / b)
    def gt(self, x): return self._with(x, lambda a, b: float(a > b))
    def updateMask(self, mask): return self                    # the town is built everywhere it is counted
    def reduceRegion(self, reducer, geometry, scale, maxPixels=None):
        a = scale ** 2 * math.cos(math.radians(geometry.lat))
        return Info({k: v * geometry.area / a if reducer == "sum" else v for k, v in self.at(a).items()})


class Info:
    def __init__(self, v): self.v = v
    def getInfo(self): return self.v
    def distinct(self): return self


class Collection:
    def __init__(self, epoch=None): self.epoch = epoch
    def filterBounds(self, g): return self
    def filter(self, epoch): return Collection(epoch)
    def aggregate_array(self, prop): return Info(list(EPOCH))
    def mosaic(self):
        n, h = TOWN[EPOCH[self.epoch]]
        per_pixel = n * 0.25 / AREA                             # the band: a building's share on one 0.5 m pixel
        return Image(lambda a: {"building_fractional_count": per_pixel, "building_height": h, "building_presence": 0.9})


ee = types.SimpleNamespace(
    Geometry=types.SimpleNamespace(Point=lambda xy: types.SimpleNamespace(buffer=lambda r: types.SimpleNamespace(area=math.pi * r ** 2, lat=xy[1]))),
    ImageCollection=lambda _id: Collection(),
    Filter=types.SimpleNamespace(eq=lambda prop, v: v),
    Reducer=types.SimpleNamespace(sum=lambda: "sum", mean=lambda: "mean"),
    Image=types.SimpleNamespace(pixelArea=lambda: Image(lambda a: {"area": a})))

# near the equator a 4 m pixel is almost square; at Cape Town it is a sixth narrower, and a flat 64 reads a fifth high
for lat, lon in ((-8.82, 115.16), (-33.98, 18.60)):
    got = S.yearly(ee, lat, lon, RADIUS)
    assert [y for y, _, _ in got] == [2016, 2019, 2023], got
    for (year, count, height), (n, h) in zip(got, TOWN.values()):
        assert abs(count - n) < 1, f"{year} at {lat}: the town has {n:.0f} buildings in the circle and yearly() counted {count:.1f} ({n / count:.2f} times off)"
        assert height == h, (year, height)
print("  yearly: the count is the buildings in the circle, not a sixty-fourth of them, at either latitude")

# The footprints are fetched a quadrant at a time, because Earth Engine hands over 5,000 features at once. The lines
# between the quadrants cross at the house, so a building cut on them points at it, and is counted twice or four times.
# This town is laid out in metres from a house in a made-up place, and it is cut only where the pack asks for a cut.
HOUSE, KY = (10.0, 20.0), 111_320
KX = KY * math.cos(math.radians(HOUSE[0]))


def block(x0, y0, x1, y1):
    return [[[HOUSE[1] + x / KX, HOUSE[0] + y / KY] for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0))]]


class Area:
    """A box in metres from the house, the circle that bounds it, if one does, and the circle cut out of it."""
    def __init__(self, box, r=None, hole=0): self.box, self.r, self.hole = box, r, hole
    def intersection(self, other, _error): return Area(self.box, other.r)
    def difference(self, other, _error): return Area(self.box, self.r, other.r)
    def touches(self, b):
        x0, y0, x1, y1 = (max(b[0], self.box[0]), max(b[1], self.box[1]), min(b[2], self.box[2]), min(b[3], self.box[3]))
        near, far = [min(max(0, a), b) for a, b in ((x0, x1), (y0, y1))], [max(-a, b) for a, b in ((x0, x1), (y0, y1))]
        return x0 <= x1 and y0 <= y1 and (self.r is None or math.hypot(*near) <= self.r) and math.hypot(*far) >= self.hole


class Building:
    def __init__(self, confidence, *boxes): self.confidence, self.boxes = confidence, boxes
    def touches(self, area): return any(area.touches(b) for b in self.boxes)
    def intersection(self, area, _error):
        return Building(self.confidence, *((max(b[0], area.box[0]), max(b[1], area.box[1]), min(b[2], area.box[2]), min(b[3], area.box[3]))
                                           for b in self.boxes if area.touches(b)))
    def geometry(self):
        rings = [block(*b) for b in self.boxes]
        return {"type": "Polygon", "coordinates": rings[0]} if len(rings) == 1 else {"type": "MultiPolygon", "coordinates": rings}
    def feature(self):
        return {"type": "Feature", "geometry": self.geometry(), "properties": {"confidence": self.confidence, "area_in_meters": 100.0}}


class Buildings(list):
    def filterBounds(self, area): return Buildings(b for b in self if b.touches(area))
    def filter(self, least): return Buildings(b for b in self if b.confidence >= least)
    def map(self, f): return Buildings(f(b) for b in self)
    def getInfo(self): return {"features": [b.feature() for b in self]}


INSIDE = [Building(0.70, (40, 40, 50, 50)),                              # in one quadrant
          Building(0.75, (40, 40.5, 50, 50.5)),                          # nearly the same outline, another building
          Building(0.80, (200, -5, 210, 5)),                             # on the parallel of the house
          Building(0.85, (-5, 300, 5, 310)),                             # on its meridian
          Building(0.90, (-6, -4, 4, 6)),                                # on both: the house itself
          Building(0.95, (RADIUS - 5, 20, RADIUS + 5, 30)),              # on the edge of the circle
          Building(0.99, (-30, 500, -4, 510), (4, 500, 30, 510))]        # one building in two parts, across the meridian
# drawn and not counted: in one quadrant, across the parallel of the house, and on the edge of the wider circle
SHAPES = RADIUS + 200
BETWEEN = [Building(0.72, (RADIUS + 50, 20, RADIUS + 60, 30)), Building(0.82, (-RADIUS - 90, -5, -RADIUS - 80, 5)),
           Building(0.92, (20, SHAPES - 5, 30, SHAPES + 5))]
OUTSIDE = [Building(0.50, (60, 60, 70, 70)), Building(0.50, (RADIUS + 50, 60, RADIUS + 60, 70)),       # not sure enough
           Building(0.90, (SHAPES + 50, 0, SHAPES + 60, 10))]                                          # too far


def corners(c):
    """What the pack asks Earth Engine for in degrees, as metres from the house."""
    return ((c[0] - HOUSE[1]) * KX, (c[1] - HOUSE[0]) * KY, (c[2] - HOUSE[1]) * KX, (c[3] - HOUSE[0]) * KY)


town = types.SimpleNamespace(
    Geometry=types.SimpleNamespace(Point=lambda xy: types.SimpleNamespace(buffer=lambda r: Area((-r, -r, r, r), r)), Rectangle=lambda c: Area(corners(c))),
    FeatureCollection=lambda _id: Buildings(INSIDE + BETWEEN + OUTSIDE), Filter=types.SimpleNamespace(gte=lambda prop, v: v))


class Kept:
    """A database that keeps the rows it is given."""
    rows = None
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return self
    def commit(self): pass
    def execute(self, sql, params=None): pass
    def executemany(self, sql, rows): self.rows = list(rows)


kept = Kept()
sure = sum(b.confidence for b in INSIDE) / len(INSIDE)
for shapes, beyond in ((SHAPES, BETWEEN), (RADIUS, [])):       # a wider circle for the shapes, and one circle for both
    count, mean = S.footprints(town, kept, *HOUSE, RADIUS, shapes)
    stored = [json.loads(r[3]) for r in kept.rows]
    for b in INSIDE + beyond:
        assert stored.count(b.geometry()) == 1, f"the building of confidence {b.confidence} is stored whole {stored.count(b.geometry())} times"
    assert len(stored) == len(INSIDE + beyond) and count == len(INSIDE), f"{len(INSIDE)} buildings to count and {len(beyond)} to draw, {len(stored)} rows and a count of {count}"
    counted = [r for r in kept.rows if r[4]]
    assert sorted(r[1] for r in counted) == sorted(b.confidence for b in INSIDE), "the rows say which are counted: all that touch the counting circle, its edge included"
    assert abs(mean - sure) < 1e-9 and abs(sum(r[1] for r in counted) / len(counted) - sure) < 1e-9, f"each building weighs once in the mean: {mean} for {sure}"
    assert {r[2] for r in kept.rows} == {100.0}, "and each keeps its own area"
print("  footprints: a building on a line between two quadrants is stored whole, once, and counted once; past the counting circle it is stored and not counted")

# A recount has to reach the readings. The node keeps the first value it files (app/store.py overwrites only a
# forecast still to come), and the series is dated 1 July of each year, so the low rows of a node that ran before the
# fix would outlive every refresh. And `planetai run place refresh` is another process: a poll that read the old count
# just before it must not be able to file the old rows back, so the recount writes its rows itself, over what stands.
ran = []


class Cur:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def execute(self, sql, params=None): ran.append((" ".join(sql.split()), params))


class Con:
    commits = 0
    def cursor(self): return Cur()
    def commit(self): Con.commits += 1


sys.modules["satellite"] = types.SimpleNamespace(init_ee=lambda: ee, footprints=lambda ee, con, lat, lon, r, shapes: ran.append(("footprints", r, shapes)) or (5994, 0.8),
                                                yearly=lambda ee, lat, lon, r: [(2016, 5530.0, 4.1), (2023, 8172.0, None)])
assert place.satellite_refresh(Con(), -8.82, 115.16, RADIUS) == 2
assert ran.pop(0) == ("footprints", RADIUS, 1200), "the footprints first, the series is read against them; counted to the radius, drawn to 1200 m"
sql = [s for s, _ in ran]
ups = [(s, p) for s, p in ran if s.startswith("INSERT INTO place_yearly")]
assert [p for _, p in ups] == [(2016, 5530.0, 4.1), (2023, 8172.0, None)] and all("ON CONFLICT (year) DO UPDATE SET buildings=EXCLUDED.buildings" in s for s, _ in ups), ups
gone = [i for i, s in enumerate(sql) if s.startswith("DELETE FROM readings")]
assert len(gone) == 1 and "sensor_id='place-point'" in sql[gone[0]] and ran[gone[0]][1] == (["sat_buildings_yearly", "sat_height_m_yearly"],), gone
filed = [(i, s, p) for i, (s, p) in enumerate(ran) if s.startswith("INSERT INTO readings")]
JULY = lambda y: datetime(y, 7, 1, tzinfo=timezone.utc)   # noqa: E731
assert [p for _, _, p in filed] == [(JULY(2016), "place-point", "sat_buildings_yearly", 5530.0), (JULY(2016), "place-point", "sat_height_m_yearly", 4.1),
                                    (JULY(2023), "place-point", "sat_buildings_yearly", 8172.0)], filed
assert all(i > gone[0] and "ON CONFLICT (sensor_id, metric, ts) DO UPDATE SET value = EXCLUDED.value" in s for i, s, _ in filed), "the recount is written over whatever stands, after the old rows go"
assert all("WHERE EXISTS (SELECT 1 FROM sensors WHERE sensor_id='place-point')" in s for _, s, _ in filed), "a node that has not filed its sensor yet has nothing to correct, and a reading without its sensor is refused"
assert Con.commits == 1, "the old rows go and the new count lands in one commit"
assert place.yearly_readings([(2016, 5530.0, 4.1), (2023, 8172.0, None)]) == [p for _, _, p in filed], "the poll files the same rows the recount wrote"
print("  recount: place_yearly is rewritten by year, and the readings are replaced in the same commit")

# every way a count is fetched goes through that one function: the monthly poll and `planetai run place refresh`
_adapter, _refresh = open("packs/place/adapter.py").read(), open("packs/place/refresh.py").read()
assert "satellite_refresh(con, lat, lon, radius)" in _adapter.split("def fetch(hc):")[1], "the poll does not run the satellite half"
assert "A.satellite_refresh(con, lat, lon, radius)" in _refresh, "`planetai run place refresh` does not run the satellite half"
assert _adapter.count("S.yearly(") == 1, "one place fetches the series"
assert "readings + yearly_readings(yearly)" in _adapter.split("def fetch(hc):")[1], "the poll files the series from place_yearly"


# the command itself, with no database and no network: whatever stops the satellite half, the map's result is said
class Db:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return Cur()
    def commit(self): pass


def says(script, lat, lon, **fakes):
    """What a command of the pack prints, run from its own file with `fakes` in the place of the modules it imports."""
    kept, out = {k: sys.modules.get(k) for k in fakes}, io.StringIO()
    os.environ.update(DATABASE_URL="postgresql://nowhere", NODE_LAT=str(lat), NODE_LON=str(lon))
    sys.modules.update(fakes)
    try:
        with contextlib.redirect_stdout(out):
            runpy.run_path(f"packs/place/{script}.py")
    finally:
        for k, v in kept.items():
            if v is None:
                del sys.modules[k]
            else:
                sys.modules[k] = v
    return out.getvalue()


HTTPX = types.SimpleNamespace(Client=lambda timeout: None)


def refresh_says(satellite_refresh):
    return says("refresh", -8.82, 115.16, httpx=HTTPX, psycopg=types.SimpleNamespace(connect=lambda url: Db()),
                adapter=types.SimpleNamespace(DDL="", refresh=lambda con, hc, lat, lon, r: 3510, satellite_refresh=satellite_refresh, shapes_radius=place.shapes_radius))


def stops(e):
    def f(con, lat, lon, r): raise e
    return f


assert "3510 features within 1000 m, the shapes to 1200 m, 8 years of Open Buildings recounted." in refresh_says(lambda con, lat, lon, r: 8)
assert "3510 features within 1000 m, the shapes to 1200 m, Open Buildings skipped (TimeoutError: )." in refresh_says(stops(TimeoutError())), "an exception with no message"
assert "3510 features within 1000 m, the shapes to 1200 m, Open Buildings skipped (SystemExit: place: the satellite half needs earthengine-api)." in refresh_says(stops(SystemExit("place: the satellite half needs earthengine-api\n      planetai packs install")))
print("  refresh: the poll and `planetai run place refresh` both recount, and the command says what it did when Earth Engine stops it")


# `planetai run place verify` fetches too. When the map cannot be fetched, place_runs still holds the point and the
# radius of the last fetch, so footprints fetched round the point of today would be stored beside another place's map.
class Moved(Db):
    """A node whose last fetch was round another point than the one in its settings now."""
    def cursor(self): return self
    def execute(self, sql, params=None):
        self.row = ("3.4",) if "PostGIS_Version" in sql else (datetime(2026, 11, 1, tzinfo=timezone.utc), RADIUS, 10.0, 20.0)
    def fetchone(self): return self.row


def verify_says(refresh):
    """(what it printed, what it asked the satellite for)"""
    asked = []
    sat = types.SimpleNamespace(init_ee=lambda: ee, footprints=lambda *a: asked.append("footprints") or (5994, 0.8),
                                yearly=lambda *a: asked.append("yearly") or [(2023, 6000.0, 4.0)])
    out = says("verify", 10.5, 20.5, httpx=HTTPX, psycopg=types.SimpleNamespace(connect=lambda url: Moved()), satellite=sat,
               adapter=types.SimpleNamespace(DDL="", metres=place.metres, moved=place.moved, refresh=refresh, shapes_radius=place.shapes_radius))
    return out, asked


out, asked = verify_says(lambda con, hc, lat, lon, r: 3510)
assert asked == ["footprints", "yearly"] and "\u2713 5: Open Buildings V3: 5994 footprints" in out and "\u2713 6:" in out, out
def no_map(con, hc, lat, lon, r): raise TimeoutError("Overpass is busy")   # noqa: E704


out, asked = verify_says(no_map)
assert "\u2717 3: OpenStreetMap via Overpass: Overpass is busy" in out, out
assert "footprints" not in asked, f"the map was not fetched, and the footprints were fetched all the same: {asked}"
assert "\u2713 4: Earth Engine credentials accepted" in out, f"the key is still checked: {out}"
assert "\u2717 5: Open Buildings V3: not fetched" in out and "6:" not in out, f"and what was left out is said: {out}"
print("  verify: with no map fetched it leaves the footprints as they are, and says so")


# The four nearest_* figures are measured from the middle of the node's res-8 cell and kept to the nearest 100 m, so two
# node points inside one cell store the same four numbers. The database is a fake that measures from whatever point
# the adapter hands METRICS_SQL, over the features the fetch kept.
import h3  # noqa: E402

_cell = h3.latlng_to_cell(-8.8277, 115.15418, 8)
_c, _v = h3.cell_to_latlng(_cell), h3.cell_to_boundary(_cell)
P1, P2 = [(_c[0] + 0.8 * (v[0] - _c[0]), _c[1] + 0.8 * (v[1] - _c[1])) for v in (_v[0], _v[3])]   # near opposite corners
_dlat, _dlon = 1 / 111320.0, 1 / (111320.0 * math.cos(math.radians(_c[0])))
# all four within PLACE_RADIUS_M less the cell's circumradius of the middle (about 480 m here), so all four are sure
FEATURES = {"school": [(_c[0] + 300 * _dlat, _c[1])], "health": [(_c[0], _c[1] + 200 * _dlon)],
            "market": [(-8.8301, 115.1520)], "worship": [(_c[0] - 250 * _dlat, _c[1] - 150 * _dlon)]}
handed = []


class PlaceCur:
    def __init__(self): self.row, self.description = None, None
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def execute(self, sql, params=None):
        if "place_runs ORDER BY" in sql and "radius_m" in sql:     # a recent run here: no refresh
            self.row = (datetime.now(timezone.utc), 1200, float(os.environ["NODE_LAT"]), float(os.environ["NODE_LON"]), 1000)
        elif "to_regclass" in sql:
            self.row = (False,)
        elif sql is place.METRICS_SQL:
            handed.append(params)
            # the features the fetch kept: those within PLACE_RADIUS_M of NODE_LAT, NODE_LON, as Overpass's around: does
            node = float(os.environ["NODE_LAT"]), float(os.environ["NODE_LON"])
            near = {k: min((place.metres(params["mlat"], params["mlon"], *f) for f in fs if place.metres(*node, *f) <= 1000), default=None)
                    for k, fs in FEATURES.items()}
            cols = ["buildings", "building_area_m2", "commercial_buildings", "roads_km", "green_area_m2", "school", "health", "market", "worship", "pois"]
            self.description = [types.SimpleNamespace(name=c) for c in cols]
            self.row = (100, 50000.0, 10, 3.0, 1000.0, near["school"], near["health"], near["market"], near["worship"], {})
        elif "n_features" in sql:
            self.row = (datetime(2026, 11, 1, tzinfo=timezone.utc), 1234)
    def fetchone(self): return self.row


class PlaceCon:
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def cursor(self): return PlaceCur()
    def commit(self): pass


place.psycopg = types.SimpleNamespace(connect=lambda url: PlaceCon())
os.environ["DATABASE_URL"] = "postgresql://nowhere"
got = []
for pt in (P1, P2):
    os.environ.update(NODE_LAT=str(pt[0]), NODE_LON=str(pt[1]))
    _, rows = place.fetch(None)
    got.append({m: v for _, _, m, v in rows if m.startswith("nearest_")})
assert set(got[0]) == {"nearest_school_m", "nearest_health_m", "nearest_market_m", "nearest_worship_m"}, got[0]
assert got[0] == got[1], f"two points in one cell must store the same nearest_* figures: {got}"
assert all(v % 100 == 0 for v in got[0].values()), f"each kept to the nearest 100 m: {got[0]}"
assert handed[0] == handed[1], "the query is handed one point for both"
print("  nearest: the four distances are from the middle of the node's cell, to the nearest 100 m")

# A place of worship 990 m from P1, on the side away from P2: inside P1's fetch, outside P2's. From the middle it is
# farther than the fetch reaches for every point of the cell, so neither point can be sure it is the nearest: no row.
_u = math.hypot((P1[0] - P2[0]) / _dlat, (P1[1] - P2[1]) / _dlon)
FEATURES["worship"] = [(P1[0] + 990 * (P1[0] - P2[0]) / _u, P1[1] + 990 * (P1[1] - P2[1]) / _u)]
got = []
for pt in (P1, P2):
    os.environ.update(NODE_LAT=str(pt[0]), NODE_LON=str(pt[1]))
    _, rows = place.fetch(None)
    got.append({m: v for _, _, m, v in rows if m.startswith("nearest_")})
assert got[0] == got[1], f"a place only one point's fetch reaches must give both points the same figures: {got}"
assert "nearest_worship_m" not in got[0], f"a nearest beyond what the fetch is sure of is kept as no row: {got[0]}"
print("  nearest: kept only when it is sure to be the nearest from the middle, whatever point the fetch was centred on")

# A refresh on a node whose image has no earthengine-api: init_ee leaves with SystemExit, which `planetai run place ...`
# prints and stops on. In the poll it costs the satellite's buildings, and the map's own rows are filed in that poll.
import logging  # noqa: E402

_run, _refresh_map, _said = PlaceCur.execute, place.refresh, []
PlaceCur.execute = lambda self, sql, params=None: setattr(self, "row", None) if "radius_m" in sql else _run(self, sql, params)   # no run yet
place.refresh = lambda con, hc, lat, lon, r: 1234
_say = logging.Handler()
_say.emit = lambda rec: _said.append(rec.getMessage())
place.log.addHandler(_say)
sys.modules.update(satellite=S, ee=None)            # the pack's own init_ee, where `import ee` fails
try:
    _, rows = place.fetch(None)
except SystemExit as e:
    rows = f"the fetch left with SystemExit ({str(e).splitlines()[0]})"
finally:
    PlaceCur.execute, place.refresh = _run, _refresh_map
    place.log.removeHandler(_say)
assert "buildings" in {r[2] for r in rows if len(r) == 4}, rows
skipped = [m for m in _said if "Open Buildings skipped" in m]
assert len(skipped) == 1 and "SystemExit" in skipped[0] and "needs earthengine-api" in skipped[0], _said
try:
    S.init_ee()
    raise AssertionError("init_ee went on without earthengine-api")
except SystemExit as e:
    assert "planetai packs install" in str(e), "a command run by hand still stops here and says what to install"
print("  poll: without earthengine-api the map's rows are filed and the log says the satellite half did not run")
print("place yearly tests pass")
