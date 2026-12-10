"""The Place report (SPEC_place_report §4, §5, §6, §8, kept privately in planetai-design, node-docs/specs/): the sheet's grid in metres, its legend, the house blurred
to its res-10 cell, the pages after it and their count, and no text closer than the res-8 cell. app/static/doors-sheet.js
is required as it is, and doors-placemap.js and doors-place.js are booted in node with a map that does nothing and a deck
that records its layers, and #place/report drawn by report() itself, on node #1's capture
(app/issues/fixtures/node1-2026-10-06-figures.json). The capture goes in through stdin, never argv: Linux CI caps argv at
128 KB. Nothing here needs a browser; the print itself is the visual gate's `report` stage."""
import json
import math
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "app/issues/fixtures/node1-2026-10-06-figures.json"

PROG = r"""
const fs = require('fs'), vm = require('vm'), d3 = require('./app/static/d3.min.js');
const L = require('./app/static/doors-load.js');
const F = (f => (f.sensors.forEach(s => { if (s.sensor_id === 'sc-19236') s.lat = +(s.lat + 0.003).toFixed(3); }), f))(JSON.parse(fs.readFileSync(0, 'utf8'))), D = L.buildD({ ...F, days: F.issues_days, place_yearly: [2020, 2021, 2022].map((y, i) => ({ ts: `${y}-07-01T08:00:00+08:00`, value: 100 + 20 * i })) }, 'en'), D0 = L.buildD({ ...F, days: F.issues_days, earth: null }, 'en');
const core = fs.readFileSync('./app/static/doors-core.js', 'utf8'), pick = n => core.match(new RegExp('^const ' + n + ' = .*$', 'm'))[0];
const src = ['doors-cake.js', 'doors-draw.js', 'doors-sheet.js', 'doors-placemap.js', 'doors-place.js'].map(f => fs.readFileSync('./app/static/' + f, 'utf8')).join('\n');
const pm = fs.readFileSync('./app/static/doors-placemap.js', 'utf8');
const HOME = D.geometry.ladder.find(l => l.res === 10).id, AWAY = '8a95a4c84ffffff';
/* node #1's res-8 cell as GET /geo/cell rings it: [id, lat, lng, …], six decimals */
const C8 = ['8895a4c843fffff', -8.812929, 115.160071, -8.817406, 115.159467, -8.82056, 115.16294, -8.819237, 115.167017, -8.814759, 115.167621, -8.811605, 115.164148];
const HOUSE = ['x', -8.815065, 115.164795, -8.815705, 115.164709, -8.816155, 115.165205, -8.815966, 115.165787, -8.815326, 115.165873, -8.814876, 115.165377];
/* the node's answers: which res-10 cell each point is in. The capture puts every kit and the model stack on the node's
   point, in the house's cell; sc-19236 is moved 330 m north below, so one kit, and the sea model, are not */
const cellOf = p => /lat=-8\.815000/.test(p) ? HOME : AWAY;
const CAPS = [{ id: 1, kind: 'phone', at: [-8.8161, 115.1635], cell: HOME, analysis: { confirmed_by: 'T', findings: [{ scientific: 'Hibiscus rosa-sinensis' }] } },
  { id: 2, kind: 'phone', at: [-8.8150, 115.1700], cell: AWAY, analysis: { confirmed_by: 'T', findings: [{ scientific: 'Plumeria rubra' }] } }];
const noop = () => {};
const el = () => ({ innerHTML: '', textContent: '', hidden: false, style: {}, dataset: {}, kids: [], className: '', attrs: {}, setAttribute(k, v) { this.attrs[k] = v; },
  getAttribute(k) { return this.attrs[k]; }, appendChild(x) { this.kids.push(x); }, append(...x) { this.kids.push(...x); }, querySelector: () => null, querySelectorAll: () => [],
  addEventListener: noop, remove: noop, focus: noop, closest: () => null, contains: () => false, getContext: () => ({ setTransform: noop, clearRect: noop }), clientWidth: 900, clientHeight: 560 });
/* GET /hydro, token-only on the node: the nearest river in the pack's sentence, and its attribution */
const HYDRO = { nearest: { dist_m: 3555 }, sentence: 'Tukad Mati, 3.6 km away', largest_sentence: '21.9 km to Tukad Badung', attribution: 'Rivers and basins: HydroSHEDS, as published in HydroATLAS v1.0 under CC-BY 4.0.' };
/* GET /supply, and /supply?reader=1 as the report asks: the sources and the works mapped round the node */
const SUPPLY = { state: 'both', sources: [{ id: 'a', name: 'PDAM Tirta Mangutama', kind: 'piped', holds: 'fails often', origin: { how: 'mapped', name: 'Waduk Muara', km: 12, basin: 'other', lat: -8.7, lon: 115.3 } }],
  works: [{ kind: 'reservoir', name: 'Waduk Muara', operator: null, km: 12, lat: -8.7, lon: 115.3 }], counts: { reservoir: 1 }, radius_km: 25,
  attribution: ['Water supply as stated by the keeper of this node'] };
async function boot(tok, D, D0m) {
  const els = {}, map = el(), rec = [], THROW = { on: false }, shots = [], styles = [], asked = [], SAT = { src: false, loaded: true };
  let last = [];
  const ask = p => {
    if (!tok && (L.DOORS_LOCKED.test(p) || p === '/hydro')) return Promise.resolve(new Response('{}', { status: 403 }));
    const b = p.startsWith('/geo/cell?id=' + HOME) ? { id: HOME, ring: HOUSE } : p === '/geo/cell?id=' + C8[0] ? { id: C8[0], ring: C8 } : p === '/hydro' ? HYDRO : p.split('?')[0] === '/supply' ? SUPPLY : p.startsWith('/geo/cell?lat=') ? { id: cellOf(p) }
      : p.startsWith('/captures') ? CAPS : p.startsWith('/species') ? { species: [{ name: 'Plumeria rubra', rank: 'SPECIES' }] } : p.startsWith('/place/maps') ? { maps: [], palette: {} } : {};
    return Promise.resolve(new Response(JSON.stringify(b), { status: 200 }));
  };
  const layer = function (props) { return { id: props && props.id, props }; };
  const c = { D, d3, console, Response, URL, doorsLocal: L.doorsLocal, setTimeout, clearTimeout, $: q => (els[q] ||= el()), DOORS_TOKEN: () => (tok ? 't' : ''), DOORS_AUTH: () => ({}),
    doorsFetch: ask, UNLOCK_AT: 'Set up › This screen', sign: id => `<svg data-s="${id}"></svg>`, lastRaw: () => null, plain: s => s, hhmm: s => s, when: s => s, scrollTo: noop,
    dLabel: s => s, dayOf: s => s, CLOCK: { reduced: () => true, on: noop, off: noop }, view: () => 'place', location: { origin: 'http://node', hash: '#place' }, devicePixelRatio: 1,
    localStorage: { getItem: () => null, setItem: noop }, requestAnimationFrame: f => setTimeout(f, 0),
    document: { documentElement: { dataset: {} }, body: { classList: { toggle: noop } }, querySelector: () => null, querySelectorAll: () => [], createElement: () => el(), getElementById: () => null, activeElement: null,
      fullscreenEnabled: true, fullscreenElement: null, addEventListener: noop },
    maplibregl: { ScaleControl: function () {}, Map: function (opts) { return Object.assign(map, { opts, on: noop, once: (t, f) => (SAT.loaded ? f() : setTimeout(f, 5)), addControl: noop, getContainer: () => map,
      triggerRepaint: noop, getLayer: () => null, getSource: id => (id === 'imagery' && SAT.src ? {} : undefined), isSourceLoaded: () => SAT.loaded, areTilesLoaded: () => SAT.loaded, loaded: () => true, resize: () => rec.push(['resize', map.style.width, map.style.height]), jumpTo: a => rec.push(['jump', a.center.lng, a.center.lat, a.zoom]), setStyle: s => styles.push(s.layers[0].paint['background-color']),
      getCanvas: () => ({ width: 1800, height: 1120, clientWidth: 900, clientHeight: parseInt(map.style.height) || 560, toDataURL: type => { if (THROW.on) throw new Error('canvas lost'); rec.push(['shot', map.style.width, map.style.height]); asked.push(type); shots.push(last.map(l => ({ id: l.id, data: l.props.data }))); return 'data:' + type + ';base64,AAAA'; } }),
      touchZoomRotate: { disableRotation: noop }, doubleClickZoom: { enable: noop, disable: noop }, getZoom: () => 14.5, getCenter: () => ({ lng: 115.164, lat: -8.816 }),
      project: ([x, y]) => ({ x: x * 1e4, y: -y * 1e4 }), unproject: ([x, y]) => ({ lng: x / 1e4, lat: -y / 1e4 }), easeTo: noop }); } },
    deck: new Proxy({}, { get: (t, k) => k === 'MapboxOverlay' ? function () { return { _deck: {}, setProps: x => { if (x.layers) last = x.layers; } }; } : layer }) };
  c.window = c; vm.createContext(c);
  vm.runInContext(['esc', 'fmt', 'num', 'said', 'loc', 'wdhm', 'SAT', 'PROV', 'prov', 'ISSUES_DRAWN', 'VIEWS'].map(pick).join('\n') + '\n' + src + '\nwindow.placeMap()', c);
  await new Promise(r => setTimeout(r, 80));
  c.__PM.on.models = true; c.__PM.on.rings = true;   /* the model stack sits on the house's point; the rings are centred on it */
  map.style.width = '100%'; map.style.height = '';
  const s = await c.placeSheet(true);
  const capture = { log: rec.splice(0), style: { ...map.style } };
  /* then #place/report as the page draws it: the sheet and the pages after it */
  c.location.hash = '#place/report'; await c.report();
  const res = { capture, s, asked: [...asked], shot: shots[0] || null, styles: [...styles], after: { sheet: c.__PM.sheet, ids: last.map(l => l.id) },
    html: c.sheetHTML(D, { ...s, img: s.img ? 'data:image/png;base64,AAAA' : undefined }, C8), report: els['#psheets'].innerHTML };
  if (tok && D === D0m) {
    /* the satellite: on and in, on and never in (the wait is cut to 60 ms here), and what report() then sets for the printer */
    const ds = c.document.documentElement.dataset, flags = () => ({ preport: ds.preport || null, why: ds.preportwhy || null });
    c.__PM.on.imagery = true; SAT.src = true; SAT.loaded = true;
    const inS = await c.placeSheet(true); await c.report(true); const inF = flags();
    SAT.loaded = false; c.SHEET_WAIT_MS = 60;
    const t0 = Date.now(), outS = await c.placeSheet(true), took = Date.now() - t0; await c.report(true); const outF = flags();
    SAT.loaded = true; await c.report(true); const backF = flags();
    res.sat = { inWhole: inS.whole, inFlags: inF, outWhole: outS.whole, outImg: !!outS.img, took, outFlags: outF, backFlags: backF };
  }
  if (tok && D === D0m) { rec.length = 0; THROW.on = true; let threw = null; try { await c.placeSheet(true); } catch (e) { threw = e.message; } THROW.on = false;
    res.capture.thrown = { threw, style: { ...map.style }, log: rec.splice(0) }; }
  return res;
}
(async () => {
  const S = require('./app/static/doors-sheet.js');
  const LAYERS = eval(pm.match(/const LAYERS = \[[\s\S]*?\n\];/)[0] + '; LAYERS');
  global.cakeSections = require('./app/static/doors-cake.js').cakeSections; vm.runInThisContext(pick('esc').replace('const esc', 'global.esc'));
  const odbl = S.reportPages(D, { date: '2026-11-16', figures: 'f', cake: [], change: null, credits: ['© OpenStreetMap contributors · Protomaps', 'Natural Earth', 'Natural Earth'] });
  const grid = [];
  for (let m = 50; m <= 40000; m *= 1.002) for (const [w, h] of [[900, 560], [560, 900], [1440, 640]]) {
    const g = S.gridLines(w, h, m / Math.max(w, h)); grid.push([m, g.step, (w >= h ? g.xs : g.ys).length]);
  }
  const on = { own: true, public: true, wind: false, satonly: true, street: true, mine: true, images: true, rivers: true, terrain: true, species: false };
  console.log(JSON.stringify({ grid, legend: S.sheetLegend(LAYERS, on, 13), legendFar: S.sheetLegend(LAYERS, on, 11), tok: await boot(true, D, D), locked: await boot(false, D), bare: await boot(true, D0), odbl,
    point: D.point, version: D.health.version, name: D.node.name, home: HOME }));
})();
"""

