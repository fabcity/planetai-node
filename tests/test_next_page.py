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
IDS = re.findall(r'\sid="([^"]+)"', HTML)
# the stand-in page below keeps one element for each id, so it cannot see the browser take the first of two
assert len(IDS) == len(set(IDS)), f"an id is in the page twice: {sorted({i for i in IDS if IDS.count(i) > 1})}"
STUB = (ROOT / "tests" / "nx_stub.js").read_text()


def node(steps, *files, tz=None, before=""):
    """Run `steps` after the stub and the page's scripts. The last line it prints is JSON."""
    prog = STUB + before + "\nuse(" + ", ".join(json.dumps(f) for f in files or ("next-core.js",)) + ");\n(async () => {" + steps + "})().catch(e => { console.error(e); process.exit(1); });"
    env = {**os.environ, **({"TZ": tz} if tz else {})}
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, env=env, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


# --- what the node answers at each address -----------------------------------------------------------------------
import main                                                                      # noqa: E402
from fastapi.testclient import TestClient                                        # noqa: E402

from issues.schema import DISTANCES                                              # noqa: E402

c = TestClient(main.app)
assert c.get("/", params={"layout": "next"}).text == HTML, "/?layout=next does not answer the new page"
for q, f in (({}, "next.html"), ({"layout": "doors"}, "doors.html"), ({"layout": "classic"}, "index.html"),
             ({"layout": "mobile"}, "mobile.html"), ({"layout": "nxt"}, "next.html")):
    assert c.get("/", params=q).text == (STATIC / f).read_text(), f"{q or '/'} does not answer {f}"
print("  · the plain address and /?layout=next answer the new page, and each named layout its own")

refs = sorted(set(re.findall(r'(?:src|href)="static/([^"#?]+)', HTML)))
assert {"tokens.css", "planetai-theme.css", "next.css", "next-core.js"} <= set(refs), refs
for name in refs + sorted(f.name for f in STATIC.glob("next-*.js")) + ["learn.json"]:
    r = c.get(f"/static/{name}")
    assert r.status_code == 200, f"/static/{name} answers {r.status_code}"
    want = {"js": "javascript", "css": "css", "json": "json"}[name.rsplit(".", 1)[-1]]
    assert want in r.headers["content-type"], (name, r.headers["content-type"])
print(f"  · the node serves every file of the page ({len(refs)})")

# one bar: the new page, Set up and the report carry the same lines, and only the door the reader stands in is marked differently
def bar(name):
    found = re.search(r"<!-- bar: .*?-->\n(.*?)<!-- /bar -->", (STATIC / name).read_text(), re.S)
    assert found, f"{name} has no bar"
    return re.sub(r'\s*aria-current="[a-z]+"', "", found.group(1))
for name in ("setup.html", "report.html"):
    assert bar(name) == bar("next.html"), f"the bar of {name} is not the bar of next.html"
for key in re.findall(r'<(?:a|button)[^>]*class="[^"]*nx-sign[^"]*".*?</(?:a|button)>', bar("next.html"), re.S):
    assert re.sub(r"<svg.*?</svg>|<[^>]+>|\s", "", key, flags=re.S), f"a key drawn as an icon has no name: {key[:90]}"
print("  · one bar on the new page, Set up and the report, and every icon in it has a name")

# The sheets of the loading drawing carry single characters, which a screen reader does not read and no one can take for a reading.
PAGE = re.sub(r'(<div class="nx-load-s wait"><svg.*?</svg>)((?:<i>[0-9a-f]</i>){8})(</div>)', r"\1\3", HTML)
assert "<i>" not in PAGE and 'id="nx-load" aria-hidden="true"' in PAGE, "a character stands outside the sheets of the loading drawing"
shown = re.sub(r"<!--.*?-->|<head>.*?</head>|<span class=.nx-ix.*?</span>|<[^>]+>", " ", PAGE, flags=re.S)
assert not re.search(r"\d", shown), f"next.html carries a figure of its own: {re.search(r'.{0,30}[0-9].{0,30}', shown, re.S).group()!r}"
CSS = "\n".join(f.read_text() for f in sorted(STATIC.glob("next*.css")))
screen = "".join(re.findall(r"^\[data-theme=\"dark\"\], \.nx-screen \{(.*?)^\}", CSS, re.S | re.M))      # the bar has its own, next.css the page's
assert "--satellite-only: #FF931E;" in screen, "on paper, the satellite is drawn on a dark screen in the orange meant for paper"
drawn = "".join(p.read_text() for p in sorted(STATIC.glob("next-*.js")))
worn = {c for said in re.findall(r'class="([^"]*)"', HTML + drawn) for c in re.findall(r"(?<![\w${.-])nx-[\w-]+", re.sub(r"\$\{[^}]*\}", " ", said))}
worn |= set(re.findall(r"spot\('(nx-[\w-]+)'", drawn))
bare = sorted(c for c in worn if not re.search(rf"\.{c}(?![\w-])", CSS))
assert not bare, f"printed with no rule of their own: {bare}"
told = set(re.findall(r'data-distance="(\w+)"', CSS))
assert told and told <= set(DISTANCES), f"next.css draws a distance the node does not send: {sorted(told - set(DISTANCES))}"
early = [s for s in re.findall(r"<script[^>]*>", HTML[:HTML.index("<body")]) if " defer" not in s and " async" not in s]
assert not early, f"read before the page is there, and it asks for elements as it is read: {early}"
FIRST = (STATIC / "next-first.js").read_text()
assert HTML.index("next-first.js") < HTML.index('rel="stylesheet"') and not re.search(r"querySelector|getElement|NX\b|fetch", FIRST) and len(FIRST) < 500, "the one script that may run before the page is there does more than set paper or dark"
assert "planetai_layout" not in HTML + "".join(f.read_text() for f in STATIC.glob("next-*.js")), "the new page rewrites which page this browser opens"
print("  · the frame carries no figure, and the page leaves the browser's own choice of page alone")

nav = re.search(r'<nav[^>]*id="nx-doors".*?</nav>', HTML, re.S).group()
doors = re.findall(r'<a [^>]*href="([^"]+)"[^>]*>([^<]+)</a>', nav)
assert doors == [(f"?layout=next#{d}", d) for d in ("now", "map", "place", "data", "node")], doors
assert re.search(r'<a class="nx-tool nx-sign" data-door="wall" href="\?layout=next#wall">', HTML), "the Wall has no key in the bar"
assert nav.count("aria-current") == 1 and "aria-current" in nav.split("</a>")[0], "the open door is not the marked one"
assert re.search(r"(?i)open today.s page", shown), "nothing says where a door that is not built goes"
print("  · five tabs in one order, the Wall a key beside them, and one line for a door that is not built")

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
CLOCK = """const RealDate = Date; const clock = iso => { const at = RealDate.parse(iso); globalThis.Date = class extends RealDate { constructor(...a) { super(...(a.length ? a : [at])); } static now() { return at; } }; };\n"""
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

# a token the node refuses is not used again: another one takes its place, or the screen says so and offers the way to correct it
TOKENS = """const E = id => document.getElementById(id), wait = async () => { for (let i = 0; i < 60; i++) await null; }; const GOOD = o => o.headers.authorization === 'Bearer good', ONLY = v => o => GOOD(o) ? v : 403; const seen = () => [NX.state.phase, NX.state.viewOnly, E('nx-unlocker').hidden, NX.sentence()]; ANSWERS.alerts = ONLY([]); ANSWERS.actions = ONLY([]); """
r = node(NODE + TOKENS + "STORE.planetai_admin = 'old'; STORE.planetai_act = 'good'; await NX.load(); const n = CALLS.length; await NX.load(); console.log(JSON.stringify([...seen(), NX.data.alerts, NX.data.actions, CALLS.slice(n).map(c => c[1].headers.authorization)]))")
assert r[:6] == ["ready", False, True, "", [], []] and set(r[6]) == {"Bearer good"}, ("an old admin token shuts out the good one beside it", r)
r = node(NODE + TOKENS + "STORE.planetai_act = 'old'; await NX.load(); console.log(JSON.stringify(seen()))")
assert r[:3] == ["ready", True, False] and "token" in r[3], ("a token the node refuses leaves no way to correct it", r)
r = node(NODE + TOKENS + """STORE.planetai_act = 'good'; await fire('DOMContentLoaded'); const a = seen(); ANSWERS.actions = 401; const e = await NX.get('actions', {method: 'POST'}).catch(x => x.status); const b = seen();
ANSWERS.actions = []; E('nx-act').value = 'good'; E('nx-unlock').on.submit[0]({preventDefault() {}}); await wait(); console.log(JSON.stringify([a, e, b, seen()]))""")
assert r[0][:3] == ["ready", False, True] and r[1] == 401 and r[2][:3] == ["ready", True, False], ("an answer refused for its token leaves the screen as if it could answer", r)
assert r[3] == ["ready", False, True, ""], ("the token typed again is not tried", r)
# a refusal is said as one, whatever else failed beside it, and a screen left without a token keeps no answers of the house
r = node(NODE + TOKENS + "ANSWERS.layers = 500; ANSWERS.issues = 403; await NX.load(); console.log(JSON.stringify(NX.state.phase))")
assert r == "refused", ("a refusal beside another failure is read as a silent node", r)
r = node(NODE + TOKENS + """STORE.planetai_act = 'good'; ANSWERS.alerts = ONLY([{id: 1}]); ANSWERS.actions = ONLY([{id: 2}]); await NX.load(); const a = [NX.data.alerts, NX.data.actions].map(x => (x || []).length);
for (const k of ['alerts', 'actions']) ANSWERS[k] = 401; ANSWERS.layers = 500; await NX.load(); console.log(JSON.stringify([a, NX.state.viewOnly, NX.data.alerts, NX.data.actions]))""")
assert r == [[1, 1], True, None, None], ("a refused token leaves the answers of the house on the screen", r)
# what only a token could read goes with the token, even when the node stops answering before it is asked again without one
r = node(NODE + TOKENS + """STORE.planetai_act = 'good'; await NX.load(); const a = !!NX.data.layers, go = globalThis.fetch;
globalThis.fetch = async (url, opt = {}) => { if ((opt.headers || {}).authorization) return go(url, opt); throw new TypeError('Failed to fetch'); };
ANSWERS.layers = 401; await NX.load(); console.log(JSON.stringify([a, NX.state.phase, NX.state.viewOnly, NX.data.layers, NX.data.issues, NX.data.alerts, NX.data.actions]))""")
assert r == [True, "silent", True, None, None, None, None], ("a refused token leaves its readings on a screen whose node went silent", r)
# a token typed while the node is still answering the screen without one is used as soon as that answer is in
r = node(NODE + TOKENS + """const mine = v => o => (o.headers || {}).authorization === 'Bearer good' ? v : 403; for (const k of ['layers', 'issues']) ANSWERS[k] = mine(ANSWERS[k]);
const go = globalThis.fetch; let answer; const slow = new Promise(yes => { answer = yes; }); globalThis.fetch = async (url, opt = {}) => { if (!(opt.headers || {}).authorization && String(url).includes('layers')) await slow; return go(url, opt); };
fire('DOMContentLoaded'); await wait(); E('nx-act').value = 'good'; E('nx-unlock').on.submit[0]({preventDefault() {}}); await wait(); answer(); await wait(); await wait();
console.log(JSON.stringify([...seen(), !!NX.data.layers]))""")
assert r == ["ready", False, True, "", True], ("a token typed while the first answer was on its way is not used", r)
print("  · a token the node refuses gives way to another, and a screen left without one can be unlocked again")

# --- five states, each with its sentence -----------------------------------------------------------------------------
said = {}
said["loading"] = node("console.log(JSON.stringify([NX.state.phase, NX.sentence()]))")
r = node(NODE + "await NX.load(); const L = NX.data.layers; ANSWERS = {'*': 'down'}; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence(), NX.data.layers === L]))")
assert r[2] is True and "19:19" in r[1], f"a node that stops answering loses its last figures, or their hour: {r}"
said["silent"] = r[:2]
r = node("ANSWERS = {'*': 'down'}; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence()]))")
assert r[0] == "silent" and "network" in r[1], r
said["refused"] = node(NODE + "ANSWERS.layers = 403; ANSWERS.issues = 403; ANSWERS.body = {error: 'this node is set to SHARE_LEVEL=off, so /layers answers only this machine'}; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence(), NX.state.why]))")
assert "north-node" in said["refused"][1] and "SHARE_LEVEL=off" in said["refused"][2], said["refused"]
r = node(NODE + "location.search = '?layout=next&fixture=a-day'; ANSWERS = {'issues/fixtures/a-day': {as_of: '2026-10-06T11:22:40Z', health: ANSWERS.health, layers: ANSWERS.layers, issues: ANSWERS.issues, alerts: [], actions: []}}; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence(), CALLS.map(c => c[0]), NX.state.viewOnly]))")
assert r[2] == ["issues/fixtures/a-day"] and r[3] is True and "6 Oct" in r[1], f"a recording asks the node for something live, or does not say its day: {r}"
said["recording"] = r[:2]
# what a house was asked and what it answered show on a recording to a screen with a token, as they do on today's page
r = [node(NODE + key + "location.search = '?layout=next&fixture=a-day'; ANSWERS = {'issues/fixtures/a-day': {...ANSWERS, alerts: [{id: 1}], actions: [{id: 2}]}}; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.data.alerts, NX.data.actions]))")
     for key in ("", "STORE.planetai_act = 'good'; ")]
