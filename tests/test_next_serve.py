"""tools/next_serve.py: the new page's browser check needs a node to open, and this one is built from a capture and
the packs asked for. It answers as the node answers: the same code, the same refusals, and what is posted is read
back in the next answer.

    python3 tests/test_next_serve.py
"""
import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def ask(base, path, body=None, method=None):
    """(status, the answer): JSON where it is JSON."""
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"content-type": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            code, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read()
    try:
        return code, json.loads(raw)
    except ValueError:
        return code, raw.decode(errors="replace")


def test_tab_answers():
    """A tab leaves what its own drawing asks for in tools/answers/<tab>.py, and the server reads all of them."""
    import tempfile
    sys.path.insert(0, str(ROOT / "tools"))
    import answers
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "roof.py").write_text('ROUTES = {"/roof": lambda q: {"asked": q}}\n')
        (Path(d) / "tree.py").write_text('ROUTES = {"/tree": lambda q: {}}\n')
        got = answers.routes(Path(d))
        assert sorted(got) == ["/roof", "/tree"] and got["/roof"]({"a": ["1"]}) == {"asked": {"a": ["1"]}}, got
        (Path(d) / "tree.py").write_text('ROUTES = {"/roof": lambda q: {}}\n')
        try:
            answers.routes(Path(d))
        except ValueError as e:
            assert "/roof" in str(e) and "roof" in str(e) and "tree" in str(e), e
        else:
            raise AssertionError("two tabs answered the same address and nobody said so")
    assert "answers.routes()" in (ROOT / "tools/next_serve.py").read_text(), "next_serve.py never reads them"
    table = {"/tree/{key}/hours": lambda q: {"asked": q["key"][0]} if q["key"] != ["gone"] else None,
             "/tree/oak/hours": lambda q: {"asked": "by its own address"}}
    assert answers.ask(table, "/tree/fig/hours", {"d": ["1"]}) == (200, {"asked": "fig"}), "a name in an address is not read"
    assert answers.ask(table, "/tree/oak/hours", {}) == (200, {"asked": "by its own address"}), "the exact address goes first"
    assert answers.ask(table, "/tree/gone/hours", {})[0] == 404, "a tab with nothing to say answers 404, as the node does"
    assert answers.ask(table, "/tree/a/b/hours", {}) is None and answers.ask(table, "/tree", {}) is None, "nobody's address"


def foot(base):
    """The foot of Now: 72 hours ahead, what the node said, no model, and a layer's last day, or 404 for no such layer."""
    code, f = ask(base, "/forecast?hours=72")
    assert code == 200 and len({h["ts"] for h in f["hours"]}) == 72 and f["figures"] and f["days"], (code, list(f))
    assert f["point"] is None or f["point"]["lat"] < -15, "the forecast is made up over the open ocean"
    assert ask(base, "/insights")[1]["insights"] and ask(base, "/predict")[1]["state"] == "off"
    got = [ask(base, f"/layers/{x['key']}/hours") for x in ask(base, "/layers")[1]["layers"]]
    assert all(code == 200 for code, _ in got) and any(x["value"] is not None for _, h in got for x in h["hours"]), got[:2]
    assert ask(base, "/layers/nothing-here/hours")[0] == 404


def bare(base):
    """Every pack off: the forecast's address is not there, and nothing is said."""
    assert ask(base, "/forecast?hours=72")[0] == 404 and ask(base, "/insights")[1]["insights"] == []


def served(kind, packs, look, role="", *also):
    """Start one, wait for the line with its address, look at it, stop it. `role` is a NODE_KIND this shell already had."""
    run = subprocess.Popen([sys.executable, str(ROOT / "tools/next_serve.py"), "--kind", kind, "--packs", packs,
                            "--port", "0", *also], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                           env={**os.environ, "NODE_KIND": role})
    try:
        base = run.stdout.readline().strip()
        assert base.startswith("http://127.0.0.1:"), (kind, packs, base)
        return look(base.rstrip("/"))
    finally:
        run.terminate()
        run.wait(timeout=20)


def sheet(base, href):
    """(the answer as JSON, or None for the picture; what X-Half says): the square the page asks for."""
    with urllib.request.urlopen(f"{base}{href}?sheet=1", timeout=30) as r:
        raw = r.read()
        return (None if raw.startswith(b"\x89PNG") else json.loads(raw)), r.headers.get("X-Half")


