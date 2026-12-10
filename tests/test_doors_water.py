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
LINED = [{"id": "a", "lat": -8.8, "lon": 115.2, "upslope_ha": 3.2, "hollow_m": 0.4, "water_24h_m3": 1920, "yes_days": 3, "needed": 3, "line_mm": 40.0, "no_above": 1},
         {"id": "b", "lat": -8.81, "lon": 115.21, "upslope_ha": 0.8, "hollow_m": 0.1, "water_24h_m3": None, "yes_days": 4, "needed": 3, "line_mm": None, "no_above": 2},
         {"id": "c", "lat": -8.82, "lon": 115.22, "upslope_ha": 12.4, "hollow_m": 1.0, "water_24h_m3": 7440, "yes_days": 2, "needed": 3, "line_mm": None, "no_above": 0},
         {"id": "d", "lat": -8.83, "lon": 115.23, "upslope_ha": 1.5, "hollow_m": 0.2, "water_24h_m3": None, "yes_days": 0, "needed": 3, "line_mm": None, "no_above": 0},
         {"id": "e", "lat": -8.84, "lon": 115.24, "upslope_ha": 1.5, "hollow_m": 0.2, "water_24h_m3": None, "yes_days": 5, "needed": 3, "line_mm": None, "no_above": 3}]
