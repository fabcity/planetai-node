#!/usr/bin/env python3
"""A node to open the new page against, with no database: a capture, the packs asked for, and the node's own code.

    python3 tools/next_serve.py --kind home --packs own --port 8092
    open 'http://127.0.0.1:8092/?layout=next'

`--packs own` is what this repository carries, `all` adds the invented ones the tests keep, each with a few readings,
and `none` is a node without a pack. `--kind community` is the same capture without its indoor sensors. The routes
are the preview's (tools/preview.py), and this adds what the new page asks beyond them: /layers, /packs, the
documentation search and the answers a person sends, which last as long as the server does.

The address is printed on the first line. It listens on this machine only, and every reader is this machine, so
nothing here asks for a token.
"""
from __future__ import annotations

import argparse
import atexit
import copy
import json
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
import preview  # noqa: E402

import ask  # noqa: E402 — these are the node's own, and preview put app/ on the path
import buttons  # noqa: E402
import events_pg  # noqa: E402
import events_wire  # noqa: E402
import frame  # noqa: E402
import h3  # noqa: E402
import layers  # noqa: E402
import packs  # noqa: E402
from PIL import Image  # noqa: E402

TZ = "Asia/Makassar"
# what the invented packs would have measured: sensor, metric, value, cadence
TRIED = (("try-beds-probe", "bed_moisture_pct", 41.0, "PT1H"), ("try-beds-probe", "bed_ph", 6.4, "PT1H"),
         ("try-beds-probe", "compost_temp_c", 58.3, "PT1H"), ("council-desk", "motions_open", 4, "P1D"),
         ("council-desk", "turnout_pct", 62, "P1Y"), ("council-desk", "minutes_pages", 118, "P1D"),
         ("try-noise-1", "noise_db", 57.0, "PT5M"), ("try-lamps", "lamps_out", 3, "P1D"),
         ("try-birds-1", "bird_species", 17, "P1D"))


def captured() -> dict:
    """The capture as this node would hold it: its kind, its packs' readings, and its issues worked out again."""
    snap = json.loads((preview.FIXTURES / f"{args.capture}.json").read_text())
    now = datetime.fromisoformat(snap["as_of"])
    snap["health"]["kind"] = args.kind
    if args.kind == "community":
        indoor = {s["sensor_id"] for s in snap["sensors"] if s.get("indoor")}
        for name, rows in snap.items():
            if isinstance(rows, list):
                snap[name] = [r for r in rows if not (isinstance(r, dict) and r.get("sensor_id") in indoor)]
        snap["alerts"], snap["actions"] = [], []
        (snap["issues"].get("events") or {}).update(open=[], recent=[])
    if args.packs == "all":
        for sensor, metric, value, cadence in TRIED:
            row = {"sensor_id": sensor, "name": sensor, "kind": "sensor", "scale": "local", "local": True,
                   "cadence": cadence, "meta": {}}
            if not any(s["sensor_id"] == sensor for s in snap["sensors"]):
                snap["sensors"].append({**row, "source": "try", "lat": None, "lon": None, "indoor": False,
                                        "custody": True})
            snap["observations"].append({**row, "metric": metric, "value": value,
                                         "ts": (now - timedelta(minutes=9)).isoformat()})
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


def held() -> dict:
    """GET /layers, over the readings of the capture in place of a database."""
    rows = [{"sensor_id": o["sensor_id"], "metric": o["metric"], "value": o["value"], "kind": o.get("kind") or "sensor",
             "ts": datetime.fromisoformat(o["ts"]), "cadence": o.get("cadence"),
             "nc": (o.get("meta") or {}).get("licence") == "non-commercial"}
            for o in SNAP["observations"] if o.get("value") is not None and o.get("ts")]
    told = packs.manifests()
    return json.loads(json.dumps(layers.build(layers.load(told), SNAP["issues"], rows, datetime.fromisoformat(SNAP["as_of"]),
                                              args.kind, tz=TZ, manifests=told), default=str))


SEA = (-21.5, 80.3)                               # the ground drawn here is made up, and lies in the open ocean
CELL = frame.frame(SEA, [h3.latlng_to_cell(*SEA, 8)])


def ground(shape: str) -> dict:
    """GET /frame/<shape> with no database: made-up shapes, in the node's own answer and inside one cell."""
    def box(x, y, r):
        return [[x - r, y - r], [x + r, y - r], [x + r, y + r], [x - r, y + r], [x - r, y - r]]

    def path(at):                                 # the part of a path across the cell that the cell holds
        return [p for p in ([round(v) for v in at(t)] for t in range(-600, 601, 20)) if frame.inside(CELL, *p)]
    across = range(-400, 401, 100)
    rings = {"buildings": [box(x + y // 5, y, 12 + (x * y // 100) % 9) for x in across for y in across],
             "green": [box(x, y, 70) for x in (-250, 50) for y in (-150, 200)], "water": [box(180, -60, 60)]}
    lines = {"roads": [path(lambda t, c=c: (t, c + t / 4)) for c in (-200, 60, 260)] + [path(lambda t: (40 - t / 5, t))],
             "streams": [path(lambda t: (90 * math.sin(t / 150) - 120, t))],
             "contours": [path(lambda t, c=c: (t, c + 60 * math.sin(t / 170))) for c in range(-360, 361, 60)]}
    held = [r for r in rings.get(shape, []) if all(frame.inside(CELL, *p) for p in r)]
    return frame._answer(CELL, shape, held, lines.get(shape, []), ["made-up ground, for the browser check"])


def pixels() -> bytes:
    """GET /frame/picture: made-up pixels where a node has its satellite, cut to the cell as the node cuts them."""
    xs, ys = zip(*(p for ring in CELL.outline for p in ring))
    size = (max(xs) - min(xs), max(ys) - min(ys))

    def pixel(lng, lat):
        x, y = CELL.metres(lng, lat)
        return x - min(xs), max(ys) - y
    noise = Image.effect_noise((size[0] // 20, size[1] // 20), 60).resize(size).convert("RGB")
    return frame._png(frame._painted(CELL, noise, pixel)[0])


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


class H(preview.H):
    def do_GET(self):                             # noqa: N802
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/" and "fixture" not in q:  # the page asks this node, never a capture by its name
            return self.send(200, preview.MAIN.ui((q.get("layout") or [""])[0]).body, "text/html")
        if u.path == "/layers":
            return self.send(200, held())
        if u.path.startswith("/frame/"):
            shape = u.path.removeprefix("/frame/")
            if shape not in frame.SHAPES:
                return self.send(404, {"detail": "There is no such shape."})
            return self.send(200, pixels(), "image/png") if shape == "picture" else self.send(200, ground(shape))
        if u.path == "/packs":
            return self.send(200, json.loads(json.dumps(packs.manifests(), default=str)))
        if u.path == "/actions":
            return self.send(200, copy.deepcopy(SNAP["actions"]))
        if u.path == "/docs/search":
            return self.send(200, ask.docs_search((q.get("q") or [""])[0]))
        if u.path == "/ask/status":
            return self.send(404, {"detail": "no model is set up"})
        return super().do_GET()

    def do_POST(self):                            # noqa: N802
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("content-length") or 0)) or b"{}")
        except ValueError:
            return self.send(400, {"detail": "not JSON"})
        if urlparse(self.path).path != "/actions":
            return self.send(404, {"detail": f"this node takes no {self.path}"})
        return self.send(*answered(body))


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))     # so the folder of packs goes with the server
    server = ThreadingHTTPServer(("127.0.0.1", args.port), H)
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
