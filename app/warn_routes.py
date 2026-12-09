"""GET /warn: the record behind the warnings ahead, for the node's keeper. Admin token only, community node only, as
the subscriber routes are. It reads the three warn tables and writes nothing; no feed line is queued from here."""
from __future__ import annotations

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse

import placewords
import warn_pg
from auth import _admin

router = APIRouter()


def _db():
    from db import db  # noqa: PLC0415 — db.py needs DATABASE_URL at import
    return db()


@router.get("/warn")
def warn_view(authorization: str = Header(default="")):
    _admin(authorization)
    if placewords.is_house():
        return JSONResponse({"error": placewords.NO_ACT}, status_code=409)
    with _db() as con, con.cursor() as cur:
        return warn_pg.keeper_view(cur)
