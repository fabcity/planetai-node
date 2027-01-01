"""What the Map door asks, answered with no database: made-up ground over the open ocean, measured and ranked by the
node's own code. Five thousand buildings and two hundred notes, so the browser check moves a full map."""
import io
import itertools
import math
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

import h3
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import frame  # noqa: E402
import ground  # noqa: E402
import kilometre  # noqa: E402
import packs  # noqa: E402
import questions  # noqa: E402
from issues import geometry  # noqa: E402

SEA = (-21.5, 80.3)
MID = ground.middle(*SEA)
HOME = h3.latlng_to_cell(*SEA, 8)
FRAME = frame.frame(SEA, [HOME])
MAP_AT, SEEN_AT = "2026-09-06", "2026-09-07"
EAST = 111320 * math.cos(math.radians(SEA[0]))
AT = dict(zip(("lat", "lon"), MID))


def _lonlat(x, y):
    """Metres east and north of the middle, as lon, lat."""
    return [round(AT["lon"] + x / EAST, 7), round(AT["lat"] + y / 111320, 7)]


def _shape(kind, type_, coordinates, **more):
    return {"type": "Feature", "properties": {"kind": kind, **more}, "geometry": {"type": type_, "coordinates": coordinates}}


def _box(x, y, r):
    return [[_lonlat(x - r, y - r), _lonlat(x + r, y - r), _lonlat(x + r, y + r), _lonlat(x - r, y + r), _lonlat(x - r, y - r)]]


def _ground():
    rng = random.Random(8)

    def somewhere(far=1100):
        d, a = far * rng.random() ** .5, rng.random() * math.tau
        return d * math.cos(a), d * math.sin(a)
    out = [_shape("green", "Polygon", _box(*somewhere(900), rng.randint(35, 80))) for _ in range(40)]
    for i in range(-10, 11):                       # streets that wander a little, each way
        for turn in (False, True):
            line = [(t, i * 105 + 30 * math.sin(t / 230 + i)) for t in range(-1100, 1101, 100)]
            out.append(_shape("road", "LineString", [_lonlat(*(p[::-1] if turn else p)) for p in line]))
    for i in range(5000):
        x, y = somewhere()
        out.append(_shape("sat" if i % 6 == 0 else "building", "Polygon", _box(x, y, 3 + rng.random() * 5)))
    out += [_shape("poi", "Point", _lonlat(*somewhere(900)), name=f"made-up place {n}") for n in range(1, 41)]
    return out


GROUND = _ground()


def _plan(q: dict) -> dict:
    wanted = set((q.get("kinds") or ["building,green,road,poi,sat"])[0].split(","))
    return {"type": "FeatureCollection", "center": [AT["lon"], AT["lat"]],
            "features": [f for f in GROUND if f["properties"]["kind"] in wanted]}


def _cells(size: str) -> list:
    res = kilometre.SIZES[size]
    rows = []
    for n, cid in enumerate(kilometre.touching(MID, 1000, res), 1):
        ring = [[round(v) for v in FRAME.metres(lng, lat)] for lat, lng in h3.cell_to_boundary(cid)]
        far = max(math.hypot(x, y) for x, y in ring)
        inside = 100 if far < 1000 else 70 if far < 1100 else 30
        share = dict(zip(kilometre.SHARES, kilometre.hundred([10 + n % 23, 20 + (n * 7) % 31, 8 + n % 5, n % 4, 30])))
        built, only = (n * 13) % 90 + 4, (n * 5) % 11
        names = [{"name": f"made-up place {n}", "group": "food"}] if n % 4 == 0 else []
        rows.append({"n": n, "inside": inside, "outline": ring + ring[:1], "map": built, "satellite": built + only,
                     "only_satellite": only, "road_m": (n * 37) % 420, "path_m": (n * 19) % 180, "names": names, "share": share})
    kilometre.rank(rows)
    for r in rows:
        key = kilometre.kind(r)
        r["kind"] = {"key": key, **kilometre.KINDS[key]}
    return rows


LIST = {size: _cells(size) for size in kilometre.SIZES}


def _kilometre(q: dict) -> dict:
    size = (q.get("cells") or ["small"])[0]
    return {"cells": size, "edge_m": ground._edge_m(h3.latlng_to_cell(*MID, kilometre.SIZES[size])),
            "radius_m": 1000, "map_at": MAP_AT, "satellite_at": SEEN_AT, "list": LIST[size]}


