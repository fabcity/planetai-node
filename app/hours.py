"""GET /layers/{key}/hours: a layer's last day, hour by hour, in the unit and with the line its figure has.

The hours come from `readings_1h`, the same rows the Wall and /issues read. An hour nobody heard is left out of the
list, never sent as a zero. Hours still to come are a forecast's and are not sent. A layer read once a day or less
answers with no hours and a sentence that says why.

An issue's hours are worked out the way /issues works out its 24 (the function per sensor, then the aggregate), at the
distance the layer's figure is shown at. Without a token nothing read inside the house is used: the answer is then the
nearest distance outside that has a figure, and a layer with none is a 404 that reads the same as an unknown key. A
community node leaves its own rooms out with a token too: a layer only they read then has no hours.
"""
from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request

import layers
import packs
import placewords
import usable
from issues import engine

router = APIRouter()
HOURS = 24
NO_LAYER = "This node has no layer with that key."
WHY = {"day": {"en": "This is read once a day, so it has no hours to show.",
               "id": "Ini dibaca sekali sehari, jadi tidak ada data per jam.",
               "es": "Esto se lee una vez al día, así que no hay horas que mostrar."},
       "month": {"en": "This is read once a month, so it has no hours to show.",
                 "id": "Ini dibaca sebulan sekali, jadi tidak ada data per jam.",
                 "es": "Esto se lee una vez al mes, así que no hay horas que mostrar."},
       "year": {"en": "This is read once a year, so it has no hours to show.",
                "id": "Ini dibaca setahun sekali, jadi tidak ada data per jam.",
                "es": "Esto se lee una vez al año, así que no hay horas que mostrar."},
       "once": {"en": "This was read once, so it has no hours to show.",
                "id": "Ini dibaca satu kali saja, jadi tidak ada data per jam.",
                "es": "Esto se leyó una sola vez, así que no hay horas que mostrar."},
       "quiet": {"en": "Nobody heard this in the last 24 hours.",
                 "id": "Tidak ada yang terbaca dalam 24 jam terakhir.",
                 "es": "Nadie lo ha escuchado en las últimas 24 horas."}}


def last_day(now: datetime, tz: str) -> list[datetime]:
    """The last 24 hours in the node's zone, oldest first, ending with the one it is in. Stepped in UTC, so the night
    the clocks change neither skips an hour nor sends one twice."""
    top = now.astimezone(usable._zone(tz)).replace(minute=0, second=0, microsecond=0)
    first = top.astimezone(timezone.utc)
    return [(first - timedelta(hours=k)).astimezone(top.tzinfo) for k in range(HOURS - 1, -1, -1)]


def _heard(cur, reads: dict, now: datetime, tz: str, trusted: bool) -> list[tuple[datetime, float]]:
    """The hours of the last day somebody heard, with the value of each. No private channel, peer node or facility is
    read, and nothing from inside the house without a token."""
    if not reads:
        return []
    buckets = last_day(now, tz)
    indoor = "" if trusted else "AND NOT COALESCE(s.indoor, false) "
    one = "AND h.sensor_id = %s " if reads.get("sensor_id") else ""
    cur.execute(
        "SELECT h.bucket, h.sensor_id, h.metric, h.mean, s.indoor, s.local, s.kind "
        "FROM readings_1h h JOIN sensors s USING (sensor_id) "
        "WHERE h.bucket >= %s AND h.bucket <= %s AND h.metric = ANY(%s) " + one + indoor +
        f"AND COALESCE(s.kind, 'sensor') NOT IN ('peer', 'facility') AND {packs.public_sql('h')}",
        (buckets[0], buckets[-1], list(reads["metrics"]), *([reads["sensor_id"]] if one else [])))
    keys = [b.astimezone(timezone.utc) for b in buckets]    # in one local zone the two 01:00s would be the same key
    by: dict = {k: [] for k in keys}
    for r in cur.fetchall():
        k = r["bucket"].astimezone(timezone.utc)
        if k in by:
            by[k].append(dict(r))
    place = reads.get("place")
    values = engine._values({"aggregate": "mean", **reads}, by, keys,
                            lambda r: place is None or engine._ambient(r, place))
    return [(b, v) for b, v in zip(buckets, values) if v is not None]


