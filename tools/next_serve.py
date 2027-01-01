#!/usr/bin/env python3
"""A node to open the new page against, with no database: a capture, the packs asked for, and the node's own code.

    python3 tools/next_serve.py --kind home --packs own --port 8092
    open 'http://127.0.0.1:8092/?layout=next'

`--packs own` is what this repository carries, `all` adds the invented ones the tests keep, each with a few readings,
and `none` is a node without a pack. `--kind community` is the same capture without its indoor sensors. The routes
are the preview's (tools/preview.py), and this adds what the new page asks beyond them: /layers, /packs, the
documentation search and the answers a person sends, which last as long as the server does. What a single tab asks
is in tools/answers/, a file for each.

The address is printed on the first line. It listens on this machine only, and every reader is this machine, so
nothing here asks for a token.
"""
from __future__ import annotations

import argparse
import atexit
import copy
import json
import re
import math
import os
import shutil
import signal
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
TRY = ROOT / "tests" / "fixtures" / "packs-try"

args = argparse.ArgumentParser(description=__doc__.split("\n")[0])
args.add_argument("--kind", choices=("home", "community"), default="home")
args.add_argument("--packs", choices=("own", "all", "none"), default="own")
args.add_argument("--port", type=int, default=8092, help="0 takes a free one")
args.add_argument("--capture", default="node1-2026-10-06-events", help="a name in app/issues/fixtures")
args.add_argument("--cells", type=int, choices=(1, 7, 19), default=1, help="7 adds the ring round the home cell, 19 the ring round that")
args.add_argument("--rooms", action="store_true", help="give each indoor sensor a made-up room name, for tools/report_check.mjs")
args = args.parse_args()
os.environ["NODE_KIND"] = args.kind               # before preview too: the node's code asks here what it is for

if args.packs != "own":                           # before preview: the node's code reads the folder once, on import
    folder = Path(tempfile.mkdtemp(prefix="next-packs-"))
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    if args.packs == "all":
        for pack in (*(ROOT / "packs").iterdir(), *TRY.iterdir()):
            if pack.is_dir():
                shutil.copytree(pack, folder / pack.name)
                if pack.parent == TRY:
                    (folder / pack.name / ".wild").touch()        # what `planetai pack add` leaves in one
    os.environ["PACKS_DIR"] = str(folder)

sys.path.insert(0, str(ROOT / "tools"))
import answers  # noqa: E402
import preview  # noqa: E402

import ask  # noqa: E402 — these are the node's own, and preview put app/ on the path
import buttons  # noqa: E402
import could  # noqa: E402
import events_pg  # noqa: E402
import events_wire  # noqa: E402
import frame  # noqa: E402
import h3  # noqa: E402
import layers  # noqa: E402
import packs  # noqa: E402
import reading  # noqa: E402
import usable  # noqa: E402
import written as writer  # noqa: E402
from PIL import Image  # noqa: E402

TZ = "Asia/Makassar"
# what the invented packs would have measured: sensor, metric, value, cadence
TRIED = (("try-beds-probe", "bed_moisture_pct", 41.0, "PT1H"), ("try-beds-probe", "bed_ph", 6.4, "PT1H"),
         ("try-beds-probe", "compost_temp_c", 58.3, "PT1H"), ("council-desk", "motions_open", 4, "P1D"),
         ("council-desk", "turnout_pct", 62, "P1Y"), ("council-desk", "minutes_pages", 118, "P1D"),
         ("try-noise-1", "noise_db", 57.0, "PT5M"), ("try-lamps", "lamps_out", 3, "P1D"),
         ("try-birds-1", "bird_species", 17, "P1D"))


# Readings only a pack's own section shows: how each was had, how old it is, and whether it has a day behind it.
SECTIONS_TRIED = (("try-birds-1", "rare_species", 0, "P1D", "sensor", 9, 0),
                  ("try-tide-model", "fc_try_tide_m", 1.8, "PT1H", "model", 9, 0.6),
                  ("try-tide-model", "tide_from_mean_m", -0.4, "PT1H", "model", 9, 0),
                  ("try-tide-gauge", "tide_gauge_m", 0.9, "PT10M", "sensor", 3 * 24 * 60, 0),
                  ("try-long-1", "vast_count", 98765432109, "P1Y", "sensor", 9, 0),
                  ("try-long-1", "supercalifragilisticexpialidocious_metric", 7, "P1D", "sensor", 9, 0))
