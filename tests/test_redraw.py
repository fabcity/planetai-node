"""Bringing the public map in again (POST and GET /place/redraw): one run at a time, at most every ten minutes, what
changed, the editor link, the wider view, and a street fetch that dies half way. Nothing here reaches the network.

Run: PYTHONPATH=app PACKS_DIR=packs python3 tests/test_redraw.py
"""
import atexit
import json
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))

TMP = Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, TMP, True)
# open ocean: the node stands off the middle of its cell, so the two are never the same place
HOME = (-30.0031, -125.0042)
os.environ.update(PACKS_DIR=str(ROOT / "packs"), PACK_OUT=str(TMP / "out"), NODE_VERSION="v0.94.0",
                  DATABASE_URL="postgresql://x:x@127.0.0.1:1/x", ADMIN_TOKEN="admintok", PACKS_ENABLED="",
                  NODE_LAT=str(HOME[0]), NODE_LON=str(HOME[1]), GROUND_WIDE_KM="", GROUND_WIDE_NAME="")

import settings              # noqa: E402
settings._cache = {"at": time.time() + 1e9, "rows": {"ACT_TOKEN": "acttok", "SHARE_LEVEL": "open"}}
import basemap as B          # noqa: E402
import ground                # noqa: E402
import main                  # noqa: E402
main._HOUSE["at"] = 1e12     # there is no database here to read the node's own sensors from
import redraw as R           # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

logging.disable(logging.CRITICAL)
c = TestClient(main.app)
KEY = {"Authorization": "Bearer acttok"}
HELD = {"buildings": {1: "a", 2: "b"}, "roads": {10: "r"}, "names": {1: "Hall"}}
R.held = lambda: HELD
G = TMP / "out/ground"
G.mkdir(parents=True)


def settle():
    for _ in range(600):
        got = c.get("/place/redraw", headers=KEY).json()
        if got["state"] != "running":
            return got
        time.sleep(0.05)
    raise AssertionError("the run never ended")


def child(body: str) -> list[str]:
    f = TMP / f"child{len(list(TMP.glob('child*.py')))}.py"
    f.write_text(body)
    return [sys.executable, str(f)]


# --- who may ------------------------------------------------------------------------------------
for headers in ({}, {"Authorization": "Bearer wrong"}):
    for r in (c.get("/place/redraw", headers=headers), c.post("/place/redraw", headers=headers)):
        assert r.status_code == 403 and "openstreetmap" not in r.text, (r.status_code, r.text)
settings._cache["rows"]["BACKUP_TOKEN"] = "backuptok"
for verb in (c.get, c.post):
    r = verb("/place/redraw", headers={"Authorization": "Bearer backuptok"})
    assert r.status_code == 401 and "openstreetmap" not in r.text, (r.status_code, r.text)
assert R._state["state"] == "idle"
print("  the household's alone")

# --- what runs ----------------------------------------------------------------------------------
cmds = R.steps()
assert [Path(x[1]).name for x in cmds] == ["refresh.py", "basemap.py"], cmds
assert cmds[1][2:] == ["--only", "vector", "--if-newer"] and all(x[0] == sys.executable for x in cmds), cmds
os.environ.update(GROUND_WIDE_KM="70", GROUND_WIDE_NAME="The island")
assert R.steps()[1][2:] == ["--only", "vector", "--if-newer", "--wide"]
os.environ.update(GROUND_WIDE_KM="", GROUND_WIDE_NAME="")
print("  the map first, then the street tiles where a newer build exists, and the wider cut when one is set")

# --- idle, the editor link -------------------------------------------------------------------------
got = c.get("/place/redraw", headers=KEY).json()
assert set(got) == {"state", "at", "took_s", "changed", "why", "again_at", "editor"}, got
assert got["state"] == "idle" and got["at"] is got["changed"] is got["why"] is got["again_at"] is None, got
mid = ground.middle(*HOME)
assert got["editor"] == f"https://www.openstreetmap.org/edit#map=17/{mid[0]:.5f}/{mid[1]:.5f}", got["editor"]
assert f"{HOME[0]:.4f}" not in got["editor"] and f"{HOME[1]:.4f}" not in got["editor"]
print("  the editor opens on the middle of the node's cell, never on the house")

# --- one at a time, then ten minutes ----------------------------------------------------------------
gate = TMP / "go"
R.steps = lambda: [child(f"import time, pathlib\nwhile not pathlib.Path({str(gate)!r}).exists(): time.sleep(0.02)\n")]
r = c.post("/place/redraw", headers=KEY)
assert r.status_code == 202 and r.json()["state"] == "running" and r.json()["at"], (r.status_code, r.text)
r = c.post("/place/redraw", headers=KEY)
assert r.status_code == 409 and set(r.json()["detail"]["say"]) == {"en", "es", "id"}, (r.status_code, r.text)
gate.write_text("")
got = settle()
assert got["state"] == "done" and got["took_s"] >= 0 and got["why"] is None, got
assert got["changed"] == {"buildings": 0, "roads": 0, "names": 0}, got
r = c.post("/place/redraw", headers=KEY)
assert r.status_code == 429 and r.json()["detail"]["again_at"] == got["again_at"], (r.status_code, r.text, got)
assert set(r.json()["detail"]["say"]) == {"en", "es", "id"} and 0 < int(r.headers["retry-after"]) <= 600, r.headers
assert c.get("/place/redraw", headers=KEY).json()["state"] == "done", "a refused press changes nothing"
print("  one run at a time (409), one every ten minutes (429, saying when)")

