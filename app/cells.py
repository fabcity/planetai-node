"""The res-8 cells a node covers (SPEC_eyes §5, §7 step 4). `own` answers which, and every reader takes them from it.

A private node covers its own cell, and its keeper may add any of the six that touch it, up to seven, and give them
back. A community node covers nineteen, the two rings around its first cell, and more: one that holds fewer is filled
as it starts (`fill`). From there its keeper adds cells by a drawn limit or one at a time, up to 500, and it keeps them
in one piece and never fewer than nineteen. On a community node a person chooses; an agent may ask for the look.

A claimed cell shows as `claimed` until an own sensor reading lands in it in the last 24 h, and then as `held`. `held`
is derived on every read, never stored, so it cannot disagree with the readings.
"""
from __future__ import annotations

import base64
import importlib.util
import os
import re
import zlib

import h3
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from issues import geometry as geo
from placewords import role

RES = 8
START = 19                      # a community node's own cell and the two rings around it
STATES = ("home", "held", "claimed", "open")

# what a refusal says, one sentence each
NOT_JOINED = "A cell has to touch the node's cells, or be joined to them by others on the same list."
NOT_A_CELL = "That is not one of the cells a node can hold."
WHAT_TO_LOOK_AT = "Send a limit or a list of cells, one of the two."
WHICH_RULE = "The rule is middle or touch."
CORNERS = "A limit needs three corners or more."
CROSSES = "That limit crosses itself. Draw it again without the crossing."
TOO_DETAILED = "That limit has too many corners. Draw it with fewer."
OVER = "A node covers 500 cells at most."
LOOK_FIRST = "Look again before you change the cells."
MOVED = "The cells have changed since you looked. Look again."
CUT = "That would cut the node's area in two."
BOTH = "A cell cannot be added and taken away at once."
OLDER = "That would bring back cells the node held before. Look again, then add or take away each of them by name."
HOME_STAYS = "The cell the node stands in cannot be released."
FLOOR = "A community node covers nineteen cells at least."
BY_A_PERSON = "On a community node a person chooses the cells. An agent can ask for the look."
PRIVATE_LIMIT = "A private node takes its cells one at a time: its own and the six that touch it."
PRIVATE_FAR = "A private node can add only the six cells that touch its own."


def home(lat: float, lon: float) -> str:
    return h3.latlng_to_cell(float(lat), float(lon), RES)


def ring(home_cell: str) -> list[str]:
    return [home_cell] + sorted(c for c in h3.grid_disk(home_cell, 1) if c != home_cell)


def own(home_cell: str, claims: set[str], kind: str | None = None) -> set[str]:
    """The cells the node covers, from the rows it keeps. `kind` is the node's NODE_KIND unless one is given.

    A private node: its own cell, and the claimed ones of the six touching it. A community node: its own cell, and
    every claimed cell joined to it through touching cells, so a row left behind by a move is not counted."""
    if role(kind) != "community":
        return {home_cell} | (set(claims) & set(ring(home_cell)))
    held, edge, rest = {home_cell}, [home_cell], set(claims) - {home_cell}
    while edge:
        near = rest & set(h3.grid_disk(edge.pop(), 1))
        rest -= near
        held |= near
        edge.extend(near)
    return held


def _outward(home_cell: str, some: set[str]) -> list[str]:
    """The node's own cell first where it is among them, then the rest, nearest first."""
    centre = h3.cell_to_latlng(home_cell)
    return sorted(some, key=lambda c: (h3.great_circle_distance(centre, h3.cell_to_latlng(c)), c))


def cell_of(lat: float | None, lon: float | None) -> str | None:
    if lat is None or lon is None:
        return None
    return h3.latlng_to_cell(float(lat), float(lon), RES)


def states(home_cell: str, claims: set[str], seen: set[str], kind: str | None = None) -> list[dict]:
    """A private node: the seven, its own and the six touching it, with the ones it has not claimed `open`. A community
    node: the cells it covers, its own first and then nearest first."""
    mine = own(home_cell, claims, kind)
    out = []
    for c in _outward(home_cell, mine) if role(kind) == "community" else ring(home_cell):
        if c == home_cell:
            state = "home"
        elif c not in mine:
            state = "open"
        else:
            state = "held" if c in seen else "claimed"
        out.append({"cell": c, "state": state, "ring": geo._row(c)})
    return out


