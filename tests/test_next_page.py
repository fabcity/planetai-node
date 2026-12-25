#!/usr/bin/env python3
"""The page at /?layout=next: what the node serves at that address and what it still serves at the others, and the
page's own functions, run in node. The numbers and the words are the node's; these tests hand the page answers and
read what it does with them. The drawing itself is checked in a browser, tools/next_check.mjs."""
import json
import os
import pathlib
import re
import subprocess
import sys
from datetime import datetime

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("DATABASE_URL", "postgresql://test@127.0.0.1:1/test")     # no database is read here
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
STATIC = ROOT / "app" / "static"
HTML = (STATIC / "next.html").read_text()
STUB = (ROOT / "tests" / "nx_stub.js").read_text()


def node(steps, *files, tz=None, before=""):
    """Run `steps` after the stub and the page's scripts. The last line it prints is JSON."""
    prog = STUB + before + "\nuse(" + ", ".join(json.dumps(f) for f in files or ("next-core.js",)) + ");\n(async () => {" + steps + "})().catch(e => { console.error(e); process.exit(1); });"
    env = {**os.environ, **({"TZ": tz} if tz else {})}
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, env=env, check=False)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


# --- what the node answers at each address -----------------------------------------------------------------------
import main                                                                      # noqa: E402
from fastapi.testclient import TestClient                                        # noqa: E402

c = TestClient(main.app)
assert c.get("/", params={"layout": "next"}).text == HTML, "/?layout=next does not answer the new page"
for q, f in (({}, "doors.html"), ({"layout": "doors"}, "doors.html"), ({"layout": "classic"}, "index.html"),
             ({"layout": "mobile"}, "mobile.html"), ({"layout": "nxt"}, "doors.html")):
    assert c.get("/", params=q).text == (STATIC / f).read_text(), f"{q or '/'} does not answer {f} as it did"
print("  · /?layout=next answers the new page, and every other address the page it had")

refs = sorted(set(re.findall(r'(?:src|href)="static/([^"#?]+)', HTML)))
assert {"tokens.css", "planetai-theme.css", "next.css", "next-core.js"} <= set(refs), refs
for name in refs + sorted(f.name for f in STATIC.glob("next-*.js")) + ["learn.json"]:
    r = c.get(f"/static/{name}")
    assert r.status_code == 200, f"/static/{name} answers {r.status_code}"
    want = {"js": "javascript", "css": "css", "json": "json"}[name.rsplit(".", 1)[-1]]
    assert want in r.headers["content-type"], (name, r.headers["content-type"])
print(f"  · the node serves every file of the page ({len(refs)})")

shown = re.sub(r"<!--.*?-->|<head>.*?</head>|<[^>]+>", " ", HTML, flags=re.S)
assert not re.search(r"\d", shown), f"next.html carries a figure of its own: {re.search(r'.{0,30}[0-9].{0,30}', shown, re.S).group()!r}"
assert "planetai_layout" not in HTML + "".join(f.read_text() for f in STATIC.glob("next-*.js")), "the new page rewrites which page this browser opens"
print("  · the frame carries no figure, and the page leaves the browser's own choice of page alone")

nav = re.search(r'<nav[^>]*id="nx-doors".*?</nav>', HTML, re.S).group()
doors = re.findall(r'<a [^>]*href="([^"]+)"[^>]*>([^<]+)</a>', nav)
assert doors == [("/?layout=next", "now"), ("/#place", "place"), ("/#place", "map"), ("/#node", "node"), ("/#data", "data"), ("/#wall", "wall")], doors
assert nav.count("aria-current") == 1 and "aria-current" in nav.split("</a>")[0], "the open door is not the marked one"
assert re.search(r"(?i)open today.s page", shown), "nothing says where the other five doors go"
print("  · six doors: Now is this page, the other five open today's page and one line says so")

