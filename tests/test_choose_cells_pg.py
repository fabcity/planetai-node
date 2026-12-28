"""Choosing a node's cells: the look, the change, what is refused, and the steps read back from the ledger.

A community node adds cells by a drawn limit or one at a time, up to 500, never below nineteen and always in one piece.
A private node adds and gives back the six that touch its own. A change carries the `seen` of the look before it, so two
keepers cannot write over each other. On a real database, because the ledger and the cells are read back from it.

Run: RHO_PG_URL=postgresql://... PYTHONPATH=app PACKS_DIR=packs python3 tests/test_choose_cells_pg.py
"""
import os
import sys

url = os.getenv("RHO_PG_URL")
if not url:
    print("  - choosing cells on a real database skipped (set RHO_PG_URL to a Postgres with init.sql applied)")
    sys.exit(0)
import math  # noqa: E402
import time  # noqa: E402

LAT, LON = -33.012345, -140.067891                     # open ocean; nobody lives there
SCHEMA = "choose_cells_test"
DSN = url + ("&" if "?" in url else "?") + f"options=-csearch_path%3D{SCHEMA},public"
os.environ.update(DATABASE_URL=DSN, NODE_LAT=str(LAT), NODE_LON=str(LON), NODE_KIND="community", NODE_NAME="invented",
                  ADMIN_TOKEN="choose-test-token")

import h3  # noqa: E402
import psycopg  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from psycopg.rows import dict_row  # noqa: E402

import area  # noqa: E402
import cells  # noqa: E402
from issues import geometry as geo  # noqa: E402
import main  # noqa: E402
import settings  # noqa: E402

settings._cache = {"at": time.time() + 1e9, "rows": {}}
cells._db = lambda: psycopg.connect(DSN, row_factory=dict_row, autocommit=True)     # the routes, on this suite's schema

fails = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


HOME = cells.home(LAT, LON)
R1 = sorted(h3.grid_ring(HOME, 1))
R2 = sorted(h3.grid_ring(HOME, 2))
R3 = sorted(h3.grid_ring(HOME, 3))
TWO_RINGS = {HOME, *R1, *R2}


def outside(cell, ring):
    return sorted(set(h3.grid_disk(cell, 1)) & set(h3.grid_ring(HOME, ring)))[0]


# a tail that hangs by one cell at each step, so taking its middle away cuts it
T3 = outside(R2[0], 3)
T4 = outside(T3, 4)
T5 = outside(T4, 5)

KY = 111_320.0
KX = KY * math.cos(math.radians(LAT))


def limit(*points):
    """A polygon from points in metres east and north of the node."""
    ring = [[LON + x / KX, LAT + y / KY] for x, y in points]
    return {"type": "Polygon", "coordinates": [ring + ring[:1]]}


SQUARE = limit((-3000, -3000), (3000, -3000), (3000, 3000), (-3000, 3000))
BACKWARDS = limit((-3000, 3000), (3000, 3000), (3000, -3000), (-3000, -3000))
BOWTIE = limit((-2000, -2000), (2000, 2000), (2000, -2000), (-2000, 2000))
LINE = limit((-2000, -2000), (2000, 2000))


def db():
    return psycopg.connect(DSN, row_factory=dict_row, autocommit=True)


def fresh(rows=None, kind="community"):
    os.environ["NODE_KIND"] = kind
    with psycopg.connect(url, autocommit=True) as con:
        con.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        con.execute(f"CREATE SCHEMA {SCHEMA}")
        for t in ("sensors", "readings", "node_cells", "actions"):
            con.execute(f"CREATE TABLE {SCHEMA}.{t} (LIKE public.{t} INCLUDING ALL)")
    with db() as con:
        for c, by in (rows or {}).items():
            con.execute("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, %s)", (c, by))


def table():
    with db() as con:
        return {r["cell"]: r["claimed_by"] for r in con.execute("SELECT cell, claimed_by FROM node_cells")}


def lines():
    with db() as con:
        return con.execute("SELECT actor, note, choice FROM actions WHERE stage = 'place' ORDER BY ts").fetchall()


keeper = TestClient(main.app, client=("127.0.0.1", 51000))
stranger = TestClient(main.app)
AGENT = {"X-Agent": "bot"}


def look(body, **kw):
    return keeper.post("/place/cells/look", json=body, **kw)


def seen():
    return look({"cells": [HOME]}).json()["seen"]