out = subprocess.run(["node", "-e", PROG], input=FIX.read_text(), capture_output=True, text=True, cwd=ROOT)
assert out.returncode == 0, out.stderr[-3000:]
R = json.loads(out.stdout)

# the grid: a round step with five to eight lines on the longer side, from 50 m to 40 km across, either way up
bad = [g for g in R["grid"] if not 5 <= g[2] <= 8]
assert not bad, f"{len(bad)} widths give a grid of other than five to eight lines, e.g. {bad[:4]}"
steps = {g[1] for g in R["grid"]}
assert all(round(s / 10 ** math.floor(math.log10(s)), 6) in (1, 2, 2.5, 5) for s in steps), sorted(steps)
print(f"  report: the grid gives five to eight lines on the longer side at every width from 50 m to 40 km ({len(steps)} round steps)")

# the legend: the layers on and in view, under their cake section, in the cake's order, each with its source
assert R["legend"] == [
    {"name": "microclimate", "rows": [{"name": "Outdoor kit", "src": "this house"}, {"name": "Stations", "src": "nearby"}]},
    {"name": "built", "rows": [{"name": "Satellite only", "src": "satellite"}]},
    {"name": "water", "rows": [{"name": "Rivers", "src": "HydroRIVERS"}]},
    {"name": "ground", "rows": [{"name": "Terrain", "src": "GLO-30"}]},
    {"name": "frame", "rows": [{"name": "Node cell", "src": "H3"}, {"name": "Street map", "src": "OSM"}, {"name": "Images", "src": "this house"}]},
], R["legend"]
assert [s["name"] for s in R["legendFar"]] == ["microclimate", "water", "ground", "frame"], "a layer out of its zoom is not in the legend"
print("  report: the legend lists the layers on, under their section of the cake, in its order, with their sources")