# --- the node's hour, whatever hour this machine keeps -----------------------------------------------------------
hours = """NX.data.health = {tz: 'Asia/Makassar', locale: 'en'};
console.log(JSON.stringify([NX.time('2026-10-06T11:22:40Z'), NX.time('2026-10-06T11:22:40+00:00'), NX.time('2026-10-06T19:22:40+08:00'), NX.day('2026-10-06T20:30:00Z'), NX.time(null), NX.time('soon')]))"""
for tz in ("America/New_York", "Asia/Makassar", "Pacific/Auckland"):
    assert node(hours, tz=tz) == ["19:22", "19:22", "19:22", "Wed 7 Oct", "", ""], (tz, node(hours, tz=tz))
assert node("console.log(JSON.stringify(NX.time('2026-10-06T19:22:40+08:00')))", tz="America/New_York") == "19:22", "without a zone the reading keeps its own clock"
print("  · a time is the node's, on a machine in New York or Auckland")

# --- the node's words and its figures -----------------------------------------------------------------------------
assert node("""const t = {en: 'Heat', id: 'Panas', es: 'Calor'}, out = [];
for (const l of ['en', 'id', 'es', 'pt']) { NX.data.health = {locale: l}; out.push(NX.say(t)); }
out.push(NX.say({id: 'Panas'}), NX.say('plain'), NX.say(null), NX.say({}));
console.log(JSON.stringify(out))""") == ["Heat", "Panas", "Calor", "Heat", "Panas", "plain", "", ""]
assert node("""console.log(JSON.stringify([[31.22521, 1], [7.794444, 0], [-0.04, 0], [1234567.891, 2], [0, 0], [null, 1], [1.7, null]].map(([v, d]) => NX.num(v, d))))""") \
    == ["31.2", "8", "0", "1,234,567.89", "0", "", "1.7"], "a figure is not printed at the node's decimals"
assert node("console.log(JSON.stringify(NX.esc(`<b title=\"x\">a & 'b'</b>`)))") == "&lt;b title=&quot;x&quot;&gt;a &amp; &#39;b&#39;&lt;/b&gt;"
print("  · the node's three languages, its decimals, and markup in a name printed as text")

# --- asking the node ------------------------------------------------------------------------------------------------
NODE = """ANSWERS = {health: {node: 'north-node', city: 'bali', tz: 'Asia/Makassar', locale: 'en'}, layers: {schema: 'layers-v0', kind: 'home', as_of: '2026-10-06T11:22:40Z', layers: [{key: 'a', time: {at: '2026-10-06T11:19:33Z'}}, {key: 'b', time: {at: '2026-10-06T09:00:00Z'}}, {key: 'c', time: {at: null}}, {key: 'd', time: {at: '2026-10-07T00:00:00Z'}}, {key: 'e'}]}, issues: {headline: null, issues: {}, as_of: '2026-10-06T11:22:40Z'}, alerts: [], actions: []};
"""
r = node(NODE + """let n = 0; NX.on('data', () => n++);
await Promise.all([NX.load(), NX.load(), NX.load()]); const one = ['layers', 'issues', 'alerts', 'actions'].map(asked);
await NX.load(); console.log(JSON.stringify({one, two: asked('layers'), n, phase: NX.state.phase, view: NX.state.viewOnly, newest: NX.newest(), keys: Object.keys(NX.data).sort()}))""")
assert r["one"] == [1, 1, 0, 0], f"asked at the same moment three times, or asked for what a screen without a token is refused: {r['one']}"
assert r["two"] == 2 and r["n"] == 2 and r["phase"] == "ready" and r["view"] is True, r
assert r["newest"] == "2026-10-06T11:19:33Z", "the bar's hour is not the newest reading's"
assert r["keys"] == ["actions", "alerts", "health", "issues", "layers"], r["keys"]
print("  · three loads at the same moment ask once, and a screen without a token asks for no alert")

for name in ("planetai_admin", "planetai_act"):
    r = node(NODE + f"STORE.{name} = 'abc'; await NX.load(); console.log(JSON.stringify([asked('alerts'), asked('actions'), CALLS.filter(c => c[0] !== 'reload').map(c => (c[1].headers || {{}}).authorization), NX.state.viewOnly]))")
    assert r[0] == r[1] == 1 and set(r[2]) == {"Bearer abc"} and r[3] is False, (name, r)