def change(add=(), remove=(), at=None, aside=(), **kw):
    return keeper.post("/place/cells", json={"add": list(add), "remove": list(remove), "aside": list(aside),
                                               "seen": at or seen()}, **kw)


def refused(r, status, sentence, what):
    got = r.json().get("detail")
    check(r.status_code == status and got == sentence, f"{what}: {r.status_code} {got!r}, wanted {status} {sentence!r}")


# ---------------------------------------------------------------- the look
fresh()
cells.at_start()
before, said = table(), lines()
a = look({"polygon": SQUARE, "rule": "middle"}).json()
check(set(a) == {"add", "already", "before", "refused", "seen", "rows"}, f"the look answers add, already, before, refused, seen and rows: {sorted(a)}")
check([r["cell"] for r in a["rows"]] == a["add"] and all(r["ring"] == geo._row(r["cell"]) for r in a["rows"]),
      "the look draws what it would add")
check(a["before"] == [], f"none of them was stored: {a['before']}")
check(a["add"] and not set(a["add"]) & TWO_RINGS and a["already"] > 0 and a["refused"] == [],
      f"a limit around the node adds what is new and counts what it has: {len(a['add'])}, {a['already']}")
check(look({"polygon": SQUARE, "rule": "middle"}).json() == a, "the same limit gives the same list, in the same order")
check(look({"polygon": BACKWARDS, "rule": "middle"}).json() == a, "a limit drawn the other way round gives the same list")
check(look({"polygon": SQUARE}).json() == a, "with no rule, the rule is middle")
t = look({"polygon": SQUARE, "rule": "touch"}).json()
check(set(a["add"]) < set(t["add"]), f"every cell of middle is in touch, and touch takes more: {len(a['add'])}, {len(t['add'])}")
check(look({"polygon": SQUARE, "rule": "middle"}, headers=AGENT).status_code == 200, "an agent may ask for the look")
one = look({"cells": [T3, T5, R1[0]]}).json()
check(one["add"] == [T3] and one["already"] == 1, f"cells by id: {one}")
check(one["refused"] == [{"cell": T5, "why": cells.NOT_JOINED}], f"a cell that touches nothing is refused: {one['refused']}")
check(table() == before and lines() == said, "a look changes nothing")
far = R3[0]                                          # a limit 10 m wide, between that cell's middle and its edge
clat, clon = h3.cell_to_latlng(far)
vlat, vlon = h3.cell_to_boundary(far)[0]
x, y = ((clon + vlon) / 2 - LON) * KX, ((clat + vlat) / 2 - LAT) * KY
tiny = limit((x - 5, y - 5), (x + 5, y - 5), (x + 5, y + 5), (x - 5, y + 5))
m = look({"polygon": tiny, "rule": "middle"}).json()
check(m["add"] == [] and m["refused"] == [] and m["already"] == 0, f"no cell's middle is inside, so middle takes none: {m}")
check(look({"polygon": tiny, "rule": "touch"}).json()["add"] == [far], "and touch takes the one it lies in")
refused(look({"polygon": LINE, "rule": "middle"}), 400, cells.CORNERS, "a limit with two corners")
refused(look({"polygon": BOWTIE, "rule": "middle"}), 400, cells.CROSSES, "a limit that crosses itself")
refused(look({"polygon": SQUARE, "rule": "all"}), 400, cells.WHICH_RULE, "a rule that is neither")
refused(look({}), 400, cells.WHAT_TO_LOOK_AT, "a look with neither")
refused(look({"cells": ["nothing"]}), 400, cells.NOT_A_CELL, "a look for something that is not a cell")
huge = look({"polygon": limit((-40000, -40000), (40000, -40000), (40000, 40000), (-40000, 40000))})
check(huge.status_code == 400 and "500" in huge.json()["detail"], f"a limit over 500 cells: {huge.status_code} {huge.text}")
refused(look({"cells": list(h3.grid_disk(HOME, 13))}), 400, cells.OVER, "cells past 500")

# ---------------------------------------------------------------- the change, on a community node
at = seen()
r = change([T3], at=at)
check(r.status_code == 200 and r.json()["added"] == [T3] and r.json()["removed"] == [], f"add one: {r.status_code} {r.text}")
check(table().get(T3) == "keeper" and r.json()["seen"] == seen(), "it is written, and the new seen is the present one")
r = keeper.post("/place/cells", json={"add": [R3[-1]], "remove": [], "seen": at})
check(r.status_code == 409 and r.json()["detail"] == cells.MOVED and r.json()["added"] == [T3]
      and r.json()["removed"] == [] and r.json()["seen"] == seen(),
      f"a second keeper with the same seen is told what moved: {r.status_code} {r.text}")
