"""GET /terrain/low: the places in this node's own cells where the most ground drains, and what the next day's rain
would put on each.

On the pack's `share:` open list: the points are inside the node's cells, never the node's own point, and the body
carries neither NODE_LAT, NODE_LON nor the cell list. An operator's own DEM with no TERRAIN_DEM_LICENCE answers
`not shown`. The route only reads terrain.json, the forecast and, when it exists, the confirmed-days count.
"""
from __future__ import annotations

import importlib.util
import logging
import math
import os
from pathlib import Path

from fastapi import APIRouter

router = APIRouter()
log = logging.getLogger("planetai.pack.terrain")

_spec = importlib.util.spec_from_file_location("planetai_pack_terrain_adapter_for_routes", Path(__file__).with_name("adapter.py"))
pack = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pack)  # type: ignore[union-attr]

SCHEMA = "low-points-v0"
MODEL = "a 30 m surface model: it sees the street, not the yard"


def rain():
    return pack.rain()


def _lines() -> dict:
    """{point id: {"yes_days", "needed", "line_mm", "no_above"}}, from app/water.py when it exists; {} when it does
    not or when the database cannot be read."""
    try:
        import water
        import psycopg
        from psycopg.rows import dict_row    # water.py reads its rows by column name
        with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as con, con.cursor() as cur:
            return dict(water.lines(cur))
    except (ImportError, AttributeError):
        return {}
    except Exception as e:  # noqa: BLE001 — no count means 0 days, never no answer
        log.info("terrain: no confirmed days to read (%s)", type(e).__name__)
        return {}


def _speaker(held: dict):
    """The id of the point whose line speaks, from app/water.py; None when it does not exist."""
    try:
        import water
        return water.speaks(held)
    except (ImportError, AttributeError):
        return None


# Two seams the test replaces on the mounted module: `rain` (the forecast read) and `lines` (the confirmed days and
# the alert line of each point). The route calls them by module name, so a patched one is the one that answers;
# `_lines` stays reachable to test.
lines = _lines


def _count(h) -> dict:
    """The four numbers one point shows: days confirmed, days an alert needs, the line in mm and the dry days above it."""
    h = h or {}
    return {"yes_days": int(h.get("yes_days") or 0), "needed": int(h.get("needed") or 3), "line_mm": h.get("line_mm"),
            "no_above": int(h.get("no_above") or 0)}


def _alert(fc, held: dict):
    """The forecast read now against the line of the point that speaks: the same comparison the rain feed's rule makes."""
    pid = _speaker(held) if fc and held else None
    h = held.get(pid) if pid is not None else None
    mm = round(fc["mm"], 1) if fc else None           # the forecast as the adapter stores it
    if not h or h.get("line_mm") is None or mm < h["line_mm"]:
        return None
    return {"point": pid, "mm": math.floor(mm + 0.5), "line_mm": h["line_mm"], "days": int(h.get("yes_days") or 0)}


@router.get("/terrain/low")
def low():
    r = pack.result()
    if not r or "low_points" not in r:
        return {"schema": SCHEMA, "state": "not fetched"}
    kind = (r.get("dem") or {}).get("kind")          # a result without `dem` is an unknown source, not an own DEM
    if kind == "file" and not os.getenv("TERRAIN_DEM_LICENCE"):
        return {"schema": SCHEMA, "state": "not shown"}
    fc = rain()
    pts = [p for p in r["low_points"] or [] if isinstance(p, dict)]
    held = lines() if pts else {}
    until = fc and (fc["until"].isoformat() if hasattr(fc["until"], "isoformat") else fc["until"])
    out = {"schema": SCHEMA, "computed_at": r.get("computed_at"), "model": MODEL,
           "rain": {"mm": fc["mm"], "source": fc["source"], "until": until} if fc else None,
           "points": [{"id": p.get("id"), "lat": p.get("lat"), "lon": p.get("lon"), "upslope_ha": p.get("upslope_ha"),
                       "hollow_m": p.get("hollow_m"),
                       "water_24h_m3": round(fc["mm"] / 1000 * p["upslope_ha"] * 1e4)
                       if fc and p.get("upslope_ha") is not None else None,
                       **_count(held.get(p.get("id")))} for p in pts],
           "attribution": os.getenv("TERRAIN_DEM_LICENCE") if kind == "file" else pack.ATTRIBUTION}
    out["alert"] = _alert(fc, held)
    if not pts:
        out["none"] = True
    return out
