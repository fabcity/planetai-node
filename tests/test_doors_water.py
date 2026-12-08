"""Place's Where water gathers: the layer (off), its label, note and credit, the inspector's lines and the figures' row
(doors-placemap.js :: LAYERS, WGW, lowLabel, lowRows, lowFacts; doors-place.js :: lowRow), in en, id and es, in the three
states of GET /terrain/low (points, none found, not fetched) and not shown.

JSON goes through a temp file, never argv.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
if not shutil.which("node"):
    print("  ✓ doors-water: node not installed (skipped)")
    sys.exit(0)

EVIL = '<img src=x onerror=1>"&'
ATTR = "produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014"
PTS = [{"id": "a", "lat": -8.8, "lon": 115.2, "upslope_ha": 3.2, "hollow_m": 0.4, "water_24h_m3": 1920, "yes_days": 0},
       {"id": "b", "lat": -8.81, "lon": 115.21, "upslope_ha": 0.8, "hollow_m": 0.1, "water_24h_m3": None, "yes_days": 3},
       {"id": "c", "lat": -8.82, "lon": 115.22, "upslope_ha": 12.4, "hollow_m": 1.0, "water_24h_m3": 7440, "yes_days": 1}]
CASES = {
    "points": {"schema": "low-points-v0", "points": PTS, "attribution": ATTR, "model": "m"},
    "one": {"schema": "low-points-v0", "points": PTS[:1], "attribution": ATTR},
    "none": {"schema": "low-points-v0", "points": [], "none": True, "attribution": ATTR},
    "unfetched": {"schema": "low-points-v0", "state": "not fetched"},
    "hidden": {"schema": "low-points-v0", "state": "not shown"},
    "evil": {"schema": "low-points-v0", "points": [{**PTS[0], "id": EVIL}], "attribution": EVIL},
    "off": None,
}
with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp) / "c.json"
    p.write_text(json.dumps(CASES))
    prog = f"""
