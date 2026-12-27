"""How many cells a node covers, which follows what the node is for.

A private node (a home, a business, or a node that never said) has its own cell, and its keeper may add any of the six
that touch it. A community node has nineteen by default, the two rings around its first cell, and grows from there.

Run: PYTHONPATH=app python3 tests/test_own_cells.py
"""
import os
import sys
from datetime import datetime, timedelta, timezone

import h3

import cells
from sources import metres

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


# a made place in open ocean, so no real node is named here
LAT, LON = -33.012345, -140.067891
HOME = h3.latlng_to_cell(LAT, LON, 8)
RING = sorted(c for c in h3.grid_disk(HOME, 1) if c != HOME)
SECOND = sorted(set(h3.grid_disk(HOME, 2)) - set(h3.grid_disk(HOME, 1)))
THIRD = sorted(set(h3.grid_disk(HOME, 3)) - set(h3.grid_disk(HOME, 2)))
TWO_RINGS = set(h3.grid_disk(HOME, 2))
# a cell with nothing between it and the first cell: what an old address leaves behind
STRAY = sorted(set(h3.grid_disk(HOME, 9)) - set(h3.grid_disk(HOME, 8)))[0]
os.environ.pop("NODE_KIND", None)
os.environ["NODE_LAT"], os.environ["NODE_LON"] = str(LAT), str(LON)


def centre_distance(c):
    return h3.great_circle_distance(h3.cell_to_latlng(HOME), h3.cell_to_latlng(c))


class Cur:
    """The three tables these functions read and write, held in memory."""

    def __init__(self, sensors=(), rows=None):
        self.sensors = list(sensors)
        self.cells = dict(rows or {})          # cell -> claimed_by
        self.actions = []                      # dicts: ts, actor, note, choice
        self.recent = set()
        self.clock = datetime(2026, 12, 1, tzinfo=timezone.utc)
        self.rowcount, self._last = 0, []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def transaction(self):
        return self

    def cursor(self):
        return self

    def execute(self, q, params=()):
        u = " ".join(q.split())
        self.rowcount, self._last = 0, []
        if u.startswith("SELECT pg_advisory_xact_lock"):
            return
        if "FROM readings" in u:
            self._last = [{"lat": s["lat"], "lon": s["lon"]} for s in self.sensors if s["sensor_id"] in self.recent]
        elif u.startswith("SELECT") and "FROM node_cells" in u:
            want = [params[0]] if "WHERE cell" in u else list(self.cells)
            self._last = [{"cell": c, "claimed_by": self.cells[c]} for c in want if c in self.cells]
        elif u.startswith("SELECT") and "FROM sensors" in u:
            self._last = [s for s in self.sensors if s.get("local")]
        elif u.startswith("INSERT INTO node_cells"):
            c = params[0]
            by = params[1] if len(params) == 2 else ("home" if "'home'" in u else "adopted" if "'adopted'" in u else "start")
            if c not in self.cells or "DO UPDATE" in u:
                self.cells[c], self.rowcount = by, 1
        elif u.startswith("DELETE FROM node_cells"):
            self.rowcount = int(self.cells.pop(params[0], None) is not None)
        elif u.startswith("INSERT INTO actions"):
            self.clock += timedelta(seconds=1)
            self.actions.append({"ts": self.clock, "actor": params[0], "note": params[1], "choice": params[2]})
        elif u.startswith("SELECT") and "FROM actions" in u:
            self._last = sorted(self.actions, key=lambda a: a["ts"])
        else:
            raise AssertionError(f"unexpected query: {u}")

    def fetchall(self):
        return list(self._last)

    def fetchone(self):
        return self._last[0] if self._last else None


# ---------------------------------------------------------------- which cells are the node's
check(cells.START == 19, f"a community node starts at nineteen cells, got {getattr(cells, 'START', None)}")
for kind in ("", "home", "business"):
    check(cells.own(HOME, set(), kind) == {HOME}, f"a {kind or 'node that never said'} alone is one cell")
