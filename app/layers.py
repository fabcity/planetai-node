"""GET /layers: every layer a node holds, with what it is, its figure, how old it is and whether it can be used.

A pack declares its layers in packs/<id>/layers.yml; app/layers.yml holds the ones no pack owns. A layer tied to an
issue takes its figure, its date and its verdict from /issues, so the two never disagree. An issue nobody declared a
layer for gets one all the same. The node works all of it out here and the page only draws.
"""
from __future__ import annotations

import logging
import math
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

import cells
import could
import packs
import settings
import usable
from issues import LABEL_WORDS, LOCALES

log = logging.getLogger("planetai.layers")
router = APIRouter()

# The closed lists. GROUPS is also the order the layers are drawn in.
GROUPS = ("sky", "air", "plants", "built", "water", "soil", "ground")
COLOURS = ("sky", "satellite", "heat", "air", "plants", "built", "energy", "land", "sea", "water", "soil", "ground")
KINDS = ("streams", "hexagons", "outlines", "contours", "picture", "rings")
SHAPES = ("buildings", "green", "roads", "water", "contours", "streams", "picture")
BEATS = ("PT5M", "PT1H", "P1D", "P30D", "P1Y", "once")
GRAINS = ("hour", "day", "month", "year", "once")

# Where an issue with no declared layer is drawn, from its pack's `domain`. Any other domain is `built`.
DOMAIN_GROUP = {"air": "air", "weather": "sky", "heat": "sky", "species": "plants", "coast": "water",
                "water": "water", "land": "ground"}
MAX_PER_PACK = 4
SHOWN = 6                       # how many undeclared issues stand on the page; the rest wait behind "more"
NO_READING = {"en": "This node has no figure for this yet.",
              "id": "Node ini belum punya angka untuk ini.",
              "es": "Este nodo todavía no tiene una cifra para esto."}
FIELDS = ("key", "name", "group", "colour", "order", "issue", "figure", "lines", "time", "whole", "licence",
          "credit_of", "drawing", "reason", "could")
_KEY = re.compile(r"[a-z0-9][a-z0-9-]*")

_said: set = set()


def _warn_once(msg: str, *args) -> None:
    """The packs are read on every request, and a warning on every one would bury the log."""
    if (msg, args) not in _said:
        _said.add((msg, args))
        log.warning(msg, *args)


def _three(x) -> bool:
    # one name too many is refused: it would go into the answer unread
    return isinstance(x, dict) and set(x) == set(LOCALES) and all(isinstance(x.get(loc), str) and x[loc].strip() for loc in LOCALES)


def _named(x, other: str | int | None = None) -> str | int:
    """A value out of a pack's file, as a log line may carry it: a text on one line and cut short. Anything
    else is never written out, since a few lines of aliases can stand for gigabytes."""
    if isinstance(x, str):
        return repr(x[:60])[:60]
    return type(x).__name__ if other is None else other


def _whole_number(x, top: int) -> bool:
    return type(x) is int and 0 <= x <= top           # `true` is an int to Python and not a number here


def _map(x) -> dict:
    return x if isinstance(x, dict) else {}