T = R["tok"]
assert T["asked"] and set(T["asked"]) == {"image/jpeg"} and T["s"]["img"].startswith("data:image/jpeg"), ("the sheet's picture is taken as JPEG, the PDF stays small", T["asked"])
print("  report: the sheet's map is taken as JPEG")
shot = {l["id"]: l.get("data") for l in T["shot"]}   # a layer the stub gives no data (the seven cells: no /place/cells here) has none
house = R["home"]
assert "node" not in shot and shot.get("house") == [{"ring": [[115.164795, -8.815065], [115.164709, -8.815705], [115.165205, -8.816155], [115.165787, -8.815966], [115.165873, -8.815326], [115.165377, -8.814876], [115.164795, -8.815065]]}], \
    ("on the sheet the house is its res-10 cell, filled, and not the ring at its point", shot.get("house"), list(shot))
assert [s["sensor_id"] for s in shot["own"]] == ["sc-19236"], ("no kit inside the house's res-10 cell is a point", shot["own"])
assert [c["id"] for c in shot["images"]] == [2] and [d["c"]["id"] for d in shot["species"]] == [2], "no image inside the house's cell is a point, nor its species"
assert all(g["ss"][0]["sensor_id"] == "marine-point" for g in shot["models"]) and shot["models"], ("the model stack on the house's point is left off", shot["models"])
assert "rings" not in shot and "measure" not in shot, "nothing drawn round the house's point"
assert T["styles"] == ["#DCE2E6", "#0E1012"] * 2 and T["after"]["sheet"] is None and "node" in T["after"]["ids"] and "house" not in T["after"]["ids"], \
    ("Paper draws the light palette for the picture, then the screen is black again and draws as before; twice, the second report()'s", T["styles"], T["after"])
assert [s["name"] for s in T["s"]["legend"]][:1] == ["microclimate"] and "Rings" not in json.dumps(T["s"]["legend"]), "the rings are not drawn on the sheet, so not in its legend"
print("  report: the sheet's layers hold no kit, model or image point inside the house's res-10 cell, only the cell, and the screen comes back")

# no text on the sheet holds the house's point, with the token, where /health gives this screen the point itself
lon, lat = R["point"]
html = T["html"]
for v in (lat, lon):
    for t in {f"{v}", f"{v:.3f}", f"{v:.4f}"}:
        assert t not in html, f"the sheet says {t}, the house's point"
assert "-8.8161, 115.1635" in html and "cell 8895a4c843fffff" in html and "Cell, res" in html, "the coordinates line is the res-8 cell's centre and id"
assert f"Made on PLANETAI {R['version']}" in html and "Natural Earth" in html, "the credits and the version"
assert re.search(r"\d+(\.\d+)? km across · grid \d", html), "the sheet's width and grid step"
print("  report: no text on the sheet is closer than the res-8 cell; the coordinates are its centre")

X = R["locked"]
assert X["shot"] is None and "img" not in X["s"] and "stays on this house’s own screens" in X["html"] and "<svg" not in X["html"], \
    ("without the token no picture is taken and the node's sentence stands where the map would be", X["html"][:300])
for v in (lat, lon):
    assert f"{v}" not in X["html"]
print("  report: without the token the sheet has no map, only the node's sentence")

# the sheet is A4 portrait like the pages: one named page, the map above the legend
_doors = open("app/static/doors.html").read()
assert "@page sheet{size:A4 portrait;margin:0}" in _doors and "landscape" not in _doors.split("THE PLACE REPORT", 1)[1].split("EVOLUTION VARIATION", 1)[0], "the sheet is portrait"
assert "body.preport .sheet{page:sheet;width:210mm;height:296mm;" in _doors and "aspect-ratio:210/297;container-type" in _doors, "the sheet is 210 x 296 mm in print, 210/297 on screen"
assert ".sin{display:flex;flex-direction:column;" in _doors and "grid-template-columns:minmax(0,1fr) 22em" not in _doors, "the map sits above the legend, not beside it"
assert html.index('class="smap"') < html.index('class="sleg"'), "the map comes first, the legend under it"
print("  report: the sheet is A4 portrait, the map across the top and the legend under it")