claims = {RING[0], RING[1], RING[2], SECOND[0]}
check(cells.own(HOME, claims, "home") == {HOME, RING[0], RING[1], RING[2]},
      "a private node counts its claims among the six that touch it, and no other")
check(cells.own(HOME, set(RING) | set(SECOND), "home") == set(h3.grid_disk(HOME, 1)), "and never goes past seven")
check(cells.own(HOME, set()) == {HOME} and cells.own(HOME, claims) == {HOME, RING[0], RING[1], RING[2]},
      "asked without a kind, it reads NODE_KIND, and unset is private")

for kind in ("community", "district"):
    check(cells.own(HOME, claims, kind) == claims | {HOME}, f"a {kind} node counts every claim joined to its cell")
check(cells.own(HOME, set(RING) | {STRAY}, "community") == set(RING) | {HOME},
      "a claim nothing joins to the first cell, left from an earlier address, is not counted")
os.environ["NODE_KIND"] = "community"
check(cells.own(HOME, claims) == claims | {HOME}, "asked without a kind, a community node's NODE_KIND is read")
os.environ.pop("NODE_KIND")

# ---------------------------------------------------------------- the fill at a community node's start
new = Cur()
added = cells.fill(new, HOME, "community")
check(set(new.cells) == TWO_RINGS and len(added) == 18,
      f"a new community node takes the two rings around its first cell: {len(new.cells)} rows, {len(added)} added")
check(cells.load(new, HOME, "community") == TWO_RINGS, "and reads nineteen cells back")
check([centre_distance(c) for c in added] == sorted(centre_distance(c) for c in added), "nearest first")
check({new.cells[c] for c in added} == {"start"} and new.cells[HOME] == "home", f"claimed_by: {set(new.cells.values())}")
check(len(new.actions) == 1 and new.actions[0]["actor"] == "node" and new.actions[0]["choice"] == "cells:new",
      f"one ledger line, written by the node: {[(a['actor'], a['choice']) for a in new.actions]}")
check(all(c in new.actions[0]["note"] for c in TWO_RINGS), "a new node's line carries all nineteen")
check("19" in new.actions[0]["note"], "and says why in words")
check(cells.fill(new, HOME, "community") == [] and len(new.actions) == 1, "a second start writes nothing")

seven = Cur(rows={HOME: "home", **{c: "keeper" for c in RING}})
added = cells.fill(seven, HOME, "community")
check(sorted(added) == SECOND and len(added) == 12, f"seven cells before the update, twelve added: {len(added)}")
check(seven.actions[-1]["choice"] == "cells:start" and all(c in seven.actions[-1]["note"] for c in SECOND)
      and RING[0] not in seven.actions[-1]["note"], "its line carries the twelve and not the seven it had")

two = SECOND[:2]                                                       # two of the second ring, and three beyond them
beyond = [c for c in THIRD if set(h3.grid_disk(c, 1)) & set(two)][:3]
twelve = Cur(rows={HOME: "home", **{c: "keeper" for c in RING + two + beyond}})
added = cells.fill(twelve, HOME, "community")
check(len(added) == 7 and len(cells.load(twelve, HOME, "community")) == 19,
      f"seven on the ring and five further out: seven more, to nineteen, got {len(added)}")

thirty = Cur(rows={HOME: "home", **{c: "keeper" for c in sorted(set(h3.grid_disk(HOME, 3)) - {HOME})[:29]}})
before = dict(thirty.cells)
check(cells.fill(thirty, HOME, "community") == [] and thirty.cells == before and not thirty.actions,
      "a node with thirty keeps thirty and writes nothing")

private = Cur(rows={HOME: "home", RING[0]: "keeper"})
check(cells.fill(private, HOME, "home") == [] and private.cells == {HOME: "home", RING[0]: "keeper"} and not private.actions,
      "a private node writes nothing")

moved = Cur(rows={STRAY: "home", **{c: "start" for c in h3.grid_disk(STRAY, 2) if c != STRAY}})
added = cells.fill(moved, HOME, "community")
check(cells.load(moved, HOME, "community") == TWO_RINGS and moved.actions[-1]["choice"] == "cells:new",
      "a node at a new address takes the two rings around it, and the old address's cells are not counted")