const fs = require('fs'), vm = require('vm');
const pm = fs.readFileSync('./app/static/doors-placemap.js', 'utf8'), pl = fs.readFileSync('./app/static/doors-place.js', 'utf8');
const lift = (src, n) => src.match(new RegExp('^(?:async )?function ' + n + '\\\\([\\\\s\\\\S]*?\\\\n}}\\\\n', 'm'))[0];
const cases = JSON.parse(fs.readFileSync({json.dumps(str(p))}, 'utf8')), out = {{ layer: {{}}, row: {{}}, fact: {{}}, label: {{}}, credit: {{}} }};
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({{ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }}[c]));
const layers = pm.match(/const LAYERS = \\[[\\s\\S]*?\\n\\];/)[0];
out.def = vm.runInNewContext(layers + '; LAYERS.find(l => l.id === "lowpoints")');
out.on = vm.runInNewContext(layers + '; LAYERS.filter(l => l.on).map(l => l.id)');
for (const loc of ['en', 'id', 'es']) {{
  out.layer[loc] = {{}}; out.row[loc] = {{}}; out.fact[loc] = {{}}; out.label[loc] = {{}};
  for (const [k, T] of Object.entries(cases)) {{
    const c = {{ D: {{ health: {{ locale: loc }} }}, PM: {{ low: T, on: {{ lowpoints: true }} }}, esc, num: (key, v, cmp) => `<span data-num="${{key}}">${{v}}</span>`, prov: w => `[${{w}}]`, window: {{}} }};
    vm.createContext(c);
    vm.runInContext(layers + '\\n' + pm.match(/^const WGW = [\\s\\S]*?\\n}};/m)[0] + '\\n' + pm.match(/^const wgw = .*$/m)[0] + '\\n' + pm.match(/^const WGLOC = .*$/m)[0] + '\\n' + pm.match(/^const wgPts = .*$/m)[0] + '\\n' + pm.match(/^const wgHa = .*$/m)[0]
      + '\\n' + lift(pm, 'lowLabel') + lift(pm, 'lowRows') + lift(pm, 'lowFacts') + lift(pl, 'lowRow')
      + 'window.waterWords = wgw; window.waterHa = wgHa; window.waterPts = wgPts; lowRows();'
      + 'this.l = LAYERS.find(l => l.id === "lowpoints"); this.labels = ((PM.low || {{}}).points || []).map(lowLabel);'
      + 'this.fact = ((PM.low || {{}}).points || []).slice(0, 1).map(q => lowFacts(q, (a, b) => `<i>${{a}}=${{b}}</i>`, h => `<u>${{h}}</u>`)).join("");'
      + 'this.r = [lowRow(PM.low, true), lowRow(PM.low, false)];', c);
    out.layer[loc][k] = {{ l: c.l, onAfter: !!c.l.on }}; out.row[loc][k] = c.r; out.fact[loc][k] = c.fact; out.label[loc][k] = c.labels;
  }}
}}
/* the real code path with a hostile attribution: the layer's note as about() builds it, and the credit as credits() sets it */
out.hostile = {{}};
for (const loc of ['en', 'id', 'es']) {{
  const sunk = {{ text: null, html: null }}, el = {{ set textContent(v) {{ sunk.text = v; }}, set innerHTML(v) {{ sunk.html = v; }} }};
  const c = {{ D: {{ health: {{ locale: loc }} }}, PM: {{ low: cases.evil, on: {{ lowpoints: true }}, map: null, meta: null, flat: false }}, esc, window: {{}}, SAT_MAX: 15, WH: '', UNLOCK_AT: '', FLAT: [],
    DOORS_TOKEN: () => 't', $: () => el }}; vm.createContext(c);
  vm.runInContext(layers + '\\n' + pm.match(/^const WGW = [\\s\\S]*?\\n}};/m)[0] + '\\n' + pm.match(/^const wgw = .*$/m)[0] + '\\n' + pm.match(/^const WGLOC = .*$/m)[0] + '\\n' + pm.match(/^const wgPts = .*$/m)[0] + '\\n' + pm.match(/^const wgHa = .*$/m)[0]
    + '\\n' + lift(pm, 'lowLabel') + lift(pm, 'lowRows') + lift(pm, 'about') + lift(pm, 'creditList') + pm.match(/^function credits\\(\\) .*$/m)[0]
    + 'lowRows(); this.note = about(LAYERS.find(l => l.id === "lowpoints")).long; credits(); this.list = creditList();', c);
  out.hostile[loc] = {{ note: c.note, list: c.list, sunk }};
}}
const cc = {{ PM: {{ on: {{ lowpoints: true }}, low: cases.points }} }}; vm.createContext(cc);
out.aboutEsc = /esc\\(l\\.sub\\)/.test(pm) && /el\\.textContent = creditList\\(\\)/.test(pm);
out.six = /sort\\(\\(x, y\\) => \\+y\\.upslope_ha - \\+x\\.upslope_ha\\)\\.slice\\(0, 6\\)/.test(pm);
out.creditSrc = /where water gathers: ' \\+ PM\\.low\\.attribution/.test(pm);
out.drawn = /id: 'lowpoints'/.test(pm) && /id: 'lowpoints-l'/.test(pm) && /id === 'lowpoints' \\? \\{{ kind: 'low'/.test(pm) && /window\\.placeWater = \\(\\) => \\{{ setLayer\\('lowpoints', true\\); if \\(PM\\.map\\) fly\\(8\\); \\}};/.test(pm);
out.asked = /ask\\('terrain\\/low'\\)/.test(pm) && /doorsFetch\\('\\/terrain\\/low'\\)/.test(pl);
console.log(JSON.stringify(out));
"""
    _p = subprocess.run(["node"], input=prog, capture_output=True, text=True)
    if _p.returncode:
        print(_p.stderr[-1500:])
        sys.exit(1)
    r = json.loads(_p.stdout)

fails: list[str] = []


def check(ok, msg):
    if not ok:
        fails.append(msg)


strip = lambda h: re.sub(r"<[^>]+>", "", h)
d = r["def"]
check(d["on"] is False and d["cake"] == "water" and d["pack"] == "terrain" and d["src"] == "Copernicus DEM" and d["empty"] is True, f"the layer: {d}")
check(d["name"] == "Water gathers" and d["sub"] == "from the shape of the ground, 30 m", f"its words: {d}")
check("lowpoints" not in r["on"], "off by default")
for loc, nm in (("en", "Water gathers"), ("id", "Air berkumpul"), ("es", "Agua acumulada")):
    got = r["layer"][loc]["points"]["l"]["name"]
    check(got == nm and len(got) <= 14, f"{loc}: the toggle name fits the column: {got}")
check(r["six"], "the map labels the largest six")
for loc, h in r["hostile"].items():
    check("<img" not in h["note"] and "&lt;img" in h["note"], f"{loc}: the layer note, built by about(), has no live element: {h['note'][:120]}")
    check(h["sunk"]["html"] is None and h["sunk"]["text"] and EVIL in h["sunk"]["text"], f"{loc}: credits() sets text, never html")
    check(any(EVIL in c for c in h["list"]) and not any("<script" in c for c in h["list"]), f"{loc}: the credit list carries the notice as a string")
# the number format follows the node's language
check("3.2 ha drains here" in r["label"]["en"]["points"][0], "en: 3.2")
check(r["label"]["id"]["points"][0].startswith("3,2 ha mengalir ke sini · 1.920 m³"), f"id: 3,2 and 1.920: {r['label']['id']['points'][0]}")
check(r["label"]["es"]["points"][0].startswith("3,2 ha drenan aquí · 1920 m³"), f"es: 3,2: {r['label']['es']['points'][0]}")
check("drains 3.2 ha" in r["row"]["en"]["one"][0] and "dari 3,2 ha" in r["row"]["id"]["one"][0] and "drena 3,2 ha" in r["row"]["es"]["one"][0], "the row follows the node's format too")
# a state without points: the row says the state, the layer says nothing and draws nothing, and neither says none
for loc in ("en", "id", "es"):
    for st in ("unfetched", "hidden"):
        L = r["layer"][loc][st]["l"]
        check(L["empty"] is True, f"{loc} {st}: draws nothing")
        check("Nowhere" not in json.dumps(L) and "Tidak ada tempat" not in json.dumps(L) and "Ningún lugar" not in json.dumps(L), f"{loc} {st}: the layer never says none: {L}")
        check(r["row"][loc][st][0] != "", f"{loc} {st}: the row says the state")
ev = r["layer"]["en"]["evil"]["l"]
esc_ = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
check("<img" not in esc_(ev["sub"]) and EVIL in ev["sub"], "a hostile attribution reaches the note only through esc")
check(r["drawn"] and r["asked"] and r["creditSrc"], "marks, labels, the pick, the way up and the credit are wired")

en = r["label"]["en"]["points"]
check(en[0] == "3.2 ha drains here · 1,920 m³ if the forecast’s rain all ran off · Nobody has confirmed water here yet", en[0])
check(en[1] == "0.8 ha drains here · Water stood here on 3 days", f"no rain figure, no m³: {en[1]}")
check(en[2].endswith("Water stood here on 1 day") and en[2].startswith("12 ha drains here"), en[2])
check(r["label"]["id"]["points"][0].endswith("Belum ada yang memastikan ada air di sini") and "mengalir ke sini" in r["label"]["id"]["points"][0], r["label"]["id"]["points"][0])
check(r["label"]["es"]["points"][1].endswith("El agua se acumuló aquí durante 3 días"), r["label"]["es"]["points"][1])

for loc, street in (("en", "it sees the street, not the yard"), ("id", "melihat jalan, bukan pekarangan"), ("es", "ve la calle, no el patio")):
    L = r["layer"][loc]
    pl = L["points"]["l"]
    check(pl["empty"] is False and street in pl["sub"] and ATTR in pl["sub"], f"{loc}: the layer note carries the model sentence and the Copernicus notice: {pl['sub']}")
    check(not pl["on"] and not L["points"]["onAfter"], f"{loc}: still off")
    check(L["none"]["l"]["empty"] is True and L["unfetched"]["l"]["empty"] is True and L["hidden"]["l"]["empty"] is True, f"{loc}: no point, no draw")
    rows = r["row"][loc]
    pg, rp = rows["points"]
    check(street in pg and 'data-k="lowpoints"' in pg and 'id="plowgo"' in pg and "plowgo" not in rp, f"{loc}: the row says it sees the street, and links up only on the page: {pg}")
    check(street in r["fact"][loc]["points"], f"{loc}: the inspector says it too: {r['fact'][loc]['points']}")
    check("<code>" not in rows["none"][0] and street not in rows["none"][0], f"{loc}: none found is the brief's sentence alone")
    check("planetai run terrain fetch" in rows["unfetched"][0] and "<code>" in rows["unfetched"][0], f"{loc}: not fetched names the command: {rows['unfetched'][0]}")
    check(rows["off"] == ["", ""], f"{loc}: pack off, no row")
    check("<img" not in rows["evil"][0] and "<img" not in r["fact"][loc]["evil"], f"{loc}: escaped: {rows['evil'][0]} {r['fact'][loc]['evil']}")
pg = strip(r["row"]["en"]["points"][0])
check("3 places in this cell; the largest drains 12 ha" in pg, pg)
check("1 place in this cell, and it drains 3.2 ha" in strip(r["row"]["en"]["one"][0]), strip(r["row"]["en"]["one"][0]))
check("Nowhere in this cell gathers much water, by the shape of the ground." in strip(r["row"]["en"]["none"][0]), strip(r["row"]["en"]["none"][0]))
check("Run planetai run terrain fetch to find them." in strip(r["row"]["en"]["unfetched"][0]), strip(r["row"]["en"]["unfetched"][0]))
check(r["layer"]["en"]["unfetched"]["l"]["why"] == "planetai run terrain fetch", "the layer row names the fetch")
check(not any(w in pg for w in ("undefined", "null", "NaN")), f"no stray word: {pg}")

if fails:
    print("\n".join("  x " + f for f in fails))
    sys.exit(1)
print("  ✓ doors-water: the layer is off; label, note, credit, inspector and row in en, id, es; points, none, not fetched, not shown")