def held_count(rows: list[dict]) -> int:
    return sum(1 for r in rows if r["state"] in ("home", "held"))


def adoptable(home_cell: str, local_points: list[tuple[float, float]]) -> set[str]:
    neighbours = set(ring(home_cell)) - {home_cell}
    return {c for lat, lon in local_points if (c := cell_of(lat, lon)) in neighbours}


def _node_point(home_cell: str) -> tuple[float, float]:
    """NODE_LAT/NODE_LON when they fall in home_cell, else the cell's centre. Adoption measures the old 500 m from
    this point."""
    try:
        lat, lon = float(os.getenv("NODE_LAT") or "x"), float(os.getenv("NODE_LON") or "x")
        if home(lat, lon) == home_cell:
            return lat, lon
    except ValueError:
        pass
    return h3.cell_to_latlng(home_cell)


def _has_home(cur, home_cell: str) -> bool:
    cur.execute("SELECT cell, claimed_by FROM node_cells WHERE cell = %s", (home_cell,))
    r = cur.fetchone()
    return bool(r) and r["claimed_by"] == "home"


def adopt(cur, home_cell: str, radius_m: float = 500) -> set[str]:
    """Once per home cell: claim every neighbour that holds a sensor local under the old LOCAL_RADIUS_M rule, so
    upgrading drops no sensor out of `local`. The ('home') row it writes marks adoption done for this cell."""
    from sources import metres  # noqa: PLC0415 — sources imports this module for stamp_local
    if _has_home(cur, home_cell):
        return set()
    cur.execute("SELECT lat, lon FROM sensors WHERE local AND kind = 'sensor' AND lat IS NOT NULL AND lon IS NOT NULL")
    nlat, nlon = _node_point(home_cell)
    pts = [(float(r["lat"]), float(r["lon"])) for r in cur.fetchall()
           if metres(nlat, nlon, float(r["lat"]), float(r["lon"])) <= radius_m]
    claimed = adoptable(home_cell, pts)
    cur.execute("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, 'home') "
                "ON CONFLICT (cell) DO UPDATE SET claimed_by = 'home'", (home_cell,))
    for c in sorted(claimed):
        cur.execute("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, 'adopted') ON CONFLICT (cell) DO NOTHING", (c,))
    return claimed


def load(cur, home_cell: str, kind: str | None = None) -> set[str]:
    """The cells the node covers (`own`), adopting first the first time it stands in home_cell."""
    adopt(cur, home_cell)
    cur.execute("SELECT cell FROM node_cells")
    return own(home_cell, {r["cell"] for r in cur.fetchall()}, kind)


def _lock(cur) -> None:
    """Nobody else changes the cells until this transaction ends."""
    cur.execute("SELECT pg_advisory_xact_lock(hashtext('node_cells'))")


def fill(cur, home_cell: str, kind: str | None = None) -> list[str]:
    """Bring a community node that covers fewer than nineteen cells up to nineteen, nearest first, and answer the cells
    it gained. Nobody is asked, and one line in the ledger says so. A private node, or a community node at nineteen or
    more, is left as it is. It never takes the node past the cap."""
    if role(kind) != "community":
        return []
    from area import AREA_CAP  # noqa: PLC0415
    _lock(cur)
    new = not _has_home(cur, home_cell)         # read first: `load` writes the home row
    before = load(cur, home_cell, kind)
    cur.execute("SELECT cell FROM node_cells")
    rows = {r["cell"] for r in cur.fetchall()}
    want, missing = max(0, START - len(before)), []
    # two rings are the usual reach; a third is used beside one of H3's pentagons, or where the cap rules a nearer cell out
    for c in _outward(home_cell, set(h3.grid_disk(home_cell, 4)) - before):
        if len(missing) == want:
            break
        then = own(home_cell, rows | set(missing) | {c}, kind)  # a new cell can bring old rows back into the node
        if c in then and len(then) <= AREA_CAP:
            missing.append(c)
    if not missing:
        return []
    for c in missing:
        cur.execute("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, 'start') ON CONFLICT (cell) DO NOTHING", (c,))
    now = load(cur, home_cell, kind)
    gained = _outward(home_cell, now - before)
    # the line names the cells, so what the node covered before it can be read back from the ledger
    if new:
        verb, said, named = "cells:new", f"This node starts with {len(now)} cells", _outward(home_cell, now)
    else:
        verb, said, named = "cells:start", f"{len(gained)} cells added, so this node covers {len(now)}", gained
    cur.execute("INSERT INTO actions (stage, actor, note, choice) VALUES ('place', %s, %s, %s)",
                ("node", f"{said}. added: {' '.join(named)}", verb))
    return gained