CASES = {
    "points": {"schema": "low-points-v0", "points": PTS, "attribution": ATTR, "model": "m"},
    "lined": {"schema": "low-points-v0", "points": LINED, "attribution": ATTR, "alert": {"point": "a", "mm": 41, "line_mm": 40.0, "days": 3}},
    "lined_quiet": {"schema": "low-points-v0", "points": LINED, "attribution": ATTR, "alert": None},
    "lined_none": {"schema": "low-points-v0", "points": LINED[2:4], "attribution": ATTR, "alert": None},
    "lined_held": {"schema": "low-points-v0", "points": LINED[1:2], "attribution": ATTR, "alert": None},
    "old": {"schema": "low-points-v0", "points": PTS, "attribution": ATTR},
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
      + '\\n' + pm.match(/^const lowOpen = .*$/m)[0] + '\\n' + lift(pm, 'lowShort') + lift(pm, 'lowState') + lift(pm, 'lowLabel') + lift(pm, 'lowRows') + lift(pm, 'lowFacts') + lift(pl, 'lowRow')
      + 'window.waterWords = wgw; window.waterHa = wgHa; window.waterPts = wgPts; lowRows();'
      + 'this.l = LAYERS.find(l => l.id === "lowpoints"); this.labels = ((PM.low || {{}}).points || []).map(lowLabel); this.short = ((PM.low || {{}}).points || []).map(lowShort);'
      + 'this.fact = ((PM.low || {{}}).points || []).slice(0, 1).map(q => lowFacts(q, (a, b) => `<i>${{a}}=${{b}}</i>`, h => `<u>${{h}}</u>`)).join("");'
      + 'this.r = [lowRow(PM.low, true), lowRow(PM.low, false)];', c);
    out.layer[loc][k] = {{ l: c.l, onAfter: !!c.l.on }}; out.row[loc][k] = c.r; out.fact[loc][k] = c.fact; out.label[loc][k] = c.labels; (out.short = out.short || {{}})[loc] = out.short[loc] || {{}}; out.short[loc][k] = c.short;
  }}
}}
/* the real code path with a hostile attribution: the layer's note as about() builds it, and the credit as credits() sets it */
out.hostile = {{}};
for (const loc of ['en', 'id', 'es']) {{
  const sunk = {{ text: null, html: null }}, el = {{ set textContent(v) {{ sunk.text = v; }}, set innerHTML(v) {{ sunk.html = v; }} }};
  const c = {{ D: {{ health: {{ locale: loc }} }}, PM: {{ low: cases.evil, on: {{ lowpoints: true }}, map: null, meta: null, flat: false }}, esc, window: {{}}, SAT_MAX: 15, WH: '', UNLOCK_AT: '', FLAT: [],
    DOORS_TOKEN: () => 't', $: () => el }}; vm.createContext(c);
  vm.runInContext(layers + '\\n' + pm.match(/^const WGW = [\\s\\S]*?\\n}};/m)[0] + '\\n' + pm.match(/^const wgw = .*$/m)[0] + '\\n' + pm.match(/^const WGLOC = .*$/m)[0] + '\\n' + pm.match(/^const wgPts = .*$/m)[0] + '\\n' + pm.match(/^const wgHa = .*$/m)[0]
    + '\\n' + pm.match(/^const lowOpen = .*$/m)[0] + '\\n' + lift(pm, 'lowState') + lift(pm, 'lowLabel') + lift(pm, 'lowRows') + lift(pm, 'about') + lift(pm, 'creditList') + pm.match(/^function credits\\(\\) .*$/m)[0]
    + 'lowRows(); this.note = about(LAYERS.find(l => l.id === "lowpoints")).long; credits(); this.list = creditList();', c);
  out.hostile[loc] = {{ note: c.note, list: c.list, sunk }};
}}
const cc = {{ PM: {{ on: {{ lowpoints: true }}, low: cases.points }} }}; vm.createContext(cc);
out.aboutEsc = /esc\\(l\\.sub\\)/.test(pm) && /el\\.textContent = creditList\\(\\)/.test(pm);
out.keys = vm.runInNewContext(pm.match(/^const WGW = [\\s\\S]*?\\n}};/m)[0] + '; ({{ missing: [...Object.keys(WGW.en).filter(k => !(k in WGW.id) || !(k in WGW.es))] }})');
out.six = /sort\\(\\(x, y\\) => \\+y\\.upslope_ha - \\+x\\.upslope_ha\\)\\.slice\\(0, 6\\)/.test(pm);
out.creditSrc = /where water gathers: ' \\+ PM\\.low\\.attribution/.test(pm);
out.drawn = /id: 'lowpoints'/.test(pm) && /id: 'lowpoints-l'/.test(pm) && /id === 'lowpoints' \\? \\{{ kind: 'low'/.test(pm) && /window\\.placeWater = \\(\\) => \\{{ setLayer\\('lowpoints', true\\); if \\(PM\\.map\\) fly\\(8\\); \\}};/.test(pm);
out.shortDrawn = /id: 'lowpoints-l', data: lab, getPosition: lngLat, getText: lowShort,/.test(pm) && /lab = \\[\\.\\.\\.six, \\.\\.\\.P\\.filter\\(q => lowOpen\\(q\\) && !six\\.includes\\(q\\)\\)\\]/.test(pm)
  && /getLineColor: q => A\\(lowOpen\\(q\\) \\? OVER : WATER/.test(pm) && /OVER = \\[230, 32, 56\\]/.test(pm) && /getTextAnchor: q => \\(east\\(q\\) \\? 'end' : 'start'\\)/.test(pm);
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
street_of = {"en": "it sees the street, not the yard", "id": "melihat jalan, bukan pekarangan", "es": "ve la calle, no el patio"}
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

# the count, the line and the open alert
L = lambda loc, case="lined": r["label"][loc][case]
check(L("en")[0].endswith("Water stood here on 3 days · alert from 40 mm of forecast rain · 41 mm forecast in the next 24 hours: at or above this place’s line"), L("en")[0])
check(L("en")[1].endswith("Water stood here on 4 days, but 2 days with more rain stayed dry, so there is no alert line yet") and "forecast in the next" not in L("en")[1], L("en")[1])
check(L("en")[2].endswith("Water stood here on 2 of the 3 days an alert needs"), L("en")[2])
check(L("en")[3].endswith("Nobody has confirmed water here yet · an alert needs 3 such days"), L("en")[3])
check(L("en")[4].endswith("but 3 days with more rain stayed dry, so there is no alert line yet"), L("en")[4])
check(L("en", "lined_quiet")[0].endswith("alert from 40 mm of forecast rain"), "no alert: no open sentence")
check(L("id")[0].endswith("peringatan mulai dari 40 mm hujan prakiraan · Prakiraan 41 mm dalam 24 jam ke depan: sama dengan atau di atas ambang tempat ini"), L("id")[0])
check(L("id")[2].endswith("pada 2 dari 3 hari yang dibutuhkan peringatan") and L("id")[3].endswith("peringatan membutuhkan 3 hari seperti itu"), str(L("id")[2:4]))
check(L("es")[0].endswith("alerta desde 40 mm de lluvia pronosticada · Pronóstico de 41 mm en las próximas 24 horas: igual o por encima del umbral de este lugar"), L("es")[0])
check(L("es")[2].endswith("en 2 de los 3 días que necesita una alerta") and L("es")[3].endswith("una alerta necesita 3 días así"), str(L("es")[2:4]))
# the map's own label is a few words; the sentences above are the inspector's, after a tap
S = lambda loc, case="lined": r["short"][loc][case]
check(S("en") == ["41 mm forecast · line 40 mm", "4 days, no line yet", "2 of 3 days", "0 of 3 days", S("en")[4]] and S("en")[4].endswith("days, no line yet"), f"en short: {S('en')}")
check(S("en", "lined_quiet")[0] == "line 40 mm", f"no alert, the line alone: {S('en', 'lined_quiet')[0]}")
check(S("id")[:4] == ["prakiraan 41 mm · ambang 40 mm", "4 hari, belum ada ambang", "2 dari 3 hari", "0 dari 3 hari"], f"id short: {S('id')}")
check(S("es")[:4] == ["pronóstico 41 mm · umbral 40 mm", "4 días, todavía sin umbral", "2 de 3 días", "0 de 3 días"], f"es short: {S('es')}")
check(all(len(t) <= 32 and "ha" not in t.split() and "m³" not in t for loc in ("en", "id", "es") for k in r["short"][loc] for t in r["short"][loc][k]), "a map label is short and leaves the drainage and the m³ to the inspector")
check(all(re.fullmatch(r"\d+ (days|hari|días)", t) for loc in ("en", "id", "es") for t in r["short"][loc]["old"]), f"an older body: the days alone: {r['short']['en']['old']}")
check(r["shortDrawn"], "the map draws the short label, labels the alerting point always, draws it in the row mark's red, and flips a label east of the middle")
check("drains here" in r["fact"]["en"]["lined"] and "at or above this place’s line" in r["fact"]["en"]["lined"], f"the tapped point still says the whole sentence: {r['fact']['en']['lined']}")
# an older node: points without `needed`, no `alert`, as before
check(r["label"]["en"]["old"] == en, f"an older body reads as it did: {r['label']['en']['old']}")
for loc in ("id", "es"):
    check(r["label"][loc]["old"] == r["label"][loc]["points"], f"{loc}: an older body reads as it did")
check("alert" not in strip(r["row"]["en"]["old"][0]) and "over" not in r["row"]["en"]["old"][0], "an older body's row gains nothing")
# the row: the count stays, the small text gains one sentence, a crossed line carries the existing marker
for loc, op, ln, nd in (("en", "41 mm of rain forecast in the next 24 hours, at or above the line of one of these places (40 mm)", "An alert line is set for 1 of 5", "none has the 3 confirmed days an alert needs yet"),
                        ("id", "Prakiraan hujan 41 mm dalam 24 jam ke depan, sama dengan atau di atas ambang salah satu tempat ini (40 mm)", "Ambang peringatan sudah ada untuk 1 dari 5", "belum ada yang punya 3 hari terkonfirmasi yang dibutuhkan peringatan"),
                        ("es", "Pronóstico de 41 mm de lluvia en las próximas 24 horas, igual o por encima del umbral de uno de estos lugares (40 mm)", "Hay umbral de alerta para 1 de 5", "ninguno tiene aún los 3 días confirmados que necesita una alerta")):
    o, q, n_ = r["row"][loc]["lined"][0], r["row"][loc]["lined_quiet"][0], r["row"][loc]["lined_none"][0]
    check(op in o and 'class="over"' in o and '<span data-num="place.lowpoints">5</span>' in o, f"{loc}: open alert row: {o}")
    check(ln in q and 'class="over"' not in q and '<span data-num="place.lowpoints">5</span>' in q and op not in q, f"{loc}: lines row: {q}")
    check(nd in n_ and 'class="over"' not in n_ and '<span data-num="place.lowpoints">2</span>' in n_, f"{loc}: need row: {n_}")
    check(street_of[loc] in o and street_of[loc] in q, f"{loc}: the model sentence stays")
for loc, held, need in (("en", "none has an alert line yet", "none has the 3 confirmed days"), ("id", "belum ada yang punya ambang peringatan", "belum ada yang punya 3 hari"), ("es", "ninguno tiene aún un umbral de alerta", "ninguno tiene aún los 3 días")):
    h = r["row"][loc]["lined_held"][0]
    check(held in h and need not in h, f"{loc}: a point with its days and no line says rowheld, not rowneed: {h}")
    check(need in r["row"][loc]["lined_none"][0] and held not in r["row"][loc]["lined_none"][0], f"{loc}: below the days still says rowneed")
check(not any(w in strip(r["row"]["en"]["lined"][0]) for w in ("undefined", "null", "NaN")), "the open row has no stray word")
# every new key is in all three tables
check(r["keys"]["missing"] == [], f"id and es hold every key en holds: {r['keys']['missing']}")

if fails:
    print("\n".join("  x " + f for f in fails))
    sys.exit(1)
print("  ✓ doors-water: the layer is off; label, note, credit, inspector and row in en, id, es; points, none, not fetched, not shown")