assert r == [["recording", None, None], ["recording", [{"id": 1}], [{"id": 2}]]], ("a recording shows a house's alerts and answers to a screen without a token", r)
said["view only"] = node(NODE + "await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence()]))")
r = node(NODE + "STORE.planetai_act = 'abc'; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence()]))")
assert r == ["ready", ""], f"a screen with nothing to say says something: {r}"
assert [said[k][0] for k in said] == ["loading", "silent", "refused", "recording", "ready"], said
assert all(s[1].strip() for s in said.values()) and len({s[1] for s in said.values()}) == 5, said
r = node(NODE + "await NX.load(); ANSWERS.layers = 500; await NX.load(); console.log(JSON.stringify([NX.state.phase, NX.sentence(), NX.data.layers !== null]))")
assert r[0] == "silent" and "did not answer" not in r[1] and r[2], f"a node that answers with a fault is said to be away: {r}"
# just after a restart the node answers 503 for a moment: that is no fault, and nobody waits five minutes for the next asking
r = node(NODE + """const due = []; globalThis.setTimeout = (f, ms) => { due.push([f, ms]); return due.length; }; globalThis.clearTimeout = () => {};
const layers = ANSWERS.layers; ANSWERS.layers = 503; await NX.load(); const a = [NX.state.phase, NX.sentence(), due.map(d => d[1])];
ANSWERS.layers = layers; await due[0][0](); const b = NX.state.phase; ANSWERS.layers = 500; await NX.load(); const c = due.length;
document.hidden = true; ANSWERS.layers = 503; await NX.load(); console.log(JSON.stringify([a, b, c, due.length]))""")
assert r[0][0] == "silent" and "starting" in r[0][1] and "fault" not in r[0][1], f"a node that is starting is said to be at fault: {r}"
assert len(r[0][2]) == 1 and 5000 <= r[0][2][0] <= 30000 and r[1] == "ready", f"a node that is starting is not asked again soon: {r}"
assert r[2:] == [1, 1], f"a fault, or a page nobody looks at, asks again as if the node were starting: {r}"
r = node(NODE + """const due = []; globalThis.setTimeout = (f, ms) => { due.push(f); return due.length; }; globalThis.clearTimeout = () => {};
const layers = ANSWERS.layers; ANSWERS.layers = 503; await NX.load(); const n = CALLS.length; document.hidden = true; await due[0](); const a = CALLS.length - n;
ANSWERS.layers = layers; document.hidden = false; await fire('visibilitychange'); for (let i = 0; i < 200; i++) await null;
console.log(JSON.stringify([due.length, a, CALLS.length > n, NX.state.phase]))""")
assert r == [1, 0, True, "ready"], f"a page hidden before the next asking still asks, or stays on 'starting' once it is looked at again: {r}"
r = node(NODE + "ANSWERS.layers = 401; await NX.load(); const a = NX.state.phase; ANSWERS.layers = {schema: 'layers-v0', kind: 'home', layers: []}; await NX.load(); console.log(JSON.stringify([a, NX.state.phase, NX.state.why]))")
assert r == ["refused", "ready", ""], f"a node that opens again is still refused: {r}"
# a node silent since yesterday: its figures say the day, because the page's own clock moved on
r = node(NODE + "const E = id => document.getElementById(id); await NX.load(); const a = E('nx-age').textContent; clock('2026-10-07T13:00:00Z'); ANSWERS = {'*': 'down'}; await NX.load(); console.log(JSON.stringify([a, E('nx-age').textContent, NX.sentence()]))", before=CLOCK)
assert "OCT" not in r[0].upper() and "6 OCT" in r[1] and "6 Oct" in r[2], ("figures from yesterday are shown with an hour and no day", r)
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
# /ask/status answers with the model it would ask, and with 404 where none is set up (app/ask.py)
ASKED = """const field = document.getElementById('nx-q'), thread = document.getElementById('nx-thread'); field.value = 'is it loud?';
thread.insertAdjacentHTML = () => {}; thread.lastElementChild = document.getElementById('said'); await fire('DOMContentLoaded'); CALLS.length = 0;
const send = async () => { await document.getElementById('nx-qform').on.submit[0]({preventDefault() {}}); for (let i = 0; i < 40; i++) await null; };
await send(); """
SENT, SAID, ASKED = ASKED, ASKED + "console.log(JSON.stringify(document.getElementById('said').innerHTML))", ASKED + "console.log(JSON.stringify([CALLS.map(c => c[0]), document.getElementById('nx-mode').textContent]))"
STATUS = {"model": "a-model", "rung": "local", "where": "here", "host": "box", "running": True, "why": None, "rungs": [], "leaves": False, "tools": [], "stored": False}
r = node("ANSWERS = {'ask/status': " + json.dumps(STATUS) + ", 'docs/search': []}; " + ASKED)
assert "ask" in r[0] and "answers" in r[1], ("a node with a model never asks it", r)
r = node("ANSWERS = {'ask/status': 404, 'docs/search': []}; " + ASKED)
assert "ask" not in r[0] and "docs/search" in r[0] and "No model" in r[1], ("a node with no model asks one", r)
# a refusal is no word on the model: it is asked again, with a token too, and a question's own refused token gives way to the other
r = node("ANSWERS = {'ask/status': o => o.headers.authorization ? " + json.dumps(STATUS) + " : 403, 'docs/search': []}; " + SENT + """const mode = () => document.getElementById('nx-mode').textContent, a = mode();
document.getElementById('nx-act').value = 'good'; document.getElementById('nx-unlock').on.submit[0]({preventDefault() {}}); field.value = 'and now?'; await send(); console.log(JSON.stringify([a, mode(), CALLS.filter(c => c[0] === 'ask').length]))""")
assert "No model" not in r[0] and "answers" in r[1] and r[2] == 1, ("a screen that was refused is told there is no model", r)
r = node("STORE.planetai_admin = 'old'; STORE.planetai_act = 'good'; ANSWERS = {'ask/status': " + json.dumps(STATUS) + ", 'docs/search': [], ask: o => o.headers.authorization === 'Bearer good' ? [] : 401}; "
         + SENT + "console.log(JSON.stringify(CALLS.filter(c => c[0] === 'ask').map(c => [c[1].headers.authorization, c[1].method, !!c[1].signal])))")
assert r == [["Bearer old", "POST", False], ["Bearer good", "POST", False]], ("a question is sent once, with a token the node refuses, or is cut off while the model writes", r)
# UI_ASK off is the keeper's switch for every ask: no key, and nothing sent
OFF = "const SET = v => ({runtime: [{key: 'UI_ASK', value: v}]}); ANSWERS = {health: {}, layers: {layers: []}, issues: {issues: {}}, 'ask/status': " + json.dumps(STATUS) + ", 'docs/search': [], settings: SET('%s')}; "
SHOWN = SENT + "console.log(JSON.stringify([!!document.getElementById('nx-asker').hidden, CALLS.map(c => c[0]).filter(p => /^(ask|docs)/.test(p))]))"
assert node(OFF % "off" + SHOWN) == [True, []], ("the ask is switched off and the page still has it", node(OFF % "off" + SHOWN))
assert node(OFF % "" + SHOWN)[0] is False, "the ask is on and the page has no key for it"
# the key arrives hidden and shows when the node has said: nothing is sent before, and a failed or masked read is no word on it
assert re.search(r'<button[^>]*id="nx-asker"[^>]*\shidden>', HTML), "the ask is offered before the node has said it is on"
WAIT = OFF % "on" + """const key = document.getElementById('nx-asker'), pane = document.getElementById('nx-ask'), ticks = async () => { for (let i = 0; i < 80; i++) await null; };
const sent = () => CALLS.filter(c => /^(ask$|docs)/.test(c[0])).length, ask = async () => { document.getElementById('nx-q').value = 'is it loud?'; document.getElementById('nx-qform').on.submit[0]({preventDefault() {}}); await ticks(); };
const thread = document.getElementById('nx-thread'); thread.insertAdjacentHTML = () => {}; thread.lastElementChild = document.getElementById('said'); key.hidden = true;
const round = async () => { for (const t of [...TIMERS.values()]) t.f(); await ticks(); }; """
r = node(WAIT + """let tell; ANSWERS.settings = () => new Promise(r => { tell = r; }); fire('DOMContentLoaded'); await ticks(); await ask();
const a = [key.hidden, sent()]; tell(SET('on')); await ticks(); await ask(); console.log(JSON.stringify([a, key.hidden, sent() > 0]))""")
assert r == [[True, 0], False, True], ("a question is taken while the node has not said whether the ask is on", r)
for no in ("'down'", "SET('•••• set')"):
    r = node(WAIT + f"ANSWERS.settings = {no}; await fire('DOMContentLoaded'); await ask(); const a = [key.hidden, sent()]; ANSWERS.settings = SET('on'); await round(); console.log(JSON.stringify([a, key.hidden]))")
    assert r == [[True, 0], False], ("a read that says nothing about the ask is taken for a word on it, or is not asked again", no, r)
r = node(WAIT + """await fire('DOMContentLoaded'); const a = key.hidden; pane.showModal(); ANSWERS.settings = 'down'; await round(); const b = [key.hidden, pane.open];
ANSWERS.settings = SET('off'); await round(); await ask(); console.log(JSON.stringify([a, b, key.hidden, pane.open, sent()]))""")
assert r == [False, [False, True], True, False, 0], ("the ask is switched off and an open page keeps it", r)
r = node(WAIT + """ANSWERS.settings = SET('•••• set'); await fire('DOMContentLoaded'); ANSWERS.settings = SET('on'); document.getElementById('nx-act').value = 'good';
document.getElementById('nx-unlock').on.submit[0]({preventDefault() {}}); await ticks(); console.log(JSON.stringify(key.hidden))""")
assert r is False, "a screen that was unlocked waits for the next round before it has the ask"
print("  · a refusal is no word on the model, a question follows the token that works, and the keeper's switch takes the ask away")
# what the model proposed stays on a card with a link the person presses, and the answer names its model and where that runs
def streamed(*events):
    said = "".join(f"event: {name}\ndata: {json.dumps(data)}\n\n" for name, data in events)
    return node("ANSWERS = {'ask/status': " + json.dumps(STATUS) + ", 'docs/search': [], ask: {stream: " + json.dumps([said[:30], said[30:]]) + "}}; " + SAID)
WHO = {"rung": "local", "model": "<i>small-model</i>", "host": "box", "where": "this machine", "leaves": False}
WORDS = ("token", {"text": "A <b>quiet</b>"}), ("token", {"text": " day."})
r = streamed(*WORDS, ("done", WHO))
assert "A &lt;b&gt;quiet&lt;/b&gt; day." in r and "&lt;i&gt;small-model&lt;/i&gt;" in r and "runs on this machine" in r and "<a" not in r, ("an answer does not say which model wrote it and where", r)
assert "runs on box, on your network" in streamed(*WORDS, ("done", {**WHO, "where": "your network"})), "a model on the network is not named as one"
assert "runs online at box" in streamed(*WORDS, ("done", {**WHO, "where": "online", "leaves": True})), "a model that runs online is not named as one"
SET = {"tool": "settings_set", "args": {"changes": {"A_KEY": "on"}}, "setting": "A_KEY", "current": "off", "proposed": "on", "choices": ["on", "off"], "group": "Map",
       "leaves": {"en": "It asks <a server>."}, "undo": {"en": "Set A_KEY back to off."}}
r = streamed(*WORDS, ("proposal", SET), ("done", WHO))
assert 'href="/?layout=setup"' in r and all(w in r for w in ("A_KEY", "off", "on", "It asks &lt;a server&gt;.", "Set A_KEY back to off.")), ("a setting the model proposed is lost", r)
assert "Now: off. Proposed: on." in r, ("a card does not say what the setting is and what it would be", r)
r = streamed(*WORDS, ("proposal", {**SET, "current": None, "proposed": None}), ("done", WHO))
assert "Now: blank. It can be on, off." in r and "Proposed" not in r, ("a value the node would refuse is shown as one to set", r)
for tool, args, href in (("act", {"alert_id": 12}, "#now"), ("place_report", {"register": "paper"}, "?layout=report#place"), ("run_<b>", {}, "/?layout=setup")):
    r = streamed(*WORDS, ("proposal", {"tool": tool, "args": args, "setting": None}), ("done", WHO))
    assert f'href="{href}"' in r and "<b>" not in r.replace("<b>quiet", ""), ("a proposal has nothing to press", tool, r)
r = streamed(("proposal", SET), ("done", WHO))
assert 'href="/?layout=setup"' in r and "small-model" in r and "did not answer" not in r, ("a proposal with no words beside it is lost", r)
assert "did not answer" in streamed(("done", WHO)) and "small-model" not in streamed(("done", WHO)), "an empty answer is signed by a model"
r = streamed(("token", {"text": "Half"}), ("proposal", SET), ("retry", {}), *WORDS, ("done", WHO))
assert "Half" not in r and "A_KEY" in r, ("the words of a model that stopped stay, or its proposal is lost", r)
r = streamed(("proposal", SET), ("error", {"message": "no model answered"}))
assert "did not answer" in r and "A_KEY" in r, ("a proposal is lost when the model stops after it", r)
print("  · a question is answered from the node's model or its docs, with markup as text, and says which model it was")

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
assert all(w in r[0] for w in ("ONE", "7.8", "ppm", "LIVE", "the year 2025", "house")) and "this hour" not in r[0], r[0]
assert "this hour" in r[1] and "MODEL" in r[2], r
assert "Nobody has sent a reading." in r[3] and "NOT READ" in r[3] and not re.search(r"\d", r[3]) and "null" not in r[3] and "undefined" not in r[3], r[3]
assert "<b>x" not in r[4] and "&lt;b&gt;x&lt;/b&gt;" in r[4] and "<i>" not in r[4] and "<s>" not in r[4], "markup in a name is markup on the page"
# a pack may call its figure "this hour". Beside a figure of another hour that is not true, and a name that is no hour stays
r = stack("""const kl = (o, label) => { NXStack.draw(EL, [L('one', false, {...o, figure: {value: 1, unit: 'm', dp: 0, label}})], null); return /class="nx-kl">([^<]*)</.exec(EL.innerHTML)[1]; };
const NOW = {time: {this_hour: true, at: '2026-10-06T11:00:00Z', word: {en: 'today'}}}, OLD = {time: {this_hour: false, at: '2026-10-05T11:00:00Z', word: {en: 'yesterday'}}};
const hour = {en: 'this hour', es: 'esta hora'}, day = {en: 'in the last day'}, name = {en: 'wind speed, modelled'}, all = o => [hour, day, name].map(l => kl(o, l)), a = [all(NOW), all(OLD)];
NX.data.health = {locale: 'es'}; a.push(kl(NOW, hour), kl(OLD, hour)); NX.data.health = {locale: 'en'}; NX.state.phase = 'silent'; a.push(all(NOW)); console.log(JSON.stringify(a))""")
assert r[0] == ["this hour", "in the last day", "wind speed, modelled"] and r[2] == "esta hora", ("a label is not said as its pack wrote it", r)
assert r[1] == ["", "in the last day", "wind speed, modelled"] and r[3] == "", ("a figure of yesterday is called this hour", r)
assert r[4] == ["", "", "wind speed, modelled"], ("a silent node's figure is called this hour", r)
print("  · a key says the name, the figure, the state in a word and the time; an absent layer says why")

r = stack("""console.log(JSON.stringify(['streams', 'hexagons', 'outlines', 'contours', 'picture', 'rings', 'spiral', undefined].map(kind => {
  NXStack.draw(EL, [L('one', false, {drawing: {kind, href: null}})], null); return [/data-kind="(\\w+)"/.exec(EL.innerHTML)[1], (EL.innerHTML.match(/class="nx-hex"/g) || []).length]; })))""")
assert r == [[k, 1] for k in ("streams", "hexagons", "outlines", "contours", "picture", "rings", "hexagons", "hexagons")], r
r = stack("""NX.data.issues = {issues: {k: {stack: {room: {value: 1}, yard: null, ring: {value: 2}, region: null}}}};
const on = lit => { NXStack.draw(EL, [L('one', false, {issue: 'k'}), L('two', false, {figure: null, state: 'absent'})], 'one', lit); return rows(); };
const lit = d => [...on(d)[0].matchAll(/data-distance="(\\w+)"/g)].map(m => m[1]), x = on(null);
console.log(JSON.stringify([[null, 'ring', 'yard'].map(lit), /nx-hex|nx-mid/.test(x[1]), x.map(h => /aria-pressed="(\\w+)"/.exec(h)[1])]))""")
assert r == [[[], ["ring"], []], False, ["true", "false"]], ("a sheet lights a distance nobody measured, an empty sheet is not empty, or the open layer is not the pressed one", r)
print("  · six kinds of sheet, each with one plain hexagon where it has a figure and no shape the node did not send")

# the wind is drawn from the speed and the direction the node sent: a leaf for each km/h, blowing from the mark on the ring
r = stack("""const wind = (values, over = {}) => { NXStack.draw(EL, [L('one', false, {drawing: {kind: 'streams', href: null, values}, ...over})], null); const h = EL.innerHTML;
  const pts = d => [...d.matchAll(/(-?[\\d.]+) (-?[\\d.]+)/g)].map(m => [+m[1], +m[2]]), mid = d => { const p = pts(d); return [0, 1].map(i => p.reduce((s, q) => s + q[i], 0) / p.length); };
  const leaves = [...h.matchAll(/class="nx-leaf" d="([^"]*)"/g)].map(m => pts(m[1])), from = /class="nx-from[^"]*" d="([^"]*)"/.exec(h);
  const span = i => Math.max(...leaves.flat().map(p => p[i])) - Math.min(...leaves.flat().map(p => p[i]));
  return {n: leaves.length, ring: h.includes('nx-rim'), calm: h.includes('nx-from calm'), hex: h.includes('nx-hex'), from: from && mid(from[1]).map(Math.round),
    long: leaves.length ? leaves.map(l => [0, 1].map(i => Math.max(...l.map(p => p[i])) - Math.min(...l.map(p => p[i])))) : [], out: leaves.flat().every(p => Math.hypot(...p) <= 1000)}; };
console.log(JSON.stringify([wind({speed: 7.4, direction: 0}), wind({speed: 7.4, direction: 90}), wind({speed: 0, direction: 90}), wind({speed: 7, direction: null}), wind({speed: null, direction: 90}), wind(undefined), wind({speed: 7, direction: 90}, {figure: null})]))""")
assert [x["n"] for x in r] == [7, 7, 0, 0, 0, 0, 0], ("not a leaf for each km/h, or leaves with no wind sent", [x["n"] for x in r])
assert r[0]["from"] == [0, -1000] and r[1]["from"] == [1000, 0], ("the wind does not come from where the node says", r[0]["from"], r[1]["from"])
assert all(h > 3 * w for w, h in r[0]["long"]) and all(w > 3 * h for w, h in r[1]["long"]), ("the leaves do not lie along the wind", r[0]["long"], r[1]["long"])
assert r[0]["out"] and r[1]["out"] and not r[0]["hex"], ("a leaf leaves the ring, or the wind lies over a lit cell", r[:2])
assert r[2]["ring"] and r[2]["calm"] and not r[0]["calm"], ("still air is not said on the ring", r[2])
assert all(x["hex"] and not x["ring"] for x in r[3:6]) and not r[6]["ring"] and not r[6]["hex"], ("wind is drawn that the node did not send", r[3:])
print("  · the wind is a leaf for each km/h, along the direction the node sent, and none where it sent nothing")

