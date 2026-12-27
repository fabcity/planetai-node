"""The notes of one map as a spreadsheet: GET /place/maps/{id}/notes.csv.

A file for carrying away, so it says where each drawing is in metres east and north of the middle of the node's own
cell, and holds no latitude, longitude or cell id. A drawing that touches the house's own cell comes with its words and
without its place or size, on a shared map or not: beside the others, they would show where the house is. The
household's token only.
"""
from __future__ import annotations

import csv
import io
import math
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

import ground
import maps
from db import NODE_TZ, db

router = APIRouter(dependencies=[Depends(maps._household)])

COLUMNS = ["number", "day", "kind", "words", "east_m", "north_m", "length_m", "area_m2"]
_FORMULA = ("=", "+", "-", "@", "\t", "\r")            # what makes a spreadsheet read a cell as a formula


def _written(text: str) -> str:
    """A person's words as a spreadsheet will show them and never run them."""
    return "'" + text if text.startswith(_FORMULA) else text


def _whole(n: float | None) -> str:
    return "" if n is None else str(round(n))


@router.get("/place/maps/{map_id:int}/notes.csv")
def notes_csv(map_id: int, request: Request, actor: str = Query("")):
    try:
        lat, lon = ground.middle(float(os.environ["NODE_LAT"]), float(os.environ["NODE_LON"]))
    except (KeyError, ValueError):
        raise HTTPException(409, "This node has no NODE_LAT and NODE_LON yet, so there is nothing to measure from.") from None
    with db() as con, con.transaction(), con.cursor() as cur:
        cur.execute("SELECT name FROM place_maps WHERE id = %s", (map_id,))
        m = cur.fetchone()
        if not m:
            raise HTTPException(404, "No such map.")
        house = maps._house_ring()
        # a line or an area is placed at its middle
        cur.execute("""SELECT k.id, k.kind, k.label, k.note, k.created_at, k.length_m, k.area_m2,
                              ST_Distance(o.g, p.g) AS away, COALESCE(ST_Azimuth(o.g, p.g), 0) AS way,
                              COALESCE(ST_Intersects(k.geom, ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)), false) AS on_house
                         FROM place_marks k,
                              LATERAL (SELECT ST_Centroid(k.geom)::geography AS g) p,
                              (SELECT ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography AS g) o
                        WHERE k.map_id = %s ORDER BY k.id""", (house, lon, lat, map_id))
        rows = cur.fetchall()
        maps.ledger(cur, maps._actor(request, {"actor": actor}), "downloaded:csv", m["name"], f"map:{map_id}")
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(COLUMNS)
    for r in rows:
        where = [None] * 4 if r["on_house"] else [
            r["away"] * math.sin(r["way"]), r["away"] * math.cos(r["way"]), r["length_m"], r["area_m2"]]
        words = "\n".join(t for t in (r["label"], r["note"]) if t)
        w.writerow([r["id"], r["created_at"].astimezone(ZoneInfo(NODE_TZ)).strftime("%Y-%m-%d"), r["kind"],
                    _written(words), *map(_whole, where)])
    day = datetime.now(ZoneInfo(NODE_TZ)).strftime("%Y-%m-%d")
    name = f'{maps._slug(os.getenv("NODE_NAME", "node")) or "node"}-{maps._slug(m["name"]) or "map"}-{day}.csv'
    return Response(out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
