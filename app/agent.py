"""The node as a set of tools for an AI agent, over MCP.

Mounted on the API at /mcp (streamable HTTP). A remote Claude reaches it over Tailscale; a local model on the same
machine reaches it on localhost. Reads are what the API already gives; writes need the admin token and record which
agent did them (the X-Agent header, default "agent").

What an agent can do here: read the node, act on an alert, change runtime settings, enable packs, run a pack's
scripts, get one day as open data. What it cannot do from here: anything that needs Docker or git on the host
(update, backup, restart). For those, `maintenance` returns the exact command to run on the node; an agent with a
shell runs it, an agent without one tells the person.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import httpx
from mcp.server.mcpserver import MCPServer

import settings
from packs import PACKS_DIR, agent_scripts
from tool_classes import PLACEHOLDER_NOTES, TOOL_CLASS  # noqa: F401 — re-exported; `planetai agent` and the loop read them

API = f"http://127.0.0.1:{os.getenv('PORT', '8080')}"
NODE = os.getenv("NODE_NAME", "node")

mcp = MCPServer(
    "planetai-node",
    instructions=(
        f"You are operating PLANETAI node '{NODE}': a small computer that connects everything measuring one place, from "
        "sensors on the wall to satellites overhead, decides where it stands, and tells the people there what to do. Raw readings never leave it. Your job is to keep it "
        "healthy and useful: read status, check alerts, record actions people took (that is how the node measures "
        "itself), adjust settings when asked, and report plainly. Never expose tokens. Prefer one clear sentence to a list. "
        "Start with `health_check`. Then call `guide` with no argument: it lists the skills this node carries, one for "
        "each thing a person asks (what is going on here, what to do about it, where to make or mend something, what "
        "the rest of the network knows), and `guide` with a name hands you that skill. Read the skill before you answer. "
        "Every number you say comes from a tool; every act you record is in the person's own words."
    ),
)


def _get(path: str):
    # X-Agent on every read: the node leaves `private` readings out of what an agent is handed (main._shows_private)
    r = httpx.get(API + path, headers={"X-Agent": "agent"}, timeout=30)
    r.raise_for_status()
    return r.json()


def _admin_headers(agent: str) -> dict:
    return {"Authorization": f"Bearer {os.getenv('ADMIN_TOKEN', '')}", "X-Agent": agent}


@mcp.tool()
def status() -> dict:
    """Is the node alive, what has it read, what fired, and its rho (share of act-level alerts somebody answered within 24 h).
    `kind` says whose node this is, and it changes how you speak: `home` or `business` is a private node, its rooms
    and its people; `community` or `district` is a node for a neighbourhood, which keeps its rooms to itself, asks
    nobody to act, and speaks about the area. On a community node rho counts the member nodes' alerts."""
    h = _get("/health"); rho = _get("/rho")
    backups = Path("/app/backups")
    last_ok = (backups / "LAST_OK").read_text().strip() if (backups / "LAST_OK").exists() else None
    return {"node": h.get("node"), "kind": h.get("kind"), "version": h.get("version"), "schema": h.get("schema"), "uptime_s": h.get("uptime_s"),
            "last_poll": h.get("last_poll"), "readings": h.get("ingested"), "polls": h.get("polls"),
            "errors": h.get("errors") or {}, "mesh": h.get("mesh"), "rho": rho, "last_backup_ok": last_ok}


