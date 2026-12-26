#!/usr/bin/env python3
"""The doors of the page at /?layout=next: which one an address opens, what happens at a door that is not built yet, the
back key, the one sentence for what a node lacks, and that every file of the page is served and read."""
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("DATABASE_URL", "postgresql://test@127.0.0.1:1/test")     # no database is read here
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
STATIC = ROOT / "app" / "static"
HTML = (STATIC / "next.html").read_text()
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

# Each test registers the doors it needs. `LOG` is what each of them was told, in order.
SETUP = """
const LOG = [], WORDS = ['now', 'place', 'map', 'node', 'data', 'wall'];
ANSWERS = {health: {node: 'Test node', locale: 'en'}, layers: {layers: [], as_of: '2026-10-06T11:00:00Z'}, issues: {issues: []}};
const links = Object.fromEntries(WORDS.map(w => { const a = new El(); a.dataset.door = w; a.attrs.href = '/#' + w; return [w, a]; }));
LISTS['[data-door]'] = Object.values(links);
const heads = {}; for (const w of WORDS) { heads[w] = new El(); document.getElementById('nx-' + w).querySelector = s => (s === 'h1' ? heads[w] : null); }
const build = (...names) => names.forEach(n => NX.door(n, {title: n, open: (el, rest) => LOG.push([n, 'open', rest]), close: () => LOG.push([n, 'close']), draw: () => LOG.push([n, 'draw'])}));
const shown = () => WORDS.filter(w => !document.getElementById('nx-' + w).hidden);
const wake = () => fire('DOMContentLoaded');
const out = v => console.log(JSON.stringify(v));
"""


def node(steps):
    prog = STUB + "\nuse('next-core.js');\n(async () => {" + SETUP + steps + "})().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_address_opens_door():
    log, seen, gone = node("""build('place', 'data'); HISTORY[0] = '#place/cell/12'; await wake();
      const a = shown(); location.hash = '#data'; out([LOG.filter(x => x[1] !== 'draw'), [a, shown()], GONE]);""")
    assert log == [["place", "open", ["cell", "12"]], ["place", "close"], ["data", "open", []]], log
    assert seen == [["place"], ["data"]] and gone == [], (seen, gone)


def test_rest_alone_opens_again_without_closing():
    log, focused = node("""build('place'); HISTORY[0] = '#place'; await wake(); LOG.length = 0; location.hash = '#place/cell/12'; location.hash = '#place/cell/12';
      out([LOG, heads.place.focused || 0]);""")
    assert log == [["place", "open", ["cell", "12"]], ["place", "draw"]] and focused == 0, (log, focused)


def test_the_open_door_alone_draws():
    log = node("""build('place', 'data'); HISTORY[0] = '#place'; await wake(); LOG.length = 0; await NX.load(); out(LOG);""")
    assert log == [["place", "draw"]], log


def test_nothing_is_drawn_before_the_node_answered():
    log, seen = node("""build('place'); ANSWERS.layers = 'down'; HISTORY[0] = '#place'; await wake(); out([LOG, shown()]);""")
    assert log == [["place", "open", []]] and seen == [], (log, seen)


def test_unbuilt_door_goes_to_todays_page():
    for word, to in (("place", "/?layout=doors#place"), ("map", "/?layout=doors#place"), ("node", "/?layout=doors#node"), ("data", "/?layout=doors#data"), ("wall", "/?layout=doors#wall")):
        typed, sent, seen, last = node(f"""await wake(); location.hash = '#{word}'; const a = GONE.splice(0); const n = HISTORY.length;
          NX.go('{word}'); out([a, GONE, shown(), HISTORY.length - n]);""")
        assert typed == [["replace", to]] and sent == [["assign", to]], (word, typed, sent)
        assert seen == ["now"] and last == 0, (word, seen, last)


def test_an_unbuilt_door_keeps_the_rest_of_the_address():
    typed, first, sent = node("""HISTORY[0] = '#place/report'; await wake(); const first = GONE.splice(0); location.hash = '#data/7';
      const typed = GONE.splice(0); NX.go('data/7'); NX.go('map/satellite'); out([typed, first, GONE]);""")
    assert first == [["replace", "/?layout=doors#place/report"]] and typed == [["replace", "/?layout=doors#data/7"]], (first, typed)
    assert sent == [["assign", "/?layout=doors#data/7"], ["assign", "/?layout=doors#place"]], sent


def test_a_tab_that_fails_does_not_stop_the_page():
    calls, seen, told = node("""const told = []; console.error = e => told.push(String(e.message || e));
      const bad = () => { throw new Error('a tab broke'); }; NX.door('place', {title: 'place', open: bad, draw: bad, close: bad});
      HISTORY[0] = '#place'; await wake(); const phase = NX.state.phase; location.hash = '#now'; out([phase, shown(), told]);""")
    assert calls == "ready" and seen == ["now"], (calls, seen)
    assert told and set(told) == {"a tab broke"}, told


def test_the_core_learns_by_itself_whether_a_model_is_set_up():
    for answer, lacks in (("{model: 'x'}", False), ("404", True), ("'down'", False)):
        said, drawn = node(f"""build('place'); ANSWERS['ask/status'] = {answer}; HISTORY[0] = '#place'; await wake();
          out([NX.need(['model']), LOG.filter(x => x[1] === 'draw').length]);""")
        assert bool(said) is lacks, (answer, said)
        assert drawn >= 1, "the open door is drawn again once the answer is in"


