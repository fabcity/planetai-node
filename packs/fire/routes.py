"""GET /smoke: the place's smoke days, one row a local day, and what they add up to.

Mounted by app/packs.py::routers() and answered 404 while PACKS_ENABLED lists packs and not this one, and 404 on a
private node: the record is a community node's. It does not follow FIRE_ENABLED, which is the FIRMS download's switch.
Open: on packs/fire/pack.yaml's share list. Before it answers it brings the record up to yesterday (smoke.write) unless
yesterday's row was made in the last hour (smoke.fresh), once at a time: a request that finds another one already
writing answers from what is stored, and so does one whose write fails.
Only days written under the rule in smoke_core.RULE are served. No sensor, station, coordinate or bearing is in the
answer: wind is one of eight sectors, calm, mixed or none, and its source is a kind, measured or forecast.
"""
from __future__ import annotations

import importlib.util
import logging
import sys
from pathlib import Path

from fastapi import APIRouter, HTTPException

import db
import issues
import placewords

router = APIRouter()
log = logging.getLogger("planetai.fire")

LOCK_KEY = 7_405_031          # one number for the whole node; nothing else takes an advisory lock with it


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"planetai_pack_fire_{name}", Path(__file__).with_name(f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


# smoke.py imports smoke_core by its bare name, and the loader does not put a pack's folder on sys.path
smoke_core = _load("smoke_core")
sys.modules.setdefault("smoke_core", smoke_core)
smoke = _load("smoke")

KINDS = ("calm", "mixed", "none")


def _stored(cur, rid: str) -> tuple[list[dict], object]:
    """The rows under the current rule and, only when there are none, the day the record can begin."""
    rows = [r for r in smoke.rows(cur) if r["rule"] == rid]
    return rows, (None if rows else smoke.start(cur))


def _read(con, cur, rid: str) -> tuple[list[dict], object]:
    """Brings the record up to yesterday when it is not already fresh, then reads it, all before the lock is let go:
    a connection the unlock had to close is never read from again."""
    try:
        cur.execute("SELECT pg_try_advisory_lock(%s) AS ok", (LOCK_KEY,))
        locked = bool(cur.fetchone()["ok"])
    except Exception:  # noqa: BLE001 — no lock, no walk: it answers from what is stored
        log.warning("smoke days: could not ask for the lock", exc_info=True)
        locked = False
    if not locked:
        return _stored(cur, rid)
    try:
        try:
            if not smoke.fresh(cur):
                smoke.write(cur, issues.load())
        except Exception:  # noqa: BLE001 — a stranger reads this: it answers from what is stored
            log.warning("smoke days: the write failed", exc_info=True)
        return _stored(cur, rid)
    finally:
        try:
            cur.execute("SELECT pg_advisory_unlock(%s)", (LOCK_KEY,))
        except Exception:  # noqa: BLE001 — a lock must not outlive its connection: drop the connection
            log.warning("smoke days: the unlock failed, closing the connection", exc_info=True)
            try:
                con.close()
            except Exception:  # noqa: BLE001
                pass


ARRIVING = "fire/smoke_local_arriving"


def _arriving(cur) -> tuple[dict | None, set[str]]:
    """What the hourly look for smoke arriving adds to the record: the side it is arriving from now, as the Wall has
    it (a direction of eight and a distance band), and the local days the node said so. A read that fails adds nothing."""
    try:
        import wall
        cur.execute(wall._SMOKE)
        now = wall.smoke(cur.fetchall())
        cur.execute("SELECT DISTINCT (ts AT TIME ZONE current_setting('TimeZone'))::date AS day FROM alerts "
                    "WHERE rule_id = %s", (ARRIVING,))
        return now, {str(r["day"]) for r in cur.fetchall()}
    except Exception:  # noqa: BLE001 — the record is served without it
        log.warning("smoke days: could not read smoke arriving", exc_info=True)
        return None, set()


def _state(r: dict) -> str:
    rule = smoke_core.RULE
    if r["judged_hours"] < rule["full_day"]:
        return "unheard"
    return "smoke" if r["smoke_hours"] >= rule["hours"] else "clear"


@router.get("/smoke")
def smoke_days():
    if placewords.is_house():
        raise HTTPException(404, "the smoke-day record is kept on a community node")
    with db.db() as con, con.cursor() as cur:
        rows, starts = _read(con, cur, smoke_core.rule_id())
        now, said = (None, set()) if con.closed else _arriving(cur)
    if not rows:
        return {"schema": "smoke-days-v0", "days": [], "starts": None if starts is None else starts.isoformat(),
                "arriving": now}
    days, months = [], {}
    hours, high = [0] * 24, 0
    sectors = {k: 0 for k in (*smoke_core.SECTORS, *KINDS)}
    for r in rows:
        state = _state(r)
        days.append({"day": r["day"], "state": state, "smoke_hours": r["smoke_hours"],
                     "peak": None if r["peak"] is None else int(round(float(r["peak"]))),
                     "first_hour": r["first_hour"], "sector": r["sector"], "wind": r["wind"],
                     "arriving": r["day"] in said})
        months.setdefault(r["day"][:7], {"smoke": 0, "clear": 0, "unheard": 0})[state] += 1
        if state != "unheard" and (r["high_hours"] or 0) * 2 > r["judged_hours"]:
            high += 1
        if state == "smoke":
            sectors[r["sector"] or (r["wind"] if r["wind"] in KINDS else "none")] += 1
            for h in range(24):
                hours[h] += (r["hour_mask"] >> h) & 1
    rule = smoke_core.RULE
    return {"schema": "smoke-days-v0",
            "rule": {k: rule[k] for k in ("line", "ratio", "hours", "stations")},
            "from": days[0]["day"], "to": days[-1]["day"], "distance": rows[-1]["distance"], "days": days,
            "months": [{"month": k, **v} for k, v in sorted(months.items())], "hours": hours, "sectors": sectors, "high": high, "arriving": now}