# a figure is laid on the ground it was read for: the house inside its cell, or every cell when it is the area's
r = stack("""const on = (stack, over = {}) => { NX.data.issues = {issues: {k: {stack}}}; NXStack.draw(EL, [L('one', false, {issue: 'k', ...over})], null); const h = EL.innerHTML; return ['nx-room', 'nx-tiles wide', 'nx-hex'].map(c => h.includes(`class="${c}"`)); };
const v = {value: 1};
console.log(JSON.stringify([on({room: v, yard: v}), on({yard: v}), on({region: v}), on({ring: v, yard: null}), on({room: {value: null}, region: v}), on({room: v}, {figure: null}), on({region: v}, {figure: null})]))""")
assert r == [[True, False, True], [False, False, True], [False, True, True], [False, True, True], [False, True, True], [False, False, False], [False, False, False]], ("a figure is not on the ground it was read for", r)
print("  · the house is marked inside its cell when it is read, and every cell when only the area is")

# how a sheet's figure came is on the sheet too: live, a model's, or neither
r = stack("""const is = o => { NXStack.draw(EL, [L('one', false, o)], null); return (/<svg class="nx-sheet"[^>]* data-is="(\\w+)"/.exec(EL.innerHTML) || [])[1] || null; };
console.log(JSON.stringify([is({}), is({figure: {value: 1, unit: '', dp: 0, model: true, label: null}}), is({state: 'partial'}), is({state: 'absent', figure: null})]))""")
assert r == ["live", "model", "partial", "held"], ("a sheet does not say how its figure came", r)
print("  · a sheet is tinted by how its figure came")

# a sheet drawn as hexagons carries one even grid to its edges, with the node's own cell marked and nothing else lit
r = stack("""const grid = (kind, over = {}) => { NXStack.draw(EL, [L('one', false, {drawing: {kind, href: null}, ...over})], null); const h = EL.innerHTML, d = (/class="nx-tiles" d="([^"]*)"/.exec(h) || [])[1] || '';
  const at = [...d.matchAll(/(-?\\d+) (-?\\d+)/g)].map(m => [+m[1], +m[2]]);
  return [(h.match(/class="nx-tiles"/g) || []).length, (h.match(/class="nx-hex"/g) || []).length, (d.match(/M/g) || []).length > 30, [0, 1].every(i => at.some(p => p[i] < -1000) && at.some(p => p[i] > 1000)) && at.flat().every(v => Math.abs(v) <= 1180)]; };
console.log(JSON.stringify([...['hexagons', 'rings', 'picture', 'outlines'].map(k => grid(k)), ...['hexagons', 'picture'].map(k => grid(k, {figure: null}))]))""")
assert r[:2] == [[1, 1, True, True]] * 2, ("no even grid to the sheet's edges, or not one cell marked on it", r)
assert r[2:4] == [[0, 1, False, False]] * 2, ("a grid where the layer is not drawn as hexagons", r)
assert r[4:] == [[1, 0, True, True], [0, 0, False, False]], ("a cell marked on a layer with no figure, or its even grid missing", r)
chart = open("app/static/next-now.js").read()
for c in ("nx-tiles", "nx-hex", "nx-areas", "nx-lines", "nx-window"):
    assert f'"{c}' not in chart, ("a sheet and the hour chart style each other", c)
print("  · one even grid of hexagons to the sheet's edges, the node's own cell marked and nothing else")

# a shape the node serves is drawn from its frame: asked once, from the node, and the plain sheet until it answers
FRAMES = """const asked = [], ok = {}; globalThis.URL.createObjectURL = () => 'blob:the-node/1';
NX.get = (path, opt = {}) => { asked.push([path, opt.as || '']); return new Promise((yes, no) => { ok[path] = [yes, no]; }); };
const beat = async () => { for (let i = 0; i < 12; i++) await null; }, no = status => Object.assign(new Error('no'), {status});
const S = (key, kind, shape) => L(key, false, {drawing: {kind, shape, href: '/frame/' + shape}}), CELL = [[[0, 500], [400, -250], [-400, -250], [0, 500]]];
const tag = re => { const t = (re.exec(EL.innerHTML) || [''])[0]; return Object.fromEntries([...t.matchAll(/ (href|x|y|width|height|d)="([^"]*)"/g)].map(m => [m[1], m[2]])); };
"""
r = stack(FRAMES + """(async () => { const l = S('one', 'outlines', 'green'), has = () => ['nx-hex', 'nx-areas'].map(c => EL.innerHTML.includes(c));
  NXStack.draw(EL, [l], null); const a = has(); NXStack.draw(EL, [l], null); NXStack.draw(EL, [l, L('two', false, {drawing: {kind: 'outlines', href: '//elsewhere/x'}})], null);
  ok['frame/green?sheet=1'][0]({half: 1000, outline: CELL, polygons: [[[1000, 1000], [900, 1000], [900, 900]]], lines: []}); await beat();
  console.log(JSON.stringify([asked, a, has(), tag(/<path class="nx-areas"[^>]*>/).d, tag(/<path class="nx-cells"[^>]*>/).d, tag(/<svg class="nx-window"[^>]*>/), EL.innerHTML.indexOf('nx-areas') < EL.innerHTML.indexOf('nx-cells')])); })()""")
assert r[:3] == [[["frame/green?sheet=1", ""]], [True, False], [True, True]], ("a frame is asked twice or from elsewhere, or its shapes are not drawn", r)
assert r[3].startswith("M1180 -1180L"), ("the corner of the node's square is not the corner of the sheet", r[3])
assert r[4].startswith("M0 -590L472 295") and r[6], ("the cell's outline is off the square's scale, or under the drawing", r[4:])
assert r[5] == {"x": "-1180", "y": "-1180", "width": "2360", "height": "2360"}, ("the drawing is not cut at the sheet's edges", r[5])
print("  · a sheet draws the square of ground the node serves out to its own edges, the cell's outline over it")

# where the node's stored map does not reach the square it says so with no `half`: the cell alone, as large as the sheet takes; a shape it lacks is asked no more
r = stack(FRAMES + """(async () => { const two = [S('one', 'outlines', 'green'), S('two', 'outlines', 'buildings')];
  NXStack.draw(EL, two, null); ok['frame/green?sheet=1'][0]({half: null, outline: CELL, polygons: [[[0, 0], [100, 0], [100, 100]]], lines: []}); ok['frame/buildings?sheet=1'][1](no(404)); await beat(); NXStack.draw(EL, two, null);
  const first = [asked.map(a => a[0]), tag(/<path class="nx-cells"[^>]*>/).d, (EL.innerHTML.match(/nx-hex/g) || []).length];
  asked.length = 0; NXStack.draw(EL, [S('one', 'outlines', 'roads')], null); ok['frame/roads?sheet=1'][1](no(403)); await beat(); NX.data.layers = {}; NXStack.draw(EL, [S('one', 'outlines', 'roads')], null);
  console.log(JSON.stringify([...first, asked.map(a => a[0])])); })()""")
assert r[0] == ["frame/green?sheet=1", "frame/buildings?sheet=1"], ("a shape is asked twice, or a missing one is asked again", r[0])
assert r[1].startswith("M0 -1180L944 590") and r[2] == 1, ("the cell is not as large as the sheet takes, or a missing shape is not plain", r[1:])
assert r[3] == ["frame/roads?sheet=1", "frame/roads?sheet=1"], ("a refused token is read as a shape the node lacks", r[3])
r = stack(FRAMES + """const l = S('one', 'outlines', 'green'), none = []; location.search = '?layout=next&fixture=a-day';
for (const phase of ['recording', 'silent']) { NX.state.phase = phase; NXStack.draw(EL, [l], null); none.push(asked.length); } const b = EL.innerHTML.includes('nx-plate');
location.search = '?layout=next'; NX.state.phase = 'ready'; NXStack.draw(EL, [l], null); console.log(JSON.stringify([none, b, asked.length]))""")
assert r == [[0, 0], True, 1], ("a recording asks the node for its own ground, once it is up or after the node went silent", r)
print("  · where the stored map does not reach, the cell alone, as large as the sheet takes")

# what an unlocked screen was sent goes when the screen may see less, what was still on its way with it, and what is open to it is asked again
r = stack(FRAMES + """(async () => { const gone = [], G = 'frame/green?sheet=1', P = 'frame/picture?sheet=1', square = {half: 1000, outline: CELL, polygons: [[[0, 0], [100, 0], [100, 100]]], lines: []}; globalThis.URL.revokeObjectURL = src => gone.push(src);
  const two = [S('one', 'outlines', 'green'), S('two', 'picture', 'picture')], shown = () => [EL.innerHTML.includes('nx-areas'), EL.innerHTML.includes('blob:')], turn = (phase, viewOnly) => { Object.assign(NX.state, {phase, viewOnly}); NX.emit('data'); NXStack.draw(EL, two, null); };
  turn('ready', false); ok[G][0](square); ok[P][0]({pixels: 'p', half: 1000}); await beat(); const out = [shown()]; turn('silent', false); turn('ready', false); out.push(shown(), asked.length);
  turn('ready', true); out.push(shown(), asked.length, [...gone]); const late = ok[G]; turn('refused', true); late[0](square); await beat(); out.push(shown());
  turn('ready', true); ok[G][0](square); await beat(); out.push(shown()); console.log(JSON.stringify(out)); })()""")
assert r[:3] == [[True, True], [True, True], 2], ("a drawing is dropped or asked again while the screen may still see it", r)
assert r[3:6] == [[False, False], 4, ["blob:the-node/1"]], ("a screen that was locked keeps the drawings it had while it was open", r)
assert r[6:] == [[False, False], [True, False]], ("a drawing asked before the refusal is drawn after it, or one still open to the screen is not asked again", r)
print("  · a screen that may see less gives back the drawings it was sent")

# a drawing that did not come is asked for once in a round, however often the sheet is drawn, and an old answer says nothing about a newer asking
r = stack(FRAMES + """(async () => { const G = 'frame/green?sheet=1', l = S('one', 'outlines', 'green'), out = [], face = () => { NXStack.face(l); return NXStack.waits(l); };
  NX.data.layers = {}; out.push(face()); for (let i = 0; i < 6; i++) { ok[G][1](no(500)); await beat(); out.push(face()); } out.push(asked.length);
  NX.data.layers = {}; out.push(face(), asked.length); ok[G][1](no(404)); await beat(); NX.data.layers = {}; out.push(face(), asked.length); console.log(JSON.stringify(out)); })()""")
assert r == [True] + [False] * 6 + [1, True, 2, False, 2], ("a drawing that failed is asked for again before the next round, or never", r)
r = stack(FRAMES + """(async () => { const G = 'frame/green?sheet=1', l = S('one', 'outlines', 'green'), out = [], turn = (phase, viewOnly) => { Object.assign(NX.state, {phase, viewOnly}); NX.emit('data', NX.data); };
  NX.data.layers = {}; turn('ready', false); NXStack.face(l); const old = ok[G]; turn('refused', true); turn('ready', true); NXStack.face(l); out.push(asked.length, NXStack.waits(l));
  old[1](no(500)); await beat(); out.push(NXStack.waits(l)); NXStack.face(l); out.push(asked.length); ok[G][0]({half: 1000, outline: CELL, polygons: [], lines: []}); await beat(); out.push(NXStack.waits(l));
  console.log(JSON.stringify(out)); })()""")
assert r == [2, True, True, 2, False], ("an answer to an asking given up ends the wait for the newer one", r)
r = stack(FRAMES + """(async () => { const G = 'frame/green?sheet=1', l = S('one', 'outlines', 'green'), out = [];
  NX.data.layers = {}; NXStack.face(l); NX.data.layers = {}; ok[G][1](no(500)); await beat(); NXStack.face(l); out.push(asked.length, NXStack.waits(l)); console.log(JSON.stringify(out)); })()""")
assert r == [2, True], ("a failure from the round before stops this round from asking", r)
r = stack(FRAMES + """(async () => { const G = 'frame/green?sheet=1', l = S('one', 'outlines', 'green'), out = []; let told = 0; NX.on('sheets', () => told++);
  NX.data.layers = {}; NXStack.draw(EL, [l], null); ok[G][1](no(500)); await beat(); out.push(asked.length, told);
  NX.data.layers = {}; NXStack.draw(EL, [l], null); NX.data.layers = {}; ok[G][1](no(500)); await beat(); out.push(asked.length, told, NXStack.waits(l));
  ok[G][1](no(500)); await beat(); out.push(asked.length, told, NXStack.waits(l)); console.log(JSON.stringify(out)); })()""")
assert r == [1, 0, 3, 1, True, 3, 1, False], ("a failure from the round before leaves the sheet plain until something else draws it", r)
print("  · a drawing that did not come is asked for once in a round")

# how far the picture reaches comes in its header, and a node that does not say so has sent the cells' own
r = node(NODE + """const sent = half => { globalThis.fetch = async () => ({ ok: true, status: 200, headers: new Headers(half), blob: async () => 'the pixels' }); return NX.get('frame/picture?sheet=1', {as: 'picture'}); };
  console.log(JSON.stringify([await sent({'X-Half': '600'}), await sent({})]))""")
assert r == [{"pixels": "the pixels", "half": 600}, {"pixels": "the pixels", "half": None}], ("the picture's reach is not read from its header", r)

# the satellite is pixels: the square's fill the sheet at once, and the cell's own lie under its outline when one is known
r = stack(FRAMES + """(async () => { const pic = S('one', 'picture', 'picture'), both = [pic, S('two', 'outlines', 'buildings')], image = () => tag(/<image [^>]*>/);
  NXStack.draw(EL, both, null); ok['frame/picture?sheet=1'][0]({pixels: {}, half: 1000}); await beat(); const square = [asked.map(a => a.join(' ')), image()];
  NXStack.draw(EL, [S('one', 'picture', 'small')], null); ok['frame/small?sheet=1'][0]({pixels: {}, half: null}); await beat(); const early = image();
  NXStack.draw(EL, [S('one', 'picture', 'small'), both[1]], null); ok['frame/buildings?sheet=1'][0]({half: null, outline: CELL, polygons: [[[0, 0], [100, 0], [100, 100]]], lines: []}); await beat();
  const own = [image(), /<clipPath id="nx-own"><path[^>]* d="M/.test(EL.innerHTML)]; NXStack.draw(EL, [pic], null);
  console.log(JSON.stringify([...square, early, ...own, EL.innerHTML.indexOf('<image') < EL.innerHTML.indexOf('nx-cells') && tag(/<path class="nx-cells"[^>]*>/).d])); })()""")
assert r[0] == ["frame/picture?sheet=1 picture", "frame/buildings?sheet=1 "], ("the picture is not asked for as the square, once", r[0])
assert r[1] == {"href": "blob:the-node/1", "x": "-1180", "y": "-1180", "width": "2360", "height": "2360"}, ("the picture waits for another shape, or does not fill the sheet", r[1])
assert r[2] == {}, ("a picture of the cell is drawn with no outline to lie under", r[2])
assert r[3] == {"href": "blob:the-node/1", "x": "-944", "y": "-1180", "width": "1888", "height": "1770"} and r[4], ("the cell's picture is not under its outline", r[3:])
assert str(r[5]).startswith("M0 -590L472 295"), ("the cell is not marked on the square picture at the picture's own scale", r[5])
print("  · the satellite fills its sheet without waiting, and the cell's own picture lies under its outline")

# a node with several cells answers with all of them and `half: null`: every cell whole on the sheet, the picture under them, one ask a sheet
r = stack(FRAMES + """(async () => { const both = [S('one', 'outlines', 'green'), S('two', 'picture', 'picture')];
  const TWO = [CELL[0], CELL[0].map(([x, y]) => [x, y - 1000])];
  NXStack.draw(EL, both, null); ok['frame/green?sheet=1'][0]({half: null, cells: 2, outline: TWO, polygons: [[[0, 0], [100, 0], [100, 100]]], lines: []});
  ok['frame/picture?sheet=1'][0]({pixels: {}, half: null}); await beat(); NXStack.draw(EL, both, null); await beat();
  console.log(JSON.stringify([asked.map(a => a[0]), tag(/<path class="nx-cells"[^>]*>/).d, tag(/<image [^>]*>/)])); })()""")