def every(kind, packs):
    def look(base):
        code, page = ask(base, "/?layout=next")
        assert code == 200 and "next-now.js" in page, (kind, packs, code)
        for path in ("/health", "/layers", "/issues", "/alerts", "/actions", "/packs", "/static/next-core.js"):
            assert ask(base, path)[0] == 200, (kind, packs, path)
        layers = ask(base, "/layers")[1]
        assert layers["schema"] == "layers-v0" and layers["kind"] == kind, (kind, packs, layers["kind"])
        assert ask(base, "/health")[1]["kind"] == kind, (kind, packs, "the node's own answer says another role")
        for href in sorted({x["drawing"]["href"] for x in layers["layers"]} - {None}):
            code, cut = ask(base, href)           # a sheet is drawn from what its own route answers
            assert code == 200, (kind, packs, href, code)
            square, said = sheet(base, href)
            if href == "/frame/picture":
                assert "PNG" in cut[:8] and square is None and said == "600", "the satellite comes as pixels, and says how far"
                continue
            assert set(square) == set(cut) | {"half"} and square["half"] == 600, (href, "not the square", sorted(square))
            assert square["outline"] == cut["outline"] and square["note"] == cut["note"], (href, "the cells changed with the square")
            assert 600 >= reach(square) > reach(cut), (href, "the ground around the cell is not there")
            assert set(cut) == {"schema", "shape", "unit", "cells", "outline", "polygons", "lines", "note", "credit"}, sorted(cut)
            assert (cut["schema"], cut["cells"]) == ("frame-v0", 1) and cut["polygons"] + cut["lines"], (href, "nothing drawn")
        assert ask(base, "/frame/moon")[0] == 404, "no such shape, as the node says it"
        for file in ("/frame/cell.svg", "/frame/cell.png"):
            assert ask(base, file)[0] == 200, (kind, packs, file)
        assert ask(base, "/ask/status")[0] == 404, "no model on this one, and the page says so"
        hits = ask(base, "/docs/search?q=backup")[1]
        assert hits, "the documentation answers without a model"
        return {(x["key"], x["pack"]) for x in layers["layers"]}, {p["id"] for p in ask(base, "/packs")[1]}
    return served(kind, packs, look, "community" if kind == "home" else "home")   # the role asked for wins


def reach(cut):
    return max(abs(v) for path in cut["polygons"] + cut["lines"] for p in path for v in p)


def written(base):
    """A community's report says what each of its cells holds and what they hold together, from the ground the page draws."""
    code, said = ask(base, "/report/write", {})
    assert code == 200, (code, said)
    assert said["where"]["places"] and all("roof" in p and "green" in p for p in said["where"]["places"]), said["where"]["places"]
    assert set(said["where"]["ground"]) >= {"roof", "green"}, said["where"]["ground"]


def several(base, cells=7, only="There are shapes for 1 of the 7 cells."):
    """A node with several cells has no square. With seven, three of its shapes are kept for the home cell alone."""
    said = {}
    for x in ask(base, "/layers")[1]["layers"]:
        href = x["drawing"]["href"]
        if href:
            square, half = sheet(base, href)
            assert half is None, (href, "a square with several cells")
            if square:
                assert square["half"] is None and square["cells"] == len(square["outline"]) == cells, (href, square["half"], square["cells"])
                assert {k: v for k, v in square.items() if k != "half"} == ask(base, href)[1], href
                said[href.removeprefix("/frame/")] = (square.get("partly") or {}).get("en")
    assert {"buildings", "contours"} <= set(said), said
    assert said == {k: only if k in ("buildings", "green", "roads") else None for k in said}, said


def answers(base):
    """An answer posted is in the next /issues, and the node's own refusals are there."""
    held = ask(base, "/issues")[1]["events"]["open"]
    e = next(x for x in held if not x.get("answer"))
    said = {"event_id": e["id"], "stage": "acted", "actor": "wayan"}
    assert ask(base, "/actions", {**said, "event_id": 10 ** 6})[0] == 404, "no such event"
    assert ask(base, "/actions", {**said, "stage": "perhaps"})[0] == 400, "not one of the three answers"
    assert ask(base, "/actions", said) == (200, {"ok": True})
    now = next(x for x in ask(base, "/issues")[1]["events"]["open"] if x["id"] == e["id"])
    assert now["answer"]["stage"] == "acted" and now["answer"]["actor"] == "wayan", now["answer"]
    assert not [x for i in ask(base, "/issues")[1]["issues"].values() for x in i.get("asking") or [] if x.get("event_id") == e["id"]], \
        "somebody answered and the node still asks"

    a, old = (x for x in ask(base, "/alerts")[1] if x.get("buttons"))
    press = {"alert_id": a["id"], "choice": a["buttons"][0][0]["value"], "actor": "wayan"}
    assert ask(base, "/actions", {**press, "choice": "never"})[0] == 400, "not one of its buttons"
    assert ask(base, "/actions", {**press, "alert_id": old["id"]}) == (409, {"detail": "this question has closed"}), \
        "a question of four days ago takes no answer"
    assert ask(base, "/actions", press) == (200, {"ok": True})
    assert ask(base, "/actions", press) == (200, {"ok": True, "kept": True}), "pressed twice, kept once"
    assert any(x["alert_id"] == a["id"] and x["choice"] == press["choice"] for x in ask(base, "/actions")[1])


