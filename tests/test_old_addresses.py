#!/usr/bin/env python3
"""Addresses people keep and the node sends in its messages: each one opens a door and a part that exists, or a page of
its own, on the page at /?layout=next. Every `#…` address is read out of the files themselves."""
import json
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STATIC = ROOT / "app" / "static"
STUB = (ROOT / "tests" / "nx_stub.js").read_text()
DOORS = ("now", "place", "map", "node", "data", "wall", "setup", "p")
ADDRESS = re.compile(r"#(?:%s)(?![\w-])(?:/(?:\$\{[^}]*\}|[\w<{])(?:\$\{[^}]*\}|[\w<>{}.-])*)*(?:\?[\w=&,%%-]*)?" % "|".join(DOORS))


def node(steps, scripts=("next-core.js",), before=""):
    prog = (STUB + before + "\nuse(%s);\n" % ", ".join(f"'{s}'" for s in scripts)
            + "globalThis.requestAnimationFrame = f => setTimeout(f, 0);\nconst out = v => console.log(JSON.stringify(v));\n(async () => {"
            + steps + "})().catch(e => { console.error(e); process.exit(1); });")
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def written():
    """Every address written in the node, its packs, its command line, its docs and today's page."""
    files = [p for d in ("app", "packs", "bin", "docs/site") for p in (ROOT / d).rglob("*")
             if p.is_file() and "vendor" not in p.parts and p.suffix not in (".css", ".png", ".jpg", ".json", ".pyc", ".bin", ".woff2")]
    found = {}
    for p in files:
        for a in ADDRESS.findall(p.read_text(errors="ignore")):
            # what stands for a sensor, a page or a date is filled with a made-up one
            a = re.sub(r"\$\{[^}]*\}|<[\w-]+>|\{[^}]*\}?", "abc", a).rstrip("./?")
            found.setdefault(a, set()).add(str(p.relative_to(ROOT)))
    return found


def sections():
    data = (STATIC / "next-data.js").read_text()
    parts = re.findall(r"\['(\w+)', '", data.split("const PARTS = [")[1].split("];")[0])
    place = re.findall(r"(\w+): \['", (STATIC / "next-place.js").read_text().split("const PART = {")[1].split("};")[0])
    html = (STATIC / "next.html").read_text()
    cards = re.findall(r'id="nx-node-(\w+)-card"', html)
    assert parts and place and cards and 'id="nx-next"' in html and 'id="nx-node-cells"' in html
    return {"data": parts, "place": ["cell", "street", *place], "map": ["full", "cell"],
            "node": [*cards, "cells"], "now": None, "wall": None, "p": None}     # None: the door takes any word and stands


def where(addresses):
    return node("out(%s.map(a => NX.where(a)));" % json.dumps(addresses))


def opens(address, to, parts):
    """What is wrong with where `address` went, or nothing."""
    if to.startswith(("/", "?")):
        return "" if re.match(r"(\?layout=report#(week|place)(\?|$)|\?layout=doors(#|$)|/\?layout=setup(#|$)|/workbench(#|$))", to) else f"goes to {to}"
    door, *rest = to.split("/")
    if door not in parts:
        return f"opens no door: {to}"
    if not rest or parts[door] is None or rest[0] in parts[door] or rest[0] == "abc":      # "abc": filled in by the page
        return ""
    if door == "data" and len(rest) == 1:
        return ""      # a sensor's name: Data opens at what the node reads
    return f"names no part of {door}: {to}"


def test_every_written_address_opens_something():
    found, parts = written(), sections()
    assert len(found) > 20 and "#data/report" in found and "#place/report" in found, sorted(found)
    wrong = {a: (why, sorted(found[a])[:2]) for a, to in zip(found, where(list(found))) if (why := opens(a, to, parts))}
    assert not wrong, wrong


def test_the_ones_the_page_promises():
    listed = ["data/ledger", "data/report", "data/models", "data/cells", "data/calibrate", "data/d-things", "data/d-images",
              "data/workbench", "node/flow", "node/nodes", "node/cells", "node/remember", "now/next", "place/figures", "place/report"]
    old, parts = node("out(NX.old);"), sections()
    assert set(listed) <= set(old), set(listed) - set(old)
    wrong = {k: why for k, to in zip(old, where(["#" + k for k in old])) if (why := opens(k, to, parts))}
    assert not wrong, wrong
    got = where(["#data/report?m=pm25&wk=2026-01-05", "#data/workbench/flash", "#place/report", "#data/d-things",
                 "#node/remember/day/2026-01-01", "#setup/sources", "#setup", "#data/ledger", "#p/abc", "#wall", ""])
    assert got == ["?layout=report#week?m=pm25&wk=2026-01-05", "/workbench#flash", "?layout=report#place", "node/home",
                   "node", "/?layout=setup#sources", "/?layout=setup", "data/ledger", "p/abc", "wall", ""], got