@mcp.tool()
def health_check() -> dict:
    """Checks with the fix named next to each failure: polling recent, sources without errors, a backup in the last two days,
    no local sensor's channel frozen, the LoRa radios heard if configured. `sources` is GET /health/sources: the fundamental sources, each
    running or not, with its fix; they never make `ok` false."""
    h = _get("/health"); checks = []
    # `fix` is the admin's (Node › Running, MCP). `who` is the display names a failing check is about, so the morning
    # message can name the room in the household's words instead of quoting `fix` (app/report.py, HEALTH).
    def chk(name, ok, fix, who=()):
        checks.append({"check": name, "ok": bool(ok), "fix": None if ok else fix, **({"who": list(who)} if who and not ok else {})})
    age = None
    if h.get("last_poll"):
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(h["last_poll"])).total_seconds() / 60
    chk("polled in the last 15 min", age is not None and age < 15, "the poll loop is stuck or the node just started; check `planetai logs`")
    chk("no source errors", not h.get("last_error") and not (h.get("errors") or {}), f"errors: {h.get('last_error') or h.get('errors')}")
    backups = Path("/app/backups")
    dumps = sorted(backups.glob("*.sql.gz"), key=lambda p: p.stat().st_mtime) if backups.exists() else []
    fresh = dumps and (datetime.now(timezone.utc) - datetime.fromtimestamp(dumps[-1].stat().st_mtime, timezone.utc)) < timedelta(days=2)
    chk("a backup in the last 2 days", fresh, "run `planetai backup` on the node and check `crontab -l | grep backup`")
    # judge each local sensor by whether its ambient channels are still moving, not by its timestamp: a dead
    # channel's kit keeps stamping fresh times over the same frozen value (see config/rules.yml, trust/channel_dead)
    try:
        trust = _get("/trust")
    except Exception as e:  # noqa: BLE001 — this check's own fetch must not take down every other check below it
        chk("no local sensor's ambient channel is frozen", False, f"/trust did not respond ({e}); check `planetai logs`")
    else:
        frozen = sorted({r["name"] or r["sensor_id"] for r in trust if r["frozen_channels"] > 0})
        named = sorted({r["name"] for r in trust if r["frozen_channels"] > 0 and r.get("name")})
        chk("no local sensor's ambient channel is frozen", not frozen,
            f"{', '.join(frozen)} {'has' if len(frozen) == 1 else 'have'} a channel stuck on the same number for hours while the kit itself "
            f"still reports. What this means: any reading or alert built from that channel is wrong; the rest of the kit and the rest of the "
            f"node are unaffected. Most often one sensor inside the kit has died: power-cycle it. If the number stays frozen, replace that "
            f"sensor — nothing it has recorded since it froze can be trusted.", named)
    if os.getenv("MQTT_HOST"):
        # judge the radios by their readings, not by in-memory packet counters that reset on every restart
        mesh = [r for r in _get("/stats") if r["sensor_id"].startswith("msh-")]
        quiet = sorted({r["sensor_id"] for r in mesh if r["silent_minutes"] > 60})
        heard = sorted({r["sensor_id"] for r in mesh if r["silent_minutes"] <= 60})
        named = sorted({r["name"] for r in mesh if r["silent_minutes"] > 60 and r.get("name")})
        chk("LoRa radios heard in the last hour", bool(heard) or not mesh,
            f"radio(s) {', '.join(quiet)} have been silent for hours. What this means: readings and alerts that travel over LoRa have "
            f"stopped; everything else (the WiFi sensors, Telegram, the dashboard) is unaffected. Most often the gateway radio (the XIAO) "
            f"lost WiFi or its MQTT session: check its power light, open its web page at its IP, or power-cycle it. `planetai logs mosquitto` shows whether the broker hears it.", named)
    # The fundamental sources (GET /health/sources), apart from the checks: a node with no sensor yet is unfinished,
    # not broken, so they never make `ok` false. Each one that is not running carries its fix.
    try:
        srcs = _get("/health/sources")["sources"]
    except Exception:  # noqa: BLE001 — an older node has no such route; the checks above stand on their own
        srcs = None
    return {"ok": all(c["ok"] for c in checks), "checks": checks, "sources": srcs}


@mcp.tool()
def sensors() -> list:
    """Every sensor the node knows: yours (local) and public references, indoor or outdoor, with the latest 15-minute mean of
    every metric it reports (pm25, temp, humidity, pressure, noise, light, eco2...) and how long since each spoke.
    For the sea, weather, satellites and land, use `context` instead."""
    stats = _get("/stats"); by = {}
    for r in stats:
        by.setdefault(r["sensor_id"], {"sensor_id": r["sensor_id"], "name": r["name"], "local": r["local"], "indoor": r["indoor"], "kind": r["kind"]})
        by[r["sensor_id"]][r["metric"]] = r["mean_15m"]
        by[r["sensor_id"]]["silent_minutes"] = round(r["silent_minutes"])
    return sorted(by.values(), key=lambda s: (not s["local"], s["sensor_id"]))