DAYS = {"noise_db": 9.0, "compost_temp_c": 4.0, "bed_moisture_pct": 7.0, "fc_try_tide_m": 0.6}


def day_of(snap: dict, sensor: str, metric: str, value: float) -> None:
    """A made day for one reading, on the capture's own hours, with two of them missing."""
    buckets = sorted({r["bucket"] for r in snap["readings_1h"]})[-24:]
    for i, bucket in enumerate(buckets):
        if i in (5, 6):
            continue
        v = value - DAYS[metric] * math.sin(math.pi * (len(buckets) - 1 - i) / 12)
        snap["readings_1h"].append({"bucket": bucket, "sensor_id": sensor, "metric": metric, "mean": v, "min": v,
                                    "max": v, "n": 6, "indoor": False, "local": True, "kind": "sensor"})


def captured() -> dict:
    """The capture as this node would hold it: its kind, its packs' readings, and its issues worked out again."""
    text = (preview.FIXTURES / f"{args.capture}.json").read_text()
    if args.rooms:                                   # the capture calls its rooms "Sensor 1" and on
        text = re.sub(r'"Sensor ([1-9])"', r'"Attic room \1"', text)
    snap = json.loads(text)
    now = datetime.fromisoformat(snap["as_of"])
    snap["health"]["kind"] = args.kind
    if args.kind == "community":
        indoor = {s["sensor_id"] for s in snap["sensors"] if s.get("indoor")}
        for name, rows in snap.items():
            if isinstance(rows, list):
                snap[name] = [r for r in rows if not (isinstance(r, dict) and r.get("sensor_id") in indoor)]
        snap["alerts"], snap["actions"] = [], []
        snap["effect"] = {**(snap.get("effect") or {}), "rules": []}      # nothing was asked here, so nothing worked
        (snap["issues"].get("events") or {}).update(open=[], recent=[])
    if args.packs == "all":
        rows = [(*t, "sensor", 9, DAYS.get(t[1], 0)) for t in TRIED] + list(SECTIONS_TRIED)
        for sensor, metric, value, cadence, kind, age, swing in rows:
            row = {"sensor_id": sensor, "name": sensor, "kind": kind, "scale": "local", "local": True,
                   "cadence": cadence, "meta": {}}
            if not any(s["sensor_id"] == sensor for s in snap["sensors"]):
                snap["sensors"].append({**row, "source": "try", "lat": None, "lon": None, "indoor": False,
                                        "custody": True})
            snap["observations"].append({**row, "metric": metric, "value": value,
                                         "ts": (now - timedelta(minutes=age)).isoformat()})
            if swing:
                day_of(snap, sensor, metric, value)
        if args.kind == "home":
            asked = {"rule_id": "try-noise/loud_evening", "sensor_id": "try-noise-1", "level": "info", "acted_at": None,
                     "text": "It is loud at the yard: 57 dB. Could the music end earlier tonight?",
                     "buttons": [[{"value": "talked", "text": {"en": "We talked"}, "stage": "acted"},
                                  {"value": "later", "text": {"en": "Later"}, "stage": "acknowledged"}]]}
            snap["alerts"].insert(0, {**asked, "id": 990001, "ts": (now - timedelta(hours=2)).isoformat()})
            snap["alerts"].append({**asked, "id": 990000, "ts": (now - timedelta(days=4)).isoformat()})
    snap["issues"] = preview.engine.replay(snap, preview.settings, preview.load())
    return snap


SNAP = captured()
preview.DEFAULT = args.capture
STORED = preview.snapshot
preview.snapshot = lambda name: SNAP if name == args.capture else STORED(name)