check(R3[-1] not in table(), "and nothing of theirs is written")
refused(keeper.post("/place/cells", json={"add": [R3[-1]], "remove": []}), 400, cells.LOOK_FIRST, "no seen")
refused(keeper.post("/place/cells", json={"add": [R3[-1]], "remove": [], "seen": "nonsense"}), 400, cells.LOOK_FIRST,
        "a seen this node did not write")
was, n = table(), len(lines())
r = change([T4, T5])
check(r.status_code == 200 and r.json()["added"] == [T4, T5], f"cells joined through one another: {r.text}")
r = change(remove=[T4, T5])
check(r.status_code == 200 and r.json()["removed"] == [T4, T5], f"and the reverse: {r.text}")
check(table() == was and len(lines()) == n + 2, "add then the reverse leaves the table as it was, and two lines more")
check(lines()[-1]["actor"] == "keeper", f"the line says who: {lines()[-1]}")
change([T4], params={"actor": "Sari"})
check(lines()[-1]["actor"] == "Sari" and T4 in lines()[-1]["note"], f"by name when one is given: {lines()[-1]}")
change([T5])
refused(change(remove=[T4]), 400, cells.CUT, "a removal that cuts the area in two")
change(remove=[T5, T4])
refused(change([T5]), 400, cells.NOT_JOINED, "a cell that touches none of the node's")
refused(change([R3[0]], remove=[R3[0]]), 400, cells.BOTH, "the same cell both ways")
refused(change(remove=[HOME]), 400, cells.HOME_STAYS, "the node's own cell")
refused(change(["nothing"]), 400, cells.NOT_A_CELL, "not a cell")
refused(change(list(h3.grid_disk(HOME, 13))), 400, cells.OVER, "past 500 cells")
change(remove=[T3])
check(set(table()) == TWO_RINGS, f"back at nineteen: {len(table())}")
refused(change(remove=[R2[-1]]), 400, cells.FLOOR, "below nineteen")
r = change([T3], remove=[R2[-1]])
check(r.status_code == 200 and len(table()) == 19, f"one for another at nineteen: {r.text}")

# ---------------------------------------------------------------- an agent, and the routes today's page uses
was = table()
refused(change([R3[-1]], headers=AGENT), 403, cells.BY_A_PERSON, "an agent adding")
refused(change(remove=[T3], headers=AGENT), 403, cells.BY_A_PERSON, "an agent taking away")
refused(keeper.post(f"/place/cells/{R3[-1]}/claim", headers=AGENT), 403, cells.BY_A_PERSON, "an agent claiming")
refused(keeper.delete(f"/place/cells/{T3}/claim", headers=AGENT), 403, cells.BY_A_PERSON, "an agent releasing")
check(table() == was, "nothing an agent sent is written")
refused(keeper.post(f"/place/cells/{T3}/claim"), 409, "That cell is already the node's.", "claim of a held cell")
refused(keeper.post(f"/place/cells/{T5}/claim"), 400, cells.NOT_JOINED, "claim of a cell that touches nothing")
r = keeper.post(f"/place/cells/{R2[-1]}/claim")
check(r.status_code == 200 and r.json()["of"] == 20, f"claim one, through the route today's page uses: {r.text}")
r = keeper.delete(f"/place/cells/{R2[-1]}/claim")
check(r.status_code == 200 and r.json()["of"] == 19, f"and release it: {r.text}")
refused(keeper.delete(f"/place/cells/{T3}/claim"), 400, cells.FLOOR, "a release below nineteen")
refused(keeper.delete(f"/place/cells/{T5}/claim"), 404, "That cell is not claimed.", "a release of a cell not held")
refused(keeper.delete(f"/place/cells/{HOME}/claim"), 400, cells.HOME_STAYS, "a release of the node's own cell")
for method, path, body in (("post", "/place/cells/look", {"cells": [T3]}), ("post", "/place/cells", {}),
                           ("get", "/place/cells", None)):
    got = getattr(stranger, method)(path, **({"json": body} if body is not None else {}))
    check(got.status_code in (401, 403) and "grown" not in got.json(), f"a stranger on {method} {path}: {got.status_code}")