# a node that has answered, with every door of the bar registered and one for a household's page
DOORS_BUILT = """const LOG = []; ANSWERS = {health: {node: 'Test node'}, layers: {layers: [], as_of: '2026-10-06T11:00:00Z'}, issues: {issues: {}}};
['now', 'place', 'map', 'node', 'data', 'wall', 'p'].forEach(n => NX.door(n, {title: n, open: (el, rest) => LOG.push([n, rest.join('/')]), draw() {}}));
"""


def test_an_old_address_opens_its_door():
    log, gone = node(DOORS_BUILT + """HISTORY[0] = '#data/d-things'; await fire('DOMContentLoaded');
      for (const a of ['#garden', '#now/next', '#data/report', '#wall']) location.hash = a; out([LOG, GONE]);""")
    assert log == [["node", "home"], ["now", ""], ["now", "next"], ["wall", ""]], log
    assert gone == [["replace", "?layout=report#week"]], gone


def test_a_door_that_did_not_load_opens_todays_page_and_never_this_one():
    gone = node("""ANSWERS = {health: {}, layers: {layers: []}, issues: {issues: {}}}; HISTORY[0] = '#map'; await fire('DOMContentLoaded');
      NX.go('#place/years'); out(GONE);""")
    assert gone == [["replace", "?layout=doors#place"], ["assign", "?layout=doors#place/years"]], gone


def test_a_public_link_that_shuts_the_new_pages_routes_opens_the_earlier_page():
    """A public link passes on only the paths it names. One set up for the earlier page answers 404 for /layers, and
    the page behind an address somebody already has must still draw."""
    shut = "location.search = '%s'; ANSWERS = {health: {node: 'Test node'}, layers: %s, issues: {issues: {}}}; HISTORY[0] = '%s'; await fire('DOMContentLoaded'); out(GONE); process.exit(0);"   # a node that is starting is asked again and again
    assert node(DOORS_BUILT + shut % ("", 404, "#wall")) == [["replace", "?layout=doors#wall"]]
    assert node(DOORS_BUILT + shut % ("", 404, "")) == [["replace", "?layout=doors#now"]]
    assert node(DOORS_BUILT + shut % ("", 404, "#map")) == [["replace", "?layout=doors#place"]]
    for search, answer in (("?layout=next", 404), ("", 500), ("", 503), ("", 401), ("", "'down'"), ("", "{layers: []}")):
        assert node(DOORS_BUILT + shut % (search, answer, "#wall")) == [], (search, answer)


def test_a_recording_without_the_sheets_opens_the_earlier_page():
    """The captures in app/issues/fixtures hold no layers, so the new page has nothing of theirs to draw. The name of the
    capture goes along, and a page asked for by name stays."""
    play = "location.search = '%s'; ANSWERS = {'issues/fixtures/a-day': %s}; HISTORY[0] = '%s'; await fire('DOMContentLoaded'); out(GONE);"
    old, new = "{health: {node: 'Test node'}, issues: {issues: {}}}", "{health: {node: 'Test node'}, layers: {layers: []}, issues: {issues: {}}}"
    assert node(DOORS_BUILT + play % ("?fixture=a-day", old, "#wall")) == [["replace", "?fixture=a-day&layout=doors#wall"]]
    assert node(DOORS_BUILT + play % ("?fixture=a-day", old, "")) == [["replace", "?fixture=a-day&layout=doors#now"]]
    for search, answer in (("?layout=next&fixture=a-day", old), ("?fixture=a-day", new)):
        assert node(DOORS_BUILT + play % (search, answer, "#wall")) == [], (search, answer)


def test_the_earlier_page_is_given_the_address_it_knows():
    """An old address has another name here. When the earlier page has to open it after all, it gets the one it wrote."""
    play = "location.search = '%s'; ANSWERS = %s; HISTORY[0] = '%s'; await fire('DOMContentLoaded'); out(GONE);"
    old = "{'issues/fixtures/a-day': {health: {node: 'Test node'}, issues: {issues: {}}}}"
    shut = "{health: {node: 'Test node'}, layers: 404, issues: {issues: {}}}"
    assert node(DOORS_BUILT + play % ("?fixture=a-day", old, "#data/models")) == [["replace", "?fixture=a-day&layout=doors#data/models"]]
    assert node(DOORS_BUILT + play % ("", shut, "#data/d-things")) == [["replace", "?layout=doors#data/d-things"]]
    assert node(DOORS_BUILT + play % ("", shut, "#map/cell/small/12")) == [["replace", "?layout=doors#place"]]
    gone = node("""ANSWERS = {health: {}, layers: {layers: []}, issues: {issues: {}}}; HISTORY[0] = '#data/models'; await fire('DOMContentLoaded');
      NX.go('#data/calibrate'); out(GONE);""")
    assert gone == [["replace", "?layout=doors#data/models"], ["assign", "?layout=doors#data/calibrate"]], gone