def held(quiet: str = "") -> dict:
    """GET /layers, over the readings of the capture in place of a database. `quiet` as the node reads it."""
    rows = [{"sensor_id": o["sensor_id"], "metric": o["metric"], "value": o["value"], "kind": o.get("kind") or "sensor",
             "ts": datetime.fromisoformat(o["ts"]), "cadence": o.get("cadence"),
             "nc": (o.get("meta") or {}).get("licence") == "non-commercial"}
            for o in SNAP["observations"] if o.get("value") is not None and o.get("ts")]
    told = packs.manifests()
    return json.loads(json.dumps(layers.build(layers.load(told), SNAP["issues"], rows, datetime.fromisoformat(SNAP["as_of"]),
                                              args.kind, tz=TZ, manifests=told,
                                              quiet=timedelta(seconds=usable.beat_seconds(quiet) or 0)), default=str))


SEA = (-21.5, 80.3)                               # the ground drawn here is made up, and lies in the open ocean
HOME = h3.latlng_to_cell(*SEA, 8)
CELL = frame.frame(SEA, [HOME])
CUT = CELL if args.cells == 1 else frame.frame(SEA, sorted(h3.grid_disk(HOME, {7: 1, 19: 2}[args.cells])))
SHEET = frame.frame(SEA, [HOME], frame.SHEET_M) if args.cells == 1 else CUT     # several cells have no square, as on a node