# the year section of the report is a chart of the place pack's counts (SVG), never /earth/frame.png pictures, orange where a year grows
_yp = r"""
const fs = require('fs'), vm = require('vm');
const L = require('./app/static/doors-load.js'), S = require('./app/static/doors-sheet.js');
const core = fs.readFileSync('./app/static/doors-core.js', 'utf8'), pick = n => core.match(new RegExp('^const ' + n + ' = .*$', 'm'))[0];
const place = fs.readFileSync('./app/static/doors-place.js', 'utf8'), fn = (s, n) => s.match(new RegExp('function ' + n + '\\(' + '[\\s\\S]*?\\n}\\n'))[0];
const F = JSON.parse(fs.readFileSync(0, 'utf8'));
const run = vals => {
  const Y = vals.map((v, i) => ({ ts: `${2016 + i}-07-01T08:00:00+08:00`, value: v })), into = { innerHTML: '' };
  const D = L.buildD({ ...F, days: F.issues_days, place_yearly: Y }, 'en');
  const c = { D, sign: () => '', $: q => ({ innerHTML: '' }), yearChart: S.yearChart, into, window: {} }; vm.createContext(c);
  vm.runInContext(['esc', 'num', 'PROV', 'prov', 'SAT'].map(pick).join('\n') + '\nlet YEAR = 2025, COMPARE = true, PAST = null;\n' + fn(place, 'layer') + 'layer(into)', c);
  return into.innerHTML;
};
console.log(JSON.stringify({ grow: run([100, 120, 120, 90, 150]), flat: run([100, 100]), one: run([100]), none: run([]) }));
"""
_yo = subprocess.run(["node", "-e", _yp], input=FIX.read_text(), capture_output=True, text=True, cwd=ROOT)
assert _yo.returncode == 0, _yo.stderr
_Y = json.loads(_yo.stdout)
_g = _Y["grow"]
assert "what changed, year on year" in _g and "<svg" in _g and "/earth/frame.png" not in _g and "<img" not in _g and "pill pv-model" in _g, _g[:400]
assert _g.count('class="new"') == 2 and '#FF931E' in _g, "orange is drawn for the two years that grew (2017 and 2020), not the flat one or the fall"
assert [m for m in re.findall(r">([\d,]+)</text>", _g) if not m.startswith("20")] == ["100", "150"], "the count stands over the first and the last bar only"
assert all(f">{y}</text>" in _g for y in range(2016, 2021)), "a year label under each bar"
assert "within a kilometre of this place" in _g and "new since the year before in orange" in _g, "one line says what is counted and where"
assert 'class="new"' not in _Y["flat"] and "<svg" in _Y["flat"], "two years that do not grow draw bars and no orange"
for k in ("one", "none"):
    assert "<svg" not in _Y[k] and "fewer than two years of counts" in _Y[k], (k, _Y[k])
assert "/earth/frame.png" not in R["tok"]["report"], "the report carries no satellite pictures"
# the foot never clips: the clipped box is the legend rows (two columns), and the foot sits outside it
assert re.search(r"\.srows\{[^}]*overflow:hidden[^}]*columns:2", _doors) and re.search(r"\.sfoot\{flex:none;", _doors) and "max-height:66%}" in _doors, "the rows clip, in two columns; the foot does not; the map caps at 66%"
assert not re.search(r"\.sleg\{[^}]*overflow", _doors), "the legend itself clips nothing"
_h = T["html"]
assert _h.index('class="srows"') < _h.index("</div><div class=\"sfoot\"") and _h.index('class="srows"') < _h.index('class="sfoot"') and _h.count("<div") == _h.count("</div>"), "the foot is outside the rows"
assert ".smap:has(.snone){flex:1 1 0;max-height:none}" in _doors, "with no picture the sentence fills the map area"
_gap = subprocess.run(["node", "-e", "const S=require('./app/static/doors-sheet.js');"
    "console.log(JSON.stringify(S.yearChart([{year:2016,value:100},{year:2017,value:100},{year:2019,value:150},{year:2020,value:160}])))"], capture_output=True, text=True, cwd=ROOT)
_gs = json.loads(_gap.stdout)
assert _gs.count('class="new"') == 1 and "2019: 150</title>" in _gs and "2020: 160, 10 more" in _gs, "2019 follows a gap, so it is a full ink bar; only 2020 is new"
assert "if (Y.length) layer(ch);" in open("app/static/doors-place.js").read() and "what changed, year on year" not in R["bare"]["report"], "the year page rests on the counts only, not on pictures"
print("  report: the year section is an SVG chart of the yearly counts, orange where a year grows, one line when there are fewer than two years")


# the pages after the sheet (§5): four with satellite years, each with its head line, and three without them, where What
# changed is left out and N counts the pages that are there
def pages(html):
    return re.findall(r'<article class="rpage"[^>]*>(.*?)</article>', html, re.S)
name, cite = R["name"], f"{R['name']}, Place report, cell 8895a4c843fffff, PLANETAI {R['version']}, made "
for k, n in (("tok", 4), ("locked", 4), ("bare", 3)):
    rep = R[k]["report"]
    P = pages(rep)
    assert rep.index('class="sheet"') < rep.index('class="rpage"') and len(P) == n, (k, len(P), rep[:300])
    assert re.findall(r'<p class="rhead">(.*?)</p>', rep) == [f"{name} · Place report · page {i + 1} of {n + 1}" for i in range(1, n + 1)], (k, re.findall(r'<p class="rhead">(.*?)</p>', rep))
    assert "the place in figures" in P[0] and "what the node holds about its place" in P[1] and "sources and how to cite" in P[-1], k
    assert ("what changed, year on year" in rep) == (n == 4), (k, "What changed is a page only with satellite years")
    assert re.search(re.escape(cite) + r"\d{4}-\d\d-\d\d\.</p>", P[-1]), (k, "the citation line", P[-1][-400:])
print("  report: the pages follow the sheet, each with its head line; without satellite years What changed is left out")

T = pages(R["tok"]["report"])
cake = re.findall(r"<tr><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td></tr>", T[1])
sec = re.findall(r'<th colspan="4">(.*?)</th>', T[1])
assert sec == ["results", "microclimate", "flows", "built", "animals", "plants", "soil", "water", "ground", "frame"], sec
rows = {r[0]: r[1:] for r in cake}
assert rows["Terrain"] == ("GLO-30", "not yet", ""), rows["Terrain"]
assert rows["Rivers"][1:] == ("not yet", "<code>planetai run hydro fetch</code>"), ("an empty row says the command that fills it", rows["Rivers"])
assert rows["Satellite"][1:] == ("held in part", "<code>planetai run earth-engine basemap</code>"), ("Sentinel-2 years and no map layer", rows["Satellite"])
assert rows["Land change"][1][:12] == "held in part" and "comparisons · a count, not a shape" in rows["Land change"][2], rows["Land change"]
assert rows["Outdoor kit"] == ("this house", "held", "") and rows["Node cell"] == ("H3", "held", ""), rows
assert "pill pv-model" in T[0] and "Tukad Mati" in T[0] and "pill pv-model" in T[2], "each figure keeps its provenance word as prov() draws it"
# two distances from the house at 0.1 km, to two rivers, place it closer than its res-8 cell: a report says whole km
assert "Tukad Mati, 4 km away" in T[0] and "22 km to Tukad Badung" in T[0] and not re.search(r"\d\.\d km", T[0]), ("river distances on the report are whole km", T[0])
assert 'data-k="supply"' in T[0] and "PDAM Tirta Mangutama, piped, fails often, from 12 km away, in another basin" in T[0] and "psupplygo" not in T[0], ("the report's figures carry the supply row, with no map link", T[0])
assert "Water supply as stated by the keeper of this node" in T[3], T[3]
assert rows["Water supply"][1:] == ("held", ""), ("the cake lists the new layer in the built section", rows.get("Water supply"))
assert "HydroSHEDS, as published in HydroATLAS" in T[3] and "Natural Earth" in T[3], T[3]
assert "Copernicus" not in T[3] and "AlphaEarth" not in T[3], "the report draws no pictures, so it owes no credit for them"
O = pages(R["odbl"])
assert len(O) == 3 and O[2].count("<p>Natural Earth</p>") == 1 and "<p>A map made from OpenStreetMap is a Produced Work under the ODbL, so it carries the credit and nothing more.</p>" in O[2], O[-1]
print("  report: page 2 is the cake, section by section, each row held, in part or not yet, with its source and the command that fills it; page 4 owes every credit once, and the ODbL line where OpenStreetMap is one")