assert r[0] == ["frame/green?sheet=1", "frame/picture?sheet=1"], ("a sheet of several cells is asked for twice", r[0])
assert r[1].count("M") == 2 and max(abs(float(n)) for n in re.findall(r"-?[\d.]+", r[1])) == 1180, ("a cell of the node is cut off at the sheet's edge", r[1])
assert {k: r[2][k] for k in ("x", "y", "width", "height")} == {"x": "-378", "y": "-472", "width": "755", "height": "1652"}, ("the picture of the cells is not under their outline", r[2])
print("  · a node with several cells has every one of them whole on its sheets")

# the same node's sheets of hexagons: its own cells in place of the even grid, once a drawing has brought them, and its own cell marked
# where it lies, whatever the order they come in. A node with one cell keeps the even grid and the mark in the middle
r = stack(FRAMES + """(async () => { const hex = S('one', 'hexagons', ''), all = []; hex.drawing.href = null;
  const away = CELL[0].map(([x, y]) => [x, y - 1000]), said = () => [tag(/<path class="nx-tiles"[^>]*>/).d, tag(/<path class="nx-hex[^>]*>/).d, EL.innerHTML.split('data-many').length - 1];
  for (const [shape, outline] of [['green', CELL], ['buildings', [away, CELL[0]]]]) { const both = [hex, S('two', 'outlines', shape)];
    NXStack.draw(EL, both, null); const before = said(); ok[`frame/${shape}?sheet=1`][0]({half: null, cells: outline.length, outline, polygons: [[[0, 0], [100, 0], [100, 100]]], lines: []}); await beat(); all.push([before, said()]); }
  console.log(JSON.stringify(all)); })()""")
one, (early, cells) = r
assert early[0].count("M") > 30 and early[2] == 0, ("the even grid is not there before the cells are known", early[2])
assert cells[0].count("M") == 2 and cells[2] == 1, ("a sheet of hexagons does not show the node's own cells", cells[0].count("M"), cells[2])
assert cells[1] == "M" + cells[0].split("M")[2] and cells[1] != early[1], ("the node's own cell is not the one in the middle", cells[1], cells[0])
assert one[0] == one[1] == early, ("a node with one cell lost its even grid", one[1][1:])
print("  · a node with several cells has the same ground under every sheet")

# some cells with no shapes: the key says for how many there are, in the node's words and the page's language, and nothing where every cell has them
for tongue, words in (("en", "There are shapes for 1 of the 2 &lt;cells&gt;."), ("es", "Hay formas para 1 de las 2 celdas.")):
    r = stack(FRAMES + f"""(async () => {{ const both = [S('one', 'outlines', 'roads'), S('two', 'outlines', 'green')]; NX.data.health = {{...NX.data.health, locale: '{tongue}'}};
      const cut = {{half: null, cells: 2, outline: [CELL[0], CELL[0].map(([x, y]) => [x, y - 1000])], polygons: [[[0, 0], [100, 0], [100, 100]]], lines: [], note: {{en: 'KNOWN'}}}};
      const keys = () => EL.innerHTML.split('<button').slice(1);
      NXStack.draw(EL, both, null); const before = keys();
      ok['frame/roads?sheet=1'][0]({{...cut, partly: {{en: 'There are shapes for 1 of the 2 <cells>.', es: 'Hay formas para 1 de las 2 celdas.'}}}});
      ok['frame/green?sheet=1'][0](cut); await beat(); console.log(JSON.stringify([before, keys(), EL.innerHTML])); }})()""")
    assert r[1][0].count(words) == 1 and r[2].count(words) == 1, (tongue, "the drawing does not say that it covers some of the cells", r[1][0])
    assert words not in r[0][0] and r[1][1] == r[0][1], (tongue, "a drawing of every cell has words it does not need", r[1][1])
    assert "KNOWN" not in r[2], (tongue, "the rest of the note is on the page")
print("  · a drawing that covers some of the node's cells says for how many, and one that covers them all says nothing")

r = stack("""NXStack.draw(EL, [L('one', false), L('two', false)], null); press({layer: 'two'}); press(null);
NXStack.draw(EL, [L('one', false), L('two', false)], 'two'); press({layer: 'one'}); console.log(JSON.stringify([PRESSED, EL.on.click.length]))""")
assert r == [["two", "one"], 1], ("a press opens nothing, or opens twice after a redraw", r)
r = stack("""const ask = (asking, open) => { NX.data.issues = {issues: {k: {stack: {}, asking}}, events: {open}}; NXStack.draw(EL, [L('one', false, {issue: 'k'})], null); return (/data-ask="(\\w+)"/.exec(EL.innerHTML) || [])[1] || ''; };
console.log(JSON.stringify([ask([{event_id: 1}], [{id: 1, issue: 'k', answer: null}]), ask([], [{id: 1, issue: 'k', answer: {stage: 'acted'}}]), ask([], [])]))""")
assert r == ["open", "answered", ""], r
print("  · a press names the layer once, and a key says when an ask waits")

# --- Now: one sentence, one layer opened ------------------------------------------------------------------------------
NOWS = """const E = id => document.getElementById(id), text = h => String(h).replace(/<svg[\\s\\S]*?<\\/svg>/g, '').replace(/<[^>]+>/g, ' ').replace(/\\s+/g, ' ');
const at = (id, d) => E(id).on.click[0]({target: {closest: () => (d ? {dataset: d} : null)}}), press = d => at('nx-open', d), out = () => E('nx-first').innerHTML + E('nx-open').innerHTML;
const send = (name, value) => E('nx-open').on.submit[0]({preventDefault() {}, target: {dataset: {form: name}, elements: {words: {value}}}});
const wait = async () => { for (let i = 0; i < 40; i++) await null; }, posts = () => CALLS.filter(c => c[1] && c[1].method === 'POST').map(c => [c[0], JSON.parse(c[1].body)]);
const show = d => { Object.assign(NX.data, {health: {locale: 'en', tz: 'Asia/Makassar', city: 'Somewhere'}, alerts: null, actions: null}, d); NX.emit('data', NX.data); };
"""


def now(steps, tz=None):
    return node(NOWS + steps, "next-core.js", "next-stack.js", "next-packs.js", "next-now.js", tz=tz)


HOURS = [f"2026-10-05T{h:02d}:00:00+08:00" for h in range(20, 24)] + [f"2026-10-06T{h:02d}:00:00+08:00" for h in range(20)]


def held(**over):
    """An invented node with three layers: one with an issue read at three of the four distances, one without an issue
    and one nobody reads. `over` changes the issue."""
    issue = {"state": "act", "name": {"en": "Hum"}, "title": {"en": "It hums"}, "tagline": {"en": "Louder than most days."}, "sentence": {"en": "A sentence."},
             "reason_text": {"en": "over its line"}, "unit": "hu", "dp": 1, "line": {"value": 40, "unit": "hu", "source": "the invented office"},
             "stack": {"room": {"value": 31.24, "provenance": "live", "sensors": ["a", "b"]}, "yard": {"value": 36, "provenance": "live", "sensors": ["c"]}, "ring": None,
                       "region": {"value": 28.5, "provenance": "model", "sensors": []}},
             "series": {"room": [20 + i for i in range(24)], "yard": [None if i in (3, 4) else 30 for i in range(24)], "ring": [None] * 24, "region": None}, "buckets": HOURS,
             "readouts": [{"value": 6.52, "dp": 1, "unit": "pH", "label": {"en": "acidity"}, "provenance": "live"}, {"value": 12, "dp": 0, "unit": "s", "label": {"en": "period"}, "provenance": "model"}],
             "asking": [], "pack": "pack-a", **over}
    layer = lambda key, **o: {"key": key, "pack": "pack-b", "issue": None, "name": {"en": key.title()}, "group": {}, "colour": "sea", "more": False, "state": "live", "reason": None, "lines": [], "licence": None,
                              "figure": {"value": 5, "unit": "m", "dp": 0, "model": False, "label": {}}, "time": {"this_hour": False, "word": {"en": "the year 2025"}}, "drawing": {"kind": "rings", "href": None}, "could": None, **o}
    layers = [layer("other", lines=[{"en": "Somebody counted it."}], licence={"name": "CC BY 4.0", "credit": "the invented survey"}),
              layer("hum", issue="hum", pack="pack-a", colour="heat", time={"this_hour": True, "word": {"en": "today"}}, lines=[{"en": "It hums"}, {"en": "A third line."}]),
              layer("gone", state="absent", figure=None, reason={"en": "Nobody has sent a reading."}, time={"this_hour": False, "word": None})]
    return {"layers": {"as_of": "2026-10-06T19:20:00+08:00", "tz": "Asia/Makassar", "kind": "home", "layers": layers},
            "issues": {"headline": "hum", "lead": {"issue": "hum", "by": "figure"}, "as_of": "2026-10-06T19:20:00+08:00", "distances": ["room", "yard", "ring", "region"],
                       "labels": {"en": {"room": "house", "yard": "street", "ring": "ring", "region": "region"}}, "issues": {"hum": issue},
                       "events": {"buttons": {"done": {"en": "Done"}, "not_now": {"en": "Not now"}, "doesnt_fit": {"en": "Doesn't fit"}}, "open": [], "recent": [], "cleared_today": 0}, "sections": []}}


def D(**over):
    return json.dumps(held(**over))


r = now(f"show({json.dumps({'layers': snap['layers'], 'issues': snap['issues']})}); console.log(JSON.stringify(['nx-kick', 'nx-head', 'nx-lead'].map(i => E(i).textContent).concat(E('nx-open').dataset.colour, out())))")
lead = snap["issues"]["issues"][snap["issues"]["lead"]["issue"]]
assert r[1] == lead["title"]["en"] and r[2] == (lead["tagline"] or lead["sentence"])["en"], ("the sentence on top is not the leading issue's", r[1:3])
assert "19:" in r[0] and "SOMEWHERE" in r[0] and r[3] == "heat", r[0]
r = now(f"""show({D()}); const a = [E('nx-head').textContent, E('nx-lead').textContent, text(out())]; const none = {D()}; none.issues.lead = none.issues.headline = null; none.issues.issues = {{}}; none.layers.layers[1].issue = null; show(none);
console.log(JSON.stringify([...a, E('nx-head').textContent, E('nx-lead').hidden]))""")
assert r[:2] == ["It hums", "Louder than most days."] and "A third line." in r[2] and "It hums" not in r[2], ("the opened layer says the sentence on top again", r)
assert r[3:] == ["Now", True], ("with nothing leading the page still says a sentence", r[3:])
print("  · the sentence on top is the leading issue's, and its layer stands open")

r = now(f"""show({D()}); const dials = () => [...out().matchAll(/<(\\w+)[^>]*class="nx-dial[^"]*"[^>]*?(?:data-dial="(\\w+)")?[^>]*>([\\s\\S]*?)<\\/\\1>/g)].map(m => [m[1], text(m[3])]);
console.log(JSON.stringify([dials(), (out().match(/class="nx-knob"/g) || []).length, (out().match(/class="nx-tick"/g) || []).length]))""")
assert [d[1].split()[0] for d in r[0]] == ["HOUSE", "STREET", "RING", "REGION"], r[0]
assert "31.2" in r[0][0][1] and "2 sensors" in r[0][0][1] and "36.0" in r[0][1][1] and "a model" in r[0][3][1] and r[0][0][0] == "button", r[0]
assert r[0][2][0] != "button" and "no reading here" in r[0][2][1] and not re.search(r"\d", r[0][2][1]) and r[1:] == [3, 3], ("an empty dial has a figure, a knob or no reason", r)
r = now(f"""const d = {D(series={'room': None, 'yard': None, 'ring': None, 'region': None}, line=None, stack={'room': None, 'yard': None, 'ring': None, 'region': {'value': 3, 'provenance': 'live', 'sensors': ['x']}})}; show(d);
console.log(JSON.stringify([text(out()), /nx-knob|nx-tick/.test(out()), /nx-chart/.test(out())]))""")
assert r[0].count("no reading here") == 3 and "1 sensor" in r[0] and r[1:] == [False, False], ("a single figure got a scale, or an issue without hours a chart", r)
r = now(f"""const d = {D()}; show(d); at('nx-now', null); NX.emit('layer', 'other'); const a = out(); NX.emit('layer', 'gone'); console.log(JSON.stringify([a, out(), E('nx-open').dataset.colour, PRESSED = 0]))""".replace(", PRESSED = 0", "").replace("at('nx-now', null); ", ""))
assert "nx-dial" not in r[0] and "nx-chart" not in r[0] and all(w in r[0] for w in ("Somebody counted it.", "the year 2025", "the invented survey", "CC BY 4.0")) and "this hour" not in r[0], r[0]
assert "Nobody has sent a reading." in r[1] and "nx-dial" not in r[1] and "null" not in r[1] and "undefined" not in r[1], r[1]
r = now(f"const d = {D()}; d.issues.issues.hum.series.ring[2] = 33; show(d); console.log(JSON.stringify(text(out())))")
assert "RING silent now" in r, ("a distance that read today and is silent now does not say so", r)
print("  · four dials from the issue's figures, an empty one with its reason, and none for a layer without an issue")
r = now(f"""show({D()}); const uses = () => [...new Set([...out().matchAll(/nx-in-sign" href="([^"]+)"/g)].map(m => m[1]))]; const a = uses();
E('nx-signs').innerHTML = '<symbol id="nx-in-hum"></symbol>'; show({D()}); console.log(JSON.stringify([a, uses()]))""")
assert r == [["static/signs.svg#sign-hum"], ["#nx-in-hum"]], ("a dial holds the page's drawing of what it measures, or the node's sign where the page has none", r)
print("  · a dial shows what it measures, and the node's own sign where the page has no drawing for it")

# one hour far above the rest: the day keeps its shape, the spike is cut at the top of the plot with its own figure on it
SPIKE = {"room": [20 + i % 5 for i in range(9)] + [900] + [20 + i % 5 for i in range(14)], "yard": [22] * 24, "ring": [None] * 24, "region": None}
DAY = """const day = () => { const o = out(), m = o.match(/nx-day[^"]*" data-distance="room" d="([^"]+)"/), y = m[1].split(/[ML]/).filter(Boolean).map(p => Number(p.split(' ')[1]));
return { ys: y, over: [...o.matchAll(/<text class="nx-over"[^>]*>([^<]*)</g)].map(m => m[1]), ticks: [...o.matchAll(/<text class="nx-ax nx-ay" data-mark[^>]*>([^<]*)</g)].map(m => Number(m[1])).filter(Number.isFinite), end: [...new Set([...o.matchAll(/<text class="nx-end"[^>]*text-anchor="end">([^<]*)</g)].map(m => m[1]))], words: text(o) }; };"""
r = now(f"""{DAY} show({D(series=SPIKE)}); const a = day(); show({D()}); const b = day(); show({D(series={**SPIKE, 'room': [20] * 23 + [900]}, stack={'room': {'value': 900, 'provenance': 'live', 'sensors': ['x']}, 'yard': None, 'ring': None, 'region': None})}); console.log(JSON.stringify([a, b, day()]))""")
rest = [y for i, y in enumerate(r[0]["ys"]) if i != 9]
assert max(rest) - min(rest) > 20 and r[0]["ys"][9] == 20 and max(r[0]["ticks"]) < 100, ("one spike flattens the day", r[0])
assert r[0]["over"] == ["900.0"] and "far above the rest" in r[0]["words"] and "900.0" not in r[0]["end"], ("the spike is cut and nothing says so", r[0])
assert r[1]["over"] == [] and "far above the rest" not in r[1]["words"], ("a plain day says its top is cut", r[1])
assert r[2]["over"] == [] and max(r[2]["ticks"]) >= 500, ("the figure of now was taken for a spike and cut", r[2])
print("  · one hour far above the rest does not flatten the day: it is cut at the top, with its own figure")

r = now(f"""show({D()}); press({{dial: 'yard'}}); const lit = () => [E('nx-stack').innerHTML, out()].map(h => [...h.matchAll(/class="(?:nx-hex|nx-day) lit" data-distance="(\\w+)"/g)].map(m => m[1])), on = () => [...out().matchAll(/data-dial="(\\w+)" aria-pressed="true"/g)].map(m => m[1]);
const a = [lit(), on()]; show({D()}); const b = [lit(), on()]; press({{dial: 'yard'}}); const c = [lit(), on()]; press({{dial: 'yard'}}); NX.emit('layer', 'other'); console.log(JSON.stringify([a, b, c, lit()]))""")
assert r[0] == [[["yard"], ["yard"]], ["yard"]] == r[1] and r[2] == [[[], []], []] and r[3] == [[], []], ("a dial does not light its cells and its line", r)
print("  · a dial lights its cells on the sheet and its line on the chart, and a new answer keeps it lit")