def test_an_old_address_leaves_once_and_takes_the_recordings_name_along():
    """An address of the earlier page sends the reader there by itself. The answer that comes in later must not send them
    somewhere else on the way, and a recording goes on being played."""
    play = "location.search = '%s'; ANSWERS = %s; HISTORY[0] = '%s'; await fire('DOMContentLoaded'); out(GONE);"
    old = "{'issues/fixtures/a-day': {health: {node: 'Test node'}, issues: {issues: {}}}}"
    shut = "{health: {node: 'Test node'}, layers: 404, issues: {issues: {}}}"
    assert node(DOORS_BUILT + play % ("?fixture=a-day", old, "#data/report?m=pm25")) == [["replace", "?fixture=a-day&layout=doors#data/report?m=pm25"]]
    assert node(DOORS_BUILT + play % ("", shut, "#place/report")) == [["replace", "?layout=report#place"]]
    gone = node(DOORS_BUILT + "location.search = '?layout=next&fixture=a-day'; ANSWERS = " + old.replace("issues: {issues", "layers: {layers: []}, issues: {issues")
                + "; await fire('DOMContentLoaded'); NX.go('#data/report'); location.hash = '#place/report'; NX.go('#setup'); out(GONE);")
    assert gone == [["assign", "?fixture=a-day&layout=doors#data/report"], ["replace", "?fixture=a-day&layout=doors#place/report"], ["assign", "/?layout=setup"]], gone


def test_an_answer_that_comes_while_the_reader_leaves_does_not_send_them_elsewhere():
    """Following an old address, or a key that leads to one, while the node is still being asked. Coming back with the
    browser's back key, the page asks again and may send them on as before."""
    late = """let answer; location.search = '?fixture=a-day'; ANSWERS = {'issues/fixtures/a-day': () => new Promise(r => { answer = r; })};
      const rest = () => new Promise(r => setTimeout(r, 20)), old = {health: {node: 'Test node'}, issues: {issues: {}}};
      fire('DOMContentLoaded'); await rest(); %s; answer(old); await rest(); %s out(GONE);"""
    assert node(DOORS_BUILT + late % ("location.hash = '#data/report'", "")) == [["replace", "?fixture=a-day&layout=doors#data/report"]]
    assert node(DOORS_BUILT + late % ("NX.go('#data/report')", "")) == [["assign", "?fixture=a-day&layout=doors#data/report"]]
    back = "fire('pageshow', {persisted: true}); await rest(); answer(old); await rest();"
    assert node(DOORS_BUILT + late % ("NX.go('#data/report')", back)) == [["assign", "?fixture=a-day&layout=doors#data/report"], ["replace", "?fixture=a-day&layout=doors#now"]]


def test_a_page_that_stayed_open_after_a_link_goes_on_asking():
    """A link can hand over a file and leave the page where it is."""
    phase = node(DOORS_BUILT + "await fire('DOMContentLoaded'); NX.go('#data/report'); ANSWERS.layers = {layers: [], as_of: '2026-10-06T12:00:00Z'}; await NX.load(); out([NX.data.layers.as_of, NX.state.phase]); process.exit(0);")
    assert phase == ["2026-10-06T12:00:00Z", "ready"], phase


def test_the_workbench_opened_on_its_own_stays():
    text = (STATIC / "workbench-node.html").read_text()
    assert "location.replace" not in text and "location.assign" not in text, "it would send a person round in a circle"
    assert 'id="nodeback"' in text, "opened on its own it needs a way back"


DATA_NODE = """ANSWERS = {health: {node: 'Test node'}, layers: {layers: [], as_of: '2026-10-06T11:00:00Z', kind: 'home'},
  issues: {issues: {air: {name: {en: 'Air'}}}, metrics: {pm25: {unit: 'x', label: 'PM2.5'}}, stations: [{sensor_id: 's1', name: 'Kit', read: {pm25: {value: 9}}},
    {sensor_id: 'm1', name: 'Model', kind: 'model', read: {pm25: {value: 9}}}], stations_silent: {stations: []}},
  alerts: [], actions: [], observations: [], series: {buckets: []}};
const settle = async () => { for (let i = 0; i < 60; i++) await null; };
const seen = []; const read = () => document.getElementById('nx-data-in-read').innerHTML;
"""