def ground(shape: str, fr) -> dict:
    """GET /frame/<shape> with no database: made-up shapes, in the node's own answer and cut to its cells or its square.
    With seven cells, what a map pack fetches cell by cell is there for the home cell alone; with nineteen it is there for all."""
    home = CELL if len(fr.cells) == 7 and shape in ("buildings", "green", "roads") else fr
    far = {1: frame.SHEET_M, 7: 1500, 19: 2600}[len(home.cells)]

    def held(x, y):
        return abs(x) <= fr.half and abs(y) <= fr.half if fr.half else frame.inside(home, x, y)

    def box(x, y, r):
        return [[x - r, y - r], [x + r, y - r], [x + r, y + r], [x - r, y + r], [x - r, y - r]]

    def path(at):                                 # the part of a path that the cells or the square hold
        return [p for p in ([round(v) for v in at(t)] for t in range(-far, far + 1, 20)) if held(*p)]
    across = range(-500, 501, 100) if far < 2600 else range(-far, far + 1, 100)
    rings = {"buildings": [box(x + y // 5, y, 12 + (x * y // 100) % 9) for x in across for y in across],
             "green": [box(x, y, 70) for x in (-250, 50, 530) for y in (-150, 200)], "water": [box(180, -60, 60), box(540, -540, 60)]}
    lines = {"roads": [path(lambda t, c=c: (t, c + t / 4)) for c in (-200, 60, 260)] + [path(lambda t: (40 - t / 5, t))],
             "streams": [path(lambda t: (90 * math.sin(t / 150) - 120, t))],
             "contours": [path(lambda t, c=c: (t, c + 60 * math.sin(t / 170))) for c in range(60 - far, far - 59, 60)]}
    whole = [r for r in rings.get(shape, []) if all(held(*p) for p in r)]
    ans = frame._answer(fr, shape, whole, lines.get(shape, []), ["made-up ground, for the browser check"],
                        reached=1 if home is not fr else None)
    if not fr.half:
        ans.held_at = [i for i, c in enumerate(fr.cells) if c in home.cells]
    return ans


def pixels(fr) -> bytes:
    """GET /frame/picture: made-up pixels where a node has its satellite, cut as the node cuts them."""
    west, south, east, north = fr.box
    size = (round(east - west), round(north - south))

    def pixel(lng, lat):
        x, y = fr.metres(lng, lat)
        return x - west, north - y
    noise = Image.effect_noise((size[0] // 20, size[1] // 20), 60).resize(size).convert("RGB")
    return frame._png(frame._painted(fr, noise, pixel)[0])


def answered(body: dict) -> tuple[int, dict]:
    """POST /actions with no database: the node's checks in the node's order, and what it keeps, in memory."""
    now = datetime.now(timezone.utc).isoformat()
    who = {"actor": str(body.get("actor") or "")[:80], "note": str(body.get("note") or "")[:500]}
    if args.kind == "community":
        return 409, {"detail": preview.MAIN.placewords.NO_ACT}
    if body.get("event_id") is not None:
        event = next((e for e in SNAP["issues"]["events"]["open"] if e["id"] == body["event_id"]), None)
        if body.get("stage") not in events_pg.EVENT_STAGES:
            return 400, {"detail": "an event's stage must be acknowledged, acted or dismissed"}
        if event is None:
            return 404, {"detail": "no such event"}
        event["answer"] = json.loads(json.dumps(events_wire._answer({"stage": body["stage"], "ts": now, **who}, event["kind"]), default=datetime.isoformat))
        for issue in SNAP["issues"]["issues"].values():
            issue["asking"] = [a for a in issue.get("asking") or [] if a.get("event_id") != event["id"]]
        return 200, {"ok": True}
    alert = next((a for a in SNAP["alerts"] if a["id"] == body.get("alert_id")), None)
    if alert is None:
        return 404, {"detail": "no such alert"}
    try:
        stage = buttons.check_answer(alert.get("buttons"), body.get("choice"), datetime.fromisoformat(alert["ts"]),
                                     datetime.fromisoformat(SNAP["as_of"]))["stage"]
    except ValueError as e:
        return 400, {"detail": str(e)}
    except TimeoutError as e:
        return 409, {"detail": str(e)}
    row = next((a for a in SNAP["actions"] if (a["alert_id"], a["actor"], a.get("choice"))
                == (alert["id"], who["actor"], body["choice"])), None)
    if row:
        note = buttons.merge(row["note"], who["note"])
        if note is None:
            return 200, {"ok": True, "kept": True}
        row["note"] = note
        return 200, {"ok": True}
    SNAP["actions"].insert(0, {"ts": now, "alert_id": alert["id"], "stage": stage, "choice": body["choice"], **who})
    return 200, {"ok": True}


def report(body: dict) -> dict:
    """POST /report/write with no database: the node's own writer over the capture and the made-up ground."""
    now = datetime.fromisoformat(SNAP["as_of"])
    manifests = packs.manifests()
    declared = {x["key"]: x.get("could") for x in layers.load(manifests)}
    found = held()
    for layer in found["layers"]:
        layer["could"] = copy.deepcopy(declared.get(layer["key"]))
    read = {k: (v, "2026-10-01") for k, v in {
        "buildings": 2459.0, "sat_buildings": 5994.0, "green_share": .341, "built_share": .076, "roads_km": 58.48,
        "businesses_per_km2": 6.048, "poi_food": 10.0, "poi_retail": 3.0, "nearest_health_m": 948.3, "lst_delta": .58}.items()}
    doc = reading.shape(latest=read, hydro={"nearest": {"dist_m": 3555}, "basin": {"level12": {"up_area": 318.6, "endo": 0},
                        "level4": {"sub_area": 140534.8}}}, energy={"grid": "the made-up", "share": {"low": .84, "high": .99}},
                        index=None, supply=None, labs=[3.4], labs_radius_km=50, air=(12, 45), held=len(CUT.cells),
                        cells_total=7, yearly=[(2016, 3105.0), (2023, 5994.0)], today=now.date())
    doc["where"] = {"cells": len(CUT.cells)}
    doc["credits"] = reading.credits(doc, manifests)
    cuts = {s: ground(s, CUT) for s in frame.SHAPES if s != "picture"} if args.packs != "none" else {}
    lang = body.get("lang") if body.get("lang") in ("en", "id") else "en"
    return writer.write(args.kind, lang, args.kind == "home" and body.get("rooms", True) is True, found, SNAP["issues"],
                        doc, cuts, could.load(), now)


TABS = answers.routes()                           # what each tab of the page asks, from tools/answers/
TAKES = answers.sends()                           # and the changes a tab sends
WRITES = answers.writes()                        # and the ones it sends to one address, held until the server stops


class Server(ThreadingHTTPServer):
    request_queue_size = 128                      # several pages open at once: with Python's 5 a Mac drops the rest


class H(preview.H):
    half = None

    def end_headers(self):                        # the square's own header, on the picture alone
        if self.half:
            self.send_header("X-Half", str(self.half))
        self.half = None
        super().end_headers()

    def do_GET(self):                             # noqa: N802
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/" and "fixture" not in q:  # the page asks this node, never a capture by its name
            return self.send(200, preview.MAIN.ui((q.get("layout") or [""])[0]).body, "text/html")
        if u.path == "/layers":
            quiet = (q.get("quiet") or [""])[0]
            if quiet and quiet not in layers.QUIET:
                return self.send(422, {"detail": f"quiet must be one of {', '.join(layers.QUIET)}"})
            return self.send(200, held(quiet))
        if u.path.startswith("/frame/") and "." not in u.path and not (SHEET.half and q.get("sheet") == ["1"] and u.path in TABS):
            shape = u.path.removeprefix("/frame/")
            if shape not in frame.SHAPES:
                return self.send(404, {"detail": "There is no such shape."})
            asked = q.get("sheet") == ["1"]
            fr = SHEET if asked else CUT
            if shape == "picture":
                self.half = fr.half
                return self.send(200, pixels(fr), "image/png")
            return self.send(200, ground(shape, fr) | ({"half": fr.half} if asked else {}))
        if u.path == "/packs":
            return self.send(200, json.loads(json.dumps(packs.manifests(), default=str)))
        if u.path == "/actions":
            return self.send(200, copy.deepcopy(SNAP["actions"]))
        if u.path == "/docs/search":
            return self.send(200, ask.docs_search((q.get("q") or [""])[0]))
        if u.path == "/ask/status":
            return self.send(404, {"detail": "no model is set up"})
        if u.path.startswith("/ground/") and u.path != "/ground/meta":     # a tile the node holds, or nothing
            if u.path.startswith("/ground/imagery/") and "/ground/imagery/tile" in TABS:
                return self.send(200, *TABS["/ground/imagery/tile"](q))
            return self.send(204, b"", "application/octet-stream")
        said = answers.ask(TABS, u.path, q)
        if said:
            return self.send(*said)
        return super().do_GET()

    def do_HEAD(self):                            # noqa: N802
        """Whether the day's PDF is there. This node prints none."""
        self.send_response(404)
        self.send_header("content-length", "0")
        self.end_headers()

    def written(self, method):
        """Hand what was sent to the tab that takes it."""
        u = urlparse(self.path)
        raw = self.rfile.read(int(self.headers.get("content-length") or 0))
        form = (self.headers.get("content-type") or "").startswith("multipart/")     # a photo: only its arrival counts
        try:
            body = {} if form else json.loads(raw or b"{}")
        except ValueError:
            return self.send(400, {"detail": "not JSON"})
        if method == "POST" and u.path == "/actions":
            return self.send(*answered(body))
        for under, take in TAKES.items():
            if u.path == under or u.path.startswith(under + "/"):
                return self.send(*take(method, u.path, body))
        if method == "POST" and u.path == "/report/write":
            return self.send(200, json.loads(json.dumps(report(body), default=str)))
        for verb, address, answer in WRITES:
            found = verb == method and re.fullmatch(address, u.path)
            if found:
                return self.send(*answer(found, parse_qs(u.query), body))
        return self.send(404, {"detail": f"this node takes no {u.path}"})

    def do_POST(self):                            # noqa: N802
        return self.written("POST")

    def do_PATCH(self):                           # noqa: N802
        return self.written("PATCH")

    def do_DELETE(self):                          # noqa: N802
        return self.written("DELETE")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))     # so the folder of packs goes with the server
    server = Server(("127.0.0.1", args.port), H)
    print(f"http://127.0.0.1:{server.server_address[1]}/", flush=True)
    # The server has its own thread and this one only looks whether it was told to stop. A signal only leaves a mark: an
    # exception raised wherever this thread is can be raised in the middle of starting another one, and a wait without an
    # end misses the signal that comes just before it.
    told = []
    for stop in (signal.SIGTERM, signal.SIGINT):
        signal.signal(stop, lambda *_: told.append(1))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    while not told:
        time.sleep(.2)
    # Its folder of packs goes, and then the program: Python's own way out waits for the log, or aborts, when a request's
    # thread is writing in it.
    if args.packs != "own":
        shutil.rmtree(folder, ignore_errors=True)
    os._exit(0)