X = pages(R["locked"]["report"])
xr = {r[0]: r[1:] for r in re.findall(r"<tr><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td><td>(.*?)</td></tr>", X[1])}
assert xr["Images"][:2] == ("token-only", "withheld") and xr["Species"][:2] == ("token-only", "withheld") and "Rivers<small>" not in X[0] and "HydroSHEDS, as published" not in X[3], \
    ("without the token the pages carry what a tokenless screen sees", xr)
print("  report: without the token the pages carry the cake's rows with their sources and the yearly figures, and no river")

# no page holds the house's point, nor the species the household confirmed
for k in ("tok", "locked", "bare"):
    rep = "".join(pages(R[k]["report"]))
    for v in (lat, lon):
        for t in {f"{v}", f"{v:.3f}", f"{v:.4f}", f"{v:.5f}"}:
            assert t not in rep, f"{k}: a page says {t}, the house's point"
    assert "Plumeria" not in rep and "Hibiscus" not in rep, f"{k}: a page names a species"
print("  report: no page holds the house's point or the species list")

# Arriving from Place itself (Download, the Tools row, Ask's button) finds the map up and its tiles still coming, so
# loaded() is false and 'load', which fires once, never comes again: the picture waited for ever (16 Nov). The gate's
# report stage walks that path; this holds the line in the source.
SRC = open("app/static/doors-placemap.js").read()
body = SRC[SRC.index("async function placeSheet"):SRC.index("async function mapFile")]
assert "once('load'" not in body and "once('idle'" in body, "placeSheet must not wait on a 'load' that has already fired"
print("  report: the picture is taken when the map is idle, so it comes from Place as well as from a fresh page")

# The energy layer labels the house's own cell with its roof when the token shows it. That is the household's, and a
# sheet leaves the house: on a sheet the cells carry the plants' MW only, and the rings stay off.
assert "cellMW(c, SH ? null : E.household)" in SRC and "if (L.rings && RINGS && !SH)" in SRC, \
    "on a sheet the energy cells must not carry the house's roof, and the rings must stay off"
print("  report: the energy cells on a sheet carry the plants' MW, never the house's roof")

# Node #1's print run, 16 Nov: the drone pin's label printed dark on its dark chip on Paper, and rivers() threw when the
# band was redrawn while /hydro was on its way.
PSRC = open("app/static/doors-place.js").read()
pins = SRC[SRC.index("id: 'drone-pins-l'"):SRC.index("id: 'drone-pins-l'") + 400]
assert "getColor: [249, 245, 242, 255]" in pins, "the drone pin's label must be light on its dark chip in both registers"
assert "if (H.nearest && go) go.onclick" in PSRC, "rivers() must not assume the link is still there after its fetch"
print("  report: the drone pin reads on Paper; the Rivers link survives a redraw")

# The grid's labels are pixels times metres a pixel, so 999.97 m came out "1000 m" beside "2 km" (node #1, 16 Nov).
lab = subprocess.run(["node", "-e", "const s=require('fs').readFileSync('app/static/doors-sheet.js','utf8');"
                      "eval(s.match(/const gridM = [^\\n]*/)[0].replace('const gridM','globalThis.gridM'));"
                      "console.log([999.97, 1000, 1999.96, 500, 2500].map(gridM).join('|'))"], capture_output=True, text=True)
assert lab.stdout.strip() == "1 km|1 km|2 km|500 m|2.5 km", lab.stdout + lab.stderr
print("  report: a grid label is rounded before it is called metres or km")

# The report is offered at the foot of Place, with what it is (Tomas, 17 Nov 2026: "more visible in the bottom of the
# place tab, explaining what the report does"). It is written for whoever reads it, so it names nobody.
HTML = open("app/static/doors.html").read()
assert HTML.index('class="plow"') < HTML.index('id="preportfoot"') < HTML.index('id="preport"'), "the block is the last thing on Place, before the report itself"
foot = HTML[HTML.index('id="preportfoot"'):HTML.index('id="preport"')]
for s in ("The Place report", "This place on paper, to hand to the neighbours, the council or a funder.",
          "A plan of the map as you have it on screen.", "Your browser prints it or saves it as a PDF.",
          'data-prf="paper"', 'data-prf="screen"', ">Open the report<", ">Dark version<", 'id="prfwho"'):
    assert s in foot, s
assert not re.search(r"mumford|mcharg|papanek|meadows|jacobs", foot, re.I)
assert "data-open-report" not in foot, "the Ask pane's button owns data-open-report; the gate presses it by that name"
assert "#preportfoot [data-prf]" in PSRC and "window.placeReport(b.dataset.prf)" in PSRC, "its buttons open the report in their register"
assert "window.placeNoMap = NOMAP" in SRC and "window.placeNoMap" in PSRC[PSRC.index("if (!DOORS_TOKEN() && !notAHouse())"):PSRC.index("if (!DOORS_TOKEN() && !notAHouse())") + 300], "without the token it says where the map of the house stays, in the sheet's own sentence"
print("  report: the foot of Place says what the report is and opens it")

# What is coming (28 Nov 2026): the forecast's days on a page of the report, each against its line, and no page with
# no days. A community node hands the picture and the reading to a reader with no token; a house does neither.
fc = subprocess.run(["node", "-e", "global.esc=s=>String(s);const S=require('./app/static/doors-sheet.js');"
                     "const F={days:[{date:'2026-11-28',part:'rest',rows:{air:{value:9,peak:22,line:15,hours_over:2},heat:{value:35.6,line:35,hours_over:3},"
                     "wind_rain:{rain_mm:4.9,rain_hours:'10:00–13:00'},sea:{value:1.4}}},{date:'2026-11-29',part:'day',rows:{air:{value:10,peak:12,line:15,hours_over:0}}}]};"
                     "const t=S.forecastPage(F).replace(/<[^>]+>/g,'|');"
                     "console.log(JSON.stringify({t,none:[S.forecastPage(null),S.forecastPage({days:[]}),S.forecastPage({days:[{date:'2026-11-28',rows:{}}]})],"
                     "pages:S.reportPages({health:{place:'Ungasan',cell:{id:'c'},version:'v'},node:{name:'bayu-ungasan'}},{credits:[],cake:[],figures:'',forecast:F,date:'2026-11-28'})}))"],
                    capture_output=True, text=True)