def data(address, before=""):
    return node(DATA_NODE + before + f"""const at = []; for (const k of ['read', 'age']) document.getElementById('nx-data-' + k).scrollIntoView = () => at.push(k);
      HISTORY[0] = '{address}'; await fire('DOMContentLoaded'); await settle(); await new Promise(r => setTimeout(r, 20)); out([read(), at]);""",
                scripts=("next-core.js", "next-stack.js", "next-packs.js", "next-data.js"))


def test_a_sensor_that_is_gone_opens_data_and_says_so():
    page, at = data("#data/%3Cb%3Egone")
    assert "No source called &lt;b&gt;gone" in page and "<b>gone" not in page and at == ["read"], (page[:300], at)


def test_a_sensor_that_is_there_opens_who_sends_its_reading():
    page, at = data("#data/s1")
    assert 'data-kind="pm25" aria-pressed="true"' in page and "No source called" not in page and at == ["read"], (page[:300], at)
    page, at = data("#data/m1")
    assert at == ["age"], at


def test_a_model_that_only_the_observations_name_is_not_gone():
    row = "{sensor_id: 'm2', name: 'Model two', kind: 'model', ts: '2026-10-06T10:00:00Z', metric: 'pm25', value: 9}"
    page, at = data("#data/m2", f"ANSWERS.observations = async () => {{ await new Promise(r => setTimeout(r, 5)); return [{row}]; }};")
    assert "No source called" not in page and at == ["age"], (page[:300], at)
    # the node did not say, so the page does not say it is gone
    page, at = data("#data/m2", "ANSWERS.observations = 500;")
    assert "No source called" not in page and at == ["read"], (page[:300], at)


def test_a_packs_link_to_an_issue_is_not_a_sensor():
    page, at = data("#data/air")
    assert "No source called" not in page, page[:300]


def test_node_and_now_go_to_the_part():
    node_at = node("""ANSWERS = {health: {node: 'Test node'}, layers: {layers: [], as_of: '2026-10-06T11:00:00Z'}, issues: {issues: {}}};
      const at = []; for (const id of ['nx-node-around-card', 'nx-node-cells']) document.getElementById(id).scrollIntoView = () => at.push(id);
      HISTORY[0] = '#node/nodes'; await fire('DOMContentLoaded'); await new Promise(r => setTimeout(r, 20));
      location.hash = '#data/cells'; await new Promise(r => setTimeout(r, 20)); out(at);""", scripts=("next-core.js", "next-pile.js", "next-stack.js", "next-node.js"))
    assert node_at == ["nx-node-around-card", "nx-node-cells"], node_at


ONE_CELL = """{outside: {map: true, satellite: true, days: 30, seconds: 300}, home: 'c0', res: 8, held: 1, of: 7, km2: 0.7, community_ready: false, grown: [],
      cells: [{cell: 'c0', state: 'home', map: 'here', stays: 'The cell the node stands in cannot be released.',
        ring: ['c0', -21.494, 80.3, -21.497, 80.305, -21.503, 80.305, -21.506, 80.3, -21.503, 80.295, -21.497, 80.295]}]}"""
CELLS = """let answer; ANSWERS = {health: {node: 'Test node'}, layers: {layers: [], as_of: '2026-10-06T11:00:00Z'}, issues: {issues: {}},
      'place/cells': () => new Promise(r => { answer = r; })};
      const at = [], cells = document.getElementById('nx-node-cells'); cells.scrollIntoView = () => at.push(cells.innerHTML.includes('nx-c-cell'));
      const rest = () => new Promise(r => setTimeout(r, 20));
      HISTORY[0] = '#node/cells'; await fire('DOMContentLoaded'); await rest(); const before = at.length;
      answer(%s); await rest(); const then = [...at]; NX.load(); await rest(); answer(%s); await rest(); out([before, then, at.length]);"""


def test_cells_are_in_place_before_the_page_goes_to_them():
    """The cells are asked for on their own. Going there before they are drawn leaves the reader above them."""
    seen = node(CELLS % (ONE_CELL, ONE_CELL), scripts=("next-core.js", "next-pile.js", "next-stack.js", "next-node.js", "next-cells.js"))
    assert seen == [0, [True], 1], seen


def test_cells_that_did_not_come_do_not_move_the_page_later():
    """The page goes to where they belong and stays. The next answer can be minutes away, with the reader somewhere else."""
    seen = node(CELLS % ("null", ONE_CELL), scripts=("next-core.js", "next-pile.js", "next-stack.js", "next-node.js", "next-cells.js"))
    assert seen == [0, [False], 1], seen


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("old addresses: ok")