r = node(NODE + "STORE.planetai_act = 'abc'; ANSWERS.alerts = 403; ANSWERS.actions = 'down'; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.data.alerts, NX.data.actions]))")
assert r == ["ready", None, None], f"a refused alert takes the whole page down: {r}"
print("  · today's page's token is sent as it is there, and an alert the node refuses leaves the readings up")

# --- five states, each with its sentence -----------------------------------------------------------------------------
said = {}
said["loading"] = node("console.log(JSON.stringify([NX.state.phase, NX.sentence()]))")
r = node(NODE + "await NX.load(); const L = NX.data.layers; ANSWERS = {'*': 'down'}; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence(), NX.data.layers === L]))")
assert r[2] is True and "19:19" in r[1], f"a node that stops answering loses its last figures, or their hour: {r}"
said["silent"] = r[:2]
r = node("ANSWERS = {'*': 'down'}; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence()]))")
assert r[0] == "silent" and "network" in r[1], r
said["refused"] = node(NODE + "ANSWERS.layers = 403; ANSWERS.issues = 403; ANSWERS.detail = 'this node is set to SHARE_LEVEL=off'; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence(), NX.state.why]))")
assert "north-node" in said["refused"][1] and "SHARE_LEVEL=off" in said["refused"][2], said["refused"]
r = node(NODE + "location.search = '?layout=next&fixture=a-day'; ANSWERS = {'issues/fixtures/a-day': {as_of: '2026-10-06T11:22:40Z', health: ANSWERS.health, layers: ANSWERS.layers, issues: ANSWERS.issues, alerts: [], actions: []}}; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence(), CALLS.map(c => c[0]), NX.state.viewOnly]))")
assert r[2] == ["issues/fixtures/a-day"] and r[3] is True and "6 Oct" in r[1], f"a recording asks the node for something live, or does not say its day: {r}"
said["recording"] = r[:2]
said["view only"] = node(NODE + "await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence()]))")
r = node(NODE + "STORE.planetai_act = 'abc'; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence()]))")
assert r == ["ready", ""], f"a screen with nothing to say says something: {r}"
assert [said[k][0] for k in said] == ["loading", "silent", "refused", "recording", "ready"], said
assert all(s[1].strip() for s in said.values()) and len({s[1] for s in said.values()}) == 5, said
r = node(NODE + "await NX.load(); ANSWERS.layers = 500; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence(), NX.data.layers !== null]))")
assert r[0] == "silent" and "did not answer" not in r[1] and r[2], f"a node that answers with a fault is said to be away: {r}"
r = node(NODE + "ANSWERS.layers = 401; await NX.load(); const a = NX.state.phase; ANSWERS.layers = {schema: 'layers-v0', kind: 'home', layers: []}; await NX.load(); console.log(JSON.stringify([a, NX.state.phase, NX.state.why]))")
assert r == ["refused", "ready", ""], f"a node that opens again is still refused: {r}"
print("  · loading, silent, refused, a recording, view only: five states and five sentences")

# --- when it asks ----------------------------------------------------------------------------------------------------
r = node(NODE + """await fire('DOMContentLoaded'); const t = [...TIMERS.values()].map(x => x.ms), a = asked('layers');
document.hidden = true; await fire('visibilitychange'); const off = TIMERS.size, b = asked('layers');
document.hidden = false; await fire('visibilitychange'); await NX.load(); console.log(JSON.stringify([t, a, off, b, TIMERS.size, asked('layers') > b]))""")
assert r == [[300000], 1, 0, 1, 1, True], f"every five minutes, never while hidden, and again when it comes back: {r}"
print("  · it asks every five minutes, stops while nobody looks and asks when they come back")

theme = "console.log(JSON.stringify([document.documentElement.dataset.theme, STORE.planetai_theme ?? null]))"
assert node(theme) == ["dark", None], "a screen nobody chose for is dark, and nothing is written down for it"
assert node(theme, before="STORE.planetai_theme = 'light';") == ["light", "light"]
assert node("NX.theme('light'); NX.theme('dark');" + theme) == ["dark", "dark"], "the choice is not kept where today's page keeps it"
print("  · paper or dark is the reader's last choice, dark until they choose")