from report import LABELS      # one copy, in the module the report is written from


@mcp.tool()
def context() -> dict:
    """What the node knows about the place beyond its sensors: the sea (waves, swell, period, direction, temperature), the
    weather, the satellite air-quality model for the district, the land within a kilometre from satellites (built, trees,
    greenness, change), and the place from the map (buildings, shops, warungs, schools, clinics, roads, green, walking
    distances). Use this for any question about the sea, weather, UV, the land, or what is around here. A zero on the map
    often means unmapped, not absent. Values carry a plain label and a timestamp."""
    out: dict = {}
    for o in _get("/observations"):
        group, labels = LABELS.get(o["sensor_id"], (o["sensor_id"], {}))
        out.setdefault(group, {})[o["metric"]] = {"value": o["value"], "means": labels.get(o["metric"], o["metric"]), "at": o["ts"]}
    return out or {"note": "no model or satellite data yet; the first poll fills this"}


@mcp.tool()
def readings(sensor_id: str, metric: str, hours: int = 24) -> dict:
    """Hourly means of one metric from one sensor over the last N hours, for a specific question ('what did the kitchen do
    overnight'). Sensor ids come from `sensors`; metrics include pm25, pm10, pm1, temp, humidity, pressure, noise, light, eco2, tvoc."""
    rows = _get(f"/sparks?metric={metric}&hours={min(hours, 168)}")
    vals = rows.get(sensor_id)
    if vals is None:
        return {"error": f"no {metric} from {sensor_id} in that window", "sensors_with_it": sorted(rows)}
    return {"sensor_id": sensor_id, "metric": metric, "hours": hours, "hourly_means_oldest_first": vals}


@mcp.tool()
def report_latest() -> dict:
    """The last report the node wrote: its text, when, how many hours it covered, whether quiet hours held it, and who
    wrote it (`rung` is `node` for the node's own). The same words the household read on Telegram."""
    return _get("/report/latest")


@mcp.tool()
def report_now(agent: str = "agent") -> dict:
    """Write and send a report right now, whatever the hour. Use it when someone asks how things are going and wants
    the report rather than an answer. It does not take the next scheduled report's place."""
    r = httpx.post(API + "/report/now", headers=_admin_headers(agent), timeout=180)
    r.raise_for_status()
    return r.json()


@mcp.tool()
def report_bundle(hours: int = 6) -> dict:
    """Every number the node has about the last N hours, as one document: each sensor and metric with its min, max,
    mean, trend and how unusual it is against the same hours of the previous week; where everything stands now; the
    sea, weather, satellite air, map and land; the alerts and which are unanswered; the quiet sensors; rho; the Index
    cells. This is what a report is written from — use it to answer a question about a stretch of time rather than a
    moment, and never write a number that is not in it."""
    r = httpx.get(API + f"/report/bundle?hours={min(max(int(hours), 1), 168)}",
                  headers={"Authorization": f"Bearer {os.getenv('ADMIN_TOKEN', '')}", "X-Agent": "agent"}, timeout=120)
    r.raise_for_status()
    return r.json()


@mcp.tool()
def learned(query: str = "", scale: str = "") -> dict:
    """What this house has learned from its own record (docs/SPEC_learn.md), and its diary. With no arguments: the
    learnings, what worked after someone acted, what is usual, and the alerts that may not fit. With `query`, a few
    keywords ('October', 'smoke purifier', 'heat'), it searches the learnings and the digests the node writes for every
    day, week, month and year; `scale` (day, week, month, year) narrows to digests of that size, and alone lists the
    newest. To compare two periods, search for each. A learning's `for_whom` names who in this house it matters most
    to, as the household said; say so when it applies. Every sentence is the node's own: quote it, never add a number or
    a cause. Answers only while every model this node may use is on the house's own machines; otherwise it says why."""
    if query or scale:
        r = httpx.get(API + "/learned/search", params={"q": query, "scale": scale}, headers=_admin_headers("agent"), timeout=30)
    else:
        r = httpx.get(API + "/learned", headers=_admin_headers("agent"), timeout=30)
    if r.status_code in (403, 422):
        return {"kept_home" if r.status_code == 403 else "error": r.json().get("detail")}
    r.raise_for_status()
    if query or scale:
        return {"results": [{k: x.get(k) for k in ("source", "scale", "label", "text")} for x in r.json().get("results", [])]}
    return {"learnings": [{k: x.get(k) for k in ("key", "kind", "status", "statement", "n", "checked_at", "for_whom")}
                          for x in r.json().get("learnings", [])]}