def day(cur, layer: dict, now: datetime, tz: str, trusted: bool) -> dict:
    """The answer for one layer. `layer` holds its key, unit, dp, line and grain, whether a model made its figure, and
    `reads`: the metrics, with either one sensor's id or the distance whose sensors are put together."""
    out = {"key": layer["key"], "unit": layer["unit"], "dp": layer["dp"], "model": layer["model"],
           "line": layer["line"], "hours": [], "low": None, "high": None, "heard": 0, "of": 0}
    if layer["grain"] != "hour":
        return out | {"why": WHY[layer["grain"]]}
    line, heard = layer["line"], _heard(cur, layer["reads"], now, tz, trusted)
    out |= {"hours": [{"at": b.isoformat(), "value": v, "over": line is not None and v > line} for b, v in heard],
            "low": min((v for _, v in heard), default=None), "high": max((v for _, v in heard), default=None),
            "heard": len(heard), "of": HOURS}
    return out if out["hours"] else out | {"why": WHY["quiet"]}


def _of_issue(cur, issue: dict, spec: dict, now: datetime, tz: str, trusted: bool) -> tuple | None:
    """What an issue's layer reads, its beat and whether a model made it: at the distance its figure is shown at or,
    without a token or on a community node, the nearest one outside the house. None when there is nothing this reader
    may be told."""
    stack = (issue.get("stack") or {}) if issue.get("watched", True) else {}
    for dist in dict.fromkeys((issue.get("headline"), *engine.DISTANCES)):
        if dist == "room" and not placewords.is_house():
            continue
        s = (spec.get("distances") or {}).get(dist)
        if not s or (stack.get(dist) or {}).get("value") is None:
            continue
        model = stack[dist].get("provenance") == "model"
        if s.get("from") == "earth":
            return {}, "P1Y", model
        if s.get("from") == "stats":
            reads = {k: s[k] for k in ("metrics", "place", "function", "aggregate") if k in s}
            if trusted or (s["place"] != "room" and _heard(cur, reads, now, tz, trusted)):
                return reads, None, model
            continue
        cur.execute("SELECT indoor, cadence FROM sensors WHERE sensor_id = %s", (s["sensor_id"],))
        row = cur.fetchone()
        if row and (trusted or not row["indoor"]):
            return {k: s[k] for k in ("metrics", "sensor_id", "function") if k in s}, row["cadence"], model
    return None


def find(cur, key: str, declared: list[dict], body: dict, now: datetime, tz: str, trusted: bool,
         manifests: list[dict]) -> dict | None:
    """The layer with this key as `day` takes it, or None when the reader is to be told there is none."""
    import issues  # noqa: PLC0415
    rows = layers.latest(cur, trusted, declared)
    shown = next((x for x in layers.build(declared, body, rows, now, "home", tz, manifests=manifests)["layers"]
                  if x["key"] == key), None)
    if shown is None:
        return None
    d = next((x for x in declared if x["key"] == key), {})
    line = None
    if shown["issue"]:
        issue = body["issues"].get(shown["issue"]) or {}
        found = _of_issue(cur, issue, issues.load().get(shown["issue"]) or {}, now, tz, trusted)
        unit, dp = issue.get("unit") or "", issue.get("dp") or 0
        line = (issue.get("line") or {}).get("value")
    else:
        fig = d.get("figure") or {}
        row = layers._newest(rows, now).get((fig.get("metric"), fig.get("sensor_id")))
        found = ({"metrics": [row["metric"]], "sensor_id": row["sensor_id"]}, row["cadence"],
                 row["kind"] == "model") if row else None
        unit, dp = fig.get("unit") or "", fig.get("dp", 0)
    if found is None and not trusted:
        return None
    reads, beat, model = found or ({}, None, False)
    over = d.get("time") or {}
    return {"key": key, "unit": unit, "dp": dp, "line": line, "model": model, "reads": reads,
            "grain": over.get("grain") or usable.grain_of(over.get("beat") or beat)}


@router.get("/layers/{key}/hours")
def layer_hours(key: str, request: Request = None):
    import main                                    # noqa: PLC0415 — main imports the routers
    from issues.api import issues_now              # noqa: PLC0415
    trusted = request is not None and bool(getattr(request.state, "share_trusted", False))
    body = issues_now(request)
    manifests = packs.manifests()
    now, tz = datetime.now(timezone.utc), os.getenv("NODE_TZ", "").strip() or "UTC"
    with main.db() as con, con.cursor() as cur:
        layer = find(cur, key, layers.load(manifests), body, now, tz, trusted, manifests)
        if layer is None:
            raise HTTPException(404, NO_LAYER)
        return day(cur, layer, now, tz, trusted)