# --- a recording, from the node itself ----------------------------------------------------------------------------------
from issues import api                                                           # noqa: E402

snap = api.fixture("node1-2026-10-06-figures")
assert snap["layers"]["schema"] == "layers-v0" and snap["layers"]["kind"] == "home" and len(snap["layers"]["layers"]) > 5, "a recording has no layers"
assert datetime.fromisoformat(snap["layers"]["as_of"]) == datetime.fromisoformat(snap["as_of"]), "a recording's layers are read at another hour"
live = {x["key"] for x in snap["layers"]["layers"] if x["state"] != "absent"}
assert live, "every layer of a recording is absent"
print(f"  · the node's own recording comes with its layers, {len(live)} of them with a figure")

# --- a question, and the words of the page ------------------------------------------------------------------------------
r = node("""const a = NX.events('event: token\\ndata: "Hel"\\n\\nevent: token\\ndata: "lo"\\n\\nevent: err'), b = NX.events('');
console.log(JSON.stringify([a, b]))""")
assert r == [{"done": [{"event": "token", "data": "Hel"}, {"event": "token", "data": "lo"}], "rest": "event: err"}, {"done": [], "rest": ""}], r
r = node("""ANSWERS = {'docs/search': [{page: 'wiki/air.md', anchor: 'the-line', title: '<b>Air</b>', snippet: 'A line.'}]}; NX.data.health = {docs: 'https://docs.example/'};
console.log(JSON.stringify([await NX.docs('is my air ok? & more'), CALLS[0][2]]))""")
assert 'href="https://docs.example/wiki/air/#the-line"' in r[0] and "&lt;b&gt;Air" in r[0] and r[1].endswith("is%20my%20air%20ok%3F%20%26%20more"), r
assert node("ANSWERS = {'docs/search': []}; console.log(JSON.stringify(await NX.docs('zzz')))").count("<a") == 0
print("  · a question is answered from the node's model or its docs, with markup as text")

# --- the stack: a sheet and a key for each layer ------------------------------------------------------------------------
STACK = """const EL = new El(), PRESSED = []; NX.on('layer', k => PRESSED.push(k)); NX.data.health = {locale: 'en'};
const press = d => EL.on.click[0]({target: {closest: () => (d ? {dataset: d} : null)}});
const L = (key, more, o = {}) => ({key, name: {en: key}, colour: 'air', more, state: 'live', reason: null, lines: [], issue: null,
  figure: {value: 7.7944, unit: 'ppm', dp: 1, model: false, label: {en: 'house'}}, drawing: {kind: 'hexagons', href: null},
  time: {this_hour: false, word: {en: 'the year 2025'}}, ...o});
const rows = () => EL.innerHTML.split('<li ').slice(1);
"""


def stack(steps):
    return node(STACK + steps, "next-core.js", "next-stack.js")


r = stack("""NX.data.issues = {issues: {}, events: {open: []}}; const S = """ + json.dumps(snap["layers"]["layers"]) + """;
NXStack.draw(EL, S, null); console.log(JSON.stringify([rows().length, rows().map(x => [...x.matchAll(/data-layer="([^"]+)"/g)].map(m => m[1]))]))""")
want = [x["key"] for x in snap["layers"]["layers"] if not x["more"]]
assert r[1][:len(want)] == [[k, k] for k in want], ("a layer has not one sheet and one key, in the node's order", r)
r = stack("NXStack.draw(EL, [L('one', false), L('two', true), L('three', false), L('four', true)], null); const a = rows();"
          "press({more: ''}); const b = rows(); press({more: ''}); console.log(JSON.stringify([a, b, rows().length]))")
assert len(r[0]) == 3 and 'data-more' in r[0][2] and "two" in r[0][2] and "four" in r[0][2] and 'aria-expanded="false"' in r[0][2], r[0]
assert len(r[1]) == 5 and 'aria-expanded="true"' in r[1][2] and 'data-layer="two"' in r[1][3] and 'data-layer="four"' in r[1][4] and r[2] == 3, "the sheet called more does not open its list"
print("  · one sheet and one key for each layer, in the node's order, and the rest behind one sheet that opens")