fcj = json.loads(fc.stdout) if fc.stdout.strip() else {}
assert fcj, fc.stderr
for s in ("what is coming", "not a measurement", "Saturday 28 Nov", "the rest of today", "|22| µg/m³", "2 h over 15", "|35.6| °C", "3 h over 35", "|4.9| mm", "10:00–13:00",
          "|1.4| m", "Sunday 29 Nov", "not held", "hours over it on 1 of 2 days", "hours over it on that day"):
    assert s in fcj["t"], f"the forecast page says {s!r}: {fcj['t']}"
assert fcj["none"] == [None, None, None], "no days, no page"
assert "Ungasan · Place report · page 1 of" in fcj["pages"] and "bayu-ungasan" not in fcj["pages"] and "what is coming" in fcj["pages"], "the report is titled with the place's name and carries the forecast"
assert "!(typeof notHouse === 'function' && notHouse((D.health || {}).kind))) return { none: NOMAP, date }" in SRC, "only a house keeps its map from a reader with no token"
assert "notAHouse() ? fetch('/place/reading', { headers: DOORS_AUTH() }) : doorsFetch('/place/reading')" in PSRC, "a community node's page asks for the reading with no token; a house's does not"
assert "get('/forecast')" in PSRC and "forecast: FC" in PSRC, "the report asks for the forecast"
print("  report: what is coming, from the forecast's days; a community node hands out the picture; the report carries the place's name")

# The page says when it is done (the printer, a browser with no token, waits on it), and shows the PDF the node printed.
rep = PSRC[PSRC.index("function report(again)"):PSRC.index("function pages(RD)")]
assert "delete document.documentElement.dataset.preport" in rep and rep.index("delete document.documentElement.dataset.preport") < rep.index("PTAKING = Promise.all"), "a new picture clears the flag before it is taken"
assert rep.index("pages(RD)") < rep.index("dataset.preport = 'ready'") < rep.index(".catch(e =>"), "ready is set after the pages are drawn and shown"
assert "show(true); window.scrollTo(0, 0);\n    document.documentElement.dataset.preport = 'ready'" in rep, "ready follows show(true)"
assert "dataset.preport = 'failed'" in rep[rep.index(".catch(e =>"):], "a failed picture says so"
foot = HTML[HTML.index('id="preportfoot"'):HTML.index('id="preport"')]
assert re.search(r'<a id="prfpdf"[^>]*\bhidden\b', foot), "the foot holds a hidden link to the printed PDF"
assert "fetch('/place/report.pdf', { method: 'HEAD', headers: DOORS_AUTH() })" in PSRC and "notAHouse()" in PSRC[PSRC.index("function printedPdf"):PSRC.index("function footPdf")], "a community node asks once, by HEAD"
SETSRC = open("app/static/doors-setup.js").read()
sp = SETSRC[SETSRC.index("function sPrinter"):SETSRC.index("function sGrafana")]
assert "sPrinter(" in SETSRC and SETSRC.index("sGrafana(d.bootstrap") < SETSRC.index("sPrinter(d.bootstrap"), "Set up draws the printer after Grafana"
assert re.search(r"if \(!notHouse\(D\.health\.kind\)\) return ''", sp), "a house has no printer block"
assert "place/#the-pdf-a-community-node-prints" in sp and "planetai printer on" in sp and "'06:00'" in sp
# lifted: the foot link and the Set up block, run under node
lift = subprocess.run(["node", "-e", r"""
const fs = require('fs'), vm = require('vm');
const place = fs.readFileSync('./app/static/doors-place.js', 'utf8'), setup = fs.readFileSync('./app/static/doors-setup.js', 'utf8');
const cut = (s, a, b) => s.slice(s.indexOf(a), s.indexOf(b));
const run = async kind => {
  const a = { hidden: true, textContent: '' }, how = { textContent: 'as written' }, calls = [];
  const c = { notHouse: k => k === 'community', D: { health: { kind } }, DOORS_AUTH: () => ({}), longDay: i => i.slice(0, 10), esc: s => String(s), $: q => (q === '#prfhow' ? how : a), setTimeout: f => f(),
    document: { getElementById: () => null },
    fetch: (u, o) => (calls.push(o.method), Promise.resolve({ ok: true, headers: { get: h => h === 'content-disposition' ? 'inline; filename="ungasan-place-report-2026-12-08.pdf"' : 'Mon, 07 Dec 2026 22:00:12 GMT' } })) };
  vm.createContext(c);
  vm.runInContext('const notAHouse = () => notHouse((D.health || {}).kind); let PPDF = null;\n' + cut(place, 'function printedPdf', 'function footWho') + '\nfootPdf(); footPdf();', c);
  await new Promise(r => setTimeout(r, 10));
  const B = [{ key: 'COMPOSE_PROFILES', value: 'printer' }, { key: 'PRINT_AT', value: '07:30' }], R = [{ key: 'PUBLIC_URL', value: 'https://x.example' }];
  const html = (vm.runInContext(cut(setup, 'function sPrinter', 'function sGrafana') + '\nsPrinter', c))(B, R);
  const off = (vm.runInContext('sPrinter', c))([], []);
  return { a, how, calls, html, off };
};
(async () => { const c = await run('community'), h = await run('private'); console.log(JSON.stringify({ c, h })); })();
"""], capture_output=True, text=True)
assert lift.stdout.strip(), lift.stderr
L = json.loads(lift.stdout)
assert L["c"]["calls"] == ["HEAD"] and L["c"]["a"]["hidden"] is False and L["c"]["a"]["textContent"] == "Open the full report as a PDF, printed 2026-12-08 ↗", L["c"]
assert L["c"]["how"]["textContent"] == "This node prints the full report as a PDF every day, for anyone to open or pass on.", "the PDF is said in the words, not as a third button"
assert L["h"]["how"]["textContent"] == "as written", "a house keeps its sentence"
assert "if (notAHouse()) $('#prfhow').textContent = 'Your browser prints it or saves it as a PDF, and nothing is sent anywhere.';" in PSRC, "a community node's card says nothing of a house"
assert re.search(r'<div class="prfb">.*<a id="prfpdf" hidden></a>\s*</div>', foot, re.S) and "ybtn" not in foot[foot.index('id="prfpdf"') - 10:foot.index('id="prfpdf"') + 40], "the PDF link sits with the words, as a plain link"
assert ".prf{display:grid;grid-template-columns:minmax(0,1fr) fit-content(26rem);" in HTML, "the doors' column is capped, so the words keep their width"
assert L["h"]["calls"] == [] and L["h"]["a"]["hidden"] is True and L["h"]["html"] == "", "a house asks for nothing and shows nothing"
assert "07:30, node time" in L["c"]["html"] and "https://x.example/place/report.pdf" in L["c"]["html"] and "Not printed yet." in L["c"]["html"] and ">On.<" in L["c"]["html"], L["c"]["html"]
assert "Off. <code>planetai printer on</code>" in L["c"]["off"] and "06:00, node time" in L["c"]["off"] and "Public address" not in L["c"]["off"]
assert "PRINT_AT" not in SETSRC[SETSRC.index("const B = (d.bootstrap"):SETSRC.index("const changed")].replace("PRINT_AT$", ""), "the Read at start table hides PRINT_AT: the printer block shows it"
assert "PRINT_AT$" in SETSRC, "the Read at start table filters PRINT_AT"
print("  report: the page flags ready or failed for the printer, and shows the PDF the node printed (06:00 in Bali, 22:00 GMT the day before, reads as the 8th)")