@mcp.tool()
def insights() -> dict:
    """What the node's own record says when its numbers are read together (GET /insights): how many hours the air was
    over its line, the street against the house, the hours of the day the dust comes, how many alerts were answered,
    and what a pack adds. Each is a sentence the node wrote, with its figure and where it came from; one the record
    is too short for is left out, and that is not a zero. Quote the sentence. The arithmetic is the node's, never
    yours: a figure that is not here is a figure you do not have."""
    return _get("/insights")


def _say(words) -> str:
    """A sentence kept in three languages, in English: an agent says it to the person in theirs."""
    return (words.get("en") or "") if isinstance(words, dict) else str(words or "")


@mcp.tool()
def could(layer: str = "") -> dict:
    """What could be done here, as the node and its packs put it (GET /could). `ideas` are the avenues the node worked
    out from its own reading of the place: a title, why, and a first step small enough to do this week, each tied to
    a layer. Where the node's reading of the place holds the same avenue, it also carries how that reading frames it:
    `action` (Map and research, Experiment or Rethink), `frame` (the layer of the Fab City Full Stack it belongs to,
    from Infrastructure to Global networks), `signal`, and `with`, the fab lab near enough to try it with. An idea
    whose action is Experiment and that names a lab is the start of a brief for makers. `layers` holds, for every layer the node keeps, the sentences its pack wrote for it and the condition
    each waits for (`when`; none means always). Pass `layer` for one of them. `read` is the day somebody in the house
    read that sentence on the report, or null.

    These are the node's words and the packs', and you offer them as that: an idea is not an alert, nobody is asked
    to answer it, and it moves no rho. The sentences a household wrote for itself are not handed over; `kept_home`
    counts them. Use this before you suggest anything of your own, and say which are yours."""
    r = httpx.get(API + "/could", headers=_admin_headers("agent"), timeout=60)
    r.raise_for_status()
    body, kept_home, out = r.json(), 0, []
    for lay in body.get("layers", []):
        if layer and lay.get("key") != layer:
            continue
        rows = []
        for s in lay.get("sentences", []):
            if s.get("own") or s.get("changed"):          # the household's own words: they stay on the machine
                kept_home += 1
            elif not s.get("off"):
                rows.append({"id": s.get("id"), "say": _say(s.get("say")), "when": s.get("when") or [], "read": s.get("read")})
        if rows:
            out.append({"layer": lay.get("key"), "name": _say(lay.get("name")), "pack": lay.get("pack"), "sentences": rows})
    if layer and not out and layer not in {x.get("key") for x in body.get("layers", [])}:
        return {"error": f"this node keeps no layer {layer!r}", "layers": sorted(x.get("key") for x in body.get("layers", []))}
    framed = {}
    try:        # the same avenues as the node's reading of its place frames them; a node with no reading has none
        rd = httpx.get(API + "/place/reading", headers=_admin_headers("agent"), timeout=60)
        if rd.status_code == 200:
            framed = {a.get("id"): a for a in ((rd.json().get("rules") or {}).get("avenues") or [])}
    except Exception:  # noqa: BLE001 — the ideas stand without their frame
        framed = {}
    ideas = [{"id": i.get("id"), "layer": i.get("layer"), "title": _say(i.get("title")), "why": _say(i.get("why")),
              "first_step": _say(i.get("first_step")), "read": i.get("read"),
              "action": (framed.get(i.get("id")) or {}).get("action"), "frame": (framed.get(i.get("id")) or {}).get("layer"),
              "signal": (framed.get(i.get("id")) or {}).get("signal"), "with": (framed.get(i.get("id")) or {}).get("with")}
             for i in body.get("ideas", []) if not layer or i.get("layer") == layer]
    return {"ideas": ideas, "layers": out, "kept_home": kept_home}