r = stack("""const out = l => { NXStack.draw(EL, [l], null); return EL.innerHTML; }, text = h => h.replace(/<svg[\\s\\S]*?<\\/svg>/g, '').replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ');
console.log(JSON.stringify([text(out(L('one', false))), text(out(L('one', false, {time: {this_hour: true, word: {en: 'today'}}}))),
  text(out(L('one', false, {state: 'partial', figure: {value: 1.2, unit: '%', dp: 0, model: true, label: null}}))),
  text(out(L('gone', false, {state: 'absent', figure: null, reason: {en: 'Nobody has sent a reading.'}, time: {word: null}}))),
  out(L('one', false, {name: {en: '<b>x</b>'}, figure: {value: 1, unit: '<i>', dp: 0, label: {en: '<s>'}}}))]))""")
assert all(w in r[0] for w in ("one", "7.8", "ppm", "live", "the year 2025", "house")) and "this hour" not in r[0], r[0]
assert "this hour" in r[1] and "a model" in r[2], r
assert "Nobody has sent a reading." in r[3] and "not read" in r[3] and not re.search(r"\d", r[3]) and "null" not in r[3] and "undefined" not in r[3], r[3]
assert "<b>x" not in r[4] and "&lt;b&gt;x&lt;/b&gt;" in r[4] and "<i>" not in r[4] and "<s>" not in r[4], "markup in a name is markup on the page"
print("  · a key says the name, the figure, the state in a word and the time; an absent layer says why")

r = stack("""console.log(JSON.stringify(['streams', 'hexagons', 'outlines', 'contours', 'picture', 'rings', 'spiral', undefined].map(kind => {
  NXStack.draw(EL, [L('one', false, {drawing: {kind, href: null}})], null); return [/data-kind="(\\w+)"/.exec(EL.innerHTML)[1], (EL.innerHTML.match(/class="nx-hex"/g) || []).length]; })))""")
assert r == [[k, 1] for k in ("streams", "hexagons", "outlines", "contours", "picture", "rings", "hexagons", "hexagons")], r
r = stack("""NX.data.issues = {issues: {k: {stack: {room: {value: 1}, yard: null, ring: {value: 2}, region: null}}}};
NXStack.draw(EL, [L('one', false, {issue: 'k'}), L('two', false, {figure: null, state: 'absent'})], 'one'); const x = rows();
console.log(JSON.stringify([[...x[0].matchAll(/data-distance="(\\w+)"/g)].map(m => m[1]), x[1].includes('nx-hex'), x.map(h => /aria-pressed="(\\w+)"/.exec(h)[1])]))""")
assert r == [["ring", "room"], False, ["true", "false"]], ("a sheet draws a distance nobody measured, or the open layer is not the pressed one", r)
print("  · six kinds of drawing, hexagons for one it does not know, and a hexagon only where there is a figure")

r = stack("""NXStack.draw(EL, [L('one', false), L('two', false)], null); press({layer: 'two'}); press(null);
NXStack.draw(EL, [L('one', false), L('two', false)], 'two'); press({layer: 'one'}); console.log(JSON.stringify([PRESSED, EL.on.click.length]))""")
assert r == [["two", "one"], 1], ("a press opens nothing, or opens twice after a redraw", r)
r = stack("""const ask = (asking, open) => { NX.data.issues = {issues: {k: {stack: {}, asking}}, events: {open}}; NXStack.draw(EL, [L('one', false, {issue: 'k'})], null); return (/data-ask="(\\w+)"/.exec(EL.innerHTML) || [])[1] || ''; };
console.log(JSON.stringify([ask([{event_id: 1}], [{id: 1, issue: 'k', answer: null}]), ask([], [{id: 1, issue: 'k', answer: {stage: 'acted'}}]), ask([], [])]))""")
assert r == ["open", "answered", ""], r
print("  · a press names the layer once, and a key says when an ask waits")

print("next page: PASS")