# ---------------------------------------------------------------- a cell where another node lives
fresh()
cells.at_start()
lat, lon = h3.cell_to_latlng(T3)
with db() as con:
    con.execute("INSERT INTO sensors (sensor_id, source, kind, lat, lon, local) "
                "VALUES ('peer-1', 'peer', 'peer', %s, %s, false)", (lat, lon))
r = change([T3])
with db() as con:
    sensors = con.execute("SELECT * FROM sensors").fetchall()
check(r.status_code == 200 and area.peers(sensors, [], set(table()))["sensors"] == 1,
      f"a cell where another node lives can be covered, and still says a node lives there: {r.text}")

# ---------------------------------------------------------------- the steps
grown = keeper.get("/place/cells").json()["grown"]
check([(s["count"], s["at"] is None) for s in grown] == [(19, False), (20, False)],
      f"a new community node has one step of nineteen, then the add: {[(s['count'], s['at']) for s in grown]}")
check(set(grown[0]["added"]) == TWO_RINGS and grown[0]["removed"] == [], "the first step names its nineteen")

SEVEN = {HOME: "home", **{c: "adopted" for c in R1}}
fresh(SEVEN)
cells.at_start()
change([T3, T4, outside(R2[6], 3)])
change(remove=[T4])
body = keeper.get("/place/cells").json()
grown = body["grown"]
check([s["count"] for s in grown] == [7, 19, 22, 21], f"four steps: {[s['count'] for s in grown]}")
check(grown[0]["at"] is None and all(s["at"] for s in grown[1:]), f"the first has no time: {[s['at'] for s in grown]}")
check(set(grown[0]["added"]) == set(SEVEN), "what was claimed before this update stands in the first step")
check(len(grown[1]["added"]) == 12 and len(grown[2]["added"]) == 3 and grown[3]["removed"] == [T4]
      and grown[3]["added"] == [], f"each step carries its cells: {grown}")
check(grown[-1]["count"] == body["of"], "the last count is today's")

# ---------------------------------------------------------------- what the page draws from, so that it works out none of it
fresh()
cells.at_start()
with db() as con:
    con.execute("UPDATE node_cells SET fetched_at = now() WHERE cell = ANY(%s)", ([HOME, *R1],))
    con.execute("UPDATE node_cells SET tried_at = now(), error = 'no answer' WHERE cell = %s", (R2[0],))
body = keeper.get("/place/cells").json()
rows = {r["cell"]: r for r in body["cells"]}
check([rows[c]["map"] for c in (HOME, R1[0], R2[1], R2[0])] == ["here", "here", "coming", "failed"],
      f"each cell says whether its map is here: {[rows[c]['map'] for c in (HOME, R1[0], R2[1], R2[0])]}")
check(rows[HOME]["stays"] == cells.HOME_STAYS, "the node's own cell says why it stays")
check(all(rows[c]["stays"] == cells.FLOOR for c in TWO_RINGS - {HOME}), "at nineteen nothing else may go, and says why")
check({r["cell"] for r in body["beside"]} == set(R3) and all(r["ring"] == geo._row(r["cell"]) for r in body["beside"]),
      "the cells touching the area, with their outlines")
check(body["km2"] == round(sum(h3.cell_area(c, unit="km^2") for c in TWO_RINGS), 1), f"the ground it covers: {body['km2']}")
change([T3, T4])
rows = {r["cell"]: r for r in keeper.get("/place/cells").json()["cells"]}
check(rows[T3]["stays"] == cells.CUT and rows[T4]["stays"] is None and rows[R2[1]]["stays"] is None,
      f"only what may go may: {rows[T3]['stays']}, {rows[T4]['stays']}")
change(remove=[T4])
grown = keeper.get("/place/cells").json()["grown"]
check(grown[-1]["removed_rows"] == [{"cell": T4, "ring": geo._row(T4)}], f"a cell taken away is still drawn: {grown[-1]}")

# ---------------------------------------------------------------- the cap, and an id in capitals
fresh({T4: "keeper", T5: "keeper"})                  # rows left from before, touching none of the nineteen
cells.at_start()
cap, area.AREA_CAP = area.AREA_CAP, 20               # T3 is one cell, and joins the two old rows to the node
refused(change([T3]), 400, cells.OVER, "a cell that joins old rows past the cap")
refused(look({"cells": [T3]}), 400, cells.OVER, "and the look says so first")
check(T3 not in table(), "nothing is written")
done = change([T3], remove=[T4, T5])                  # old rows named for removal go, so they do not come back
check(done.status_code == 200 and done.json()["added"] == [T3] and T4 not in table() and T5 not in table(),
      f"old rows named for removal are dropped: {done.status_code} {done.text}")