def _km(lat: float, lon: float, lat2: float, lon2: float) -> int:
    """Whole kilometres between two points, as packs/make stores a lab's distance."""
    p, q = math.radians(lat), math.radians(lat2)
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin(math.radians(lon2 - lon) / 2) ** 2
    return round(2 * 6371.0088 * math.asin(math.sqrt(h)))


LABS_OFF = ("no lab is listed: the make pack is off, or none stands inside MAKE_RADIUS_KM. It reads the fablabs.io "
            "directory, which is not openly licensed, so a person turns it on (MAKE_ENABLED=1 with PACKS_ALLOW_CODE=1) "
            "after reading packs/make/README.md")


@mcp.tool()
def make() -> dict:
    """Where something can be made, mended, borrowed or given near this node. `labs` are the active fab labs inside
    the make pack's radius, nearest first: name, whole kilometres from here, city, what each says it can do
    (`capabilities`) and its own page. `offers` is what this house or lab itself publishes to lend or give (GET
    /offers), each with the link that asks for it through the node's bot.

    Use it when an answer should end with somewhere to go: a filter to build, a sensor to mount, a thing to repair.
    A lab in the directory is a place with a name; whether it is open this week is on its own page, and you say so.
    The directory is not openly licensed: name the lab and link to it, and do not repeat its description. Nothing
    here is a reading, and a lab never makes a cell or an alert."""
    lat, lon = float(os.getenv("NODE_LAT", 0) or 0), float(os.getenv("NODE_LON", 0) or 0)
    labs = []
    for r in _get("/sensors"):
        if r.get("kind") != "facility":
            continue
        m = r.get("meta") or {}
        km = _km(lat, lon, r["lat"], r["lon"]) if (lat or lon) and r.get("lat") is not None and r.get("lon") is not None else None
        labs.append({"name": r.get("name"), "km": km, "city": m.get("city"), "country": m.get("country_code"),
                     "kind": m.get("kind_name"), "capabilities": m.get("capabilities") or [], "url": m.get("url"),
                     "directory": m.get("registry_slug"), "snapshot": m.get("snapshot")})
    labs.sort(key=lambda x: (x["km"] is None, x["km"] or 0, x["name"] or ""))
    out: dict = {"labs": labs}
    if not labs:
        out["labs_note"] = LABS_OFF
    try:
        o = _get("/offers")
        out["offers"] = {"contact": o.get("contact"), "cell": o.get("cell"), "things": o.get("offers") or []}
    except httpx.HTTPStatusError:       # the things pack is not loaded on this node: no route, no offers
        out["offers"] = None
        out["offers_note"] = "this node publishes no offers: the things pack is not loaded (`packs` lists what is)"
    return out


SOURCE_FIELDS = ("slug", "name", "status", "cell", "places", "license", "auth", "url", "api", "adapter")


