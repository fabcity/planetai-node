"""Bring the public map in again: POST /place/redraw starts one run, GET /place/redraw says how it went.

The run is the two scripts of the place pack, each a process of its own, as `planetai run` would start them: the map
around the node from OpenStreetMap, then the street tiles where a newer build exists. Each file is replaced
only when its new copy is whole. What finished before a failure stays, and the part that failed leaves what it had.

What the scripts print is not logged or answered: an error from the map's server can quote the question, which holds
the node's position. The state is kept in memory, so after a restart it reads idle.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
import time
from datetime import datetime, timedelta, timezone

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse

import auth
import basemap
import ground
import packs
import settings

log = logging.getLogger("planetai.redraw")
router = APIRouter(dependencies=[Depends(auth.household("Bringing the map in again needs the household's token."))])

EVERY = 600                                        # seconds between the start of one run and the next
STEP_TIMEOUT = 900


def _say(en: str, es: str, id_: str) -> dict:
    return {"en": en, "es": es, "id": id_}


# The id and es strings are ASSISTANT-WRITTEN and have not been read by a native speaker.
WHY = {
    "map": _say("The public map could not be brought in, so what the node held is unchanged.",
                "No se pudo traer el mapa público, así que lo que guardaba el nodo sigue igual.",
                "Peta publik tidak bisa diambil, jadi yang disimpan node tidak berubah."),
    "tiles": _say("The map came in but not all of the street tiles did. The node keeps what it had of the rest, "
                  "and asking again finishes it.",
                  "El mapa llegó pero no todas las calles. El nodo conserva lo que tenía del resto, "
                  "y pedirlo otra vez lo termina.",
                  "Peta sudah masuk tetapi belum semua ubin jalan. Node tetap menyimpan sisanya yang lama, "
                  "dan meminta lagi akan menyelesaikannya."),
}
RUNNING = _say("The map is being brought in already.", "El mapa ya se está trayendo.", "Peta sedang diambil.")
TOO_SOON = _say("The map was brought in a short while ago. It can be brought in again every ten minutes.",
                "El mapa se trajo hace poco. Se puede volver a traer cada diez minutos.",
                "Peta baru saja diambil. Peta bisa diambil lagi setiap sepuluh menit.")
OFF = _say("The place pack is off on this node.", "El paquete place está apagado en este nodo.",
           "Paket place sedang mati di node ini.")

_lock = threading.Lock()
_state: dict = {"state": "idle", "at": None, "took_s": None, "changed": None, "why": None}
_started: float | None = None                      # time.time() of the last run's start


def _iso(at: float) -> str:
    return datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="seconds")


def steps() -> list[list[str]]:
    """The commands of one run. The paths are the node's own and nothing from a request is in them."""
    place = packs.PACKS_DIR / "place"
    wide = ["--wide"] if basemap.wide_view() else []
    return [[sys.executable, str(place / "refresh.py")],
            [sys.executable, str(place / "basemap.py"), "--only", "vector", "--if-newer", *wide]]


def held() -> dict:
    """What the node holds of the map, small enough to compare: each building and road with a print of its shape,
    and each name."""
    out: dict = {"buildings": {}, "roads": {}, "names": {}}
    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10) as con, con.cursor() as cur:
        cur.execute("SELECT to_regclass('place_features') IS NOT NULL")
        if not cur.fetchone()[0]:
            return out
        cur.execute("SELECT osm_id, kind, name, md5(ST_AsBinary(geom)) FROM place_features "
                    "WHERE kind IN ('building', 'road') OR name IS NOT NULL")
        for osm_id, kind, name, shape in cur.fetchall():
            if kind in ("building", "road"):
                out[kind + "s"][osm_id] = shape
            if name:
                out["names"][osm_id] = name
    return out


def differs(before: dict, after: dict) -> dict:
    """How many of each were added, taken away or changed."""
    return {k: sum(before[k].get(i) != after[k].get(i) for i in before[k].keys() | after[k].keys()) for k in before}


def run() -> None:
    """One run, start to end. Whatever happens in it, the state ends as done or failed."""
    started, why, changed = time.time(), None, None
    step = "map"
    try:
        before = held()
        env = {**os.environ, "PACK_OUT": str(basemap.OUT)}
        for step, cmd in zip(("map", "tiles"), steps()):
            code = subprocess.run(cmd, capture_output=True, timeout=STEP_TIMEOUT, env=env).returncode
            if code:
                log.warning("redraw: the %s step ended with code %d", step, code)
                why = WHY[step]
                break
        changed = differs(before, held())
    except Exception as e:  # noqa: BLE001 — the class only: the message can hold the node's position
        log.warning("redraw: the %s step stopped (%s)", step, type(e).__name__)
        why = WHY[step]
    with _lock:
        _state.update(state="failed" if why else "done", why=why, changed=changed, at=_iso(time.time()),
                      took_s=round(time.time() - started))


def _again() -> float | None:
    """When a run may be started again, as time.time(). None when it may be now."""
    if _started is None or time.time() - _started >= EVERY:
        return None
    return _started + EVERY


def editor() -> str | None:
    """The public map's editor, framed on the middle of the node's cell and never on the house."""
    try:
        lat, lon = ground.middle(float(os.environ["NODE_LAT"]), float(os.environ["NODE_LON"]))
    except (KeyError, ValueError):
        return None
    return f"https://www.openstreetmap.org/edit#map=17/{lat:.5f}/{lon:.5f}"


def view() -> dict:
    again = _again()
    return {**_state, "again_at": _iso(again) if again else None, "editor": editor()}


@router.get("/place/redraw")
def redraw_state():
    return view()


@router.post("/place/redraw")
def redraw_start():
    global _started
    settings.get("PLACE_RADIUS_M")                 # a key saved in Set up is in the environment the scripts are given
    if not any(m["path"].rstrip("/").endswith("/place") for m in packs.manifests()):
        raise HTTPException(409, {"say": OFF})
    with _lock:
        if _state["state"] == "running":
            raise HTTPException(409, {"say": RUNNING})
        again = _again()
        if again:
            raise HTTPException(429, {"say": TOO_SOON, "again_at": _iso(again)},
                                {"Retry-After": str(max(1, round(again - time.time())))})
        _started = time.time()
        _state.update(state="running", at=_iso(_started), took_s=None, changed=None, why=None)
    answer = view()
    threading.Thread(target=run, daemon=True).start()
    return JSONResponse(answer, status_code=202)