# --- changed counts what differs --------------------------------------------------------------------
assert R.differs(HELD, HELD) == {"buildings": 0, "roads": 0, "names": 0}
new = {"buildings": {1: "a", 2: "moved", 3: "c"}, "roads": {}, "names": {1: "Hall", 3: "Well"}}
assert R.differs(HELD, new) == {"buildings": 2, "roads": 1, "names": 1}
assert R.differs(new, HELD) == {"buildings": 2, "roads": 1, "names": 1}
seen = iter([HELD, new])
R.held = lambda: next(seen)
R._started = None
R.steps = lambda: [child("pass\n")]
assert c.post("/place/redraw", headers=KEY).status_code == 202
assert settle()["changed"] == {"buildings": 2, "roads": 1, "names": 1}
R.held = lambda: HELD
print("  changed counts what was added, taken away or moved")

# --- a street fetch that dies half way, in a real child ------------------------------------------------
# vector() as it is, with the planet's side of it stood in for: the process dies while the new tiles are being written.
tiles = G / "vector.mbtiles"
tiles.write_bytes(b"the tiles it had")
meta = G / "meta.json"
meta.write_text(json.dumps({"vector": {"build": "old.pmtiles", "rings_km": [300.0, 60.0, 12.0]}}))
DIE = f"""
import os, sys, json
sys.argv = ["basemap.py", "--only", "vector", "--if-newer"]
import importlib.util
spec = importlib.util.spec_from_file_location("bm", {str(ROOT / "packs/place/basemap.py")!r})
bm = importlib.util.module_from_spec(spec); spec.loader.exec_module(bm)
bm.get = lambda url, *a, **k: json.dumps([{{"key": "new.pmtiles", "version": "4"}}]).encode()
class P:
    maxz = 2
    def __init__(self, url): pass
    def locate(self, tid): return (tid, 1)
bm.PMTiles = P
bm.fetch_spans = lambda pm, locs: ({{k: b"tile" for k in locs}}, 1)
put, n = bm.put, []
def half(db, *a):
    n.append(1)
    if len(n) == 2:
        db.commit(); os._exit(9)
    put(db, *a)
bm.put = half
bm.OUT.mkdir(parents=True, exist_ok=True)
bm.vector(False, True)
"""
R._started = None
R.steps = lambda: [child("pass\n"), child(DIE)]
assert c.post("/place/redraw", headers=KEY).status_code == 202
got = settle()
assert got["state"] == "failed" and set(got["why"]) == {"en", "es", "id"}, got
assert got["why"] == R.WHY["tiles"], got
# the street tiles, the letters and the wider view are three files, and the first can be in when the next one fails
assert "not all of the street tiles" in got["why"]["en"], got["why"]
for word in ("unchanged", "siguen igual", "tidak berubah"):
    assert not any(word in text for text in got["why"].values()), got["why"]
assert tiles.read_bytes() == b"the tiles it had" and (G / "vector.mbtiles.part").is_file()
assert json.loads(meta.read_text())["vector"]["build"] == "old.pmtiles"
print("  a fetch that dies half way leaves the tiles it had, and says so in one sentence")
# ... and the first step failing says so and does not go on to the second
ran = TMP / "second"
R._started = None
R.steps = lambda: [child("import sys; sys.exit(1)\n"), child(f"open({str(ran)!r}, 'w').close()\n")]
assert c.post("/place/redraw", headers=KEY).status_code == 202
got = settle()
assert got["state"] == "failed" and got["why"] == R.WHY["map"] and not ran.exists(), got
# a run that cannot even read what it holds still ends
R._started = None
R.held = lambda: (_ for _ in ()).throw(RuntimeError("no database"))
assert c.post("/place/redraw", headers=KEY).status_code == 202
got = settle()
assert got["state"] == "failed" and got["changed"] is None, got
R.held = lambda: HELD
print("  a run never stays running")

# --- --if-newer, the real script with the network gone --------------------------------------------------
gone = TMP / "gone"
gone.mkdir()
(gone / "sitecustomize.py").write_text(
    "import urllib.request, urllib.error\n"
    "def no(*a, **k): raise urllib.error.URLError('the network is gone')\n"
    "urllib.request.urlopen = no\n")