def nobody_answers(base):
    assert ask(base, "/actions", {"event_id": 1, "stage": "acted", "actor": "wayan"})[0] == 409, \
        "a community node takes no answer"


def not_now(base):
    """"Not now" lasts as long as it does on the node, and a danger is not put off. The kinds that were asked."""
    kinds = set()
    for e in ask(base, "/issues")[1]["events"]["open"]:
        assert ask(base, "/actions", {"event_id": e["id"], "stage": "acknowledged", "actor": "wayan"}) == (200, {"ok": True})
        a = next(x for x in ask(base, "/issues")[1]["events"]["open"] if x["id"] == e["id"])["answer"]
        until = a["held_until"] and (datetime.fromisoformat(a["held_until"]) - datetime.fromisoformat(a["ts"])).total_seconds()
        assert until == (None if e["kind"] == "danger" else 3 * 3600), (e["kind"], a)
        kinds.add(e["kind"])
    return kinds


def notes(base):
    """A note changes and goes the way it does on the node: whoever holds an older one is shown the newer."""
    at = {"type": "Point", "coordinates": [0, 0]}
    status, said = ask(base, "/place/maps/1/marks", {"geometry": at, "properties": {"kind": "note", "note": "one"}, "actor": "wayan"})
    assert status == 200, said
    first = said["mark"]
    note = f"/place/marks/{first['id']}"
    seen = [first["updated_at"]]
    for words in ("two", "three"):
        status, said = ask(base, note, {"seen": seen[-1], "note": words}, "PATCH")
        assert (status, said["mark"]["note"]) == (200, words), said
        seen.append(said["mark"]["updated_at"])
    assert len(set(seen)) == 3, seen
    for method, path, body in (("PATCH", note, {"seen": seen[0], "note": "four"}),
                               ("DELETE", f"{note}?seen={urllib.parse.quote(seen[0])}", None)):
        status, said = ask(base, path, body, method)
        assert status == 409 and said["detail"]["say"]["en"] and said["detail"]["mark"]["note"] == "three", (method, status, said)
    assert ask(base, f"{note}?seen={urllib.parse.quote(seen[-1])}", method="DELETE")[0] == 200
    assert first["id"] not in [m["id"] for m in ask(base, "/place/maps/1/marks")[1]["marks"]]


# The signal to stop, sent from the inside of the lock that starts a request's thread: an exception raised there leaves
# the lock as a RuntimeError, and a server takes that for one request that went wrong and goes on. It is sent from the
# server's own thread as that starts, or from the thread of the first request that waits on that lock.
HALFWAY = """
import os, runpy, signal, sys, threading, time
from http.server import ThreadingHTTPServer
release, when, asked = threading.Condition._release_save, sys.argv.pop(1), []
first = getattr(ThreadingHTTPServer, when)
def begun(self, *a):
    asked.append(1)
    return first(self, *a)
def _release_save(self):
    held = release(self)
    if asked and asked[0]:
        asked[0] = 0
        os.kill(os.getpid(), signal.SIGTERM)
        time.sleep(.3)
    return held
setattr(ThreadingHTTPServer, when, begun)
threading.Condition._release_save = _release_save
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


# A request's thread in the middle of writing its line to the log. Python ends by writing that log out, and gives up with an
# abort when another thread holds it, so the server has to leave without that.
WRITING = """
import runpy, sys, threading
from http.server import ThreadingHTTPServer
up = ThreadingHTTPServer.server_activate
def hold():
    while True:
        sys.stderr.buffer.write(b"." * 65536)
def begun(self):
    up(self)
    threading.Thread(target=hold, daemon=True).start()