r = now(f"""show({D()}); const line = d => new RegExp(`data-distance="${{d}}" d="([^"]*)"`).exec(out().slice(out().indexOf('nx-chart'))), read = () => text(/<p class="nx-read"[\\s\\S]*?<\\/p>/.exec(out())[0]).trim();
const a = [(line('yard')[1].match(/M/g) || []).length, (line('room')[1].match(/M/g) || []).length, (line('room')[1].match(/L/g) || []).length, line('ring'), (out().match(/data-hour="/g) || []).length, read()];
press({{hour: '3'}}); a.push(read()); show({D()}); a.push(read(), /aria-valuetext="([^"]*)"/.exec(out())[1]); E('nx-open').on.input[0]({{target: {{id: 'nx-hour', value: '4', dataset: {{}}}}}}); a.push(read()); console.log(JSON.stringify(a))""", tz="America/Lima")
assert r[0] == 2 and r[1] == 1 and r[2] == 23 and r[3] is None and r[4] == 24, ("the gap was closed, the day joined its own start, or a distance nobody reads got a line", r)
assert r[5].startswith("19:00") and "house 43.0" in r[5] and "street 30.0" in r[5] and "ring" not in r[5], r[5]
assert "Mon 5 Oct, 23:00" in r[6] and "house 23.0" in r[6] and "street no reading" in r[6] and r[7] == r[6] and "23:00" in r[8] and "no reading" in r[8], r[6:9]
assert r[9].startswith("00:00") and "house 24.0" in r[9], r[9]
r = now(f"show({D(series={'room': [None] * 5 + [21] + [None] * 18, 'yard': None, 'ring': None, 'region': None})}); console.log(JSON.stringify([/class=\"nx-lone\"/.test(out()), /NaN|undefined/.test(out())]))")
assert r == [True, False], ("one hour alone is not a dot", r)
# the figure of an opened layer that has no issue carries the same words as its key
# a layer a model works out, with no issue of its own, shows its last day: an hour that is missing leaves a gap
LASTDAY = """const d = """ + D() + """, l = d.layers.layers.find(x => x.key === 'other'); l.figure.model = MODEL;
const hour = h => new Date(Date.parse(d.layers.as_of) - h * 36e5).toISOString().slice(0, 13) + ':00:00Z';
ANSWERS['layers/other/hours'] = {key: 'other', unit: 'm', dp: 1, model: true, line: 3, low: 1, high: 5, heard: 4, of: 24, hours: [{at: hour(5), value: 1}, {at: hour(4), value: 2}, {at: hour(2), value: 5}, {at: hour(1), value: 4}]};
show(d); NX.emit('layer', 'other'); await wait(); show(d); await wait();
const path = (/class="nx-trace" d="([^"]*)"/.exec(out()) || [])[1] || ''; console.log(JSON.stringify([(path.match(/M/g) || []).length, text(out()), asked('layers/other/hours'), (out().match(/nx-daystrip/g) || []).length]))"""
r = now(LASTDAY.replace("MODEL", "true"))
assert r[0] == 2 and "last day: 1.0 to 5.0" in r[1] and "line at 3" in r[1], ("the missing hour was drawn over, or the last day is not there", r)
assert r[2:] == [1, 1], ("the same day is asked for again on every redraw", r)
r = now(LASTDAY.replace("MODEL", "false"))
assert r[2:] == [0, 0], ("a layer nobody modelled asked for hours", r)
# the node writes the time of its page and then answers the hours: one read in between is the newest of the day
LATE = LASTDAY.replace("MODEL", "true").replace("hours: [", "hours: [{at: hour(0), value: 3}, {at: hour(-1), value: 2}, ")
r = now(LATE.replace("(path.match(/M/g) || []).length", "(path.match(/[ML]/g) || []).length"))
assert r[0] == 6, ("an hour newer than the page is left out of the last day", r)
# an answer for an hour that has passed comes after the newer one, and does not take its place
r = now(LASTDAY.replace("MODEL", "true").split("show(d); NX.emit")[0] + """const held = [], get = NX.get; NX.get = p => (p === 'layers/other/hours' ? new Promise(r => held.push(r)) : get(p));
const says = v => ({key: 'other', unit: 'm', dp: 1, model: true, line: 9, low: v, high: v, heard: 2, of: 24, hours: [{at: hour(2), value: v}, {at: hour(1), value: v}]});
show(d); NX.emit('layer', 'other'); await wait(); d.layers.as_of = hour(-1); show(d); await wait();
held[1](says(7)); await wait(); held[0](says(5)); await wait(); show(d); await wait(); console.log(JSON.stringify([held.length, text(out())]))""")
assert r[0] == 2 and "7.0 throughout" in r[1] and "5.0 throughout" not in r[1], ("a late answer took the newer one's place", r)
print("  · a layer from a model shows its last day, and an hour that is missing leaves a gap")

ALONE = """const alone = (hour, silent) => { const d = """ + D() + """, l = d.layers.layers.find(x => x.key === 'other'); NX.state.phase = silent ? 'silent' : 'live';
Object.assign(l, {issue: null, state: 'live', figure: {value: 3, unit: 'm', dp: 0, model: false, label: {en: 'this hour'}}, time: {this_hour: hour, at: '2026-10-06T11:00:00Z', word: {en: 'today'}}});
show(d); NX.emit('layer', 'other'); const m = /<dt>([^<]*)</.exec(out()); return m && m[1]; };
"""
r = now(ALONE + "console.log(JSON.stringify([alone(true, false), alone(false, false), alone(true, true)]))")
assert r[0] == "this hour" and r[1] == r[2] and r[1] and "hour" not in r[1], ("an opened layer's old figure is called this hour", r)
# an hour nobody read at any distance is not in the answer at all: each hour still stands at its own place along the day
SKIP = HOURS[:10] + HOURS[11:]                                                    # no 06:00
FULL = [f"2026-10-05T{h:02d}:00:00+08:00" for h in range(17, 24)] + [f"2026-10-06T{h:02d}:00:00+08:00" for h in list(range(3)) + list(range(6, 20))]
PLACE = """const hr = x => Math.round((Number(x) - 40) / 423 * 23), svg = () => out().slice(out().indexOf('nx-chart'));
const hand = () => hr(/class="nx-hand" d="M([\\d.]+) /.exec(svg())[1]), cells = () => Object.fromEntries([...svg().matchAll(/data-hour="(\\d+)" x="([\\d.]+)"[^>]*? width="([\\d.]+)"/g)].map(m => [m[1], hr(Number(m[2]) + m[3] / 2)]));
const lines = () => [...svg().matchAll(/class="nx-day[^"]*" data-distance="room" d="([^"]*)"/g)].map(m => [...m[1].matchAll(/([ML])([\\d.]+) /g)].map(x => x[1] + hr(x[2])))[0];
"""
def charted(b):
    return D(buckets=b, series={"room": [20 + i for i in range(len(b))], "yard": None, "ring": None, "region": None})
# the last hour's words stand under the last hour, whatever the time the page was asked, and the two scales are told apart
r = now(PLACE + f"show({charted(SKIP)}); console.log(JSON.stringify([/class=\"nx-ax nx-now-t\"[^>]*>([^<]*)</.exec(svg())[1], [...svg().matchAll(/<text class=\"(nx-ax[^\"]*)\"[^>]*? x=\"([\\d.]+)\"[^>]*>([^<]*)</g)].map(m => [m[1], Number(m[2]), m[3]])]))")
assert r[0] == "19:00", ("the last hour of the day is named after another time", r[0])
side = [c for c, x, words in r[1] if x < 40 and words[:1].isdigit()]
assert len(side) > 1 and set(side) == {"nx-ax nx-ay"} and not [c for c, x, _ in r[1] if x >= 40 and "nx-ay" in c], ("a figure up the side has the class of an hour", r[1])
r = now(PLACE + f"show({charted(SKIP)}); const c = cells(), a = [c[0], c[9], c[10], c[22], lines()]; press({{hour: '9'}}); console.log(JSON.stringify([...a, hand(), text(out())]))")
assert r[:4] == [0, 9, 11, 23] and r[5] == 9 and "05:00" in r[6], ("an hour stands at another hour's place along the day", r[:4], r[5])
assert r[4] == ["M0"] + [f"L{i}" for i in range(1, 10)] + ["M11"] + [f"L{i}" for i in range(12, 24)], ("the line runs across an hour that is not in the answer", r[4])
# the node was away for three hours, so its last 24 hours reach back past a day: only one day is drawn
r = now(PLACE + f"show({charted(FULL)}); console.log(JSON.stringify([Object.keys(cells()).length, new Set(Object.values(cells())).size, lines().length, /id=\"nx-hour\"[^>]*min=\"(\\d+)\"/.exec(out())[1], Math.min(...Object.values(cells()))]))")
assert r[0] == r[1] == r[2] == 21 and r[3] == "3" and r[4] >= 0, ("two days lie over each other on the chart", r)
# a limit a rounding error away from a day that did not move: the scale still has its steps
r = now(f"show({D(line={'value': 1000.0000000000001, 'unit': 'hu', 'source': 'the invented office'}, series={'room': [1000] * 24, 'yard': None, 'ring': None, 'region': None}, stack={'room': {'value': 1000, 'provenance': 'live', 'sensors': ['a']}, 'yard': None, 'ring': None, 'region': None})}); console.log(JSON.stringify((out().match(/class=\"nx-grid\"/g) || []).length))")
assert 1 < r < 12, ("a day that did not move has no scale up its side", r)
# figures so large that the next round one is past what a number can hold: the page draws the day without a scale, and goes on
r = now(f"show({D(line={'value': 1.5e308, 'unit': 'hu', 'source': 'the invented office'}, series={'room': [1.5e308] * 24, 'yard': None, 'ring': None, 'region': None}, stack={'room': {'value': 1.5e308, 'provenance': 'live', 'sensors': ['a']}, 'yard': None, 'ring': None, 'region': None})}); console.log(JSON.stringify([(out().match(/class=\"nx-grid\"/g) || []).length, out().includes('nx-plot') || out().includes('<svg'), out().includes('NaN')]))")
assert r == [0, True, False], ("a figure at the edge of what a number holds", r)
print("  · the chart draws the served hours in the node's zone, a gap stays a gap, and an hour pressed is read")

r = now(f"""const d = {D()}; show(d); const a = text(out()); d.layers.layers[1].time = {{this_hour: false, word: {{en: 'yesterday'}}}}; show(d); console.log(JSON.stringify([a, text(out())]))""")
assert "this hour" in r[0] and "this hour" not in r[1] and "yesterday" in r[1], r
r = now(f"""const d = {D()}; d.layers.layers.forEach(l => {{ l.time = {{at: '2026-10-06T11:00:00Z', this_hour: true, word: {{en: 'today'}}}}; l.state = 'live'; }}); show(d); const all = () => out() + E('nx-stack').innerHTML; const a = all();
NX.state.phase = 'silent'; show(d); const b = all(); console.log(JSON.stringify([text(a), a.includes('data-now'), text(b), b.includes('data-now')]))""")
assert "this hour" in r[0] and " LIVE " in r[0] and r[1], r[0][:300]
assert "this hour" not in r[2] and " live " not in r[2].lower() and "today" not in r[2] and "19:00" in r[2] and not r[3], ("a node that went silent still says this hour, or live", r[2][:300], r[3])
assert all(w in r[0] for w in ("acidity", "6.5", "pH", "period", "12", "a model")), ("the readouts of the issue are not in its panel", r[0])
r = now(f"""const d = {D(line={'value': 500, 'unit': 'hu', 'source': 'the invented office'})}; show(d); console.log(JSON.stringify(text(out())))""")
assert "500" in r and "lowest" not in r and "highest" not in r, ("a scale that reaches the limit is called the day's highest reading", r[-500:])
r = now("""const d = """ + D() + """; d.issues.sections = [
 {id: 's1', pack: 'council', stage: 'observe', title: {en: 'Open motions'}, note: {en: 'Counted on Mondays.'}, expected: 1, readouts: [{value: 4, dp: 0, unit: 'motions', label: {en: 'open motions'}, provenance: 'live'}]},
 {id: 's2', pack: 'council', stage: 'observe', title: {en: '<b>Minutes</b>'}, expected: 1, readouts: []}, {id: 's3', pack: 'council', stage: 'measure', title: {en: 'Elsewhere'}, expected: 1, readouts: []}];
ANSWERS = {packs: [{id: 'council', name: 'Banyan council'}]}; show(d); const a = text(NXPacks.tiles()); await wait(); const b = NXPacks.tiles(); show(d); await wait();
const n = CALLS.filter(c => c[0] === 'packs').length; ANSWERS = {packs: 403}; console.log(JSON.stringify([a, text(b), n, b.includes('<b>Min')]))""")
assert "council" in r[0] and r[1].count("Banyan council") == 1 and all(w in r[1] for w in ("Open motions", "4", "motions", "Counted on Mondays.", "Minutes", "No reading yet")) and "Elsewhere" not in r[1], r
assert r[2] == 1 and not r[3], ("the names of the packs are asked for more than once, or markup in a title is markup", r)
r = now("const d = " + D() + """; d.issues.sections = [{id: 's1', pack: 'council', stage: 'observe', title: {en: 'Open motions'}, expected: 1, readouts: [{value: 4, dp: 0, unit: 'motions', label: {en: 'open motions'}, provenance: 'live'}]}]; ANSWERS = {packs: [{id: 'council', name: 'Banyan council'}]}; const n = [];
for (const [search, phase] of [['?layout=next&fixture=a-day', 'recording'], ['?layout=next&fixture=a-day', 'silent'], ['?layout=next', 'ready']]) { location.search = search; NX.state.phase = phase; show(d); await wait(); n.push(CALLS.filter(c => c[0] === 'packs').length); }
console.log(JSON.stringify(n))""")
assert r == [0, 0, 1], ("a recording asks the node for the names of its packs, once it is up or after the node went silent", r)
print("  · 'this hour' only when the node says it, readouts in the panel, and a pack's sections under its name")
h, t = now("const d = " + D() + """; d.issues.sections = [{id: 's', pack: 'beds', stage: 'observe', title: {en: 'Bed health'}, expected: 6, missing: [{label: {en: 'beds covered'}, unit: 'beds', place: 1}], readouts: [
 {value: 41, dp: 0, unit: '%', label: {en: 'soil moisture'}, range: [0, 100], line: 30, status: 'on_time', at: '2026-10-06T19:00:00+08:00', hours: [34, null, 48, 41], low: 34, high: 48},
 {value: 57, dp: 0, unit: 'dB', label: {en: 'noise'}, hours: [48, 66, 57], low: 48, high: 66, status: 'history', at: '2026-10-03T09:00:00+08:00', provenance: 'model'},
 {value: 135, dp: 0, unit: '° from north', label: {en: 'wind from'}, bearing: true, status: 'on_time', at: '2026-10-06T19:00:00+08:00'},
 {value: 'calm', unit: '', label: {en: 'sea'}, status: 'on_time'},
 {value: 118, dp: 0, unit: 'pages', label: {en: 'minutes'}, sign: 10, status: 'on_time'}]}]; show(d); const h = NXPacks.tiles(); console.log(JSON.stringify([h, text(h)]))""")