def _meta(q: dict) -> dict:
    """A node that holds its satellite picture and neither a street map nor a drone mosaic."""
    return {"layers": {"imagery": {"attribution": "Contains modified Copernicus Sentinel data 2026", "from": "2025-10-01",
                                   "to": "2026-09-30", "metres_per_pixel": 10}},
            "on_disk": {"vector": False, "imagery": True, "drone": False, "glyphs": False, "wind": False},
            "fetch": {"vector": "planetai run place basemap --only vector", "drone": "planetai run place basemap --only drone",
                      "imagery": "planetai run earth-engine basemap"}}


def _numbers(q: dict, name: str, default: str = "") -> list:
    return [float(v) for v in (q.get(name) or [default])[0].split(",")]


def _grid(q: dict) -> dict:
    return geometry.grid(*_numbers(q, "bbox"), int((q.get("res") or ["8"])[0]), *SEA)


def _rings(q: dict) -> dict:
    return {"rings": geometry.rings(*SEA, _numbers(q, "km", "1,10"))}


def _measure(q: dict) -> dict:
    return geometry.measure([tuple(float(v) for v in p.split(",")) for p in q["path"][0].split(";")])


PALETTE = {"1": "#FFFFFF", "2": "#FFE600", "3": "#9BFF2E", "4": "#00E5FF", "5": "#FF3DCB", "6": "#FF3B30"}
WHEN = "2026-09-07T03:00:00+00:00"
MAPS = [{"id": 1, "name": "Made-up notes", "owner": "Made-up", "agent": None, "pack": None, "from_node": None, "shared": False},
        {"id": 2, "name": "Made-up bus stops", "owner": None, "agent": None, "pack": "made-up", "from_node": None, "shared": False}]