before = (tiles.read_bytes(), meta.read_text())
run = subprocess.run([sys.executable, str(ROOT / "packs/place/basemap.py"), "--only", "vector", "--if-newer"],
                     capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(gone)}, timeout=60)
assert run.returncode != 0 and "network is gone" in run.stderr, run.stderr[-400:]
assert (tiles.read_bytes(), meta.read_text()) == before
view = c.get("/ground/meta").json()
assert view["on_disk"]["vector"] and view["layers"]["vector"]["build"] == "old.pmtiles", view
print("  with the network gone the node answers everything it did before")

import importlib.util                                                                     # noqa: E402


def script():
    spec = importlib.util.spec_from_file_location("bm", ROOT / "packs/place/basemap.py")
    bm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bm)
    return bm


bm = script()
CELL = bm.h3.latlng_to_cell(*HOME, 8)


def tiles_of(cell):
    bm.mbtiles(tiles, {"name": "vector", **({"cell": cell} if cell else {})}).commit()


tiles_of(CELL)
before = (tiles.read_bytes(), meta.read_text())
asked = []


def builds(url, *a, **k):
    asked.append(url)
    assert url.endswith("builds.json"), "nothing else is fetched when the build held is the newest: " + url
    return json.dumps([{"key": "old.pmtiles", "version": "4"}]).encode()


bm.get = builds
bm.vector(False, True)
assert len(asked) == 1 and (tiles.read_bytes(), meta.read_text()) == before
print("  --if-newer fetches nothing when the node holds the newest build")


class Fetching(Exception):
    pass


def fetches(url):
    raise Fetching


bm.PMTiles = fetches
for why, cell in (("another cell", bm.h3.latlng_to_cell(HOME[0] + 1, HOME[1], 8)), ("no cell written down", None)):
    tiles_of(cell)
    try:
        bm.vector(False, True)
    except Fetching:
        continue
    raise AssertionError(f"the tiles were cut around {why} and count as this node's")
tiles.write_bytes(b"not a database")
assert not bm.newest("vector", "old.pmtiles", bm.VECTOR_RINGS), "a file that cannot be read is cut again"
print("  tiles cut around another place are cut again, whatever their build")

# --- the wider view ------------------------------------------------------------------------------
with sqlite3.connect(G / "wide.mbtiles") as made:
    made.execute("CREATE TABLE tiles (zoom_level, tile_column, tile_row, tile_data)")
meta.write_text(json.dumps({"vector": {}, "wide": {"rings_km": [70.0], "name": "old"}}))
for km, name in (("", ""), ("", "The island"), ("70", "")):
    os.environ.update(GROUND_WIDE_KM=km, GROUND_WIDE_NAME=name)
    view = c.get("/ground/meta").json()
    assert set(view["layers"]) == {"vector"} and "wide" not in view["on_disk"] and "wide" not in view["fetch"], view
os.environ.update(GROUND_WIDE_KM="70", GROUND_WIDE_NAME="The island")
view = c.get("/ground/meta").json()
assert view["layers"]["wide"] == {"rings_km": [70.0], "name": "The island", "reach_km": 70.0}, view
assert view["on_disk"]["wide"] and view["fetch"]["wide"].endswith("--wide"), view
assert c.get("/ground/wide/0/0/0").status_code == 204
os.environ.update(GROUND_WIDE_KM="", GROUND_WIDE_NAME="")
print("  one wider view and its key, only on a node that set it and fetched it")

# the script cuts it from the same build, zoom 0 to 11
os.environ.update(GROUND_WIDE_KM="70", GROUND_WIDE_NAME="The island")
bm = script()
assert bm.WIDE_KM == 70.0
bm.get = lambda url, *a, **k: json.dumps([{"key": "new.pmtiles", "version": "4"}]).encode() if url.endswith(".json") else b"g"


class P:
    maxz = 15

    def __init__(self, url):
        pass

    def locate(self, tid):
        return (tid, 1)


bm.PMTiles, bm.fetch_spans = P, lambda pm, locs: ({k: b"tile" for k in locs}, 1)
bm.wide(False, True)
db = sqlite3.connect(G / "wide.mbtiles")
assert db.execute("SELECT min(zoom_level), max(zoom_level) FROM tiles").fetchone() == (0, 11)
assert db.execute("SELECT value FROM metadata WHERE name = 'cell'").fetchone() == (CELL,)
db.close()
# anyone may read /ground/meta, so the cell stays in the tiles' own file
assert CELL not in meta.read_text() and CELL not in c.get("/ground/meta").text
assert json.loads(meta.read_text())["wide"]["rings_km"] == [70.0]
os.environ.update(GROUND_WIDE_KM="", GROUND_WIDE_NAME="")
bm = script()
bm.get = lambda *a, **k: (_ for _ in ()).throw(AssertionError("nothing to fetch"))
bm.wide(False, True)
print("  the wider cut is fetched only when GROUND_WIDE_KM is set")