def _problem(d: dict, issue_keys: set, metrics: set) -> str | None:
    """What is wrong with one layer, or None."""
    if not (isinstance(d.get("key"), str) and _KEY.fullmatch(d["key"])):
        return "key must be lower-case letters, digits and dashes"
    if not _three(d.get("name")):
        return "name needs en, id and es"
    for field, allowed in (("group", GROUPS), ("colour", COLOURS)):
        if d.get(field) not in allowed:
            return f"{field} must be one of {', '.join(allowed)}"
    if "order" in d and not _whole_number(d["order"], 99):
        return "order must be a whole number from 0 to 99"
    drawing = _map(d.get("drawing"))
    if drawing.get("kind") not in KINDS:
        return f"drawing kind must be one of {', '.join(KINDS)}"
    if drawing.get("shape") not in (None,) + SHAPES:
        return f"shape must be one of {', '.join(SHAPES)}"
    values = drawing.get("values")
    if values is not None and not (isinstance(values, dict)
                                   and all(isinstance(k, str) and isinstance(v, str) and v in metrics
                                           for k, v in values.items())):
        return "values must map a name to one of this pack's metrics"
    issue, fig = d.get("issue"), d.get("figure")
    if issue is not None:
        if not isinstance(issue, str):
            return "issue must be the key of one issue"
        if fig is not None:
            return "figure and issue are both given"
        if issue not in issue_keys:
            return f"issue {_named(issue)} is not one this pack declares"
    if fig is not None:
        if not isinstance(_map(fig).get("metric"), str):
            return "figure needs a metric"
        if fig["metric"] not in metrics:
            return "figure metric must be one of this pack's metrics"
        if not isinstance(fig.get("unit"), (str, type(None))):
            return "figure unit must be text"
        if not isinstance(fig.get("sensor_id"), (str, type(None))):
            return "figure sensor_id must be text"
        if "dp" in fig and not _whole_number(fig["dp"], 6):
            return "figure dp must be a whole number from 0 to 6"
        if fig.get("label") is not None and not _three(fig["label"]):
            return "figure label needs en, id and es"
    lines = d.get("lines")
    if lines is not None:
        if not (isinstance(lines, list) and len(lines) <= 2 and all(_three(x) for x in lines)):
            return "lines must be one or two, each with en, id and es"
        if any("{" in x[loc].replace("{value}", "") for x in lines for loc in LOCALES):
            return "a line may hold {value} and no other hole"
    if not isinstance(d.get("time"), (dict, type(None))):
        return "time must hold beat or grain"
    time = _map(d.get("time"))
    if time.get("beat") not in (None,) + BEATS:
        return f"beat must be one of {', '.join(BEATS)}"
    if time.get("grain") not in (None,) + GRAINS:
        return f"grain must be one of {', '.join(GRAINS)}"
    whole = d.get("whole")
    if whole not in (None, "reaches"):
        at_least = _map(whole).get("at_least")
        if not (isinstance(_map(whole).get("metric"), str) and type(at_least) in (int, float)):
            return "whole must be `reaches`, or a metric and at_least"
        if whole["metric"] not in metrics:
            return "whole metric must be one of this pack's metrics"
    licence = d.get("licence")
    if licence is not None and not (isinstance(licence, dict) and isinstance(licence.get("name"), (str, type(None)))
                                    and type(licence.get("open")) in (bool, type(None))):
        return "licence must be a name and open: true or false"
    if "credit_of" in d and not (isinstance(d["credit_of"], str) and d["credit_of"].strip()):
        return "credit_of must be a sensor's id"
    if d.get("reason") is not None and not _three(d["reason"]):
        return "reason needs en, id and es"
    return None


# A pack.yaml is read as it was written, so nothing here trusts the type of what it says.
def _credit(manifest: dict | None) -> str:
    said = (manifest or {}).get("attribution")
    return said if isinstance(said, str) else ""


def _metric_names(manifest: dict | None) -> set:
    said = (manifest or {}).get("metrics")
    return {m for m in said if isinstance(m, str)} if isinstance(said, list) else set()


def _issue_keys(folder: Path) -> set:
    """The key of the issue a pack ships, as issues.load reads it."""
    f = folder / "issue.yml"
    if not f.is_file():
        return set()
    try:
        return {str((packs.read_yaml(f) or {}).get("key") or folder.name)}
    except Exception:  # noqa: BLE001 — issues.load says why
        return set()


def _folder(manifest: dict) -> str:
    """What the node calls a pack: its folder, as an issue's `pack` does. The id in pack.yaml is only
    the pack's own claim, and two packs can make the same one."""
    return Path(manifest["path"]).name