with db() as con:
    check(len(cells.load(con.cursor(), HOME)) == 20, "and the node stays inside the cap")
area.AREA_CAP = cap
fresh({T4: "keeper", T5: "keeper"})
cells.at_start()
r = look({"cells": [T3]}).json()
check(set(r["add"]) == {T3, T4, T5} and r["refused"] == [], f"the look names the old rows that come back: {r}")
check(r["before"] == [c for c in r["add"] if c != T3], f"and says which of them were stored before: {r}")
done = change(r["add"], at=r["seen"]).json()
check(done.get("added") == r["add"], f"and the change adds what the look said: {done}")
check(done.get("rejoined") == [c for c in r["add"] if c != T3], f"and says which of them were stored before: {done}")
back = change(remove=[T3], aside=done["rejoined"], at=done["seen"])
check(back.status_code == 200 and set(back.json()["removed"]) == {T3, T4, T5} and back.json()["seen"] == r["seen"],
      f"undone, the node covers what it covered before: {back.status_code} {back.text}")
check(T3 not in table() and table().get(T4) == "keeper" and T5 in table(), f"and the old rows are still stored: {table()}")
refused(change([T3]), 400, cells.OLDER, "a cell that brings back old rows nobody named")
check(T3 not in table(), "nothing is written for it")
r = change([T3, T4], remove=[T5])
check(r.status_code == 200 and set(r.json()["added"]) == {T3, T4} and T5 not in table(), f"an old row left out by name goes: {r.text}")
refused(change(aside=[T4]), 400, cells.CUT, "a cell set aside that still touches the node's")
refused(change([T4], aside=[T4]), 400, cells.BOTH, "one cell added and set aside at once")
fresh()
cells.at_start()
r = keeper.post(f"/place/cells/{R3[0].upper()}/claim")
check(r.status_code == 200 and R3[0] in table(), f"an id in capitals is the same cell: {r.status_code} {r.text}")
r = keeper.delete(f"/place/cells/{R3[0].upper()}/claim")
check(r.status_code == 200 and R3[0] not in table(), f"and is given back the same way: {r.status_code} {r.text}")

# ---------------------------------------------------------------- a private node
fresh(kind="home")
r = keeper.get("/place/cells")
check(r.status_code == 200 and "grown" not in r.json() and r.json()["of"] == 7, f"a private node has no grown: {r.text}")
refused(look({"polygon": SQUARE, "rule": "middle"}), 403, cells.PRIVATE_LIMIT, "a limit on a private node")
a = look({"cells": [R1[0], R2[0], HOME]}).json()
check(a["add"] == [R1[0]] and a["already"] == 1 and a["refused"] == [{"cell": R2[0], "why": cells.PRIVATE_FAR}],
      f"a private node looks at cells one at a time: {a}")
r = change([R1[0]])
check(r.status_code == 200 and r.json()["added"] == [R1[0]], f"one of its six: {r.text}")
r = change(remove=[R1[0]])
check(r.status_code == 200 and r.json()["removed"] == [R1[0]] and set(table()) == {HOME}, f"and give it back: {r.text}")
refused(change([R2[0]]), 403, cells.PRIVATE_FAR, "a cell of the second ring")
r = change([R1[1]], headers=AGENT)
check(r.status_code == 200 and table()[R1[1]] == "agent:bot", f"an agent may add on a private node, as before: {r.text}")
check("grown" not in keeper.get("/place/cells").json(), "still no grown")
r = keeper.post(f"/place/cells/{R1[2].upper()}/claim")
check(r.status_code == 200 and R1[2] in table(), f"a private node reads an id in capitals too: {r.status_code} {r.text}")
r = keeper.delete(f"/place/cells/{R1[2].upper()}/claim")
check(r.status_code == 200 and R1[2] not in table(), f"and gives it back: {r.status_code} {r.text}")

with psycopg.connect(url, autocommit=True) as con:
    con.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")

if fails:
    print("\n".join("  ✗ " + f for f in fails))
    sys.exit(1)
print("✓ choosing cells: the look, the change, each refusal, and the steps")