assert (h.count('class="nx-signrow"'), h.count('class="nx-daystrip"'), h.count('class="nx-compass"')) == (3, 2, 1), h
assert h.count('class="nx-limit"') == 2 and h.count('class="nx-pk old"') == 1 and 'nx-slot none' in h, h
assert h.count('class="nx-ticks"') == 2 and 'class="nx-hours"' not in h, ("a pack's hour marks take the day chart's class, and its box styles the chart", h)
assert all(w in t for w in ("5 of 6 readings", "each sign is 10", "scale 0 to 100, line at 30", "last day: 34 to 48", "last day: 48 to 66", "calm", "beds covered", "no reading yet")), t
assert t.count("last read") == 1 and t.lower().count("model") == 1 and t.count("read ") == 1, ("a reading on time has no date of its own", t)
assert t.index("soil moisture") < t.index("beds covered") < t.index("noise"), ("a missing reading keeps its declared place", t)
h, t = now("const d = " + D() + """; d.issues.sections = [{id: 's', pack: 'tiny', stage: 'observe', title: {en: 'Traces'}, expected: 3, missing: [], readouts: [
 {value: 1e-12, dp: 12, unit: 'g', label: {en: 'trace'}, sign: 1e-12, status: 'on_time'},
 {value: 0.0025, dp: 4, unit: 'm', label: {en: 'gap'}, range: [0, 0.005], line: 0.004, status: 'on_time'},
 {value: 0, dp: 0, unit: 'g', label: {en: 'speck'}, range: [0, 2e-21], line: 1e-21, status: 'on_time'}]}]; show(d); const h = NXPacks.tiles(); console.log(JSON.stringify([h, text(h)]))""")
assert "each sign is 0.000000000001" in t and "scale 0 to 0.005, line at 0.004" in t and "scale 0 to 2e-21, line at 1e-21" in t, ("a small number is rounded away", t)
print("  · a pack's reading is drawn: signs on its scale with its line, its last day, a bearing, words, or a place kept for it")


# --- an ask is answered by a person ---------------------------------------------------------------------------------------
EVENT = {"id": 7, "issue": "hum", "kind": "danger", "level": "act", "opened_at": "2026-10-06T13:05:00+08:00", "cleared_at": None, "peak": 44, "line": 40, "action": {"id": "x", "text": {"en": "Close the lid."}}, "message": None, "answer": None}


def asked(actor="Ana", view="false", answer="{ok: true}"):
    store = f"STORE.planetai_actor = '{actor}'; " if actor else ""
    return store + f"""const d = {D(asking=[{'event_id': 7, 'since': EVENT['opened_at'], 'says': {'en': 'It hums.'}, 'how': {'en': 'Answer it.'}}])}; d.issues.events.open = [{json.dumps(EVENT)}];
NX.state.viewOnly = {view}; ANSWERS = {{actions: {answer}}}; let LOADS = 0; NX.load = async () => {{ LOADS++; }}; show(d); const buttons = () => [...out().matchAll(/data-answer="(\\w+)"/g)].map(m => m[1]);
"""


r = now(asked() + """const a = [text(out()), buttons()]; press({answer: 'not_now', event: '7'}); await wait(); const b = [posts(), LOADS, text(out()), buttons()];
d.issues.issues.hum.asking = []; d.issues.events.open[0].answer = {stage: 'acknowledged', actor: 'Ana', ts: '2026-10-06T19:25:00+08:00', held_until: '2026-10-06T22:25:00+08:00'}; show(d); console.log(JSON.stringify([...a, ...b, text(out()), buttons()]))""")
assert "Close the lid." in r[0] and "dangerous" in r[0].lower() and "13:05" in r[0] and r[1] == ["done", "not_now", "doesnt_fit"], r[:2]
assert r[2] == [["actions", {"event_id": 7, "stage": "acknowledged", "actor": "Ana", "note": ""}]] and r[3] == 1, ("the answer is not the call today's page makes", r[2:4])
assert "Ana" in r[4] and "Not now" in r[4] and r[5] == [], ("after the answer the page does not say who took it", r[4:6])
assert "Not now" in r[6] and "Ana" in r[6] and "19:25" in r[6] and "22:25" in r[6] and r[7] == [], r[6:]
# the hold ran out and it is still high: the node asks again, so the page does, under the answer that stood
AGAIN = """d.issues.events.open[0].answer = {stage: 'acknowledged', actor: 'Ana', ts: '2026-10-06T14:00:00+08:00', held_until: '2026-10-06T17:00:00+08:00'}; show(d); """
r = now(asked() + AGAIN + """const a = [text(out()), buttons()]; press({answer: 'done', event: '7'}); await wait(); const b = [posts().length, text(out()), buttons()];
d.issues.events.open[0].answer = {stage: 'acted', actor: 'Ana', ts: '2026-10-06T19:25:00+08:00'}; show(d); console.log(JSON.stringify([...a, ...b, text(out()), buttons()]))""")
assert "Not now" in r[0] and "17:00" in r[0] and "still open" in r[0].lower() and r[1] == ["done", "not_now", "doesnt_fit"], ("an event asked again cannot be answered", r[:2])
assert r[2] == 1 and "The node has it." in r[3] and "17:00" not in r[3] and r[4] == [], ("the new answer is not the one said", r[2:5])
assert "19:25" in r[5] and r[6] == ["done", "not_now", "doesnt_fit"], ("the node's word on whether it still asks is not followed", r[5:])
# the minute's load can bring the new answer before the call that made it is back: from there on the node's word stands
r = now(asked(answer="""() => { d.issues.events.open[0].answer = {stage: 'acknowledged', actor: 'Ana', ts: '2026-10-06T19:25:00+08:00', held_until: '2026-10-06T19:26:00+08:00'}; return {ok: true}; }""")
        + "press({answer: 'not_now', event: '7'}); await wait(); show(d); console.log(JSON.stringify([posts().length, buttons()]))")
assert r == [1, ["done", "not_now", "doesnt_fit"]], ("an event that asks again has no buttons, for an answer the node already gave back", r)
for word, stage in (("done", "acted"), ("doesnt_fit", "dismissed")):
    r = now(asked() + f"press({{answer: '{word}', event: '7'}}); await wait(); console.log(JSON.stringify(posts()))")
    assert r[0][1]["stage"] == stage, r
r = now(asked(actor=None) + """press({answer: 'done', event: '7'}); await wait(); const a = [posts().length, out().includes('data-form="name"')]; send('name', '  '); await wait(); a.push(posts().length);
send('name', ' Ana '); await wait(); console.log(JSON.stringify([...a, posts(), STORE.planetai_actor]))""")
assert r[:3] == [0, True, 0] and r[3][0][1]["actor"] == "Ana" and r[4] == "Ana", ("an answer went without a name", r)
r = now(asked(view="true") + "press({answer: 'done', event: '7'}); await wait(); console.log(JSON.stringify([text(out()), buttons(), posts().length]))")
assert r[1] == [] and r[2] == 0 and "cannot answer" in r[0] and "Close the lid." in r[0], ("a screen that may not answer has buttons, or does not say so", r)
for answer, words in (("401", "cannot answer"), ("409", "too old"), ("'down'", "did not answer")):
    r = now(asked(answer=answer) + "ANSWERS.detail = 'this ask is too old'; press({answer: 'done', event: '7'}); await wait(); console.log(JSON.stringify([text(out()), buttons().length, LOADS]))")
    assert words in r[0] and r[1] == 3 and "Ana" not in r[0].split(words)[0][-20:], ("a refusal is not said, or it took the buttons away", answer, r)
r = now(asked() + "press({answer: 'done', event: '7'}); press({answer: 'done', event: '7'}); await wait(); console.log(JSON.stringify(posts().length))")
assert r == 1, "pressing twice answers twice"
# the answer goes and the form with it: the keyboard stands on the sentence that says who took it, or on the refusal
KEYS = """let ON = null; E('nx-open').querySelectorAll = () => [...out().matchAll(/data-key="([^"]+)"/g)].map(m => ({dataset: {key: m[1]}, focus() { ON = m[1]; }})); """
for answer, key in (("{ok: true}", "took-event-7"), ("409", "fault-event-7")):
    r = now(asked(actor=None, answer=answer) + KEYS + "press({answer: 'done', event: '7'}); send('name', 'Ana'); await wait(); console.log(JSON.stringify([ON, out().includes(`data-key=\"${ON}\"`)]))")
    assert r == [key, True], ("after an answer the keyboard is nowhere", r)
# an event is answered and another ask of the same subject still waits: both are said, the answered one first
STILL = """d.issues.issues.hum.asking = [{alert_id: 91, since: '2026-10-06T09:03:00+08:00', says: {en: 'asked at 09:03, and still true'}, how: {en: 'Reply on Telegram.'}}]; """
r = now(asked() + STILL + """d.issues.events.open[0].answer = {stage: 'acted', actor: 'Ana', ts: '2026-10-06T19:25:00+08:00'}; show(d); console.log(JSON.stringify([text(out()), buttons()]))""")
assert "Close the lid." in r[0] and "by Ana" in r[0] and "still true" in r[0].split("by Ana")[1] and r[1] == [], ("another ask took the place of the answer", r)
print("  · an ask is answered by a person with today's own call, a refusal is said, and a read-only screen has no buttons")

ALERT = {"id": 31, "ts": "2026-10-06T18:00:00+08:00", "rule_id": "pack-a/loud", "level": "act", "text": "Somebody is loud.",
         "buttons": [[{"text": {"en": "I heard it"}, "value": "heard", "stage": "acted"}, {"text": {"en": "Not mine"}, "value": "no", "stage": "dismissed", "ask": {"en": "Why not?"}}]]}
STEP = f"STORE.planetai_actor = 'Ana'; const d = {D()}; NX.state.viewOnly = false; ANSWERS = {{actions: {{ok: true}}}}; NX.load = async () => {{}}; d.actions = []; const choices = h => [...h.matchAll(/data-choice=\"(\\w+)\"/g)].map(m => m[1]);\n"
r = now(STEP + f"""d.alerts = [{json.dumps(ALERT)}, {{...{json.dumps(ALERT)}, id: 32, ts: '2026-10-01T18:00:00+08:00'}}, {{...{json.dumps(ALERT)}, id: 33, buttons: null}}]; show(d);
const a = [text(out()), choices(out()), /data-ask="(\\w+)"/.exec(E('nx-stack').innerHTML)[1]]; press({{choice: 'no', alert: '31'}}); await wait(); a.push(posts()[0], text(out()), choices(out()));
send('note', 'It was the neighbour'); await wait(); a.push(posts()[1], out().includes('data-form="note"')); d.alerts[0].rule_id = 'pack-z/x'; d.actions = []; show(d); a.push(choices(out()), choices(E('nx-packs').innerHTML)); console.log(JSON.stringify(a))""")
assert "Somebody is loud." in r[0] and r[1] == ["heard", "no"] and r[2] == "open", ("a pack's ask is not in its layer, or an old one still asks", r[:3])
assert r[3] == ["actions", {"alert_id": 31, "choice": "no", "actor": "Ana", "note": ""}] and "Why not?" in r[4] and r[5] == [], r[3:6]
assert r[6] == ["actions", {"alert_id": 31, "choice": "no", "actor": "Ana", "note": "It was the neighbour"}] and r[7] is False, r[6:8]
assert r[8] == [] and r[9] == [], ("an ask of a pack without a layer stayed in another pack's layer", r[8:])
r = now(STEP + f"d.alerts = [{{...{json.dumps(ALERT)}, rule_id: 'pack-z/x'}}]; show(d); console.log(JSON.stringify([choices(out()), choices(E('nx-packs').innerHTML)]))")
assert r == [[], ["heard", "no"]], ("a pack with no layer has nowhere to ask", r)
r = now(STEP + f"d.alerts = [{{...{json.dumps(ALERT)}, rule_id: 'pack-z/x'}}]; d.layers.layers.forEach(l => {{ l.pack = null; }}); show(d); console.log(JSON.stringify([choices(out()), E('nx-stack').innerHTML.includes('data-ask=\"open\"')]))")
assert r == [[], False], ("a layer of no pack took another pack's ask", r)
print("  · a pack's own ask stands in that pack's layer, or under its name below, and its note goes with the same choice")

r = now(f"""const d = {D()}; show(d); NX.emit('layer', 'other'); show(d); const a = E('nx-open').dataset.colour; NARROW = true; NX.emit('layer', 'hum'); const f = E('nx-open').focused || 0; press({{back: ''}}); console.log(JSON.stringify([a, f]))""")
assert r == ["sea", 1], ("a new answer closed the layer the reader had open, or a phone was not taken to it", r)
r = now(asked(actor=None) + "press({answer: 'done', event: '7'}); E('nx-open').on.input[0]({target: {id: 'nx-words1', name: 'words', value: 'An', dataset: {}}}); show(d); console.log(JSON.stringify(out().includes('value=\"An\"')))")
assert r is True, "a new answer from the node took the words somebody was typing"
print("  · a new answer keeps the opened layer and the words somebody is typing")

# --- Now in its order: what the numbers of this place say, for the three people who read it ------------------------------
page = (STATIC / "next.html").read_text()
now_part = page[page.index('<section class="nx-door" id="nx-now"'):page.index('<section class="nx-door" id="nx-map"')]
spots = [now_part.index(f'id="{i}"') for i in ("nx-head", "nx-lead", "nx-by", "nx-first", "nx-care", "nx-beside", "nx-tabs", "nx-two", "nx-who", "nx-next", "nx-numbers", "nx-packs", "nx-foot")]
assert spots == sorted(spots), "Now is not in its order: the answer first, what comes next after the layers, the packs last"
r = now("const d = " + D() + """; show(d); const home = [E('nx-two').ahead === undefined, E('nx-place-tab').ahead === undefined]; show(d); d.layers.kind = 'community'; show(d); show(d);
const two = E('nx-two').ahead, tab = E('nx-place-tab').ahead; console.log(JSON.stringify([home, two[0] === E('nx-who') && two[1] === E('nx-next'), tab[0] === E('nx-next-tab')]))""")
assert r == [[True, True], True, True], ("a community node does not put what comes next before its layers, or a home does", r)
print("  · the parts of Now stand in their order, and a community node says what comes next before its layers")

r = now(asked() + """const a = [E('nx-first').innerHTML, E('nx-open').innerHTML]; NX.emit('layer', 'other'); console.log(JSON.stringify([a, E('nx-first').innerHTML, E('nx-first').dataset.colour, E('nx-open').dataset.colour]))""")
assert "Close the lid" in r[0][0] and "Close the lid" not in r[0][1], ("the one thing to do does not stand under the sentence on a wide screen", r[0][0][:200])
assert "Close the lid" in r[1] and r[2] == "heat" and r[3] == "sea", ("another layer opened takes the one thing to do away", r[1][:200], r[2:])
print("  · the one thing to do stands under the sentence at every width, whichever layer is open")

r = now("const d = " + D() + """; show(d); const a = E('nx-beside').innerHTML; d.issues.issues.hum.stack.room = null; show(d); const b = E('nx-beside').innerHTML + E('nx-beside').hidden;
const c = """ + D() + """; c.layers.kind = 'community'; show(c); console.log(JSON.stringify([text(a), a, b, E('nx-beside').innerHTML, E('nx-beside').hidden]))""")
assert all(w in r[0] for w in ("31.2", "36.0", "inside", "outside", "2 sensors", "1 sensor", "line at 40", "hu")), ("inside and outside are not said side by side with the line", r[0])
assert r[1].count('class="nx-bs-at') == 2 and r[1].count('class="nx-bs-line') == 1, ("inside, outside and the line are not drawn on one scale", r[1][:400])
assert r[2] == "true" and r[3] == "" and r[4] is True, ("a house with no reading inside, or a community node, still draws inside beside outside", r[2:])
print("  · a home sees inside and outside on one scale with the line; a community node never does")

CARE = "{en: 'Invented people feel it first.'}"
r = now("const d = " + D() + f"""; d.layers.kind = 'community'; d.issues.issues.hum.headline = 'yard'; d.issues.issues.hum.care = {CARE}; show(d); const a = text(E('nx-who').innerHTML), by = text(E('nx-by').innerHTML);
d.issues.issues.hum.headline = 'room'; show(d); const b = text(E('nx-who').innerHTML); d.issues.issues.hum.headline = 'yard'; d.issues.issues.hum.care = null; show(d); const c = E('nx-who').hidden;
d.layers.kind = 'home'; d.issues.issues.hum.care = {CARE}; show(d); console.log(JSON.stringify([a, by, b, c, E('nx-who').hidden, E('nx-by').hidden]))""")
assert all(w in r[0] for w in ("Invented people feel it first.", "36.0", "hu", "40")), ("who should take care is not said with the figure and its line", r[0])
assert "1 sensor" in r[1] and "31" not in r[2] and r[3:] == [True, True, True], ("the sentence does not say how many sensors say it, or the block shows a room, or nothing", r[1:])
print("  · a community node says how many sensors say it and who should take care, and never from a room")