def still_covered(cur, cell: str) -> bool:
    """Whether the node covers this cell now. A stored cell that nothing joins to the node is not covered. The cells
    stay as they are until this transaction ends."""
    _lock(cur)
    return cell in load(cur, home(float(os.environ["NODE_LAT"]), float(os.environ["NODE_LON"])))


def next_to_fetch(cur) -> str | None:
    """The cell whose map is asked for next, or None. A cell never fetched comes first, nearest the node's own; then the
    one fetched longest ago, once it is PLACE_REFRESH_DAYS old. A cell whose last try failed waits an hour. A node that
    covers only its own cell has nothing to fetch: the place's circle already holds it."""
    lat, lon = os.getenv("NODE_LAT"), os.getenv("NODE_LON")
    if not (lat and lon):
        return None
    home_cell = home(float(lat), float(lon))
    mine = load(cur, home_cell)
    if len(mine) < 2:
        return None
    cur.execute("""SELECT cell, fetched_at FROM node_cells
                   WHERE cell = ANY(%s) AND (error IS NULL OR tried_at <= now() - interval '1 hour')
                     AND (fetched_at IS NULL OR fetched_at < now() - make_interval(days => %s))""",
                (list(mine), int(os.getenv("PLACE_REFRESH_DAYS", "30"))))
    due = {r["cell"]: r["fetched_at"] for r in cur.fetchall()}
    never = _outward(home_cell, {c for c, at in due.items() if at is None})
    return never[0] if never else min(due, key=due.get, default=None)


_owed = False          # the fill at the start has not gone through yet


def at_start() -> list[str]:
    """Run as the node starts: `fill`, where the node has a place. If it fails, `fill_if_owed` asks again."""
    global _owed
    lat, lon = os.getenv("NODE_LAT"), os.getenv("NODE_LON")
    if not (lat and lon):
        return []
    _owed = True
    with _db() as con, con.transaction(), con.cursor() as cur:
        added = fill(cur, home(float(lat), float(lon)))
    _owed = False          # only once it is committed
    return added


def fill_if_owed() -> list[str]:
    """The background job's side of `at_start`: nothing to do once the fill has gone through."""
    return at_start() if _owed else []


# ---------------------------------------------------------------- the routes under /place/cells
# GET /cells is the Index contract (fci-cells-v0, main.cells_) and stays as it is. These are the household's alone at
# every SHARE_LEVEL, as /place/maps is: on no allowlist in app/auth.py, and the router checks the admin or act token
# itself, because the SHARE_LEVEL middleware also lets BACKUP_TOKEN through. auth and db are imported where they are
# used: sources imports this module everywhere, db.py needs DATABASE_URL at import and auth reads the packs' allowlists.

def _household(request: Request, authorization: str = Header("")) -> None:
    from auth import ACT_TOKEN, _bearer_ok, _is_local  # noqa: PLC0415
    if not (_is_local(request) or _bearer_ok(authorization, os.getenv("ADMIN_TOKEN", "").strip(), ACT_TOKEN())):
        raise HTTPException(401, "The node's cells need the household's token.")


router = APIRouter(dependencies=[Depends(_household)])


def _db():
    from db import db  # noqa: PLC0415
    return db()


_SEEN = """SELECT s.lat, s.lon FROM sensors s
           WHERE s.custody AND s.kind = 'sensor' AND s.lat IS NOT NULL AND s.lon IS NOT NULL
             AND EXISTS (SELECT 1 FROM readings r WHERE r.sensor_id = s.sensor_id
                           AND r.ts > now() - interval '24 hours' AND r.ts <= now())"""


def _seen(cur) -> set[str]:
    """Res-8 cells with a reading in the last 24 h from one of this node's own sensors: what makes a claim `held`."""
    cur.execute(_SEEN)
    return {cell_of(r["lat"], r["lon"]) for r in cur.fetchall()}