def _made() -> list:
    """Two hundred notes to move a full map, as the node lists them, and a map a pack drew."""
    rng = random.Random(200)
    out = []
    for i in range(200):
        x, y = rng.uniform(-700, 700), rng.uniform(-700, 700)
        type_, coords = (("Point", _lonlat(x, y)), ("LineString", [_lonlat(x, y), _lonlat(x + 40, y + 25)]),
                         ("Polygon", _box(x, y, 14)))[i % 3]
        out.append(_mark(i + 1, ("note", "line", "area")[i % 3], {"type": type_, "coordinates": coords},
                         note=f"made-up note {i + 1}", drawn_by="Made-up", colour=(2, 4, 5)[i % 3]))
    for i in range(24):                                               # what a pack draws, on a map of its own and in other colours
        x, y = 90 * (i % 6) - 225, 90 * (i // 6) - 135
        type_, coords = (("Point", _lonlat(x, y)), ("LineString", [_lonlat(x, y), _lonlat(x + 60, y + 10)]))[i % 2]
        out.append(_mark(201 + i, ("note", "line")[i % 2], {"type": type_, "coordinates": coords}, map_id=2,
                         note=f"made-up stop {i + 1}", drawn_by="made-up-pack", colour=(3, 6)[i % 2]))
    return out


def _mark(id_: int, kind: str, geometry_: dict, **more) -> dict:
    return {"id": id_, "map_id": 1, "kind": kind, "colour": 2, "label": None, "note": None, "capture_id": None,
            "length_m": 47 if kind == "line" else None, "area_m2": 784 if kind == "area" else None, "drawn_by": "",
            "created_at": WHEN, "updated_at": WHEN, "geometry": geometry_, **more}


MARKS = _made()


def _maps(q: dict) -> dict:
    return {"maps": [{**m, "marks": len(_on(m["id"])), "colours": sorted({k["colour"] for k in _on(m["id"])})} for m in MAPS],
            "palette": PALETTE}


def _on(map_id: int) -> list:
    return [m for m in MARKS if m["map_id"] == map_id]


CAPTURES = [{"id": 7, "kind": "phone", "note": "a made-up gate", "ts": WHEN}]


def _captures(q: dict) -> list:
    return CAPTURES


def _new_capture(found, q: dict, body: dict) -> tuple:
    CAPTURES.insert(0, {"id": CAPTURES[0]["id"] + 1, "kind": "phone", "note": None, "ts": WHEN})
    return 200, {"capture": CAPTURES[0]}


def _new_mark(found, q: dict, body: dict) -> tuple:
    props = body.get("properties") or {}
    mark = _mark(max((m["id"] for m in MARKS), default=0) + 1, props.get("kind") or "note", body["geometry"], map_id=int(found[1]),
                 note=props.get("note"), capture_id=props.get("image"), drawn_by=body.get("actor") or "")
    MARKS.append(mark)
    return 200, {"mark": mark}


CHANGED = itertools.count(1)
SAY = {"en": "Somebody changed this drawing while you had it.", "es": "Alguien cambió este dibujo mientras lo tenías.",
       "id": "Seseorang mengubah gambar ini saat Anda membukanya."}


def _change(found, q: dict, body: dict) -> tuple:
    mark = next((m for m in MARKS if m["id"] == int(found[1])), None)
    if mark is None:
        return 404, {"detail": "no such drawing"}
    if body.get("seen") != mark["updated_at"]:
        return 409, {"detail": {"say": SAY, "mark": mark}}
    mark.update(geometry=body.get("geometry") or mark["geometry"], note=body.get("note", mark["note"]),
                capture_id=body.get("image"), updated_at=(datetime.fromisoformat(WHEN) + timedelta(seconds=next(CHANGED))).isoformat())
    return 200, {"mark": mark}


def _take_away(found, q: dict, body: dict) -> tuple:
    mark, seen = next((m for m in MARKS if m["id"] == int(found[1])), None), (q.get("seen") or [None])[0]
    if mark and seen and seen != mark["updated_at"]:
        return 409, {"detail": {"say": SAY, "mark": mark}}
    MARKS[:] = [m for m in MARKS if m is not mark]
    return 200, {"ok": True}


REDRAW = {"state": "idle", "at": None, "took_s": None, "changed": None, "why": None, "again_at": None,
          "editor": "https://www.openstreetmap.org/edit#map=17/0.00000/0.00000"}


def _redraw(q: dict) -> dict:
    """A run begun here has ended by the next time it is asked about."""
    asked = dict(REDRAW)
    if REDRAW["state"] == "running":
        REDRAW.update(state="done", took_s=3, changed={"buildings": 3, "roads": 1, "names": 0})
        asked = dict(REDRAW)
    return asked


def _new_redraw(found, q: dict, body: dict) -> tuple:
    REDRAW.update(state="running", at=WHEN, took_s=None, changed=None)
    return 202, dict(REDRAW)


def _drawing(q: dict) -> tuple:
    return b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"/>', "image/svg+xml"


def _notes_file(q: dict) -> tuple:
    return b"number,day,kind,words,east_m,north_m,length_m,area_m2\r\n", "text/csv; charset=utf-8"


def _questions(q: dict) -> dict:
    """The node's own questions, with some of what they read held."""
    held = [{"key": k, "state": "live", "usable": {"word": "usable"}} for k in ("buildings", "green", "weather", "air")]
    return {"schema": "questions-v0", "questions": questions.answer(questions.load(packs.manifests()), held, {})}


def _png(image) -> tuple:
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue(), "image/png"


TILE = _png(Image.blend(Image.effect_noise((256, 256), 50).convert("RGB"), Image.new("RGB", (256, 256), (58, 82, 60)), .65))


def _earth(q: dict) -> dict:
    return {"imagery": {"sentinel": list(range(2018, 2026)), "credit": ["Contains modified Copernicus Sentinel data, made-up years"]}}


def _year(q: dict) -> tuple:
    return TILE


ROUTES = {"/ground/meta": _meta, "/place/geojson": _plan, "/geo/grid": _grid, "/geo/rings": _rings, "/geo/measure": _measure,
          "/captures": _captures, "/place/maps": _maps, "/place/maps/1/marks": lambda q: {"marks": _on(1)},
          "/place/maps/2/marks": lambda q: {"marks": _on(2)}, "/questions": _questions,
          "/place/redraw": _redraw, "/frame/cell.svg": _drawing, "/frame/cell.png": lambda q: TILE, "/place/maps/1/notes.csv": _notes_file,
          "/ground/imagery/tile": lambda q: TILE}                     # tools/next_serve.py gives every tile address this one
if not (Path(__file__).parent / "place.py").exists():                 # the Place door answers these three where it is built
    ROUTES |= {"/place/kilometre": _kilometre, "/earth": _earth, "/earth/frame.png": _year}

WRITES = [("POST", r"/captures", _new_capture), ("POST", r"/place/maps/(\d+)/marks", _new_mark), ("PATCH", r"/place/marks/(\d+)", _change),
          ("DELETE", r"/place/marks/(\d+)", _take_away), ("POST", r"/place/redraw", _new_redraw)]