ThreadingHTTPServer.server_activate = begun
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def stops_while_writing():
    """Its log is full and nobody reads it: one thread waits there for good, and it still stops with its folder gone."""
    with tempfile.TemporaryDirectory() as tmp:
        run = subprocess.Popen([sys.executable, "-c", WRITING, str(ROOT / "tools/next_serve.py"), "--packs", "none", "--port", "0"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, "TMPDIR": tmp})
        try:
            assert run.stdout.readline().startswith("http://127.0.0.1:")
            time.sleep(.5)      # so the log is full
            run.terminate()
            assert run.wait(timeout=20) == 0, run.returncode
            assert not os.listdir(tmp), "it left its folder of packs behind"
        finally:
            run.kill()


def stops_halfway(when):
    """What it was in the middle of does not matter: told to stop it stops, and its folder of packs goes with it."""
    with tempfile.TemporaryDirectory() as tmp:
        run = subprocess.Popen([sys.executable, "-c", HALFWAY, when, str(ROOT / "tools/next_serve.py"), "--packs", "none", "--port", "0"],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, env={**os.environ, "TMPDIR": tmp})
        try:
            base = run.stdout.readline().strip().rstrip("/")
            end = time.monotonic() + 20
            while time.monotonic() < end:   # not every request waits on that lock, and it may answer a few more before it goes
                try:
                    ask(base, "/layers")
                except (OSError, http.client.HTTPException):    # nobody there any more, or gone in the middle of an answer
                    break
            else:
                raise AssertionError("told to stop, it went on answering")
            assert run.wait(timeout=20) == 0, run.returncode
            assert not os.listdir(tmp), "it left its folder of packs behind"
        finally:
            run.kill()


def test_a_burst_waits_its_turn(burst=100):
    """Several pages open at once ask for a hundred things in the same instant. While the server is busy those wait in
    line: with no room left in the line the Mac drops them, and the page says ERR_CONNECTION_TIMED_OUT."""
    run = subprocess.Popen([sys.executable, str(ROOT / "tools/next_serve.py"), "--packs", "none", "--port", "0"],
                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    waiting = []
    try:
        port = int(run.stdout.readline().strip().rstrip("/").rsplit(":", 1)[1])
        os.kill(run.pid, signal.SIGSTOP)          # as busy as it gets: it takes nobody in
        try:
            for _ in range(burst):
                waiting.append(socket.create_connection(("127.0.0.1", port), timeout=2))
        except TimeoutError:
            raise AssertionError(f"only {len(waiting)} of {burst} connections found room in the line") from None
        finally:
            os.kill(run.pid, signal.SIGCONT)
        for c in waiting:
            c.sendall(b"GET /health HTTP/1.0\r\n\r\n")
        for c in waiting:
            c.settimeout(30)
            assert c.recv(12).startswith(b"HTTP/1."), "it waited in line and was never answered"
    finally:
        for c in waiting:
            c.close()
        run.terminate()
        run.wait(timeout=20)


test_a_burst_waits_its_turn()
test_tab_answers()
with ThreadPoolExecutor(8) as pool:
    sets = {(k, p): pool.submit(every, k, p) for k in ("home", "community") for p in ("own", "all", "none")}
    more = [pool.submit(served, "home", "own", several, "", "--cells", "7"),
            pool.submit(served, "community", "own", lambda base: several(base, 19, None), "", "--cells", "19"), pool.submit(served, "home", "all", answers), pool.submit(served, "community", "own", nobody_answers),
            pool.submit(served, "home", "own", notes), pool.submit(served, "community", "own", written),
            *(pool.submit(served, k, "own", foot) for k in ("home", "community")), pool.submit(served, "home", "none", bare),
            pool.submit(stops_halfway, "server_bind"), pool.submit(stops_halfway, "process_request"), pool.submit(stops_while_writing)]
    held = [pool.submit(served, "home", "own", not_now, "", "--capture", f"node1-2026-10-06-{c}") for c in ("events", "figures")]
    sets = {k: v.result() for k, v in sets.items()}
    for m in more:
        m.result()

assert [h.result() for h in held] == [{"danger"}, {"sustained"}], "the two kinds were not both asked"

for kind in ("home", "community"):
    (own, mine), (whole, them), (none, no) = (sets[(kind, p)] for p in ("own", "all", "none"))
    assert mine and not no, "none is a node without a single pack"
    assert them > mine and {"try-council", "try-noise"} <= them, sorted(them - mine)
    assert own <= whole and {"try-council", "try-tide"} <= {p for _, p in whole - own}, "a pack nobody here wrote brings its own layer"
    assert not any((p or "").startswith("try-") for _, p in none)

print("next serve: PASS")