def _home() -> str:
    lat, lon = os.getenv("NODE_LAT"), os.getenv("NODE_LON")
    if not (lat and lon):
        raise HTTPException(404, "This node has no place yet. Set its address in Set up.")
    return home(float(lat), float(lon))


_LINES = ("cells:new", "cells:start", "cells:changed", "claimed", "released")    # the ledger's lines about cells


def _named(note: str, word: str) -> set[str]:
    found = re.search(word + r":((?: [0-9a-f]{15})*)", note)
    return set(found.group(1).split()) if found else set()


def _grown(cur, home_cell: str, mine: set[str]) -> list[dict]:
    """How a community node came to the cells it covers, oldest first, read back from the ledger. Each step is undone
    from today's cells, so the last count is today's. What was held before the first line has no time."""
    cur.execute("SELECT ts, note, choice FROM actions WHERE stage = 'place' AND choice = ANY(%s) ORDER BY ts",
                (list(_LINES),))
    lines = [r for r in cur.fetchall() if r["choice"] in _LINES]
    born = max((i for i, r in enumerate(lines) if r["choice"] == "cells:new"), default=0)    # a move starts again
    lines = lines[born:]
    first = next((i for i, r in enumerate(lines) if r["choice"].startswith("cells:")), len(lines))
    now, steps = set(mine), []
    for r in reversed(lines[first:]):
        note = r["note"]
        if r["choice"] in ("claimed", "released"):                  # written while the node was private
            cell = {note.removeprefix("cell ")}
            added, removed = (cell, set()) if r["choice"] == "claimed" else (set(), cell)
        else:
            added, removed = _named(note, "added"), _named(note, "removed")
        added, removed = added & now, removed - now
        if not (added or removed):
            continue
        if r["choice"].startswith("cells:"):
            steps.append({"at": r["ts"], "count": len(now), "added": _outward(home_cell, added),
                          "removed": _outward(home_cell, removed)})
        now = (now - added) | removed
    if now:
        steps.append({"at": None, "count": len(now), "added": _outward(home_cell, now), "removed": []})
    return steps[::-1]


def _rows(cells: list[str]) -> list[dict]:
    """Cells with their outlines, for a page that draws them and works out none."""
    return [{"cell": c, "ring": geo._row(c)} for c in cells]


def _marks(cur, home_cell: str, rows: list[dict], mine: set[str], community: bool) -> None:
    """On each covered cell: whether its map is here, still coming or failed at the last try, and why it cannot be
    taken away, where it cannot. A node that covers only its own cell has nothing to fetch."""
    cur.execute("SELECT cell, fetched_at, error FROM node_cells")
    kept = {r["cell"]: r for r in cur.fetchall()}
    near = {c: set(h3.grid_disk(c, 1)) & mine - {c} for c in mine}

    def holds_together(without: str) -> bool:     # ponytail: a walk per cell, fine at the cap of 500
        seen, edge = {home_cell}, [home_cell]
        while edge:
            for n in near[edge.pop()] - seen - {without}:
                seen.add(n)
                edge.append(n)
        return len(seen) == len(mine) - 1

    for r in rows:
        c = r["cell"]
        if c not in mine:
            continue
        k = kept.get(c) or {}
        r["map"] = "here" if len(mine) < 2 or k.get("fetched_at") else "failed" if k.get("error") else "coming"
        if c == home_cell:
            r["stays"] = HOME_STAYS
        elif community and len(mine) <= START:
            r["stays"] = FLOOR
        else:
            r["stays"] = None if not community or holds_together(c) else CUT


def _outside() -> dict:
    """What a new cell is sent to from this node, and how often. packs/place asks for one cell a poll: its outline goes
    to the map server, and to Earth Engine where that is set up. With the pack off, neither is asked."""
    import packs  # noqa: PLC0415
    place = next((d for d in packs._enabled() if d.name == "place"), None)
    on = place is not None and (packs._allow_code() or packs._official_on(place))
    key = os.getenv("EE_KEY_FILE")
    return {"map": on, "satellite": bool(on and key and os.path.exists(key) and importlib.util.find_spec("ee")),
            "days": int(os.getenv("PLACE_REFRESH_DAYS", "30")), "seconds": int(os.getenv("POLL_SECONDS", "300"))}


