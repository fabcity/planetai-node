"""GET /terrain/low: the places in this node's own cells where the most ground drains, and what the next day's rain
would put on each.

On the pack's `share:` open list: the points are inside the node's cells, never the node's own point, and the body
carries neither NODE_LAT, NODE_LON nor the cell list. An operator's own DEM with no TERRAIN_DEM_LICENCE answers
`not shown`. The route only reads terrain.json, the forecast and, when it exists, the confirmed-days count.
"""
from __future__ import annotations

import importlib.util
import logging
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


def _confirmed() -> dict:
    """{point id: days someone confirmed water there}, from app/water.py when it exists; {} when it does not or when
    the database cannot be read."""
    try:
        import water
        import psycopg
        from psycopg.rows import dict_row    # water.py reads its rows by column name
        with psycopg.connect(os.environ["DATABASE_URL"], row_factory=dict_row) as con, con.cursor() as cur:
            return dict(water.confirmed(cur))
    except (ImportError, AttributeError):
        return {}
    except Exception as e:  # noqa: BLE001 — no count means 0 days, never no answer
        log.info("terrain: no confirmed days to read (%s)", type(e).__name__)
        return {}


# Two seams the test replaces on the mounted module: `rain` (the forecast read) and `confirmed` (the day counts). The
# route calls them by module name, so a patched one is the one that answers; `_confirmed` stays reachable to test.
confirmed = _confirmed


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
    yes = confirmed() if pts else {}
    until = fc and (fc["until"].isoformat() if hasattr(fc["until"], "isoformat") else fc["until"])
    out = {"schema": SCHEMA, "computed_at": r.get("computed_at"), "model": MODEL,
           "rain": {"mm": fc["mm"], "source": fc["source"], "until": until} if fc else None,
           "points": [{"id": p.get("id"), "lat": p.get("lat"), "lon": p.get("lon"), "upslope_ha": p.get("upslope_ha"),
                       "hollow_m": p.get("hollow_m"),
                       "water_24h_m3": round(fc["mm"] / 1000 * p["upslope_ha"] * 1e4)
                       if fc and p.get("upslope_ha") is not None else None,
                       "yes_days": int(yes.get(p.get("id"), 0))} for p in pts],
           "attribution": os.getenv("TERRAIN_DEM_LICENCE") if kind == "file" else pack.ATTRIBUTION}
    if not pts:
        out["none"] = True
    return out