@mcp.tool()
def sources(query: str = "", pillar: str = "", scale: str = "", place: str = "", status: str = "", limit: int = 12) -> dict:
    """The network's registry of what can be measured (fabcity/awesome-fabcity-data, as this node carries it): every
    open source somebody filed and verified, for any place, with its licence, whether it needs a key, the Index
    cell it could fill and the pack that already reads it (`adapter`, absent when none does). This is how a node reaches past what it
    measures: "is there open data on water quality for Barcelona", "what could fill Social|City here".

    `query` is a few words matched against name, description, tags and places ('groundwater', 'noise barcelona');
    `pillar` is environmental, social, economic or governance; `scale` is community, city, region, bioregion or planet; `place`
    is a city the entry names; `status` is the registry's own word (live, candidate, stale, deprecated, paywalled,
    planned). Returns the `limit` best of `count`, and the registry's commit and the day it was synced: it is a
    snapshot, and a source may have moved since. A candidate is verified and unread: no node has run it. Adding one
    to a node is a pack (`guide('write-a-pack')`), and filing a new one is a pull request upstream."""
    params = {k: v for k, v in (("pillar", pillar), ("scale", scale), ("status", status)) if v}
    body = httpx.get(API + "/sources", params=params, headers={"X-Agent": "agent"}, timeout=30)
    if body.status_code == 503:
        return {"error": body.json().get("detail")}
    body.raise_for_status()
    body = body.json()
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 1]
    want = place.lower().strip()
    hits = []
    for e in body.get("sources", []):
        if want and want not in [str(p).lower() for p in (e.get("places") or []) + (e.get("pilot_relevance") or [])]:
            continue
        head = " ".join(str(e.get(k) or "") for k in ("name", "slug")).lower()
        rest = " ".join([str(e.get("description") or ""), " ".join(map(str, e.get("tags") or [])),
                         " ".join(map(str, e.get("places") or []))]).lower()
        found = [w for w in words if w in head or w in rest]
        if words and len(found) * 2 < len(words) + (len(words) > 2):      # most of the words, as GET /docs/search asks
            continue
        score = sum(3 * (w in head) + (w in rest) for w in found) + (e.get("status") == "live")
        row = {k: e.get(k) for k in SOURCE_FIELDS if e.get(k) not in (None, "", [])}
        row["description"] = " ".join(str(e.get("description") or "").split())[:280]
        hits.append((score, row))
    hits.sort(key=lambda x: (-x[0], x[1].get("slug") or ""))
    return {"registry": body.get("registry"), "count": len(hits),
            "sources": [h for _, h in hits[:min(max(int(limit), 1), 40)]]}


SKILLS_DIR = Path(os.getenv("SKILLS_DIR", "/app/skills"))
SKILLS_RAW = "https://raw.githubusercontent.com/fabcity/planetai-node/main/skills/{name}/SKILL.md"


def _skill_head(text: str) -> dict:
    """The frontmatter of a SKILL.md: name and description, one line each (tools/check_docs.py holds them to that)."""
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return dict(re.findall(r"^(name|description):\s*(.+)$", m.group(1), re.M)) if m else {}


@mcp.tool()
def guide(skill: str = "") -> dict:
    """The skills this node carries: how to do each thing a person asks of a PLANETAI agent, written for an agent
    and kept with the node's own version, so they describe the tools this node actually has. With no argument,
    the list: each skill's name and when to use it. With a name, the whole skill. Read the one that fits BEFORE you
    answer or call a write tool. `read-the-place` for "what is going on here", `act-on-the-data` for "what do I do
    about it", `make-it-here` for making, mending and fab labs, `connect-to-the-commons` for what the rest of the
    network and the open data know, `troubleshoot-node` when the node itself is wrong. When a skill and a document
    disagree, the document wins."""
    found = {}
    for f in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        try:
            found[f.parent.name] = f.read_text(encoding="utf-8")
        except OSError:
            continue
    if not found:
        return {"error": f"this node carries no skills folder ({SKILLS_DIR}): it was installed before v0.96, and "
                         "`planetai update` brings them", "read_instead": SKILLS_RAW.format(name="<name>"),
                "start_at": "https://raw.githubusercontent.com/fabcity/planetai-node/main/AGENTS.md"}
    name = Path(skill).name if skill else ""
    if not name:
        return {"version": os.getenv("NODE_VERSION", ""),
                "skills": [{"name": n, "when": _skill_head(t).get("description", "")} for n, t in found.items()]}
    if name not in found:
        return {"error": f"no skill named {name!r}", "skills": sorted(found)}
    return {"skill": name, "version": os.getenv("NODE_VERSION", ""), "text": found[name]}


@mcp.tool()
def history(sensor_id: str, metric: str) -> list:
    """Every reading of a slow series, oldest first: e.g. sensor_id='place-point', metric='sat_buildings_yearly' for how
    many buildings stood within a kilometre each year 2016-2023, or 'sat_height_m_yearly' for their mean height."""
    return _get(f"/history?sensor_id={sensor_id}&metric={metric}")