def _body(cur, home_cell: str, kind: str | None = None) -> dict:
    mine = load(cur, home_cell, kind)
    rows = states(home_cell, mine, _seen(cur), kind)
    n = held_count(rows)
    community = role(kind) == "community"
    covered = own(home_cell, mine, kind)
    _marks(cur, home_cell, rows, covered, community)
    body = {"home": home_cell, "res": RES, "cells": rows, "held": n, "of": len(rows), "community_ready": n >= START,
            "km2": round(sum(h3.cell_area(c, unit="km^2") for c in covered), 1), "outside": _outside()}
    if community:
        beside = {n for c in covered for n in h3.grid_disk(c, 1)} - covered
        body["beside"] = _rows(_outward(home_cell, beside))
        body["grown"] = _grown(cur, home_cell, mine)
        for step in body["grown"]:
            step["removed_rows"] = _rows(step["removed"])
    return body


def _ledger(cur, request: Request, actor: str, verb: str, cell: str) -> None:
    """One `place` row in the actions ledger, as app/maps.py writes them. X-Agent wins over ?actor=, as there."""
    cur.execute("INSERT INTO actions (stage, actor, note, choice) VALUES ('place', %s, %s, %s)",
                ((request.headers.get("x-agent") or actor)[:80], f"cell {cell}", verb))


@router.get("/place/cells")
def place_cells():
    """The node's cells, each home, held, claimed or open, and how many are held. A private node answers the seven
    around it; a community node the cells it covers, and the steps that brought it to them."""
    home_cell = _home()
    with _db() as con, con.transaction(), con.cursor() as cur:
        return _body(cur, home_cell)


def _ids(v) -> set[str]:
    if not isinstance(v, list) or not all(isinstance(c, str) and h3.is_valid_cell(c) and h3.get_resolution(c) == RES
                                          for c in v):
        raise HTTPException(400, NOT_A_CELL)
    return {c.lower() for c in v}