def load(manifests: list[dict]) -> list[dict]:
    """The good layers of app/layers.yml and of every pack given, each with its "pack" (None for the node's own).

    The node's packs are read before outside ones (a `.wild` file in the folder), each by folder name, and the first to take a
    key keeps it. A wrong layer is left out alone; a file that cannot be read loses its own layers only.
    """
    order = sorted(manifests, key=lambda m: ((Path(m["path"]) / ".wild").is_file(), _folder(m)))
    sources = [(Path(__file__).with_name("layers.yml"), None)] + [(Path(m["path"]) / "layers.yml", m) for m in order]
    out, taken = [], set()
    for f, manifest in sources:
        if not f.is_file():
            if manifest is None:                  # part of the install, so its absence is a fault; a pack's is not
                _warn_once("app/layers.yml is missing: the node's own layers are left out")
            continue
        pid = _folder(manifest) if manifest else None
        who = pid or "app"
        try:
            entries = packs.read_yaml(f)["layers"]
            if not isinstance(entries, list):
                raise TypeError("`layers` is not a list")
        except Exception as e:  # noqa: BLE001 — one pack's broken file must not take the others' layers
            _warn_once("pack %s: layers.yml not read (%s)", who, type(e).__name__)
            continue
        issue_keys = _issue_keys(f.parent) if manifest else set()
        metrics = _metric_names(manifest)
        good = 0
        for i, d in enumerate(entries):
            why = _problem(d, issue_keys, metrics) if isinstance(d, dict) else "it is not a mapping"
            if why is None and d["key"] in taken:
                why = "its key is already taken"
            if why is None and manifest and good == MAX_PER_PACK:
                why = "a pack may have four layers"
            if why:
                name = d.get("key") if isinstance(d, dict) else None
                _warn_once("pack %s layers.yml: layer %s left out: %s", who, _named(name or None, i + 1), why)
                continue
            for field in d:
                if field not in FIELDS:
                    _warn_once("pack %s layers.yml: %s is not a field the node reads", who, _named(field))
            good += 1
            taken.add(d["key"])
            sentences, said = could.sift(d.get("could") or [])      # a wrong sentence goes alone, not its layer
            for why in said:
                _warn_once("pack %s layers.yml: layer %s: %s", who, _named(d["key"]), why)
            out.append({**{k: v for k, v in d.items() if k in FIELDS}, "could": sentences, "pack": pid,
                        "credit": _credit(manifest)})
    return out


def _metrics(declared: list[dict]) -> list[str]:
    """Every metric a declared layer reads a number of."""
    out = set()
    for d in declared:
        out.add(_map(d.get("figure")).get("metric"))
        out.update(_map(_map(d.get("drawing")).get("values")).values())
        out.add(_map(d.get("whole")).get("metric"))
    return sorted(m for m in out if m)


def latest(cur, trusted: bool, declared: list[dict] | None = None) -> list[dict]:
    """The newest reading of each metric the layers name, from each sensor the reader may hear.

    Never a private channel, a peer node or a facility. A sensor's reading may be a few minutes ahead of the node's
    clock, since the sensor keeps its own. A forecast, a portal or a satellite reads up to now, so a forecast gives
    the hour it is in. Without a token, no indoor sensor. One index lookup per sensor and metric. The private test
    sits outside it, so a private channel costs one row and not its whole history.
    """
    metrics = _metrics(load(packs.manifests()) if declared is None else declared)
    if not metrics:
        return []
    indoor = "" if trusted else "AND NOT COALESCE(s.indoor, false) "
    cur.execute(
        "SELECT r.sensor_id, r.metric, r.value, r.ts, s.kind, s.cadence, "
        "COALESCE(s.meta->>'licence' = 'non-commercial', false) AS nc "
        "FROM sensors s CROSS JOIN unnest(%s::text[]) AS m(metric) "
        "CROSS JOIN LATERAL (SELECT x.sensor_id, x.metric, x.value, x.ts FROM readings x "
        "WHERE x.sensor_id = s.sensor_id AND x.metric = m.metric "
        "AND x.ts <= now() + make_interval(secs => CASE WHEN COALESCE(s.kind, 'sensor') = 'sensor' THEN %s ELSE 0 END) "
        "ORDER BY x.ts DESC LIMIT 1) r "
        "WHERE COALESCE(s.kind, 'sensor') NOT IN ('peer', 'facility') " + indoor + f"AND {packs.public_sql('r')}",
        (metrics, usable.AHEAD))
    return [dict(r) for r in cur.fetchall()]


def _newest(rows: list[dict], now: datetime) -> dict:
    """{(metric, sensor or None): row}. None is any sensor; of two at the same moment the first sensor id wins."""
    out: dict = {}
    ahead = now + timedelta(seconds=usable.AHEAD)     # a sensor's own clock; nothing else is read past now
    for r in sorted(rows, key=lambda r: str(r["sensor_id"])):
        limit = ahead if (r.get("kind") or "sensor") == "sensor" else now
        if r["value"] is None or not math.isfinite(r["value"]) or r["ts"] > limit:
            continue
        for k in ((r["metric"], None), (r["metric"], r["sensor_id"])):
            if k not in out or r["ts"] > out[k]["ts"]:
                out[k] = r
    return out


