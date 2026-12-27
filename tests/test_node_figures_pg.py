#!/usr/bin/env python3
"""Two figures the Node door draws: how many readings the last 24 hours kept (GET /health/sources) and how wide the
cell is that presence announces (GET /presence). The place, the sensor and the readings are made up.

The presence half needs no database. The readings half needs a Postgres with init.sql applied, at RHO_PG_URL (CI's
lint job starts one), and is skipped without it. One transaction, rolled back: nothing stays.
Run: RHO_PG_URL=postgresql://planetai:x@127.0.0.1:5432/planetai PYTHONPATH=app PACKS_DIR=packs python3 tests/test_node_figures_pg.py
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))
url = os.getenv("RHO_PG_URL")
os.environ.setdefault("DATABASE_URL", url or "postgresql://x:x@127.0.0.1:1/x")
os.environ.update(PACKS_DIR=str(ROOT / "packs"), NODE_LAT="-33.012345", NODE_LON="-140.067891")  # open ocean
os.environ.pop("NODE_TZ", None)

import h3  # noqa: E402

import settings  # noqa: E402

settings._cache = {"at": time.time() + 1e9, "rows": {}}
import main  # noqa: E402
import presence  # noqa: E402

# --- the cell presence announces, and how wide it is ----------------------------------------------------------------
current = {}
presence.settings.get = lambda key, default="": current.get(key, default)
here = h3.latlng_to_cell(-33.012345, -140.067891, 8)
presence._node_cell = lambda: {"id": here}


def says(**setting):
    current.clear()
    current.update(setting)
    return presence.presence()


sizes = []
for res in (3, 5):
    a = says(RETICULUM_PRESENCE="1", RETICULUM_PRESENCE_RES=str(res))
    assert a["res"] == res and a["cell"] == h3.cell_to_parent(here, res)
    assert a["side_km"] == round(h3.average_hexagon_edge_length(res, unit="km"), 2), a["side_km"]
    assert a["km2"] == round(h3.cell_area(a["cell"], unit="km^2"), 1), a["km2"]
    sizes.append((a["side_km"], a["km2"]))
assert sizes[0][0] > sizes[1][0] and sizes[0][1] > sizes[1][1], sizes
off = says(RETICULUM_PRESENCE="0")
assert off["enabled"] is False and off["side_km"] is None and off["km2"] is None and "cell" not in off and "res" not in off, sorted(off)
presence._node_cell = lambda: None                           # before setup there is no place
a = says(RETICULUM_PRESENCE="1")
assert a["cell"] is None and a["side_km"] is None and a["km2"] is None, (a["side_km"], a["km2"])
print("  · presence says how wide the announced cell is, and nothing of it while presence is off")

# --- the readings the last day kept ---------------------------------------------------------------------------------
if not url:
    print("  - the readings of the last day on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)

from contextlib import nullcontext  # noqa: E402

import psycopg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

con = psycopg.connect(url, row_factory=dict_row)
cur = con.cursor()


def q(sql, *args):
    cur.execute(sql, args)
    return cur.fetchall()


main.q = q                                                   # the route reads inside this transaction
main.db = lambda: nullcontext(con)
cur.execute("DELETE FROM readings")                          # rolled back with everything else
assert main.health_sources()["kept"] == {"hours": 24, "readings": 0}, "an empty node"

cur.execute("INSERT INTO sensors (sensor_id, source, name) VALUES ('zz-kept', 'zz-src', 'zz')")
times = [f"-{n} minutes" for n in range(1, 25)]              # 24 inside the day
times += [f"-{n} hours" for n in (25, 30, 48, 100)]          # 4 older
times += ["1 hour", "2 days"]                                # 2 ahead of the clock, as a forecast is
for n, t in enumerate(times):
    cur.execute("INSERT INTO readings (ts, sensor_id, metric, value) VALUES (now() + %s::interval, 'zz-kept', 'zz_probe', %s)", (t, n))
assert len(times) == 30
kept = main.health_sources()["kept"]
assert kept == {"hours": 24, "readings": 24}, kept

home = TestClient(main.app, client=("127.0.0.1", 51000))
assert not {"kept", "side_km", "km2"} & set(home.get("/health").json()), "/health gained a figure"
con.rollback()
print("  · /health/sources counts the readings of the last day, none older and none ahead")