def test_unknown_word_opens_now():
    seen, gone = node("""build('place'); HISTORY[0] = '#place'; await wake(); const all = [];
      for (const w of ['#garden', '#%', '#constructor', '#/place', '']) { location.hash = '#place'; location.hash = w; all.push(shown()); } out([all, GONE]);""")
    assert seen == [["now"]] * 5 and gone == [], (seen, gone)


def test_back_key():
    seen, marked, titles, focused = node("""build('place', 'node', 'data'); await wake(); const say = () => [shown(), WORDS.filter(w => links[w].attrs['aria-current']), document.title], all = [];
      NX.go('place'); all.push(say()); NX.go('node'); all.push(say()); NX.go('data'); all.push(say()); back(); all.push(say()); back(); all.push(say());
      out([all.map(x => x[0]), all.map(x => x[1]), all.map(x => x[2]), [heads.now.focused || 0, heads.place.focused, heads.node.focused, heads.data.focused]]);""")
    way = ["place", "node", "data", "node", "place"]
    assert seen == [[w] for w in way] == marked, (seen, marked)
    assert titles == [f"Test node · {w}" for w in way], titles
    assert focused == [0, 2, 2, 1], f"the heading takes the focus when a person opens it, not when the page loads: {focused}"


def test_every_door_titles_the_browser_tab_with_its_own_word():
    said = dict(re.findall(r"NX\.door\('(\w+)',\s*\{\s*title: '([^']*)'", "".join(f.read_text() for f in (ROOT / "app/static").glob("next-*.js"))))
    assert said == {w: w for w in ("now", "place", "map", "node", "data", "wall")}, said


def test_a_door_opens_at_its_top():
    tops = node("""build('place'); const tops = []; globalThis.scrollTo = (x, y) => { tops.push([x, y]); }; await wake();
      const before = tops.length; NX.go('place'); out([before, tops]);""")
    assert tops == [0, [[0, 0]]], f"a door a person opens starts at its top, and loading the page moves nothing: {tops}"


def test_a_part_of_the_page_keeps_its_door():
    seen, gone, moved = node("""build('place'); const part = document.getElementById('nx-next'), now = document.getElementById('nx-now'); now.id = 'nx-now'; part.closest = () => now;
      let moved = 0; part.scrollIntoView = () => { moved++; }; HISTORY[0] = '#place'; await wake(); const all = [];
      location.hash = '#nx-main'; all.push(shown()); location.hash = '#nx-next'; all.push(shown()); location.hash = '#nx-main'; all.push(shown()); out([all, GONE, moved]);""")
    assert seen == [["place"], ["now"], ["now"]] and gone == [] and moved == 1, (seen, gone, moved)


def test_links_and_the_line_follow_what_is_built():
    href, old = node("""build('place'); await wake(); out([Object.fromEntries(WORDS.map(w => [w, links[w].attrs.href])), document.getElementById('nx-old').textContent]);""")
    assert href == {"now": "#now", "place": "#place", "map": "/#map", "node": "/#node", "data": "/#data", "wall": "/#wall"}, href
    assert old == "Map, Node, Data and Wall open today's page.", old
    one, none = node("""build('place', 'map', 'node', 'data'); await wake(); const old = document.getElementById('nx-old'), a = old.textContent; build('wall'); await wake(); out([a, old.hidden]);""")
    assert one == "Wall opens today's page." and none is True, (one, none)


def test_need_says_one_sentence():
    said = node("""ANSWERS['ask/status'] = 'down'; await wake(); const all = {}; for (const w of ['map', 'satellite', 'sensor', 'model']) { const unknown = NX.need([w]); NX.state.has[w] = false; all[w] = [unknown, NX.need([w])]; NX.state.has[w] = true; all[w].push(NX.need([w])); }
      NX.state.viewOnly = false; const may = NX.need(['token']); NX.state.viewOnly = true; all.token = ['', NX.need(['token']), may]; NX.state.has.map = false; all.first = ['', NX.need(['model', 'map', 'token']), NX.need([])]; out(all);""")
    for word, (unknown, lacks, has) in said.items():
        assert unknown == has == "", f"{word}: said to be missing when the node has it, or has not said"
        assert re.fullmatch(r"[A-Z][^<>{}]+\.", lacks) and not re.search(r"null|undefined|NaN", lacks), (word, lacks)
    assert said["first"][1] == said["map"][1], "it says one sentence, the first that is missing"
    assert len({v[1] for k, v in said.items() if k != "first"}) == 5, said


def test_every_file_registered():
    import main
    from fastapi.testclient import TestClient
    c = TestClient(main.app)
    files = sorted(f.name for f in STATIC.glob("next*") if f.suffix in (".js", ".css"))
    assert {f"next-{w}.{e}" for w in ("ahead", "place", "map", "notes", "node", "cells", "data", "wall") for e in ("js", "css")} <= set(files), files
    for name in files:
        assert name in main.COMPANIONS and c.get(f"/static/{name}").status_code == 200, f"{name} is not served"
        assert f'"static/{name}"' in HTML, f"next.html does not read {name}"
    sections = re.findall(r'<section class="nx-door[^"]*" id="nx-(\w+)"[^>]*\shidden>', HTML)
    assert sections == ["now", "place", "map", "node", "data", "wall", "p"], sections     # the last is a household's own page, outside the bar's six


for name, test in list(globals().items()):
    if name.startswith("test_"):
        test()
        print("  ·", name[5:].replace("_", " "))
print("next doors: PASS")