@mcp.tool()
def alerts(limit: int = 10, since_hours: int = 0) -> dict | list:
    """Recent alerts, newest first, each with its id, level (info/warn/act) and whether anyone acted on it.

    For "how many in the last day", pass since_hours=24: that returns {since_hours, count, alerts}, where `count` is
    every alert in the window and `alerts` the newest `limit` of them with their text shortened. Answer a count from
    `count`, never by counting a list."""
    if not since_hours:
        return _get(f"/alerts?limit={min(limit, 100)}")
    rows = _get(f"/alerts?since_hours={int(since_hours)}&limit=1000")
    return {"since_hours": since_hours, "count": len(rows),
            "alerts": [{**r, "text": (r.get("text") or "")[:160]} for r in rows[:min(limit, 100)]]}


@mcp.tool()
def act(alert_id: int, note: str, agent: str = "agent") -> dict:
    """Record that a PERSON acted on an alert, in their own words. `note` is required and must be what they said.

    rho — the share of act-level alerts that led to an action — is the one number this project has that nobody can
    measure from orbit, and this tool is how it is written. Do not call this because an alert looked handled, or
    because you suggested something sensible. Call it when somebody told you they did a thing, and put what they
    told you in `note`. If you do not have their words, ask for them."""
    if not (note or "").strip() or (note or "").strip().lower() in PLACEHOLDER_NOTES:
        raise ValueError(
            "act() needs the person's own words in `note`, not a placeholder. rho is the share of alerts a HUMAN "
            "answered; a row written without anything a human said is a model measuring itself. Ask them what they "
            "did and call this again with their answer.")
    r = httpx.post(API + "/actions", json={"alert_id": alert_id, "stage": "acted", "actor": agent, "note": note}, timeout=30)
    r.raise_for_status()
    return {"recorded": True, "alert_id": alert_id, "by": agent}


@mcp.tool()
def settings_get() -> dict:
    """Every runtime setting with its group, help and current value. Secrets are masked. Bootstrap settings (ports, database)
    are shown read-only; they change only in .env on the node."""
    return settings.describe(unlocked=True)      # every MCP call is already behind the admin token


@mcp.tool()
def settings_set(changes: dict, agent: str = "agent") -> dict:
    """Change runtime settings, e.g. {"SC_USER": "tomasdiez", "MESH_ALERTS": "1"}. Live within ~20 s, no restart. Blank returns a
    key to its .env value. Only keys listed by settings_get under `runtime` are allowed. AUTO_UPDATE is not one an agent can
    set: a person turns it on, from Set up or `planetai update auto on`."""
    if "AUTO_UPDATE" in changes:
        raise ValueError("AUTO_UPDATE is turned on by a person, from Set up or planetai update auto on; an agent does not set it")
    r = httpx.put(API + "/settings", json=changes, headers=_admin_headers(agent), timeout=30)
    r.raise_for_status()
    return r.json()


@mcp.tool()
def packs() -> list:
    """The packs loaded on this node: id, kind (data/code), description. Enable or disable with settings_set PACKS_ENABLED."""
    return _get("/packs")


@mcp.tool()
def cells() -> list:
    """The Fab City Index cells this node computes, with value, unit and provenance state (live = measured here, partial = derived
    or modelled)."""
    return _get("/cells")


@mcp.tool()
def issues(issue: str | None = None) -> dict:
    """What this place is better or worse at right now, named the way the household names it.

    One entry per issue the keeper watches (air, heat, land, coast — the order is theirs, set as
    NODE_ISSUES). Each carries: its state (act = something needs doing now · notable = something
    changed today · quiet = nothing to say · context = it informs and never asks · none = not
    watched or no source) and why; the same quantity at four distances (room, yard, ring, region)
    with a source and a provenance word for each; the line it is judged against and where that line
    comes from; the open alerts, and whether each is still true; `asking`, what is asked of the
    household now; and one sentence in English, Bahasa and Spanish.

    `headline` is the issue to lead with: the highest state present, ties going to the keeper's
    order. Prefer this tool over `stats` or `readings` for any question about how the place is
    doing — it is the same vocabulary the household's own screen uses, so you and they will not
    describe the same evening in two different ways. Pass `issue` for one of them.
    """
    out = _get("/issues")
    if not issue:
        return out
    one = (out.get("issues") or {}).get(issue)
    if one is None:
        return {"error": f"this node does not declare {issue!r}", "declares": out.get("order", []),
                "also_knows": out.get("undeclared", [])}
    return {"issue": issue, "as_of": out.get("as_of"), "labels": out.get("labels"), **one}