# ---- the printer (printer/print.py), imported by path; websockets is only imported inside the Chromium driver
import importlib.util
from datetime import datetime, timedelta, timezone
import tempfile
spec = importlib.util.spec_from_file_location("printer_print", ROOT / "printer/print.py")
PR = importlib.util.module_from_spec(spec)
spec.loader.exec_module(PR)
assert PR.guard("Rumah Makan Padang, 300 m. Guest House Bingin. A warehouse.") is None, "place names are not houses"
assert PR.guard("The households here share one well.")[0] == "household"
assert PR.guard("Udara dalam ruangan")[0] == "dalam ruangan"
assert "households" in PR.guard("A. The households here share one well.")[1] and "A." not in PR.guard("A. The households here share one well.")[1]
assert PR.guard("This House is ours")[0] == "this house" and PR.guard("x" * 10) is None
WITA = timezone(timedelta(hours=8))
t = datetime(2026, 12, 8, 5, 59, tzinfo=WITA)
assert PR.next_run(t, "06:00") == datetime(2026, 12, 8, 6, 0, tzinfo=WITA)
assert PR.next_run(datetime(2026, 12, 8, 6, 0, tzinfo=WITA), "06:00") == datetime(2026, 12, 9, 6, 0, tzinfo=WITA)
for bad in ("25:00", "6", "", "ab:cd", None):
    assert PR.next_run(t, bad) == datetime(2026, 12, 8, 6, 0, tzinfo=WITA), bad
assert PR.next_run(t, "07:30") == datetime(2026, 12, 8, 7, 30, tzinfo=WITA)
S_OPEN = {"runtime": [{"key": "SHARE_LEVEL", "value": "open"}]}
S_OFF = {"runtime": [{"key": "SHARE_LEVEL", "value": "off"}]}
assert PR.eligible({"kind": "community"}, S_OPEN) is None and PR.eligible({"kind": "District"}, S_OPEN) is None
assert PR.eligible({"kind": "private"}, S_OPEN) and PR.eligible({"kind": "community"}, S_OFF) and PR.eligible({}, S_OPEN)
with tempfile.TemporaryDirectory() as td:
    td = Path(td)
    pdf, tmp, prev = td / "p.pdf", td / "p.pdf.tmp", td / "p.prev.pdf"
    tmp.write_bytes(b"new")
    PR.swap(tmp, pdf, prev)
    assert pdf.read_bytes() == b"new" and not prev.exists() and not tmp.exists()
    tmp.write_bytes(b"newer")
    PR.swap(tmp, pdf, prev)
    assert pdf.read_bytes() == b"newer" and prev.read_bytes() == b"new", "yesterday's file is kept as .prev"
    meta = td / "m.json"
    PR.record(meta, t, ok={"pages": 3, "bytes": 9, "version": "0.9"})
    r = PR.record(meta, t + timedelta(days=1), error="blocked: the house")
    j = json.loads(meta.read_text())
    assert j == r and j["printed_at"] == t.isoformat() and j["pages"] == 3 and j["error"] == "blocked: the house" and "failed_at" in j
    r = PR.record(meta, t + timedelta(days=2), ok={"pages": 4, "bytes": 10, "version": "0.9"})
    assert "error" not in r and "failed_at" not in r and r["pages"] == 4
    assert not list(td.glob("*.tmp")), "the JSON is written through a temp file"
DC = open(ROOT / "docker-compose.yml").read()
blk = DC[DC.index("\n  printer:"):]
nxt = re.search(r"\n  (?!printer)\w[\w-]*:\n|\n\S", blk[2:])
blk = blk[: nxt.start() + 2] if nxt else blk
assert "network_mode" not in re.sub(r"#.*", "", blk) and "mem_limit" in blk and "profiles: [printer]" in blk
assert re.findall(r'"(\./[^:"]*):', blk) == ["./out/reports"], "the printer mounts only ./out/reports"
assert "init: true" in blk, "Chromium's children get reaped"
for empty in ("", "  \n", None):
    try:
        PR.readable(empty)
        raise SystemExit("an empty page must be refused")
    except RuntimeError:
        pass
assert PR.readable("text") == "text"
base = re.search(r'PRINT_BASE: "http://([^:/"]+)', blk).group(1)
HSTS = {"app", "dev", "page", "foo", "new", "day", "bank", "insurance", "mov", "zip"}
assert "." not in base and base not in HSTS and base.rsplit(".", 1)[-1] not in HSTS, "Chromium would upgrade this host to https"
assert re.search(r"aliases: \[[^\]]*\b" + re.escape(base) + r"\b", DC) or base in re.findall(r"\n  (\w[\w-]*):\n", DC), "PRINT_BASE host must be an alias or service the compose file declares"
assert "planetai-app" in PR.__dict__.get("__doc__", "") or 'PRINT_BASE", "http://' + base in open(ROOT / "printer/print.py").read(), "print.py default matches"
print("  printer: guard, next_run, eligible, swap, record, and a compose block with no host network")
t0 = datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc)
assert PR.retry_at("failed", 0, t0) == t0 + timedelta(minutes=5), "a failure is tried again in five minutes"
assert PR.retry_at("failed", 2, t0) == t0 + timedelta(minutes=5), "the third retry is still given"
assert PR.retry_at("failed", 3, t0) is None, "the fourth failure falls back to the schedule"
assert PR.retry_at("blocked", 0, t0) is None and PR.retry_at("ok", 0, t0) is None and PR.retry_at("skipped", 0, t0) is None, "only a plain failure is retried"
print("  printer: a failed print is retried 5 minutes later, three times at most, never after a block")