def _turn(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _crosses(pts: list) -> bool:
    """Whether any two sides of the ring cross. Sides are taken from west to east, so only neighbours are compared."""
    n = len(pts)
    sides = sorted((min(pts[i][0], pts[(i + 1) % n][0]), max(pts[i][0], pts[(i + 1) % n][0]), i) for i in range(n))
    near: list = []
    for west, east, i in sides:
        near = [s for s in near if s[0] >= west]
        a, b = pts[i], pts[(i + 1) % n]
        for _, j in near:
            c, d = pts[j], pts[(j + 1) % n]
            if abs(i - j) not in (1, n - 1) and _turn(a, b, c) * _turn(a, b, d) < 0 and _turn(c, d, a) * _turn(c, d, b) < 0:
                return True
        near.append((east, i))
    return False


def _inside(polygon, rule: str) -> set[str]:
    """The cells a drawn limit takes. `middle`: those whose middle is inside it. `touch`: every one it meets."""
    import area  # noqa: PLC0415 — area imports this module
    polys = area._poly_rings(polygon)
    rings = [r for p in polys for r in p]
    if sum(len(r) for r in rings) > 5000:
        raise ValueError(TOO_DETAILED)
    for r in rings:
        pts = [tuple(p[:2]) for p in r]
        pts = pts[:-1] if pts[0] == pts[-1] else pts
        if len(set(pts)) < 3:
            raise ValueError(CORNERS)
        if _crosses(pts):
            raise ValueError(CROSSES)
    area.cover({"polygon": polygon})                       # for its refusals: not a polygon, or past the cap
    # not cover's own answer: where a limit holds no cell's middle it gives the cells the corners are in
    found = set(h3.geo_to_cells(polygon, RES))
    if rule == "touch":
        found |= set(h3.h3shape_to_cells_experimental(h3.geo_to_h3shape(polygon), RES, contain="overlap"))
    return found


def _token(mine: set[str]) -> str:
    """What the node held when somebody looked, as one string. A change sends it back, so two keepers cannot write over
    each other, and the second is told what moved."""
    packed = b"".join(int(c, 16).to_bytes(8, "big") for c in sorted(mine))
    return base64.urlsafe_b64encode(zlib.compress(packed)).decode()


def _read_token(token) -> set[str] | None:
    try:
        packed = zlib.decompressobj().decompress(base64.urlsafe_b64decode(token.encode()), 8 * 4096)
    except (AttributeError, ValueError, zlib.error):
        return None
    if not packed or len(packed) % 8:
        return None
    found = {format(int.from_bytes(packed[i:i + 8], "big"), "x") for i in range(0, len(packed), 8)}
    return found if all(h3.is_valid_cell(c) for c in found) else None


def _a_person(request: Request) -> None:
    if role() == "community" and request.headers.get("x-agent"):
        raise HTTPException(403, BY_A_PERSON)


def _would_hold(cur, home_cell: str, add: set[str], remove: set[str] = frozenset()) -> set[str]:
    """What the node would read back after this change: rows left from before count again once `add` joins them."""
    cur.execute("SELECT cell FROM node_cells")
    return own(home_cell, ({r["cell"] for r in cur.fetchall()} | add) - remove)


def _change(cur, request: Request, actor: str, home_cell: str, mine: set[str], add: set[str], remove: set[str],
            aside: set[str] = frozenset(), by_name: bool = False):
    """Add and take away together, or nothing. Answers what was added, what was taken away, what the node holds and
    which of the added were stored before. `aside` names cells that stop counting and stay stored, as they were before
    an earlier change joined them. `by_name` refuses to bring back a stored cell the caller did not name."""
    from area import AREA_CAP  # noqa: PLC0415
    community = role() == "community"
    if not community and add - set(ring(home_cell)):
        raise HTTPException(403, PRIVATE_FAR)
    if home_cell in remove:
        raise HTTPException(400, HOME_STAYS)
    want = (mine | add) - remove - aside
    then = _would_hold(cur, home_cell, add, remove)
    if add and len(then) > AREA_CAP:
        raise HTTPException(400, OVER)
    if community and by_name and add and then - mine - add:
        raise HTTPException(400, OLDER)
    if community and add - own(home_cell, mine | add):
        raise HTTPException(400, NOT_JOINED)
    if own(home_cell, want) != want:
        raise HTTPException(400, CUT)
    if community and (remove | aside) & mine and len(want) < START:
        raise HTTPException(400, FLOOR)
    agent = (request.headers.get("x-agent") or "")[:80]
    stored = set()
    for c in _outward(home_cell, add - mine):
        cur.execute("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, %s) ON CONFLICT (cell) DO NOTHING",
                    (c, f"agent:{agent}" if agent else "keeper"))
        if not cur.rowcount:
            stored.add(c)
    for c in _outward(home_cell, remove):   # an older row the node does not count goes too, so it cannot come back
        cur.execute("DELETE FROM node_cells WHERE cell = %s", (c,))
    now = load(cur, home_cell)
    if aside and now != want:                       # one of them still touches the node's cells, so it would count
        raise HTTPException(400, CUT)
    added, removed = _outward(home_cell, now - mine), _outward(home_cell, mine - now)
    if added or removed:
        cur.execute("INSERT INTO actions (stage, actor, note, choice) VALUES ('place', %s, %s, %s)",
                    (agent or actor[:80] or "keeper", f"added: {' '.join(added)}. removed: {' '.join(removed)}",
                     "cells:changed"))
    return added, removed, now, [c for c in added if c in stored]


@router.post("/place/cells/look")
def look(body: dict = Body(...)):
    """{"polygon": GeoJSON, "rule": "middle"|"touch"} or {"cells": [id]}: what a change would add. Changes nothing.
    `before` are the ones in `add` that were stored already. `seen` goes back with the change."""
    from area import AREA_CAP  # noqa: PLC0415
    home_cell = _home()
    community = role() == "community"
    if ("polygon" in body) == ("cells" in body):
        raise HTTPException(400, WHAT_TO_LOOK_AT)
    if "cells" in body:
        wanted = _ids(body["cells"])
    else:
        if not community:
            raise HTTPException(403, PRIVATE_LIMIT)
        rule = body.get("rule") or "middle"
        if rule not in ("middle", "touch"):
            raise HTTPException(400, WHICH_RULE)
        try:
            wanted = _inside(body["polygon"], rule)
        except (ValueError, h3.H3BaseException) as e:
            raise HTTPException(400, str(e)) from e
    with _db() as con, con.transaction(), con.cursor() as cur:
        mine = load(cur, home_cell)
        joined = own(home_cell, mine | wanted) if community else set(ring(home_cell))
        then = _would_hold(cur, home_cell, (wanted & joined) - mine)
        add = then - mine                                # older rows the new cells join are named too
        if add and len(then) > AREA_CAP:
            raise HTTPException(400, OVER)
        cur.execute("SELECT cell FROM node_cells WHERE cell = ANY(%s)", (list(add),))
        before = {r["cell"] for r in cur.fetchall()}
    why = NOT_JOINED if community else PRIVATE_FAR
    add = _outward(home_cell, add)
    return {"add": add, "rows": _rows(add), "before": [c for c in add if c in before], "already": len(wanted & mine),
            "refused": [{"cell": c, "why": why} for c in _outward(home_cell, wanted - joined - then)],
            "seen": _token(mine)}


@router.post("/place/cells")
def choose(request: Request, body: dict = Body(...), actor: str = Query("")):
    """{"add": [id], "remove": [id], "seen": from the look} → {"added", "removed", "rejoined", "seen"}. ?actor=<who>.
    `rejoined` are the added cells that were stored before. To undo, send what was removed
    in "add", and what was added in "remove", except the rejoined ones, which go in "aside": they stop counting and
    stay stored. A stored cell named in "remove" is dropped for good."""
    home_cell = _home()
    add, remove = _ids(body.get("add") or []), _ids(body.get("remove") or [])
    aside = _ids(body.get("aside") or [])
    if add or remove or aside:
        _a_person(request)
    if add & (remove | aside) or remove & aside:
        raise HTTPException(400, BOTH)
    with _db() as con, con.transaction(), con.cursor() as cur:
        _lock(cur)
        mine = load(cur, home_cell)
        seen = _read_token(body.get("seen"))
        if seen is None:
            raise HTTPException(400, LOOK_FIRST)
        if seen != mine:
            return JSONResponse({"detail": MOVED, "added": _outward(home_cell, mine - seen),
                                 "removed": _outward(home_cell, seen - mine), "seen": _token(mine)}, 409)
        added, removed, now, rejoined = _change(cur, request, actor, home_cell, mine, add, remove, aside, by_name=True)
    return {"added": added, "removed": removed, "rejoined": rejoined, "seen": _token(now)}


@router.post("/place/cells/{cell}/claim")
def claim(cell: str, request: Request, actor: str = Query("")):
    """?actor=<who>. 400 for home or a cell out of reach, 409 when it is already the node's."""
    home_cell, cell = _home(), cell.lower()
    if cell == home_cell:
        raise HTTPException(400, "The cell the node stands in is always its own.")
    community = role() == "community"
    if community:
        _a_person(request)
        _ids([cell])
    elif cell not in ring(home_cell):
        raise HTTPException(400, "Only a cell touching the one the node stands in can be claimed.")
    with _db() as con, con.transaction(), con.cursor() as cur:
        _lock(cur)
        mine = load(cur, home_cell)                        # adopts first, the first time
        if cell in mine:
            raise HTTPException(409, "That cell is already the node's.")
        if community:
            _change(cur, request, actor, home_cell, mine, {cell}, set())
        else:
            agent = (request.headers.get("x-agent") or "")[:80]
            cur.execute("INSERT INTO node_cells (cell, claimed_by) VALUES (%s, %s) ON CONFLICT (cell) DO NOTHING",
                        (cell, f"agent:{agent}" if agent else "keeper"))
            _ledger(cur, request, actor, "claimed", cell)
        return _body(cur, home_cell)


@router.delete("/place/cells/{cell}/claim")
def release(cell: str, request: Request, actor: str = Query("")):
    """?actor=<who>. 400 for home, or when the node needs the cell; 404 when it is not claimed."""
    home_cell, cell = _home(), cell.lower()
    if cell == home_cell:
        raise HTTPException(400, HOME_STAYS)
    _a_person(request)
    with _db() as con, con.transaction(), con.cursor() as cur:
        _lock(cur)
        mine = load(cur, home_cell)
        if cell not in mine:
            raise HTTPException(404, "That cell is not claimed.")
        if role() == "community":
            _change(cur, request, actor, home_cell, mine, set(), {cell})
        else:
            cur.execute("DELETE FROM node_cells WHERE cell = %s", (cell,))
            _ledger(cur, request, actor, "released", cell)
        return _body(cur, home_cell)