def _iso(at: datetime | None) -> str | None:
    return at.isoformat() if at else None


def _time(at: datetime | None, grain: str | None, beat: str | None, status: str, hour: bool, now, tz) -> dict:
    lo, hi = usable.span(at, grain, tz)
    return {"at": _iso(at), "from": _iso(lo), "to": _iso(hi), "grain": grain, "beat": beat, "status": status,
            "due": _iso(usable.due(at, beat, status)), "this_hour": hour, "word": usable.time_word(at, grain, now, tz)}


def _whole(d: dict, newest: dict, reaches: dict) -> bool | None:
    """Whether the figure covers the node's whole ground. None when nobody knows."""
    whole = d.get("whole")
    if not whole:
        return None
    if whole == "reaches":
        return reaches.get(d["pack"])
    row = newest.get((whole["metric"], None))
    return None if row is None else row["value"] >= whole["at_least"]


def _href(shape: str | None) -> str | None:
    """Where the shape's own frame is served, on a node that has the module that draws it."""
    if not shape:
        return None
    try:
        import frame  # noqa: PLC0415
    except ImportError:
        return None
    return f"/frame/{shape}" if shape in getattr(frame, "SHAPES", ()) else None


def _layer(d: dict, newest: dict, **found) -> dict:
    """One layer of the answer: what was declared, then what was found for it."""
    drawing = d["drawing"]
    values = None
    if drawing.get("values"):
        rows = {name: newest.get((metric, None)) for name, metric in drawing["values"].items()}
        if any(rows.values()):
            values = {name: row["value"] if row else None for name, row in rows.items()}
    return {"key": d["key"], "pack": d.get("pack"), "issue": d.get("issue"), "name": d["name"], "group": d["group"],
            "colour": d["colour"], "more": False, **found,
            "licence": {"name": _map(d.get("licence")).get("name") or "", "credit": d.get("credit") or ""},
            "drawing": {"kind": drawing["kind"], "shape": drawing.get("shape"), "href": _href(drawing.get("shape")),
                        "values": values},
            "could": None}


def _from_issue(d: dict, issue: dict, newest: dict, now: datetime, tz: str, reaches: dict) -> dict:
    """A layer tied to an issue: figure, lines, date and verdict as /issues has them for the headline distance."""
    headline = issue.get("headline")
    cell = _map(_map(issue.get("stack")).get(headline)) if issue.get("watched", True) else {}
    if cell.get("value") is None:
        state, figure, lines = "absent", None, []
        reason = issue.get("sentence") or d.get("reason") or NO_READING
    else:
        source = cell.get("provenance")
        state, reason = "live" if source == "live" else "partial", None
        figure = {"value": cell["value"], "unit": issue.get("unit") or "", "dp": issue.get("dp") or 0,
                  "model": source == "model", "label": {loc: LABEL_WORDS[loc][headline] for loc in LOCALES}}
        lines = [x for x in (issue.get("title"), issue.get("tagline")) if x and any(x.values())]
    time = issue.get("time") or _time(None, None, None, "none", False, now, tz)
    verdict = issue.get("usable") or usable.verdict(None, "none", True, None, None)
    # Judged at this answer's own moment, which /layers?quiet= moves on. What the layer's file says about time, reach
    # or licence wins. A date /issues did not trust stays untrusted.
    over = d.get("time") or {}
    beat = over.get("beat") or time["beat"]
    grain = over.get("grain") or (usable.grain_of(over["beat"]) if over.get("beat") else time["grain"])
    at = datetime.fromisoformat(time["at"]) if time["at"] else None
    status = "none" if time["status"] == "none" else usable.timing(at, beat, now)
    time = _time(at, grain, beat, status, usable.this_hour(at, now), now, tz)
    # a file can close what the reading leaves open, never the other way
    free = verdict["free"] and _map(d.get("licence")).get("open") is not False
    whole = _whole(d, newest, reaches) if d.get("whole") else verdict["whole"]
    verdict = usable.verdict(at, status, free, whole, verdict["agrees"])
    return _layer(d, newest, state=state, reason=reason, figure=figure, lines=lines, time=time, usable=verdict)