# A community node leaves what it reads inside out of Now, for whoever looks after it (the key) as for a visitor (who is
# sent no room at all). A home shows the same readings as it always did.
SEEN = "const seen = () => [text(out()), out(), text(E('nx-stack').innerHTML), E('nx-stack').innerHTML]; "
INSIDE = ("HOUSE", "house", "31.2", "43.0")            # the room's name, its figure now and the last of its hours
r = now(SEEN + "const d = " + D() + """; d.issues.issues.hum.headline = 'yard'; show(d); const home = seen(); d.layers.kind = 'community'; NX.state.viewOnly = false; show(d); const keyed = seen();
d.issues.issues.hum.stack.room = d.issues.issues.hum.series.room = null; NX.state.viewOnly = true; show(d); console.log(JSON.stringify([home, keyed, seen()]))""")
home, keyed, visitor = r
assert "HOUSE" in home[0] and "31.2" in home[0] and home[1].count('class="nx-dial') == 4 and "WITH THE HOUSE IN THE MIDDLE" in home[0].upper(), ("a home lost its own dial", home[0])
assert "house 31.2" in home[2] and "nx-room" in home[3], ("a home's layer lost the figure from inside", home[2])
for who_, a in (("with the key", keyed), ("a visitor", visitor)):
    assert not any(w in a[0] + a[2] for w in INSIDE) and "in the middle" not in a[0].lower(), (who_, "a community node's Now still tells what it reads inside", a[0], a[2])
    assert a[1].count('class="nx-dial') == 3 and "nx-room" not in a[1] + a[3] and "the three cells" in a[0].lower(), (who_, "a dial, a line or a cell is still drawn for inside", a[0])
    assert "36.0" in a[0] and "28.5" in a[0] and "nx-chart" in a[1] and "region 28.5" in a[2], (who_, "the figures from outside went too", a[0], a[2])
assert keyed[0] == visitor[0] and keyed[2] == visitor[2], ("whoever has the key reads another Now than a visitor", keyed[0], visitor[0])

# and an issue with nothing but the room behind it has no figure there, while a home shows it
ONLY = D(headline="room", stack={"room": {"value": 31.24, "provenance": "live", "sensors": ["a"]}, "yard": None, "ring": None, "region": None},
         series={"room": [20 + i for i in range(24)], "yard": None, "ring": None, "region": None})
r = now(SEEN + "const d = " + ONLY + """; Object.assign(d.layers.layers[1], { figure: { value: 31.24, unit: 'hu', dp: 1, model: false, label: {en: 'house'} } });
const open = { id: 7, issue: 'hum', kind: 'act', opened_at: '2026-10-06T12:00:00+08:00', peak: 43, action: null, answer: null, cleared_at: null }; d.issues.events.open = [open];
show(d); const home = seen(); d.layers.kind = 'community'; show(d); console.log(JSON.stringify([home, seen(), [E('nx-first').innerHTML, E('nx-by').innerHTML, E('nx-who').innerHTML, E('nx-beside').innerHTML].map(text)]))""")
assert "31.2" in r[0][0] and "31.2" in r[0][2], ("a home lost a layer read only inside", r[0][0], r[0][2])
assert not any(w in " ".join([r[1][0], r[1][2], *r[2]]) for w in INSIDE) and "nx-dial" not in r[1][1], ("a layer read only inside still has its figure on a community node", r[1][0], r[1][2], r[2])
assert "A sentence." in r[1][2], ("the layer does not say why it has no figure", r[1][2])
print("  · a community node leaves its own rooms out of the dials, the day, the cells and the layers, with the key too; a home keeps them")

OPEN = "Object.assign(d.issues, {stations_silent: {read: true, within_days: 7, stations: [{sensor_id: 'inv-9', name: 'Ninth <b>box</b>', last_heard: '2026-10-04T09:00:00Z'}]}});"
LATE = "[{id: 4, ts: new Date(Date.now() - 36e5).toISOString(), rule_id: 'pack-q/loud', level: 'warn', text: 'It is loud by the river.', buttons: [], acted_at: null}, {id: 3, ts: new Date(Date.now() - 36e5).toISOString(), rule_id: 'pack-q/fine', level: 'info', text: 'All well.', buttons: [], acted_at: null}, {id: 2, ts: new Date(Date.now() - 90 * 36e5).toISOString(), rule_id: 'pack-q/old', level: 'act', text: 'Long ago.', buttons: [], acted_at: null}]"
r = now("const d = " + D() + f"""; d.layers.kind = 'community'; {OPEN} const health = {{locale: 'en', tz: 'Asia/Makassar', city: 'Somewhere', errors: {{tides: 'timed out'}}}}; NX.state.viewOnly = false; show({{...d, health, alerts: {LATE}}}); const a = E('nx-care').innerHTML, f = E('nx-foot').innerHTML;
NX.state.viewOnly = true; show({{...d, health, alerts: null}}); const b = [E('nx-care').innerHTML, E('nx-care').hidden, E('nx-foot').innerHTML];
NX.state.viewOnly = false; d.issues.stations_silent.stations = []; show({{...d, alerts: []}}); const c = [text(E('nx-care').innerHTML), E('nx-foot').innerHTML]; d.issues.stations_silent = {{read: false, stations: []}}; show({{...d, alerts: null}}); const u = E('nx-care').innerHTML;
d.layers.kind = 'home'; show({{...d, health, alerts: {LATE}}}); console.log(JSON.stringify([text(a), a, f, b, c, E('nx-care').hidden, E('nx-foot').innerHTML, u]))""")
assert all(w in r[0] for w in ("Ninth <b>box</b>".replace("<", "&lt;").replace(">", "&gt;"), "tides", "timed out", "It is loud by the river.")) and "All well." not in r[0] and "Long ago." not in r[0], ("what needs care is not all there, or too much is", r[0])
assert all(w in r[1] for w in ('href="?layout=next#data/inv-9"', 'href="?layout=next#node"', 'href="?layout=next#data/ledger"')), ("a line of what needs care does not lead to its place", r[1])
assert "Open the first one" in r[2] and "#data/inv-9" in r[2], r[2]
assert r[3][0] == "" and r[3][1] is True and "Where is it?" in r[3][2] and "#map" in r[3][2], ("a visitor is told what the people who look after the node should do", r[3])
assert "Nothing needs care" in r[4][0] and "Where is it?" in r[4][1], r[4]
assert r[5] is True and "See where it comes from" in r[6] and "#map" in r[6], r[5:7]
assert "Nothing needs care" not in r[7], ("the page says nothing needs care without having read it", r[7])
print("  · who looks after a community node reads what needs care first, each line with its way there; a visitor reads none of it")
# An alert is written for a message: several lines, signs and links. Its line here is its first sentence, and the ledger
# has the rest. A pack's daily forecast is an alert too, and nobody has to answer it.
LONG = "\U0001F30A Invented swell tomorrow, 1.2 m at 14 s. Go early.\\n\\n\U0001F7E2 First beach 6:00 https://example.org/a?b=1\\nSecond beach 7:00 www.example.org/b\\nhttps://example.org/c"
ROWS = "[" + ", ".join("{id: %d, ts: new Date(Date.now() - 36e5).toISOString(), rule_id: 'pack-q/r%d', level: 'warn', text: `%s`, buttons: [], acted_at: null, forecast: %s}" % (i, i, t, f) for i, (t, f) in enumerate([
    (LONG, "false"), ("A forecast for tomorrow.", "true"), ("\u26A0\uFE0F Smoke nearby, direction not clear. Shut the windows.", "false"),
    ("Look at https://example.org/d before you go\\nMore.", "false"), ("word " * 60, "false")])) + "]"
r = now("const d = " + D() + f"""; d.layers.kind = 'community'; NX.state.viewOnly = false; show({{...d, alerts: {ROWS}}}); const a = E('nx-care').innerHTML;
console.log(JSON.stringify([...a.matchAll(/<li><a href="([^"]*)"[^>]*><b>(.*?)<\\/b> <span>(.*?)<\\/span>/g)].map(m => m.slice(1))))""")
assert [x[1] for x in r[:3]] == ["Invented swell tomorrow, 1.2 m at 14 s.", "Smoke nearby, direction not clear.", "Look at before you go"], ("a line of what needs care is not the alert's first sentence, or a forecast is in it", r)
assert len(r) == 4 and len(r[3][1]) <= 120 and r[3][1].endswith("word\u2026"), ("a long sentence is not cut at a word", r[3:])
assert all(x[0] == "?layout=next#data/ledger" and x[2].startswith("said ") and "answered" not in x[2] for x in r), ("the line does not open the ledger, or asks for an answer this node does not take", r)
print("  · an alert is one short sentence in what needs care, with no address or sign, and a daily forecast is not in it")

h, t, empty = now("const d = " + D() + """; ANSWERS = {packs: [{id: 'council', name: 'Banyan council'}]}; d.issues.sections = [{id: 's', pack: 'council', stage: 'observe', title: {en: 'Open motions'}, expected: 3, missing: [{label: {en: 'votes'}, unit: '', place: 2}], readouts: [{value: 4, dp: 0, unit: 'motions', label: {en: 'open motions'}, sign: 1}, {value: 5, dp: 0, unit: 'pages', label: {en: 'pages'}}]},
 {id: 'n', pack: 'nobody', stage: 'observe', title: {en: 'Nobody yet'}, expected: 1, readouts: []}]; d.layers.layers.push({...d.layers.layers[0], key: 'void', pack: 'nobody', state: 'absent', figure: null}); show(d); await wait(); const h = E('nx-packs').innerHTML; console.log(JSON.stringify([h, text(h), h.includes('nobody') || h.includes('Nobody') || h.includes('data-idle')]))""")
assert "Banyan council" in t and "2 readings" in t and 'href="?layout=next#data/packs"' in h and "motions" not in t and "nx-pk" not in h and "nx-signrow" not in h and not empty, ("a pack is more than one closed line on Now", t, h[:300])
print("  · a pack is one closed line on Now, with its name and how many readings it holds, and it leads to Data")

# the sheets share one page: a name Now draws with is styled in one of them, so no other sheet can hide or move it
sheets = {f: re.sub(r"/\*.*?\*/", "", (STATIC / f).read_text(), flags=re.S) for f in re.findall(r'href="static/(next[\w-]*\.css)"', HTML)}
block = (STATIC / "next.css").read_text().split("/* Now, above and below its layers")[1].split("/* what a pack measures")[0]
for name in sorted(set(re.findall(r"^\.(nx-[\w-]+)", block, re.M))):
    homes = [f for f, css in sheets.items() if re.search(rf"(?:^|[}},])\s*\.{name}(?:,[^{{}}]*)?\s*\{{", css)]
    assert homes == ["next.css"], (name, "is styled in more than one sheet", homes)
print("  · what Now draws with is styled in one sheet only")

# the way in: Set up, This screen, says which page opens first and links both; a locked screen shows neither
setup = (STATIC / "doors-setup.js").read_text()
screen = setup[setup.index("function sScreen("):setup.index("/* the phone's unlock")]
for unlocked in ("true", "false"):
    prog = ("const DOORS_TOKEN = () => '', esc = String, D = {}, sRow = r => `<p data-key=\"${r.key}\">`;\n"
            "const SETUP = {desc: {runtime: [{key: 'UI_PAGE', value: ''}]}};\n" + screen + f"process.stdout.write(sScreen({unlocked}));")
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False)
    assert r.returncode == 0, r.stderr[-800:]
    for want in ('data-key="UI_PAGE"', '<a href="?layout=next">Open the new page</a>', '<a href="?layout=doors">Open the earlier page</a>'):
        assert (want in r.stdout) == (unlocked == "true"), ("Set up's row for the first page", unlocked, want)
print("  · Set up, This screen, says which page opens first and links both")

# a setting drawn in a section of its own is named there, and not in the section its group would put it in
names = setup[setup.index("const sHolds = "):setup.index("/* the section the address asks for")]
owner = next((line for line in setup.splitlines() if line.startswith("const sOwn = ")), "")
prog = ("const SETUP = {desc: {runtime: [{key: 'A', group: 'basics', label: 'A name'}, {key: 'UI_PAGE', group: 'basics', label: 'The first page'}, "
        "{key: 'AUTO_UPDATE', group: 'sharing', label: 'Update by itself'}]}};\n" + owner + "\n" + names
        + "console.log(JSON.stringify(['basics', 'screen', 'sharing', 'updates'].map(sHolds)));")
r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False)
assert r.returncode == 0 and json.loads(r.stdout) == ["A name", "The first page", "", "Update by itself"], (r.stdout, r.stderr[-400:])

# --- the report's own page ---------------------------------------------------------------------------------------
web = TestClient(main.app)
PAGE = (STATIC / "report.html").read_text()
assert web.get("/", params={"layout": "report"}).text == PAGE, "/?layout=report does not answer the report's page"
asked_for = re.findall(r'(?:src|href)="static/([^"#?]+)', PAGE)
assert {"next.css", "report.css", "report.js", "next-stack.js"} <= set(asked_for), asked_for
assert asked_for.index("report.js") < asked_for.index("next-stack.js"), "the sheets are read before what they stand on"
for name in asked_for:
    assert web.get(f"/static/{name}").status_code == 200, name
assert "next-core.js" not in PAGE, "the report's page reads the script that asks the node for everything"
assert re.search(r'<a [^>]*href="\?layout=report"[^>]*>.*?<span class="nx-hint">write a report</span></a>', HTML), "no key writes a report"


def layer(key, colour, read=True, figure=True):
    return {"key": key, "name": f"{key} <b>", "colour": colour, "state": "live" if figure else "absent", "usable": {},
            "time": {"word": "at", "at": "2026-12-27T06:00:00+00:00"},
            "figure": {"value": 41.0, "unit": "u", "label": "in the <b> yard", "dp": 0, "model": False} if figure else None,
            "line": "A line about it.", "reason": None if figure else "Nothing reads it yet.",
            "could": {"id": "s", "text": f"Do something about {key}.", "read": read},
            "drawing": {"kind": "hexagons", "shape": None}}


REPORT = {"schema": "report-v1", "kind": "home", "lang": "en", "rooms": True, "written_at": "2026-12-27T06:00:00+00:00",
          "tz": "UTC", "title": "This house <b>, 27 December",
          "where": {"cells": 1, "reached": 1, "outline": [[[-100, -100], [100, -100], [0, 100]]],
                    "drawing": {"cuts": {"buildings": {"shape": "buildings", "outline": [[[-100, -100], [100, -100], [0, 100]]],
                                                       "polygons": [[[[0, 0], [10, 0], [0, 10]]]], "lines": []}}},
                    "text": ["The node holds one cell."]},
          "now": ["It is warm."], "last24": ["It rained."], "do": {"text": "Open a window.", "layer": "heat"},
          "ask": {"text": "Ask who is home.", "layer": None},
          "layers": [layer("sky", "sky"), layer("air", "air", read=False), layer("soil", "soil", figure=False)],
          "around": [{"id": i, "title": f"Part {i}", "text": ["Said of it."]} for i in ("region", "land")],
          "hours": [{"key": "air", "title": "Dust", "unit": "u", "values": [None, 4] + [8] * 22}],
          "ideas": [{"title": "Plant", "why": "Shade.", "first_step": "Ask a neighbour.", "layer": "air", "read": False}],
          "missing": ["No tide yet."],
          "figures": [{"name": "Dust", "value": 41.0, "unit": "u", "at": "2026-12-27T06:00:00+00:00", "state": "live", "model": False}],
          "credits": ["Somebody's map"], "unread": 2, "unread_text": "Nobody here has read some of these yet.",
          "text": "The whole report as text."}


def written_page(steps, report=None):
    before = (f"const R = {json.dumps(report or REPORT)};"
              "STORE.planetai_admin = 'the-word'; const SAVED = []; let PRINTED = 0; globalThis.print = () => PRINTED++;"
              "document.createElement = () => ({ click() { SAVED.push({ name: this.download, href: this.href }); } });"
              "globalThis.Blob = class { constructor(p) { this.text = p.join(''); } };"
              "const BLOBS = []; URL.createObjectURL = b => { BLOBS.push(b); return 'blob:' + BLOBS.length; }; URL.revokeObjectURL = () => {};"
              "ANSWERS = { 'report/write': opt => (opt.headers.authorization === 'Bearer the-word' ? (R.kind === 'home' ? { ...R, rooms: JSON.parse(opt.body).rooms } : R) : 401) };"
              "const settle = () => new Promise(r => setTimeout(r, 20)), press = async id => { for (const f of document.getElementById(id).on.click) await f({ preventDefault() {} }); await settle(); };"
              "const el = id => document.getElementById(id);")
    return node("await fire('DOMContentLoaded'); await settle();" + steps, "next-bar.js", "report.js", "next-stack.js", before=before)