@mcp.tool()
def series(metric: str = "pm25", hours: int = 24) -> dict:
    """Hourly means for the last N hours: indoor (yours), outdoor (yours and references), and the model, as aligned arrays."""
    return _get(f"/series?metric={metric}&hours={min(hours, 168)}")


@mcp.tool()
def export_day(day: str | None = None) -> dict:
    """One day as open data: hourly means per sensor, cells, alerts, rho, and what the household offers to lend or give.
    Default yesterday. What a parent node or a researcher receives."""
    day = day or (date.today() - timedelta(days=1)).isoformat()
    return _get(f"/export?day={day}")


@mcp.tool()
def run_pack_script(pack: str, script: str, args: list[str] | None = None, agent: str = "agent") -> dict:
    """Run a script a pack ships (e.g. earth-engine verify, earth-engine timelapse). Runs in the app container; output files land in out/.
    Returns stdout/stderr and the exit code."""
    import packs as _packs
    pack, script = Path(pack).name, Path(script).name
    p = PACKS_DIR / pack / (script + ".py")
    reachable = agent_scripts()
    if f"{pack}/{script}" not in reachable:
        why = (f"{pack}/{script} is in a wild pack that does not list it under agent_scripts:, so only the node's own "
               f"terminal runs it: planetai run {pack} {script}") if p.is_file() and (p.parent / ".wild").is_file() \
            else (f"{pack} is not loaded on this node (PACKS_ENABLED, or its requires:), so its scripts do not run"
                  if p.is_file() and pack not in {d.name for d in _packs._enabled()} else f"no such script: {pack}/{script}")
        return {"error": why, "available": reachable}
    r = subprocess.run(["python", str(p), *(args or [])], capture_output=True, text=True, timeout=900, env={**os.environ, "PACK_OUT": "/app/out"})
    return {"exit": r.returncode, "stdout": r.stdout[-6000:], "stderr": r.stderr[-2000:], "by": agent}


@mcp.tool()
def maintenance(task: str) -> dict:
    """Host-side tasks this server cannot run itself because they need Docker or git on the node's machine: update, backup, restore,
    restart, logs, doctor, storage, ui, telegram. Returns the exact command and what it does, so an agent with a shell on the node runs
    it, and an agent without one tells the person."""
    cmds = {
        "update": ("planetai update", "backs up, fetches the current version, migrates the database, rebuilds, verifies"),
        "backup": ("planetai backup", "dumps the database now, writes the daily export, copies off-machine if configured"),
        "restore": ("planetai restore <backups/file.sql.gz>", "replaces the live database with a dump; takes a safety backup first"),
        "restart": ("planetai restart", "restarts the containers; needed after editing .env"),
        "logs": ("planetai logs", "follows the app log; `planetai logs mosquitto` for the broker"),
        "doctor": ("planetai doctor --json", "every check with the fix named for each failure, as JSON"),
        "storage": ("planetai storage", "database size, backup destination and freshness, remote, exports, IPFS, the NAS token"),
        "ui": ("planetai ui", "dashboard URLs and the admin token"),
        "telegram": ("planetai telegram", "connects the Telegram bot"),
    }
    if task not in cmds:
        return {"error": f"unknown task; one of {sorted(cmds)}"}
    c, what = cmds[task]
    return {"run_on_the_node": c, "does": what, "where": "a shell on the node's machine (ssh, or the local agent). Not from here."}


def tool_names() -> set:
    """Every tool the server registers, for the test that TOOL_CLASS has not drifted from it."""
    return {t.name for t in mcp._tool_manager.list_tools()} if hasattr(mcp, "_tool_manager") else set()


def http_routes():
    """Routes serving MCP at exactly /mcp, to append to the main app. The caller runs session_manager in its lifespan.
    DNS-rebinding protection is off: the node is reached by many names (LAN IP, .local, the tailnet name) and the
    admin token, not the Host header, is the access control."""
    from mcp.server.transport_security import TransportSecuritySettings
    inner = mcp.streamable_http_app(streamable_http_path="/mcp",
                                    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    return inner.routes