def _own(d: dict, newest: dict, now: datetime, tz: str, reaches: dict) -> dict:
    """A layer with a figure of its own, or with none."""
    fig, over = d.get("figure"), d.get("time") or {}
    row = newest.get((fig["metric"], fig.get("sensor_id"))) if fig else None
    if row is None:
        return _layer(d, newest, state="absent", reason=d.get("reason") or NO_READING, figure=None, lines=[],
                      time=_time(None, over.get("grain"), None, "none", False, now, tz),
                      usable=usable.verdict(None, "none", True, None, None))
    value, dp = float(row["value"]), fig.get("dp", 0)
    beat = over.get("beat") or row["cadence"]
    grain = over.get("grain") or usable.grain_of(beat)
    status = usable.timing(row["ts"], beat, now)
    free = not row["nc"] and _map(d.get("licence")).get("open") is not False
    whole = _whole(d, newest, reaches)
    partial = row["kind"] != "sensor" or whole is False or status in ("due", "history")
    written = f"{value:.{dp}f}"                        # as the engine writes a figure into a sentence
    lines = [{loc: x[loc].replace("{value}", written) for loc in LOCALES} for x in d.get("lines") or []]
    return _layer(d, newest, state="partial" if partial else "live", reason=None,
                  figure={"value": value, "unit": fig.get("unit") or "", "dp": dp, "model": row["kind"] == "model",
                          "label": fig.get("label") or {loc: "" for loc in LOCALES}},
                  lines=lines, time=_time(row["ts"], grain, beat, status, usable.this_hour(row["ts"], now), now, tz),
                  usable=usable.verdict(row["ts"], status, free, whole, None))


def credits(cur, declared: list[dict]) -> dict[str, str]:
    """The credit each sensor named by a layer's `credit_of` carries. A pack that reads a different source in each
    place names them all in its pack.yaml, and its sensor names the ones behind this node's figure. No indoor sensor."""
    named = sorted({d["credit_of"] for d in declared if d.get("credit_of")})
    if not named:
        return {}
    cur.execute("SELECT sensor_id, meta->>'attribution' AS said FROM sensors WHERE sensor_id = ANY(%s) "
                "AND NOT COALESCE(indoor, false) AND jsonb_typeof(meta->'attribution') = 'string'", (named,))
    return {r["sensor_id"]: r["said"] for r in cur.fetchall() if r["said"].strip()}


def build(declared: list[dict], issues: dict, latest: list[dict], now: datetime, kind: str, tz: str = "UTC",
          manifests=(), reaches: dict | None = None, quiet: timedelta = timedelta(0),
          credits: dict | None = None) -> dict:
    """The answer, from what is handed in: no database, settings or clock.

    `issues` is the /issues body, `latest` what latest() read, `manifests` the packs' (domain and attribution for an
    issue with no declared layer), `reaches` which packs cover every cell the node holds. `quiet` judges the same
    readings that much later, as if nothing had spoken since. `credits` is what credits() read."""
    newest, reaches = _newest(latest, now), reaches or {}
    now += quiet                                   # after _newest: waiting brings in no reading dated ahead
    body = (issues or {}).get("issues") or {}
    about = {_folder(m): m for m in manifests}
    own = []
    for d in declared:
        d = {**d, "credit": (credits or {}).get(d.get("credit_of")) or d.get("credit")}
        # a figure is credited to the pack that declares its layer, so a pack may only draw its own issue
        if d.get("issue") in body and body[d["issue"]].get("pack") != d["pack"]:
            _warn_once("pack %s layers.yml: layer %s left out: issue %s is another pack's",
                       d["pack"] or "app", _named(d["key"]), _named(d["issue"]))
        else:
            own.append(d)
    declared = own
    drawn = []                                    # (place in the order, whether no file declared it, the layer)
    for d in declared:
        layer = (_from_issue(d, body.get(d["issue"]) or {}, newest, now, tz, reaches) if d.get("issue")
                 else _own(d, newest, now, tz, reaches))
        drawn.append(((GROUPS.index(d["group"]), d.get("order", 50), d["key"]), False, layer))
    covered = {d.get("issue") for d in declared}
    taken = {d["key"] for d in declared}
    for key, issue in body.items():
        if key in covered:
            continue
        pid = None if issue.get("pack") is None else str(issue["pack"])
        manifest = about.get(pid) or {}
        domain = manifest.get("domain")
        group = DOMAIN_GROUP.get(domain if isinstance(domain, str) else None, "built")
        mine, n = key, 1
        while mine in taken:                        # a declared layer may have the longer name too
            mine, n = f"{pid or 'issue'}-{key}" + (f"-{n}" if n > 1 else ""), n + 1
        d = {"key": mine, "pack": pid, "issue": key, "name": issue.get("name"), "group": group, "colour": group,
             "drawing": {"kind": "hexagons"}, "credit": _credit(manifest)}
        taken.add(mine)
        drawn.append(((GROUPS.index(group), 50, mine), True, _from_issue(d, issue, newest, now, tz, reaches)))
    undeclared = 0
    out = []
    for _, auto, layer in sorted(drawn, key=lambda x: x[0]):
        if auto:
            undeclared += 1
            layer["more"] = undeclared > SHOWN
        out.append(layer)
    return {"schema": "layers-v0", "as_of": now.isoformat(), "tz": tz, "kind": kind, "layers": out}


