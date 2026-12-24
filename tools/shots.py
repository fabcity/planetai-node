#!/usr/bin/env python3
"""Pictures of the page a node shows today, at desktop and phone width, from a capture and offline.

    python3 tools/shots.py                      the newest capture, every door, into docs/design/shots/
    python3 tools/shots.py land-led-2026-09-21  another capture in app/issues/fixtures, or several
    python3 tools/shots.py --all                every capture this page can draw
    python3 tools/shots.py --url http://127.0.0.1:8080 --token <admin>    a node that is running

Each run draws the six doors (now, place, node, data, setup, wall) at 1440 and at 390, and the phone
page a phone is sent to from `/`. It exits 1 if a page threw, scrolled sideways, came out empty, asked
another site for its code or was refused its own, so it is a check as well as a set of pictures.

The capture is served by tools/preview.py, on a free port of this machine: the node's own page route,
its own static allowlist, its own settings, and /issues replayed by the code in this checkout. What a
capture does not carry, the page draws its empty state for; the Wall's map is the hand-built one the
tests use. Requests to any other site are stopped.

With --url a second round is drawn with no token: at SHARE_LEVEL=off that is what a phone on the house
WiFi gets, and the page is supposed to say so rather than go blank. It also exits 1 if the node answers
that round in a way the SHARE_LEVEL it reports does not allow. Those pictures hold a real house's
readings: docs/design/shots/ is ignored by git, and they stay out of it.

Not in `make lint` or `make test`: it needs Chromium, which no household is asked to install.
Playwright comes from the planetai-design checkout beside this one; PLANETAI_DESIGN_REPO says where it
is when it is somewhere else, as it is from a git worktree.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "tools"))

import preview  # noqa: E402

# The visual rig calls the same checkout PAI_DESIGN_REPO, so either name is read here.
DESIGN = Path(os.environ.get("PLANETAI_DESIGN_REPO") or os.environ.get("PAI_DESIGN_REPO")
              or ROOT.parent / "planetai-design").resolve()
preview.PLAN = DESIGN / "data" / "place.geojson"


def capture_env(name: str) -> dict[str, str]:
    """The settings a capture was taken under: its city's preset, then what its own /health says of the node."""
    health = json.loads((preview.FIXTURES / f"{name}.json").read_text()).get("health") or {}
    preset = ROOT / "presets" / f"{health.get('city')}.env"
    lines = preset.read_text().splitlines() if preset.is_file() else []
    env = dict(line.strip().split("=", 1) for line in lines if "=" in line and not line.lstrip().startswith("#"))
    own = {"NODE_LAT": "lat", "NODE_LON": "lon", "NODE_CITY": "city", "NODE_NAME": "node"}
    return env | {key: str(health[field]) for key, field in own.items() if health.get(field) is not None}


@contextlib.contextmanager
def served(name: str, issues: str = ""):
    """The capture behind preview.py's own handler, for as long as the block runs. Yields its address."""
    before, default = dict(os.environ), preview.DEFAULT
    try:
        os.environ.update(capture_env(name))
        if issues:
            os.environ["NODE_ISSUES"] = issues
        preview.DEFAULT = name                   # the routes the page asks without ?fixture= answer from this one
        preview._cache.pop(name, None)
        with ThreadingHTTPServer(("127.0.0.1", 0), preview.H) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                yield f"http://127.0.0.1:{server.server_port}"
            finally:
                server.shutdown()
    finally:
        preview.DEFAULT = default
        os.environ.clear()
        os.environ.update(before)


def current(name: str) -> bool:
    """Whether today's page can draw this capture: it needs the cell a node sends in /health, and the oldest
    capture here is from a node that sent none."""
    return "cell" in (json.loads((preview.FIXTURES / f"{name}.json").read_text()).get("health") or {})


def main() -> int:
    ap = argparse.ArgumentParser(description="Pictures of the page a node shows today, from a capture and offline.")
    ap.add_argument("capture", nargs="*", help=f"captures in app/issues/fixtures (default {preview.DEFAULT})")
    ap.add_argument("--all", action="store_true", help="every capture this page can draw")
    ap.add_argument("--out", default="docs/design/shots")
    ap.add_argument("--issues", default="", help="NODE_ISSUES for the replay, instead of the preset's")
    ap.add_argument("--url", help="a node that is running, e.g. http://127.0.0.1:8080, instead of a capture")
    ap.add_argument("--token", default=os.environ.get("PAI_TOKEN", ""), help="that node's admin token")
    args = ap.parse_args()

    have = sorted(p.stem for p in preview.FIXTURES.glob("*.json"))
    names = args.capture or [preview.DEFAULT]
    if unknown := [n for n in names if n not in have]:
        ap.error(f"no capture {', '.join(unknown)}. This checkout has: {', '.join(have)}")

    if args.all:
        for n in (n for n in have if not current(n)):
            print(f"  - {n} left out: its node sent no cell in /health, and today's page needs one", flush=True)
        names = [n for n in have if current(n)]

    node, entry = shutil.which("node"), DESIGN / "node_modules" / "playwright" / "index.mjs"
    if not node or not entry.is_file():
        print(f"  ✗ no pictures: this needs node, and playwright in {entry.parent}\n"
              f"    (PLANETAI_DESIGN_REPO=<path to planetai-design> if that checkout is somewhere else)")
        return 2

    def draw(url: str, capture: str = "", token: str = "") -> int:
        return subprocess.run([node, str(ROOT / "tools/shots.mjs"), url, args.out, capture],
                              env={**os.environ, "PLAYWRIGHT_ENTRY": entry.as_uri(), "PAI_TOKEN": token}).returncode

    if args.url:
        return draw(args.url.rstrip("/"), token=args.token)
    failed = 0
    for name in names:
        with served(name, args.issues) as url:
            failed |= draw(url, name)
    return failed


if __name__ == "__main__":
    raise SystemExit(main())