got = written_page("""
  const first = el('rp-sheet').innerHTML, one = CALLS.slice();
  await press('rp-rooms'); await press('rp-again'); await press('rp-download'); await press('rp-print');
  console.log(JSON.stringify({ first, shown: !el('rp-sheet').hidden, form: el('rp-unlock').hidden, rooms: el('rp-rooms').textContent,
    calls: CALLS.map(([path, o]) => [path, o.method, o.body]), one: one.length, saved: SAVED, text: BLOBS[0] && BLOBS[0].text, printed: PRINTED }));
""")
# the bar asks whose node this is and whether it answers questions; the report itself is one call
assert got["one"] == 3 and sorted(c_[0] for c_ in got["calls"][:2]) == ["health", "settings"], got["calls"]
got["calls"] = got["calls"][2:]
assert [c_[:2] for c_ in got["calls"]] == [["report/write", "POST"]] * 3, f"the page calls more than POST /report/write: {got['calls']}"
assert [json.loads(c_[2])["rooms"] for c_ in got["calls"]] == [True, False, False], got["calls"]
assert got["shown"] and got["form"] and got["printed"] == 1, got
assert got["text"] == REPORT["text"] and got["saved"][0]["name"].endswith(".txt"), got["saved"]
page = got["first"]
assert "<b>" not in page.replace("<b>41</b>", ""), "words from the node are not escaped"
for want in ("This house &lt;b&gt;", "It is warm.", "It rained.", "Open a window.", "Ask who is home.", "Do something about air.",
             "Nothing reads it yet.", "Part region", "Dust", "Plant", "Ask a neighbour.", "No tide yet.", "Somebody&#39;s map"):
    assert want in page or want.replace("&#39;", "'") in page, (want, page[:400])
assert page.count(REPORT["unread_text"]) == 1, "the unread line is not said once"
assert page.index("Do something about sky.") < page.index(REPORT["unread_text"]) < page.index("Do something about air."), \
    "the unread line is not where the first unread sentence stands"
assert page.count('class="nx-sheet"') >= 3 and 'data-colour="soil"' in page, "a layer has no sheet of its own"
print("  · the report's page asks POST /report/write and nothing else, and draws what that answer holds")

got = written_page("""
  console.log(JSON.stringify({ rooms: el('rp-rooms').hidden, note: el('rp-note').textContent }));
""", report={**REPORT, "kind": "community", "rooms": False, "ask": None})
assert got["rooms"] is True, "a community is offered its rooms"
assert "sent nothing" in got["note"] and "recognise" in got["note"], got["note"]

got = written_page("""
  console.log(JSON.stringify({ html: el('rp-sheet').innerHTML }));
""", report={**REPORT, "where": {**REPORT["where"], "ground": {}, "places": [{"state": "read"}, {"state": "read", "roof": 12}]}})
assert "Where it is" in got["html"] and "All the cells" not in got["html"], "ground with no share prints a label with nothing after it"
assert "roofs 12%" in got["html"] and "<li></li>" not in got["html"], "a cell with no share is a number with nothing after it"

got = written_page("""console.log(JSON.stringify(el('rp-sheet').innerHTML));""", report={**REPORT, "figures": [
    {"name": "The year of the first count", "value": 2016, "unit": "", "at": "2026-10-01", "state": "held", "model": False},
    {"name": "Buildings", "value": 12345, "unit": "", "at": "2026-10-01", "state": "held", "model": False}]})
assert "<dd>2016 " in got and "<dd>12,345 " in got, "a year is printed as a year, and a thousand gets its comma from ten thousand on, as in the sentences"
got = written_page("""console.log(JSON.stringify(el('rp-sheet').innerHTML));""", report={**REPORT, "tz": "America/New_York", "figures": [
    {"name": "Trees", "value": 12, "unit": "%", "at": "2026-10-01", "state": "live", "model": False},
    {"name": "Dust", "value": 41.0, "unit": "u", "at": "2026-12-27T02:00:00+00:00", "state": "live", "model": False}]})
assert "1 October 2026" in got and "30 September" not in got, "a day with no hour is read as midnight somewhere else"
assert "26 December 2026" in got, "a time is not on the node's own clock"
print("  · a figure known by its day keeps that day, whatever the zone")

got = written_page("""
  const hold = ANSWERS['report/write'], bodies = () => CALLS.filter(([p]) => p === 'report/write').map(([, o]) => JSON.parse(o.body).rooms);
  ANSWERS['report/write'] = 'down'; await press('rp-rooms'); ANSWERS['report/write'] = hold; await press('rp-again');
  console.log(JSON.stringify({ asked: bodies(), key: el('rp-rooms').textContent }));
""")
assert got == {"asked": [True, False, True], "key": "Without the rooms"}, ("a choice the node never answered is kept", got)
print("  · the rooms change only when the node has answered")

got = written_page("""
  const hold = ANSWERS['report/write'], keys = () => ['rp-rooms', 'rp-again'].map(id => !!el(id).disabled); let go; const wait = new Promise(r => { go = r; });
  const before = keys(); ANSWERS['report/write'] = 'down'; const ask = globalThis.fetch; globalThis.fetch = async (...x) => { await wait; return ask(...x); }; document.activeElement = el('rp-rooms');
  let back = 0; el('rp-rooms').focus = () => { back++; }; const one = press('rp-rooms'); await settle(); const during = keys(); go(); await one;
  console.log(JSON.stringify({ before, during, after: keys(), back, said: el('rp-status').textContent }));
""")
assert got == {"before": [False, False], "during": [True, True], "after": [False, False], "back": 1, "said": "The node did not answer. Try again in a moment."}, ("a key that does nothing looks as if it did", got)
print("  · while the node writes, the keys that ask it again are off, and the keyboard stays where it was")

got = written_page("""
  let go; const wait = new Promise(r => { go = r; }); ANSWERS['report/write'] = 'down'; const ask = globalThis.fetch; globalThis.fetch = async (...x) => { await wait; return ask(...x); };
  document.activeElement = el('rp-rooms'); let back = 0; el('rp-rooms').focus = () => { back++; };
  const one = press('rp-rooms'); await settle(); document.activeElement = el('rp-print'); go(); await one;
  console.log(JSON.stringify([back, el('rp-status').textContent]));
""")
assert got == [0, "The node did not answer. Try again in a moment."], "the keyboard was taken from the key the reader had moved on to"
print("  · a reader who moves on while the node writes keeps the keyboard where it went")

got = written_page("""
  STORE.planetai_admin = 'old'; await press('rp-again');
  const locked = { sheet: el('rp-sheet').hidden, kept: el('rp-sheet').innerHTML, form: el('rp-unlock').hidden };
  el('rp-admin').value = 'the-word'; for (const f of el('rp-unlock').on.submit) await f({ preventDefault() {} }); await settle();
  console.log(JSON.stringify({ locked, after: el('rp-sheet').hidden, form: el('rp-unlock').hidden }));
""")
assert got["locked"] == {"sheet": True, "kept": "", "form": False} and got["after"] is False and got["form"] is True, got
print("  · an old token brings the form and takes the report off the screen")

got = node("""localStorage.setItem('planetai_admin', 'old'); localStorage.setItem('planetai_act', 'good');
ANSWERS.mine = o => (JSON.stringify(o.headers).includes('good') ? {n: 1} : 401);
const [held] = await NX.kept('mine'); ANSWERS.mine = 'down';
const [still, late] = await NX.kept('mine', held); console.log(JSON.stringify({held, still, late}));""")
assert got == {"held": {"n": 1}, "still": {"n": 1}, "late": True}, ("what the second token read goes when the node is silent", got)
print("  · an answer is kept for the token that got it, also after the first one was refused")

# --- the place's report and the week's, on the same page ---------------------------------------------------------
def other_page(where, answers, steps, key=True):
    """The report's page opened at #place or #week, with its scripts in the order the page loads them."""
    before = (f"ANSWERS = {json.dumps(answers)}; HISTORY[0] = {json.dumps(where)};"
              + ("STORE.planetai_admin = 'the-word';" if key else "")
              + "let PRINTED = 0; const SHOWN = []; globalThis.print = () => { PRINTED++; SHOWN.push(document.getElementById('rp-sheet').innerHTML); };"
              "document.body = { toggleAttribute(k, on) { this[k] = on; } };"
              "globalThis.history = { replaceState(a, b, to) { HISTORY[STEP] = to.slice(to.indexOf('#')); } };"
              "const el = id => document.getElementById(id); el('rp-unlock').hidden = true; const settle = () => new Promise(r => setTimeout(r, 20));"
              "const press = async id => { for (const f of el(id).on.click) await f({ preventDefault() {} }); await settle(); };"
              "const calls = () => CALLS.map(([path, o, url]) => [path, o.method || 'GET', !!(o.headers || {}).authorization, url || '']);")
    return node("await fire('DOMContentLoaded'); await settle();" + steps, "next-bar.js", "report.js", "report-place.js", "report-week.js", "next-stack.js", before=before)


HOME = {"kind": "home", "node": "Our <b> node", "city": "Somewhere", "place": "Our <b> street", "tz": "UTC", "version": "0.95",
        "cell": {"id": "8a65", "caption": "the 1.5 ha around the node"}}
LINE = {"id": "needs", "heading": "What people <b> need", "lines": ["Shade <b> on the walk."]}
AVENUE = {"id": "a", "title": "Plant <b>", "layer": "Streets", "action": "Build", "why": "It is hot <b>.", "first_step": "One tree <b>.", "with": "them <b>"}
PLACE = {"health": HOME, "settings": {}, "layers": {"layers": [{**layer("sky", "sky"), "licence": {"credit": "Map makers"}}, layer("soil", "soil", figure=False)]},
         "place/reading": {"rules": {"sections": [LINE], "avenues": [AVENUE], "blind": [{"what": "Noise <b>", "command": "listen"}]}, "written": None,
                           "state": "none", "can_write": True, "credits": ["Somebody's map · Map makers", "© Map makers, ODbL"]},
         "forecast": {"attribution": "The weather office · Somebody's map", "days": []},
         "earth": {"changes": [{"year_a": 2024, "year_b": 2025, "hectares_over_threshold": 3.2, "radius_m": 1500},
                               {"year_a": 2016, "year_b": 2025, "hectares_over_threshold": 99, "radius_m": 1500}]},
         "place/report.pdf": {}}
SEE = "console.log(JSON.stringify({ html: el('rp-sheet').innerHTML, form: el('rp-unlock').hidden, calls: calls(), ready: document.documentElement.dataset.preport || '', again: el('rp-again').hidden, note: el('rp-status').textContent }));"
got = other_page("#place", PLACE, SEE)
assert {c[0] for c in got["calls"]} == {"health", "settings", "layers", "place/reading", "forecast", "earth", "place/report.pdf"}, got["calls"]
assert all(c[1] == ("HEAD" if c[0] == "place/report.pdf" else "GET") for c in got["calls"]), "the place's report asks the node to write something by itself"
assert got["ready"] == "ready" and got["again"] is False, got["ready"]
page = got["html"]
assert "<b>" not in re.sub(r"<b>([\d.,]+|First step)</b>", "", page), "words from the node are not escaped"
for want in ("Our &lt;b&gt; street", "What people &lt;b&gt; need", "Plant &lt;b&gt;", "One tree &lt;b&gt;.", "Noise &lt;b&gt;", "8a65", "2024 and 2025", "3.2"):
    assert want in page, (want, page[:600])
assert "2016 and 2025" not in page, "a change over several years stands in a table of single years"
credits = page[page.index("<h2>Sources"):]
assert credits.count("Map makers") == 1 and credits.count("s map") == 1 and credits.count("The weather office") == 1, credits
got = other_page("#place", {**PLACE, "health": {**HOME, "kind": "community"}}, SEE, key=False)
assert got["again"] is True and got["form"] is True, "a visitor is offered the model"
got = other_page("#place", {**PLACE, "layers": 401}, SEE)
assert got["html"] == "" and got["form"] is False and "place/reading" not in {c[0] for c in got["calls"]}, "a node that keeps its layers to its people is still asked for the rest"
got = other_page("#place", {**PLACE, "health": "down"}, SEE)
assert got["ready"] == "failed" and got["html"] == "" and "did not answer" in got["note"], got
print("  · the place's report reads what the node already answers, says each source once, and asks for the key when the node does")

WEEKS = json.loads((ROOT / "tests" / "visual" / "weekly-fixture.json").read_text())
LOOK = ("const weekly = () => calls().filter(c => c[0] === 'weekly').map(c => [c[2], new URL('http://n/' + c[3]).searchParams.get('sensors'), new URL('http://n/' + c[3]).searchParams.get('bad')]);"
        "const look = () => ({ html: el('rp-sheet').innerHTML, weekly: weekly(), hash: location.hash, rooms: el('rp-rooms').hidden, key: el('rp-rooms').textContent, held: document.body['data-rooms'],"
        " print: el('rp-print').hidden, printed: PRINTED, form: el('rp-unlock').hidden, asked: calls().map(c => c[0]), note: el('rp-status').textContent });")
# the node answers the bare week until a sensor is picked; here the picked one each time, which is what the second answer is
week = {"health": HOME, "settings": {}, "weekly": {**WEEKS["picked"], "node": "Our <b> node"}, "smoke": {"days": [], "months": []}}
first_ones = ",".join(s["id"] for s in WEEKS["picked"]["sensors"][:WEEKS["picked"]["max_sensors"]])
got = other_page("#week", week, LOOK + "const a = look(); await press('rp-print'); console.log(JSON.stringify([a, look()]));")
one, two = got
assert one["weekly"] == [[True, "", ""], [True, first_ones, ""]], ("the week opens on a list and not on a week", one["weekly"])
assert "smoke" not in one["asked"] and one["rooms"] is False and one["key"] == "Without the rooms" and one["held"] is True, one
assert "Our &lt;b&gt; node" in one["html"] and "Our <b>" not in one["html"] and one["print"] is False
assert f"s={first_ones.replace(',', '%2C')}" in one["hash"] and "wk=2026-11-16" in one["hash"], one["hash"]
assert two["printed"] == 1 and two["weekly"][2:] == [[False, "", ""], [False, first_ones, ""]] and two["held"] is False, \
    ("a printed week is asked for with the key, so it may name a room", two["weekly"])
got = other_page("#week", {**week, "health": {**HOME, "kind": "community"}}, LOOK + "console.log(JSON.stringify(look()));")
assert got["rooms"] is True and got["held"] is False and not any(c[0] for c in got["weekly"]) and "smoke" in got["asked"], ("a community's week is its visitors' week", got)
got = other_page("#week?m=pm25&s=out-a&bad=35", week, LOOK + "console.log(JSON.stringify(look()));", key=False)
assert got["weekly"] == [[False, "out-a", "35"]] and "m=pm25" in got["hash"] and "s=out-a" in got["hash"] and "bad=35" in got["hash"], got["hash"]
assert got["rooms"] is True, "the rooms are offered to a reader with no key"
got = other_page("#week", {**week, "weekly": 401}, LOOK + "console.log(JSON.stringify(look()));", key=False)
assert got["form"] is False and got["html"] == "", "a week kept to the node's people does not say how to open it"
got = other_page("#week", {**week, "weekly": "down"}, LOOK + "console.log(JSON.stringify(look()));")
assert "did not answer" in got["note"], got["note"]
print("  · the week opens on a week, keeps its choices in the address, and is printed from what a stranger may read")

# --- the earlier page is one link away, and no other link of this page goes there ---------------------------------
FILES = re.findall(r'src="static/([\w.-]+\.js)"', HTML)
for name in FILES + ["report.js", "report-place.js", "report-week.js", "report.html", "setup.html"]:
    found = [line.strip() for line in (STATIC / name).read_text().splitlines() if "layout=doors" in line]
    assert len(found) == (1 if name == "next-core.js" else 0), (name, "leads to the earlier page", found)
assert HTML.count("layout=doors") == 2, "the new page names the earlier one in its way back and in its foot, and nowhere else"
print("  · no link of the new page leads to the earlier one, except the one that says so")

print("next page: PASS")