import area  # noqa: E402

arc = [c for c in THIRD if set(h3.grid_disk(c, 1)) & set(h3.grid_disk(SECOND[0], 1))]   # old rows on one side
capped = Cur(rows={HOME: "home", **{c: "keeper" for c in arc}})
cap, area.AREA_CAP = area.AREA_CAP, 19 + len(arc) - 2
cells.fill(capped, HOME, "community")
got = cells.load(capped, HOME, "community")
check(19 <= len(got) <= area.AREA_CAP, f"old rows the fill joins never take it past the cap: {len(got)} of {area.AREA_CAP}")
area.AREA_CAP = cap

PENTAGON = sorted(h3.get_pentagons(8))[0]           # open ocean: beside one, two rings hold fewer than nineteen cells
for where in (PENTAGON, sorted(set(h3.grid_disk(PENTAGON, 1)) - {PENTAGON})[0]):
    short = Cur()
    cells.fill(short, where, "community")
    got = cells.load(short, where, "community")
    check(len(got) == 19 and set(h3.grid_disk(where, 2)) <= got,
          f"beside a pentagon the two rings are short of nineteen, so the third ring makes it up: {len(got)}")

at = cells._node_point(HOME)                        # a sensor just over the line, within the old 500 m of the node
near, spot = next((c, p) for f in (x / 50 for x in range(1, 50)) for c in RING
                  for p in [tuple(a + f * (b - a) for a, b in zip(at, h3.cell_to_latlng(c)))]
                  if cells.cell_of(*p) == c and metres(*at, *p) <= 500)
adopting = Cur(sensors=[{"sensor_id": "s", "local": True, "lat": spot[0], "lon": spot[1]}])
cells.fill(adopting, HOME, "community")
check(adopting.cells.get(near) == "adopted" and set(adopting.cells) == TWO_RINGS,
      f"the fill adopts first, as every first read does: {adopting.cells.get(near)}")

# ---------------------------------------------------------------- states, and what /place/cells answers
rows = cells.states(HOME, TWO_RINGS, {RING[0], SECOND[0]}, "community")
check([r["cell"] for r in rows][0] == HOME and {r["cell"] for r in rows} == TWO_RINGS, "a community lists its own cells, home first")
d = [centre_distance(r["cell"]) for r in rows]
check(d == sorted(d), "nearest first")
check(sorted({r["state"] for r in rows}) == ["claimed", "held", "home"], "none of them is open")
check(cells.held_count(rows) == 3, f"held is home and the cells with a reading: {cells.held_count(rows)}")
rows = cells.states(HOME, {HOME, RING[0], SECOND[0]}, set(), "home")
check([r["cell"] for r in rows] == cells.ring(HOME) and sum(r["state"] == "open" for r in rows) == 5,
      "a private node lists its seven, open ones included, as before")

body = cells._body(new, HOME, "community")
check((body["of"], body["held"], body["community_ready"], len(body["cells"])) == (19, 1, False, 19),
      f"a community node answers of 19: {body['of']}, {body['held']}, {body['community_ready']}")
new.sensors = [{"sensor_id": f"s{i}", "lat": h3.cell_to_latlng(c)[0], "lon": h3.cell_to_latlng(c)[1]}
               for i, c in enumerate(sorted(TWO_RINGS - {HOME}))]
new.recent = {s["sensor_id"] for s in new.sensors}
body = cells._body(new, HOME, "community")
check(body["held"] == 19 and body["community_ready"] is True, f"ready at nineteen cells held: {body['held']}")
new.recent.remove("s0")
check(cells._body(new, HOME, "community")["community_ready"] is False, "eighteen held is not ready")
body = cells._body(private, HOME, "home")
check((body["of"], body["community_ready"]) == (7, False), f"a private node answers of 7: {body['of']}")
check("grown" not in body, "a private node has no history of growth")

# ---------------------------------------------------------------- the node's start
class Db(Cur):
    pass