def reaches(manifests: list[dict], settings_, home: str | None, held: set) -> dict:
    """{pack: True, False or None}: whether a pack's `footprint` covers the middle of every cell the node holds.

    Measured from the middle of the home cell for every reader, never from the node's own point. None for a pack
    with no footprint and on a node with no place set."""
    out = {}
    for m in manifests:
        fp, pid = m.get("footprint"), _folder(m)
        out[pid] = None
        if not (isinstance(fp, dict) and home and held):
            continue
        import h3  # noqa: PLC0415
        try:
            v = settings_.num(fp["setting"], fp.get("default", 0)) if fp.get("setting") else fp.get("default", 0)
            metres = float(v) * (1000 if fp.get("unit") == "km" else 1)
        except (TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(metres):
            continue
        lat, lon = h3.cell_to_latlng(home)
        points = [h3.cell_to_latlng(c) for c in held]
        if fp.get("shape") == "square":                # half a side, the way the map draws it
            east = 111320 * math.cos(math.radians(lat))
            out[pid] = all(abs(a - lat) * 111320 <= metres and abs((o - lon + 180) % 360 - 180) * east <= metres
                               for a, o in points)
        else:
            out[pid] = all(h3.great_circle_distance((lat, lon), p, unit="m") <= metres for p in points)
    return out


QUIET = ("PT90M", "PT5H", "P1D", "P30D", "P365D")


@router.get("/layers")
def layers(request: Request = None, quiet: str | None = None):
    """Every layer this node holds: what it is, its figure, how old it is and whether it can be used. A reader
    without a token gets no indoor sensor, no private channel, no place and no cell.

    `quiet`, one of QUIET, answers as if every source had gone silent that long ago. Nothing is written."""
    if quiet is not None and quiet not in QUIET:
        raise HTTPException(422, f"quiet must be one of {', '.join(QUIET)}")
    import main                                    # noqa: PLC0415 — main imports the routers
    import placewords                              # noqa: PLC0415
    from issues.api import issues_now              # noqa: PLC0415
    body = issues_now(request)
    trusted = request is not None and bool(getattr(request.state, "share_trusted", False))
    manifests = packs.manifests()
    later = timedelta(seconds=usable.beat_seconds(quiet) or 0)
    return answer(body, trusted, load(manifests), manifests, later)[0]


def answer(issues: dict, trusted: bool, declared: list[dict], manifests: list,
           quiet: timedelta = timedelta(0)) -> tuple[dict, set[str]]:
    """GET /layers' answer from what /issues answered, and the cells the node holds. A reader who is not trusted
    hears no indoor sensor."""
    import main                                    # noqa: PLC0415 — main imports the routers
    import placewords                              # noqa: PLC0415
    lat, lon = float(settings.get("NODE_LAT", 0) or 0), float(settings.get("NODE_LON", 0) or 0)
    home, held = None, set()
    with main.db() as con, con.cursor() as cur:
        rows = latest(cur, trusted, declared)
        said = credits(cur, declared)
        if lat or lon:
            cur.execute("SELECT cell FROM node_cells")          # cells.load would write; this only reads
            home = cells.home(lat, lon)
            held = cells.own(home, {r["cell"] for r in cur.fetchall()})
    return build(declared, issues, rows, datetime.now(timezone.utc), "home" if placewords.is_house() else "community",
                 tz=os.getenv("NODE_TZ", "").strip() or "UTC", manifests=manifests,
                 reaches=reaches(manifests, settings, home, held), quiet=quiet, credits=said), held
