"""What the Node tab asks: what comes in, the packs, the Index, the nodes around and what a key opens.

Every answer is made up and stands in the open ocean. The list of packs is read from the folder of packs the preview runs
with, the way GET /packs/all reads it. The Index figures are the ones tests/data holds for a city.
"""
from __future__ import annotations

import json
import os
from datetime import timedelta, datetime
from pathlib import Path

import packs
import preview
import shows
import wild

ROOT = Path(__file__).resolve().parents[2]
KIND = os.environ.get("NODE_KIND", "home")
NOW = datetime.fromisoformat(preview.snapshot(preview.DEFAULT)["as_of"])


def ago(**kw):
    return (NOW - timedelta(**kw)).isoformat()


def source(sid, name, state, age, detail, why):
    return {"id": sid, "name": name, "state": state, "ok": state == "ok", "minutes": None, "age": age, "detail": detail,
            "fix": "", "setup": "", "command": "", "why": why}


def health_sources(q):
    home = KIND == "home"
    return {"ok": True, "missing": [], "kept": {"hours": 24, "readings": 18658}, "sources": [
        source("own", "Sensors in this house" if home else "Sensors of this node", "ok", "3 min ago", "", "What the air and the heat are doing here."),
        source("public", "Public stations", "ok", "12 min ago", "", "What the stations around report."),
        source("models", "Models for this point", "ok", "40 min ago", "", "What the weather models expect."),
        source("mesh", "The radios of the mesh", "quiet", "3 h ago", "nothing heard for 3 h", "What the other radios send."),
        source("map", "The map", "ok", None, "fetched 5 Oct 2026", "Buildings, roads and green."),
        source("sat", "The satellite", "na", None, "not fetched for this node", "The ground year by year.")]}


def packs_all(q):
    return {"packs": shows.told(wild.all_packs()["packs"], True), "list": {"url": "", "read": False, "error": None}}


def index_place(q):
    d = json.loads((ROOT / "tests/data/index_place_barcelona_2026-11-06.json").read_text())
    keep = ("label", "unit", "source")
    return {"chosen": "barcelona", "place": d["place"], "read": {"at": d["generated"], "ok": True, "error": None, "tried": d["generated"]},
            "score": d["score"], "indicators": [{**{k: i.get(k) for k in keep}, "latest": (i.get("series") or [None])[-1]} for i in d["indicators"]],
            "links": {k: d["links"].get(k) for k in ("page", "report")}, "registry": {"sha": "", "at": None, "from": "pinned", "filed_here": 0}}


def presence(q):
    return {"enabled": True, "side_km": 64.8, "km2": 10857}


def nodes(q):
    return {"read": ago(hours=1), "nodes": [{"name": "A node across the water", "city": "Port Nowhere", "ll": None},
                                            {"name": "A school node", "city": "Port Nowhere", "ll": None}]}


def exports(q):
    return [{"node": "made-up-node", "name": "2026-10-05.json", "bytes": 48213}]


def household(q):
    return {"people": {"older": True, "under5": False, "lungs": True},
            "choices": {"older": "someone over 65", "under5": "a child under five", "lungs": "someone with asthma or another lung condition"}}


def things(q):
    row = lambda name, cls, n, cond, used: {"class": cls, "name": name, "count": n, "used": used, "condition": cond, "offer": None, "note": None}
    return {"things": [row("Sewing machine", "tool", 1, "works", "weekly"), row("Old phones", "device", 3, "repair", "never")],
            "classes": [], "choices": {}, "summary": {"things": 2, "idle": 1, "repair": 1, "offered": 0}}


def children(q):
    return [{"name": "Garden node", "last_seen": ago(minutes=9)}]


def reach(q):
    """GET /reach with the kinds a node with children, portals and a list of things keeps."""
    held = (("child", 40, 3), ("map", 90, 1), ("model", 400, 4), ("portal", 700, 2), ("sensor", 120, 5), ("survey", 15, 1))
    return [{"kind": k, "oldest": ago(hours=24 * d), "newest": ago(hours=1), "buckets": 24 * d, "sources": n, "days": d} for k, d, n in held]


ROUTES = {"/health/sources": health_sources, "/packs/all": packs_all, "/index/place": index_place, "/presence": presence,
          "/nodes": nodes, "/exports": exports, "/household": household, "/things": things, "/children": children, "/reach": reach}
