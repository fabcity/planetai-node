"""GET /place/gaps: what the map lacks round the node, as counts (lacks.py).

It is on no `share:` list, so only a caller the node trusts reads it, at every SHARE_LEVEL."""
import importlib.util
import logging
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

_spec = importlib.util.spec_from_file_location("planetai_pack_place_lacks", Path(__file__).with_name("lacks.py"))
lacks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lacks)

router = APIRouter()
log = logging.getLogger("planetai")


@router.get("/place/gaps")
def gaps():
    """What the map lacks within PLACE_RADIUS_M: `{map, satellite, only_satellite, untyped, no_hours, unnamed_places,
    unnamed_roads, empty, map_at, satellite_at}`."""
    import settings  # noqa: PLC0415
    from db import db  # noqa: PLC0415
    try:
        with db() as con, con.transaction(), con.cursor() as cur:
            out = lacks.counts(cur, int(settings.get("PLACE_RADIUS_M", "1000") or 1000))
    except Exception as e:  # noqa: BLE001 — a database error can carry the place in its own text
        log.warning("place gaps: %s", type(e).__name__)
        raise HTTPException(503, "The counts could not be read. Try once more, and if it fails again run "
                                 "`planetai doctor`.") from None
    return JSONResponse(out, headers={"Cache-Control": "no-store"})