db = Db()
cells._db = lambda: db
os.environ["NODE_KIND"] = "community"
check(len(cells.at_start()) == 18 and len(db.cells) == 19, "at_start fills a community node")
check(cells.at_start() == [], "and writes nothing the second time")
os.environ.pop("NODE_KIND")
db = Db()
check(cells.at_start() == [] and not db.actions, "a private node's start writes no line")
saved = os.environ.pop("NODE_LAT")
os.environ["NODE_KIND"] = "community"
check(cells.at_start() == [], "a node with no address yet has nothing to fill")
os.environ["NODE_LAT"] = saved
os.environ.pop("NODE_KIND")



def down():
    raise OSError("the database is not up")


db = Db()
cells._db = down
os.environ["NODE_KIND"] = "community"
try:
    cells.at_start()
except OSError:
    pass
cells._db = lambda: db
again = getattr(cells, "fill_if_owed", lambda: [])
check(len(again()) == 18, "a fill that failed at the start is asked again")
cells._db = down
try:
    check(again() == [], "and once it has run, it is left alone")
except OSError:
    check(False, "and once it has run, it is left alone")
cells._db = lambda: db
os.environ.pop("NODE_KIND")

main_src = open(os.path.join(ROOT, "app/main.py")).read()
check("loop(cells.fill_if_owed" in main_src, "a background job asks again")
start = main_src[main_src.index("def start() -> None:"):main_src.index("def _warn_kind_row")]
check("cells.at_start()" in start and start.index("cells.at_start()") < start.index("name=\"bootstrap\""),
      "start() fills before anything else can write the node's first cell")

# ---------------------------------------------------------------- one function for every reader
READERS = ("app/layers.py", "app/issues/geometry.py", "app/wall.py", "app/main.py", "app/frame.py",
           "packs/terrain/adapter.py", "packs/eyes/routes.py")
for path in READERS:
    src = open(os.path.join(ROOT, path)).read()
    check("node_cells" not in src or "cells.own(" in src or "cells.load(" in src or "_cells.own(" in src,
          f"{path} reads node_cells without asking cells.own what they amount to")
for path in ("packs/terrain/adapter.py", "packs/eyes/routes.py", "app/layers.py", "app/issues/geometry.py"):
    src = open(os.path.join(ROOT, path)).read()
    check("cells.own(" in src or "cells.load(" in src or "_cells.own(" in src, f"{path} takes its cells from cells.own")

# what a new cell is sent to, which the page says before the last press
import importlib.util  # noqa: E402
import tempfile  # noqa: E402
from pathlib import Path  # noqa: E402

import packs  # noqa: E402

packs.PACKS_DIR = Path(ROOT) / "packs"
for k in ("PACKS_ALLOW_CODE", "PACKS_ENABLED", "EE_KEY_FILE", "PLACE_REFRESH_DAYS", "POLL_SECONDS"):
    os.environ.pop(k, None)
said = cells._outside()
check(said == {"map": False, "satellite": False, "days": 30, "seconds": 300}, f"with the pack off nobody is asked: {said}")
os.environ["PACKS_ALLOW_CODE"] = "1"
check(cells._outside()["map"] is True and cells._outside()["satellite"] is False, "the map alone without a key")
found = importlib.util.find_spec
importlib.util.find_spec = lambda name, *a: True if name == "ee" else found(name, *a)
with tempfile.NamedTemporaryFile() as made:
    os.environ["EE_KEY_FILE"] = made.name
    check(cells._outside()["satellite"] is True, "a readable key and the library: Earth Engine is asked too")
    os.environ["PACKS_ENABLED"] = "heat"
    check(cells._outside() == {"map": False, "satellite": False, "days": 30, "seconds": 300}, "place left out: nobody")
importlib.util.find_spec = found
for k in ("PACKS_ALLOW_CODE", "PACKS_ENABLED", "EE_KEY_FILE"):
    os.environ.pop(k, None)

if fails:
    print("\n".join(f"  ✗ {f}" for f in fails))
print("  ✓ own cells: private one to seven, community nineteen and up, filled at start" if not fails
      else f"  ✗ {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