assert "(document.documentElement && document.documentElement.dataset.preport) || ''" in (ROOT / "printer/print.py").read_text(), "the printer's first look waits for the new document instead of failing on it"
print("  printer: the first look survives a page that is not there yet")
U = (ROOT / "update.sh").read_text()
assert '*,printer,*)\n  spin "building the printer" docker compose build printer ||' in U and U.index("building the printer") < U.index('"restarting the containers"'), "an update rebuilds the printer where it is on, before the restart"
print("  printer: an update rebuilds it where it is on")

# the cover is always the satellite: the picture waits for the Sentinel-2 tiles, and says so when they never came
SA = R["tok"]["sat"]
assert R["tok"]["s"]["whole"] is True and R["locked"]["s"].get("whole") is None, "no satellite on this node counts as whole"
assert SA["inWhole"] is True and SA["inFlags"] == {"preport": "ready", "why": None}, ("satellite on and loaded", SA)
assert SA["outWhole"] is False and SA["outImg"] and SA["took"] >= 55, ("on but never loaded: whole is false after the ceiling, and the picture is still taken", SA)
assert SA["outFlags"] == {"preport": "failed", "why": "the satellite picture did not load in time"}, SA["outFlags"]
assert SA["backFlags"] == {"preport": "ready", "why": None}, ("a later good picture clears the reason", SA["backFlags"])
_pm = (ROOT / "app/static/doors-placemap.js").read_text()
assert "const SHEET_WAIT_MS = 60000;" in _pm and "PM.map.isSourceLoaded('imagery') && PM.map.areTilesLoaded()" in _pm and "setTimeout(r, wait)" in _pm and "window.SHEET_WAIT_MS || SHEET_WAIT_MS" in _pm, "the ceiling is 60 s and the check is on the imagery source"
assert "delete document.documentElement.dataset.preport; delete document.documentElement.dataset.preportwhy;" in (ROOT / "app/static/doors-place.js").read_text(), "preportwhy is cleared with preport"
print("  report: the picture waits for the satellite (60 s ceiling, run here at 60 ms), whole says whether it came, and the printer is told")
_pp = (ROOT / "printer/print.py").read_text()
assert "(document.documentElement && document.documentElement.dataset.preportwhy) || ''" in _pp and 'f"The page said it failed to draw: {why}."' in _pp, "the printer's error carries the page's why"
print("  printer: a failed draw says why")

# page numbers count the cover: pages() passes 1, so a report of N pages after the cover reads page 2 of N+1 ... N+1 of N+1
assert "S.reportPages" not in _pm and "), 1);" in (ROOT / "app/static/doors-place.js").read_text()
_off = subprocess.run(["node", "-e", """const S=require('./app/static/doors-sheet.js'); global.cakeSections=require('./app/static/doors-cake.js').cakeSections;
global.esc=s=>String(s); const D={health:{place:'P',cell:{id:'c'},version:'v'},node:{name:'n'}}, r={credits:[],cake:[],figures:'',date:'2026-11-28'};
console.log(JSON.stringify([S.reportPages(D,r), S.reportPages(D,r,1)].map(h=>[...h.matchAll(/class="rhead">[^<]*page (\\d+) of (\\d+)/g)].map(m=>m[1]+'/'+m[2]))))"""],
    capture_output=True, text=True, cwd=ROOT)
assert _off.returncode == 0, _off.stderr[-1500:]
_a, _b = json.loads(_off.stdout)
assert _a[0] == "1/%d" % len(_a) and _b == ["%d/%d" % (i + 2, len(_a) + 1) for i in range(len(_a))], (_a, _b)
print("  report: with the cover before them, the pages read page 2 of N+1 to N+1 of N+1")

# the cover's map is portrait while it is taken, and the screen is as it was after (also when the capture throws)
_cp = R["tok"]["capture"]
_shot = [x for x in _cp["log"] if x[0] == "shot"][0]
assert re.search(r"const SHEET_ASPECT = 0\.92;", _pm), "the portrait shape is a named constant"
assert _shot[1] == "900px" and _shot[2] == str(round(900 * 0.92)) + "px", ("the container is portrait while the picture is taken", _shot)
assert abs(R["tok"]["s"]["h"] / R["tok"]["s"]["w"] - 0.92) < 0.01, "the returned h and w carry the sheet shape"
_jumps = [x for x in _cp["log"] if x[0] == "jump"]
assert _jumps and all(j[1:] == [115.164, -8.816, 14.5] for j in _jumps), ("the same centre and zoom, so metres per pixel stay", _jumps)
assert _cp["style"] == {"width": "100%", "height": ""}, ("the container's inline size is restored", _cp["style"])
assert _cp["log"][-2][0] == "resize" and _cp["log"][-1][0] == "jump", "restored, resized, jumped back"
_th = _cp["thrown"]
assert _th["threw"] == "canvas lost" and _th["style"] == {"width": "100%", "height": ""} and _th["log"][-1][0] == "jump", ("a failed capture restores the screen too", _th)
print("  report: the cover's picture is portrait (height 0.92 x width) at the same scale, and the map goes back as it was, also when the capture throws")

# the year chart is tall (H 460, base 425) and stands on its own page; the sources page stands alone after it
assert "H = 460, top = 24, base = 425," in open(ROOT / "app/static/doors-sheet.js").read(), "the chart is 460 tall on a 425 base"
_sh = subprocess.run(["node", "-e", """const S=require('./app/static/doors-sheet.js'); global.cakeSections=require('./app/static/doors-cake.js').cakeSections;
global.esc=s=>String(s); const D={health:{place:'P',cell:{id:'c'},version:'v'},node:{name:'n'}}, r={credits:['Natural Earth'],cake:[],figures:'',date:'2026-11-28'};
const pg=h=>[...h.matchAll(/<article class="rpage"[^>]*>([\\s\\S]*?)<\\/article>/g)].map(m=>m[1]);
console.log(JSON.stringify({ yes: pg(S.reportPages(D,{...r,change:'<svg id="yc"></svg>'},1)), no: pg(S.reportPages(D,r,1)) }))"""], capture_output=True, text=True, cwd=ROOT)
assert _sh.returncode == 0, _sh.stderr[-1500:]
_s = json.loads(_sh.stdout)
assert len(_s["yes"]) == len(_s["no"]) + 1 and "<svg" in _s["yes"][-2] and "sources" not in _s["yes"][-2] and "sources and how to cite" in _s["yes"][-1] and "<svg" not in _s["yes"][-1], "the chart and the sources are separate pages"
print("  report: the year chart is 460 tall on its own page, the sources page stands apart")
