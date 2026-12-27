"""A refresh of the map that dies half way leaves every row the node held: the real packs/place/refresh.py in a real
child process, on a real Postgres with PostGIS. Nothing here reaches the network.

Run: RHO_PG_URL=postgresql://... PYTHONPATH=app PACKS_DIR=packs python3 tests/test_redraw_pg.py
"""
import atexit
import json
import os
import shutil
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

URL = os.getenv("RHO_PG_URL")
if not URL:
    print("test_redraw_pg: skipped, set RHO_PG_URL to a Postgres with PostGIS")
    raise SystemExit(0)

import psycopg

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))
TMP = Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, TMP, True)
SCHEMA = "redraw_test"
with psycopg.connect(URL, autocommit=True) as con:
    con.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    con.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
    con.execute(f"CREATE SCHEMA {SCHEMA}")
atexit.register(lambda: psycopg.connect(URL, autocommit=True).execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE"))
DB = URL + ("&" if "?" in URL else "?") + f"options=-csearch_path%3D{SCHEMA}%2Cpublic"


# Overpass, stood in for on this machine: whatever `said` holds is its answer.
def house(i, name=None, east=0.0):
    ring = [(-125.0 + east, -30.0), (-124.9999 + east, -30.0), (-124.9999 + east, -30.0001), (-125.0 + east, -30.0)]
    return {"type": "way", "id": i, "tags": {"building": "yes", **({"name": name} if name else {})},
            "geometry": [{"lon": x, "lat": y} for x, y in ring]}


said = {"elements": [house(1, "Hall"), house(2)]}


class Overpass(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers["content-length"]))
        body = json.dumps(said).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


srv = HTTPServer(("127.0.0.1", 0), Overpass)
threading.Thread(target=srv.serve_forever, daemon=True).start()
atexit.register(srv.shutdown)
os.environ.update(DATABASE_URL=DB, PACKS_DIR=str(ROOT / "packs"), PACK_OUT=str(TMP / "out"), NODE_LAT="-30.0031",
                  NODE_LON="-125.0042", PLACE_RADIUS_M="1000", EE_PROJECT="", EE_KEY_FILE="",
                  OVERPASS_URL=f"http://127.0.0.1:{srv.server_port}/", NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")

import redraw as R  # noqa: E402


def rows():
    with psycopg.connect(DB) as con:
        return con.execute("SELECT osm_id, name, ST_AsText(geom) FROM place_features ORDER BY 1").fetchall()


def run(steps):
    R.steps = lambda: steps
    R._state.update(state="running", why=None, changed=None)
    R.run()
    return R.view()


MAP = [sys.executable, str(ROOT / "packs/place/refresh.py")]
assert R.held() == {"buildings": {}, "roads": {}, "names": {}}, "a node that never fetched holds nothing"
got = run([MAP])
assert got["state"] == "done" and got["changed"] == {"buildings": 2, "roads": 0, "names": 1}, got
had = rows()
assert len(had) == 2
got = run([MAP])
assert got["changed"] == {"buildings": 0, "roads": 0, "names": 0}, got
said["elements"] = [house(1, "Town hall"), house(2, east=0.001), house(3)]
got = run([MAP])
assert got["changed"] == {"buildings": 2, "roads": 0, "names": 1}, got
had = rows()
print("  the real refresh: changed counts what differs, and 0 when nothing did")

# it dies after the old rows are deleted and before the new ones are in
die = TMP / "die.py"
die.write_text(f"""
import os, runpy, sys, psycopg
def dies(*a, **k):
    open({str(TMP / "died-here")!r}, "w").close()
    os._exit(9)
psycopg.Cursor.executemany = dies
sys.path.insert(0, {str(ROOT / "packs/place")!r})
runpy.run_path({MAP[1]!r}, run_name="__main__")
""")
said["elements"] = [house(9)]
got = run([[sys.executable, str(die)]])
assert got["state"] == "failed" and got["why"] == R.WHY["map"] and rows() == had, (got, rows())
assert (TMP / "died-here").is_file(), "it stopped somewhere else, before the old rows were deleted"
print("  a refresh that dies with the old rows deleted leaves them all")

os.environ["OVERPASS_URL"] = "http://127.0.0.1:1/"
got = run([MAP])
assert got["state"] == "failed" and rows() == had, got
print("  with the network gone the rows are still there")
