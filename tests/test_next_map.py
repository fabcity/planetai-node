#!/usr/bin/env python3
"""The Map tab of the new page: its bases and their credits, a cell read the same as on Place, the keys and fingers
that move it, and that nothing is asked of another host and no coordinate is printed."""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT / "app"))
os.environ.setdefault("DATABASE_URL", "postgresql://test@127.0.0.1:1/test")
os.environ.setdefault("PACKS_DIR", str(ROOT / "packs"))
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

SETUP = r"""
const out = v => console.log(JSON.stringify(v));
const MADE = [];
class FakeMap {
  constructor(o) { this.o = o; this.did = []; this.src = {...(o.style || {}).sources}; this.layers = {}; this.on_ = {}; for (const l of ((o.style || {}).layers || [])) this.layers[l.id] = {...l}; this.zoom = 14; MADE.push(this);
    this.touchZoomRotate = {disableRotation: () => this.did.push('norotate')}; Promise.resolve().then(() => this.emit('load')); }
  on(n, a, b) { (this.on_[n] = this.on_[n] || []).push(b || a); } once(n, f) { this.on(n, f); }
  emit(n, e) { for (const f of this.on_[n] || []) f(e || {}); }
  addSource(id, s) { this.src[id] = s; } getSource(id) { return this.src[id] && {setData: d => { this.src[id].data = d; }}; }
  addLayer(l, before) { const all = Object.entries(this.layers), at = before ? all.findIndex(([id]) => id === before) : all.length; all.splice(at, 0, [l.id, l]); this.layers = Object.fromEntries(all); } getLayer(id) { return this.layers[id]; }
  setLayoutProperty(id, k, v) { this.layers[id].layout = {...this.layers[id].layout, [k]: v}; }
  setPaintProperty(id, k, v) { this.layers[id].paint = {...this.layers[id].paint, [k]: v}; }
  zoomIn() { this.did.push('in'); } zoomOut() { this.did.push('out'); } fitBounds(b, o) { this.did.push(['fit', b, o]); }
  jumpTo() {} getCenter() { return {lng: 0, lat: 0}; } getZoom() { return this.zoom; }
  unproject([x]) { return {lng: x / 1e5, lat: -21.5}; } queryRenderedFeatures() { return this.hit || []; }
  getCanvas() { return new El(); } resize() { this.did.push('resize'); } remove() { this.gone = true; }
}
globalThis.maplibregl = {Map: FakeMap};
El.prototype.getBoundingClientRect = () => ({left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0});
const sent = globalThis.fetch;   /* the stub answers by path alone, so the address goes with the call */
globalThis.fetch = (url, opt = {}) => sent(url, {...opt, url: String(url)});
const cell = n => ({n, kind: {key: 'houses', en: 'Houses among green'}, inside: 100, outline: [[n * 10, 0], [n * 10 + 100, 0], [n * 10 + 100, 100], [n * 10, 0]],
  map: 97 + n, satellite: 150 + n, only_satellite: 45 + n, road_m: 1000 + n, path_m: 500 + n, names: [{name: 'Warung <b>x</b>', group: 'eating'}],
  share: {roof: 13, green: 19, road: 3, water: 0, open: 65}, less: null});
const KM = q => ({cells: q.includes('street') ? 'street' : 'small', edge_m: q.includes('street') ? 71 : 188, sides: {small: 49, street: 343}, radius_m: 1000,
  map_at: '2026-09-06', satellite_at: '2026-09-07', list: [cell(1), cell(12)].map((c, i) => ({...c, n: i ? 12 : 1}))});
const META = {layers: {vector: {source: 'Protomaps', attribution: '© OpenStreetMap contributors', fetched: '2026-09-01T00:00:00Z', reach_km: 12},
    imagery: {source: 'Sentinel-2', attribution: 'Contains modified Copernicus Sentinel data 2025-2026', from: '2025-09-01', to: '2026-09-01', metres_per_pixel: 10, reach_km: 12}},
  on_disk: {vector: true, imagery: true, drone: false, glyphs: false},
  fetch: {vector: 'planetai run place basemap --only vector', drone: 'planetai run place basemap --only drone', imagery: 'planetai run earth-engine basemap'}};
const NODE = [-21.5, 80.3, -21.501, 80.3, -21.501, 80.301, -21.5, 80.3];
ANSWERS = {health: {node: 'Test node', city: 'Bali', locale: 'en'}, layers: {layers: [{key: 'green', name: 'Plants', colour: 'plants', usable: {word: 'absent'}, state: 'absent'}], as_of: '2026-10-06T11:00:00Z'},
  issues: {issues: []}, 'ground/meta': META,
  'place/geojson': {type: 'FeatureCollection', center: [80.31234567, -21.51234567], features: [{properties: {kind: 'building'}, geometry: {type: 'Point', coordinates: [80.3, -21.5]}}]},
  'place/kilometre': o => KM(o.url),
  'geo/grid': {res: 8, edge_m: 497, node: ['SECRETCELL', ...NODE.slice(0, 6)], cells_ll: []},
  'geo/rings': {rings: [{km: 1, ring: [[-21.49, 80.29], [-21.51, 80.31]]}, {km: 10, ring: [[-21.4, 80.2], [-21.6, 80.4]]}]},
  'geo/measure': {legs_m: [231], total_m: 231.4, points: 2},
  'place/maps': {maps: [{id: 1, name: 'ours'}], palette: {'2': '#ff0000'}}, 'place/maps/1/marks': {marks: [{id: 3, map_id: 1, kind: 'marker', colour: 2, geometry: {type: 'Point', coordinates: [80.3, -21.5]}}]},
  questions: {questions: [{key: 'walk-to', ask: {en: 'What can we walk to?'}, state: 'works', reads: ['green'], lacks: null, answer: {en: 'Three places <b>here</b>.'}},
    {key: 'trees', ask: {en: 'Trees near homes?'}, state: 'waits', reads: ['green'], lacks: 'green', answer: null}]},
  wall: () => WALL, 'ground/wind': () => WIND, stats: () => STATS, earth: {imagery: {years: []}}};
const HOUR = 3600e3, ago = h => new Date(Date.now() - h * HOUR).toISOString();
const RING = [[80.3, -21.5], [80.3, -21.501], [80.301, -21.501], [80.3, -21.5]];
const WALL = {home: 'SECRETCELL', centre: [80.3005, -21.5005], smoke: {sector: 2, from: 40, to: 80}, fires: {n: 2, km: 31, to: 50},
  scales: [{k: 0, res: 8, km2: .7, cells: [{id: 'SECRETCELL', own: true, ring: RING}, {id: 'OTHERCELL', own: false, ring: RING.map(([x, y]) => [x + .01, y])}]}],
  hours: {buckets: Array.from({length: 24}, (_, i) => ago(23 - i)), wind_kmh: Array.from({length: 24}, (_, i) => (i < 23 ? 14 : null)), wind_from: Array.from({length: 24}, (_, i) => (i < 23 ? 90 : null))},
  stations: [{lat: -21.5, lon: 80.5, now: 12}, {lat: -21.5, lon: 80.1, now: 9}, {lat: -21.3, lon: 80.3, now: null}]};
const field = v => Array.from({length: 48}, () => Array.from({length: 2}, () => [v, v]));
const WIND = {source: 'open-meteo', attribution: 'Open-Meteo, open-meteo.com', n: 2, km: 30, lats: [-21.7, -21.3], lons: [80.1, 80.5],
  times: Array.from({length: 48}, (_, i) => ago(24 - i)), speed_kmh: field(18), from_deg: field(45),
  at_node: {speed_kmh: Array(48).fill(18), from_deg: Array(48).fill(45)}};
const STATS = [];
const $ = id => document.getElementById(id);
const press = (act, v) => { const t = new El(); t.dataset.do = act; if (v !== undefined) t.dataset.v = v; t.closest = () => t;
  for (const f of $('nx-map').on.click || []) f({target: t, preventDefault() {}}); };
const tick = async () => { for (let i = 0; i < 30; i++) await new Promise(r => setImmediate(r)); };
const unlock = async () => { $('nx-admin').value = 'another word'; for (const f of $('nx-unlock').on.submit) f({preventDefault() {}}); await tick(); };
const shown = () => ['wind', 'foot', 'meta', 'empty', 'missing', 'keys', 'legend', 'panel', 'credit', 'scale'].map(n => $('nx-map-' + n).innerHTML + $('nx-map-' + n).textContent).join('\n');
const boot = async (hash = '#map') => { HISTORY[0] = hash; await fire('DOMContentLoaded'); await tick(); };
"""


KEY = "STORE.planetai_admin = 'a word';"


def node(steps, token=True, community=False):
    """Run the page's own script: with the key of the node unless `token` is False, which is a visitor."""
    who = (KEY if token else "") + ("ANSWERS.layers.kind = 'community';" if community else "")
    prog = STUB + "\nuse('next-core.js','next-map.js');\n(async () => {" + SETUP + who + steps + "})().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_map_opens_while_the_node_is_still_working_out_the_cells():
    """The first read of the cells takes far longer than the rest, and the map is there to be used meanwhile."""
    waits, there, patience = node("""AbortSignal.timeout = ms => ({ ms }); const lands = [];
      ANSWERS['place/kilometre'] = o => new Promise(r => lands.push(() => r(KM(o.url))));
      await boot(); press('seam', '50'); await tick(); for (const m of MADE) m.src = m.o.style.sources;
      const now = () => [MADE.map(m => m.src.cells.data.features.length), $('nx-map-dock').innerHTML];
      const a = now(); for (const land of lands) land(); await tick();
      const ms = p => CALLS.filter(x => x[0] === p).map(x => x[1].signal.ms);
      out([a, now(), [ms('place/kilometre'), ms('ground/meta')]]);""")
    assert waits[0] == [0, 0] and "working out" in waits[1], waits
    assert there[0] == [2, 2] and "working out" not in there[1], there
    assert min(patience[0]) >= 60_000 and len(patience[0]) == 2 and patience[1] == [20_000], patience


def test_cells_that_land_while_the_map_is_still_drawing_itself_are_on_it_when_it_is_done():
    got = node("""let land; ANSWERS['place/kilometre'] = o => new Promise(r => { const was = land; land = () => { if (was) was(); r(KM(o.url)); }; });
      const loads = []; const Fake = maplibregl.Map; const on = Fake.prototype.on;
      Fake.prototype.on = function (what, ...a) { if (what === 'load') { loads.push(a[a.length - 1]); return this; } return on.call(this, what, ...a); };
      await boot(); const m = MADE[0]; m.src = m.o.style.sources; const n = () => m.src.cells.data.features.length;
      const before = n(); land(); await tick(); for (const f of loads) f(); out([before, n()]);""")
    assert got == [0, 2], got


def test_a_map_that_could_not_be_opened_says_so_and_can_be_tried_again():
    shut, opened = node("""delete globalThis.maplibregl; let there = false;
      document.createElement = () => new El();
      document.head = { appendChild: el => setImmediate(() => { if (there) { globalThis.maplibregl = { Map: FakeMap }; el.onload(); } else el.onerror(); }) };
      await boot(); const a = $('nx-map-missing').innerHTML; there = true; press('reopen'); await tick(); out([a, [$('nx-map-missing').innerHTML, MADE.length]]);""")
    assert "The map could not be opened" in shut and 'data-do="reopen"' in shut and "What is drawn" not in shut, shut
    assert "could not be opened" not in opened[0] and opened[1] == 1, opened


def test_a_browser_that_cannot_draw_the_map_is_told_so():
    said = node("""globalThis.maplibregl = { Map: class { constructor() { throw new Error('no webgl'); } } }; console.error = () => {};
      await boot(); out($('nx-map-missing').innerHTML);""")
    assert "This browser cannot draw the map" in said and "The node did not send" not in said and "What is drawn" not in said, said


def test_a_cell_reads_the_same_here_and_on_place():
    said = node("await boot('#map/cell/small/12'); out(shown());")
    for want in ("Cell 12", "Houses among green", "buildings on the map", ">109<", "more only the satellite counts", ">57<", ">1,012<", ">512<", "places the map names",
                 "under a roof", "13 %", "green cover", "19 %", "188 m"):
        assert want in said, (want, said)
    assert "Warung &lt;b&gt;x" in said and "<b>x</b>" not in said


def test_one_number_per_layer_and_only_the_nodes_own():
    said = node("await boot('#map/cell/small/12'); press('ask', 'walk-to'); press('waits'); out(shown());")
    assert said.count(">109<") == 1, "the figure is said once"
    assert "Three places &lt;b&gt;here&lt;/b&gt;." in said, "a question's answer is shown as it stands"
    assert "Plants" in said, "a layer that keeps a tool waiting is named as /layers names it"


def test_each_base_shows_its_own_credit_and_never_anothers():
    plan, streets, sat = node("""await boot(); const c = () => $('nx-map-credit').textContent;
      const a = c(); press('base', 'streets'); const b = c(); press('base', 'satellite'); out([a, b, c()]);""")
    assert "Copernicus" not in plan and "Copernicus" not in streets, (plan, streets)
    assert "OpenStreetMap" in streets and "Contains modified Copernicus Sentinel data" in sat and "10 m" in sat, (streets, sat)
    assert "OpenStreetMap" not in sat and "6 Sept 2026" in plan and "1 Sept 2026" in streets, (plan, streets, sat)


def test_a_base_with_no_tiles_has_no_key_and_one_sentence():
    keys, missing = node("await boot(); out([$('nx-map-keys').innerHTML, $('nx-map-missing').innerHTML]);")
    assert 'data-v="drone"' not in keys and 'data-v="streets"' in keys and 'data-v="satellite"' in keys, keys
    assert missing.count("planetai run place basemap --only drone") == 1 and missing.count("<p") == 1, missing


def test_fingers_and_keys_both_move_and_zoom():
    opts, did = node("""await boot(); const m = MADE[0]; press('zoom', '1'); press('zoom', '-1'); press('ring', 'node'); press('ring', '10');
      out([Object.fromEntries(['dragPan', 'touchZoomRotate', 'keyboard', 'scrollZoom', 'interactive'].map(k => [k, m.o[k] !== false])), m.did]);""")
    assert all(opts.values()), opts
    assert "in" in did and "out" in did and "norotate" in did and sum(1 for d in did if d[0] == "fit") >= 3, did


def test_nothing_is_asked_of_another_host():
    urls, allowed, other = node("""await boot(); press('base', 'satellite'); await tick(); const m = MADE[0];
      out([CALLS.map(c => c[2]).filter(Boolean), m.o.transformRequest('https://tiles.example.org/1/2/3'), m.o.transformRequest(location.origin + '/ground/x')]);""")
    assert urls and all(not u.startswith(("http", "//")) for u in urls), urls
    assert allowed["url"].startswith("data:") and other["url"].endswith("/ground/x")


def test_no_coordinate_or_cell_id_is_printed():
    said = node("await boot('#map/cell/small/12'); out(shown() + location.hash);")
    for secret in ("80.31", "21.51", "SECRETCELL", "80.3,", "-21.5"):
        assert secret not in said, (secret, said)


def test_measure_points_are_sent_to_the_node():
    urls, said = node("""await boot(); press('tool', 'measure'); const m = MADE[0];
      m.emit('click', {lngLat: {lng: 80.3, lat: -21.5}, point: [1, 1]}); m.emit('click', {lngLat: {lng: 80.301, lat: -21.5}, point: [2, 2]}); await tick();
      out([CALLS.map(c => c[2]).filter(u => u && u.startsWith('/geo/measure')), shown()]);""")
    assert any("80.301" in u for u in urls) and "231 m" in said, (urls, said)


def test_a_token_is_needed_and_said():
    said = node("ANSWERS['place/geojson'] = 401; ANSWERS['geo/rings'] = 401; ANSWERS['geo/grid'] = 401; ANSWERS.wall = ANSWERS['ground/meta'] = 401; await boot(); out(shown() + MADE.length);")
    assert "Press unlock" in said and said.endswith("0"), said


def test_a_cell_pressed_on_the_map_opens_its_address():
    at = node("await boot(); const m = MADE[0]; m.hit = [{properties: {n: 12}}]; m.emit('click', {lngLat: {lng: 0, lat: 0}, point: [1, 1]}); await tick(); out(location.hash);")
    assert at == "#map/cell/small/12", at


def held(key, state, shape=None, **more):
    return "{key: '%s', name: {en: 'Layer %s <b>'}, colour: 'water', state: '%s', usable: {word: 'usable'}, drawing: {kind: 'outlines', shape: %s}, licence: {credit: 'Credit of %s'}, time: {word: {en: '3 Sept %s'}}%s}" % (
        key, key, state, "'%s'" % shape if shape else "null", key, key, "")


LAYERS = "ANSWERS.layers = {as_of: '2026-10-06T11:00:00Z', layers: [%s]};" % ", ".join(
    [held("a", "live", "buildings"), held("b", "partial", "picture"), held("c", "absent", None)])
ASKS = """ANSWERS.questions = {questions: [{key: 'one', ask: {en: 'First one?'}, state: 'part', reads: ['c', 'a', 'b', 'gone'], lacks: 'c', answer: {en: 'Said <b>so</b>.'}},
  {key: 'two', ask: {en: 'Second one?'}, state: 'waits', reads: ['c'], lacks: 'c', answer: null}]};"""


def test_a_question_is_a_tile_with_one_sheet_for_each_layer_it_reads():
    panel = node(LAYERS + ASKS + "await boot(); press('panel'); out($('nx-map-panel').innerHTML);")
    tile = panel.split('data-v="one"')[1].split("</button>")[0]
    sheets = re.findall(r'data-layer="(\w+)" data-held="(\w+)"', tile)
    assert list(reversed(sheets)) == [("a", "live"), ("b", "partial"), ("c", "absent"), ("gone", "absent")], sheets
    assert "First one?" in tile and "works in part" in tile and "Said" not in panel, panel


def test_questions_that_wait_are_folded_behind_one_key_with_their_number():
    shut, opened = node(LAYERS + ASKS + "await boot(); press('panel'); const a = $('nx-map-panel').innerHTML; press('waits'); out([a, $('nx-map-panel').innerHTML]);")
    assert re.search(r'data-do="waits"[^>]*aria-expanded="false"[^>]*>waits for data <b>1</b>', shut) and "Second one?" not in shut, shut
    assert 'aria-expanded="true"' in opened and "Second one?" in opened and "needs Layer c &lt;b&gt;" in opened, opened


def test_a_tile_pressed_opens_its_answer_under_the_tiles():
    open_, shut = node(LAYERS + ASKS + "await boot(); press('panel'); press('ask', 'one'); const a = $('nx-map-panel').innerHTML; press('ask', 'one'); out([a, $('nx-map-panel').innerHTML]);")
    answer = open_.split('id="nx-map-answer"')[1]
    assert "Said &lt;b&gt;so&lt;/b&gt;." in answer and "works in part" in answer, answer
    for want in ("Layer a &lt;b&gt;", "3 Sept a", "3 Sept b", "held", "held in part", "not held"):
        assert want in answer, (want, answer)
    assert open_.index('data-v="one"') < open_.index('id="nx-map-answer"') and 'id="nx-map-answer"' not in shut


def test_the_layers_part_switches_what_the_map_draws_and_names_what_it_cannot():
    panel, off, on = node(LAYERS + """await boot(); press('panel'); press('tab', 'layers'); const a = $('nx-map-panel').innerHTML;
      const see = () => ['plan-bldg', 'plan-road'].map(i => (MADE[0].layers[i].layout || {}).visibility);
      press('layer', 'a'); const b = see(); press('layer', 'a'); out([a, b, see()]);""")
    assert 'data-do="layer" data-v="a" aria-pressed="true"' in panel and "Credit of a" in panel and "3 Sept a" in panel, panel
    rest = panel.split("No drawing on this map")[1]
    assert "Layer c &lt;b&gt;" in rest and 'data-v="c"' not in panel, panel
    assert off == ["none", "visible"] and on == ["visible", "visible"], (off, on)


def test_the_satellite_layer_is_the_satellite_underneath():
    before, after = node(LAYERS + """await boot(); press('panel'); press('tab', 'layers'); const c = () => [$('nx-map-credit').textContent, $('nx-map-panel').innerHTML];
      const a = c(); press('layer', 'b'); out([a, c()]);""")
    assert 'data-v="b" aria-pressed="false"' in before[1] and 'data-v="b" aria-pressed="true"' in after[1], after
    assert "Copernicus" not in before[0] and "Copernicus" in after[0], (before[0], after[0])


def test_the_panel_is_shut_until_it_is_pressed():
    a, b = node("await boot(); const a = $('nx-map-panel').innerHTML; press('panel'); out([a, $('nx-map-panel').innerHTML]);")
    assert 'data-do="panel"' in a and "nx-map-tabs" not in a and "nx-map-tabs" in b, (a, b)


def test_a_note_is_drawn_in_the_colour_the_node_gives_its_number():
    colours = node("await boot(); out(MADE[0].o.style.sources.marks.data.features.map(f => f.properties.colour));")
    assert colours == ["#ff0000"], colours


def test_the_empty_pane_has_the_box_while_the_map_is_fetched():
    before, after = node("""const lands = []; const hold = (path, v) => { ANSWERS[path] = () => new Promise(r => lands.push(() => r(v))); };
      hold('ground/meta', META); hold('place/geojson', ANSWERS['place/geojson']);
      await boot(); const a = $('nx-map-empty').innerHTML; for (const land of lands) land(); await tick(); out([a, $('nx-map-empty').innerHTML]);""")
    assert '<nx-pile data-v="box">' in before and "Asking the node for its map." in before and after == "", (before, after)


def test_the_empty_pane_waits_for_the_nodes_own_cell_too():
    before, after = node("""let land, give; const own = ANSWERS['geo/grid']; ANSWERS['geo/grid'] = () => new Promise(r => { land = () => r(own); }); ANSWERS.wall = () => new Promise(r => { give = () => r(WALL); });
      await boot(); const pane = () => [$('nx-map-empty').innerHTML, $('nx-map-frame').hidden]; const a = pane(); land(); await tick(); out([a, pane()]);""")
    assert "Asking the node for its map." in before[0] and before[1] is True, before
    assert after == ["", False], after


def test_the_map_says_it_is_being_drawn_until_it_is():
    before, after = node("""const loads = [], on = maplibregl.Map.prototype.on;
      maplibregl.Map.prototype.on = function (what, ...a) { if (what === 'load') { loads.push(a[a.length - 1]); return this; } return on.call(this, what, ...a); };
      await boot(); const a = $('nx-map-opening').innerHTML; for (const f of loads) f(); out([a, $('nx-map-opening').innerHTML]);""")
    assert '<nx-pile data-v="box">' in before and "Drawing the map." in before and after == "", (before, after)


def test_the_drawing_goes_once_the_plan_stands_though_pictures_are_still_coming():
    other, plan, later = node("""const on = maplibregl.Map.prototype.on;
      maplibregl.Map.prototype.on = function (what, ...a) { return what === 'load' ? this : on.call(this, what, ...a); };
      await boot(); const says = () => $('nx-map-opening').innerHTML, m = MADE[0];
      m.emit('sourcedata', {sourceId: 'cells', isSourceLoaded: true}); const a = says();
      m.emit('sourcedata', {sourceId: 'plan', isSourceLoaded: true}); const b = says(); press('panel'); out([a, b, says()]);""")
    assert "Drawing the map." in other and plan == "" and later == "", (other, plan, later)


def test_a_map_that_could_not_be_opened_is_no_longer_being_drawn():
    said = node("""globalThis.maplibregl = { Map: class { constructor() { throw new Error('no webgl'); } } }; console.error = () => {};
      await boot(); out($('nx-map-opening').innerHTML);""")
    assert said == "", said


LATER = """const held = () => { const q = []; const ask = o => new Promise((yes, no) => q.push({url: o.url, yes, no: () => no(new TypeError('down'))})); return [q, ask]; };
  const again = async () => { for (const t of [...TIMERS.values()]) await t.f(); await tick(); };
"""


def test_a_note_is_drawn_in_the_colour_its_map_gives_that_number():
    known, unknown = node(LATER + """await boot(); const colour = () => MADE[0].src.marks.data.features[0].properties.colour, a = colour();
      ANSWERS['place/maps'].palette = {}; globalThis.getComputedStyle = () => ({ getPropertyValue: () => ' #eeeeee' }); await again(); out([a, colour()]);""")
    assert known == "#ff0000" and unknown == "#eeeeee", (known, unknown)


def test_every_note_keeps_its_own_colour():
    got = node(LATER + """ANSWERS['place/maps'].palette = {4: '#00e5ff', 5: '#ff3dcb'};
      const one = ANSWERS['place/maps/1/marks'].marks[0]; ANSWERS['place/maps/1/marks'] = {marks: [{...one, id: 7, colour: 5}, {...one, id: 8, colour: 4}]};
      await boot(); out(MADE[0].o.style.sources.marks.data.features.map(f => [f.properties.id, f.properties.colour]));""")
    assert got == [[7, "#ff3dcb"], [8, "#00e5ff"]], got


def test_the_second_map_is_made_in_a_box_that_is_already_on_the_page():
    """A map made in a hidden box takes a size of its own and keeps it. Both follow when the page changes size."""
    hidden, sized = node("""const Fake = maplibregl.Map, was = [], did = [];
      maplibregl.Map = class extends Fake { constructor(o) { super(o); was.push(o.container.hidden); } resize() { did.push(MADE.indexOf(this)); } };
      await boot(); press('seam'); did.length = 0; press('tab', 'layers'); out([was, did]);""")
    assert hidden[-1] is False and len(hidden) == 2, hidden
    assert sorted(sized) == [0, 1], sized


def test_nothing_is_said_about_reading_before_the_node_has_answered():
    early, late = node(LATER + """STORE.planetai_admin = 'a word'; const all = Object.keys(ANSWERS), had = all.map(p => ANSWERS[p]), [q, ask] = held();
      for (const p of all) ANSWERS[p] = ask;
      boot(); await tick(); const a = shown();
      all.forEach((p, i) => { ANSWERS[p] = had[i]; });
      for (let i = 0; i < q.length; i += 1) { const p = all.filter(k => q[i].url.includes(k)).sort((x, y) => y.length - x.length)[0], v = had[all.indexOf(p)]; q[i].yes(typeof v === 'function' ? v({ url: q[i].url }) : v); await tick(); }
      out([a, shown()]);""")
    assert "unlock" not in early and "only read" not in early, early
    assert "read from the plan of 6 Sept 2026" in late, late


def test_the_credit_names_no_date_while_the_date_is_on_its_way():
    early, late = node(LATER + """const km = ANSWERS['place/kilometre'], [q, ask] = held(); ANSWERS['place/kilometre'] = ask;
      boot(); await tick(); await tick(); const a = $('nx-map-credit').textContent; q.forEach(r => r.yes(typeof km === 'function' ? km({ url: r.url }) : km)); await tick(); await tick(); out([a, $('nx-map-credit').textContent]);""")
    assert early.startswith("© OpenStreetMap contributors") and "plan of" not in early, early
    assert late.startswith("© OpenStreetMap contributors, plan of 6 Sept 2026"), late


def test_the_split_view_starts_from_the_plan_and_falls_back_to_the_streets():
    plan, streets = node(LATER + """await boot(); press('seam'); const a = [$('nx-map-credit').textContent, $('nx-map-seam').attrs['aria-valuetext']];
      press('seam'); ANSWERS['place/geojson'] = {type: 'FeatureCollection', features: []}; await again(); press('seam');
      out([a, [$('nx-map-credit').textContent, $('nx-map-seam').attrs['aria-valuetext']]]);""")
    assert plan[0].startswith("© OpenStreetMap contributors, plan of 6 Sept 2026 | ") and plan[1].startswith("Plan to the left"), plan
    assert "fetched 1 Sept 2026 | " in streets[0] and streets[1].startswith("Streets to the left"), streets


def test_the_split_view_closes_when_nothing_is_left_on_its_left():
    credit, hidden, failed = node(LATER + """META.on_disk = {...META.on_disk, vector: false}; await boot(); press('seam');
      ANSWERS['place/geojson'] = {type: 'FeatureCollection', features: []};
      let failed = ''; try { await again(); } catch (e) { failed = String(e); }
      out([$('nx-map-credit').textContent, $('nx-map-seam').hidden, failed]);""")
    assert not failed and hidden and " | " not in credit and "undefined" not in credit, (credit, hidden, failed)


def test_the_split_view_closes_on_the_page_while_another_read_is_still_on_its_way():
    was, now = node(LATER + """META.on_disk = {...META.on_disk, vector: false}; await boot(); press('seam');
      const read = () => [$('nx-map-credit').textContent.includes(' | '), $('nx-map-seam').hidden, $('nx-map-over').hidden], a = read();
      const km = ANSWERS['place/kilometre'], late = []; ANSWERS['place/kilometre'] = () => new Promise(yes => late.push(yes));
      ANSWERS['place/geojson'] = {type: 'FeatureCollection', features: []}; ANSWERS['geo/rings'] = () => new Promise(() => {});
      again(); await tick(); late[0]({...km({url: 'cells=small'}), map_at: '2026-10-02T00:00:00+00:00'}); await tick(); out([a, [...read(), shown().includes('read from the plan of 2 Oct 2026')]]);""")
    assert was == [True, False, False] and now == [False, True, True, True], (was, now)


def test_a_refusal_takes_off_the_page_what_the_token_gave():
    """What the node did not refuse stays, and what it simply failed to send stays too."""
    before, down, shut = node(LATER + """await boot('#map/cell/small/12'); const m = MADE[0], src = n => m.src[n].data.features.length;
      const now = () => [src('cells'), src('marks'), src('node'), src('plan'), src('chosen'), $('nx-map-panel').innerHTML.includes('What can we walk to?'), HISTORY[HISTORY.length - 1]];
      const a = now(); for (const p of ['place/kilometre', 'place/maps', 'questions']) ANSWERS[p] = 'down'; await again(); const b = now();
      for (const p of ['place/kilometre', 'place/maps', 'questions']) ANSWERS[p] = 403; await again(); out([a, b, now()]);""")
    assert before[:6] == [2, 1, 1, 1, 1, True] and down == before, (before, down)
    assert shut[:6] == [0, 0, 1, 0, 0, False], shut


def test_a_refusal_takes_off_the_ground_it_is_about():
    """What a key opened goes when the node refuses it, and stays when a read only fails. What is open to anyone stays."""
    before, down, shut, back = node(LATER + """await boot(); const m = MADE[0], src = n => m.src[n].data.features.length;
      const now = () => [src('plan'), src('node'), src('ring'), src('cells'), $('nx-map-frame').hidden];
      const all = ['place/geojson', 'geo/rings', 'geo/grid'], had = all.map(p => ANSWERS[p]), a = now();
      for (const p of all) ANSWERS[p] = 'down'; await again(); const b = now();
      for (const p of all) ANSWERS[p] = 403; await again(); const d = [...now(), shown()];
      all.forEach((p, i) => { ANSWERS[p] = had[i]; }); await unlock(); out([a, b, d, now()]);""")
    assert before == [1, 1, 1, 2, False] and down == before, (before, down)
    assert shut[:5] == [0, 1, 0, 0, False] and "Press unlock" not in shut[5], shut
    assert back == before, back


def test_a_token_refused_on_another_tab_empties_the_map_before_it_is_seen_again():
    """What a token gave goes at once, and nothing it opened is asked for again without one."""
    before, seen, after, open_ = node(LATER + """STORE.planetai_admin = 'a word'; await boot(); const m = MADE[0], src = n => m.src[n].data.features.length;
      const now = () => [src('plan'), src('node'), src('ring'), src('cells'), src('marks'), $('nx-map-frame').hidden];
      const a = now(), all = ['place/geojson', 'geo/rings', 'geo/grid', 'place/kilometre', 'place/maps', 'questions'], had = all.map(p => ANSWERS[p]), [q, ask] = held();
      NX.go('now'); await tick(); ANSWERS['only/holders'] = 403; await NX.get('only/holders').catch(() => 0);
      all.forEach((p, i) => { ANSWERS[p] = i < 3 ? ask : 403; });
      NX.go('map'); const b = [...now(), shown()]; await tick();
      for (const one of q) { const i = all.findIndex(p => one.url.includes(p)); one.yes(had[i]); }
      await tick(); const c = [NX.state.viewOnly, q.length]; out([a, b, c, now()]);""")
    assert before == [1, 1, 1, 2, 1, False], before
    assert seen[:6] == [0, 1, 0, 0, 0, False] and "Press unlock" not in seen[6], seen
    assert after == [True, 0] and open_ == [0, 1, 0, 0, 0, False], (after, open_)


def test_ground_asked_for_with_the_token_that_was_refused_is_not_kept_and_is_asked_for_again():
    seen, late, again_, back = node(LATER + """STORE.planetai_admin = 'a word'; await boot(); const m = MADE[0], src = n => m.src[n].data.features.length;
      const now = () => [src('plan'), src('node'), src('ring')], all = ['place/geojson', 'geo/rings', 'geo/grid'], had = all.map(p => ANSWERS[p]), [q, ask] = held();
      const answer = some => { for (const one of some) one.yes(had[all.findIndex(p => one.url.includes(p))]); };
      for (const p of all) ANSWERS[p] = ask; again(); await tick(); const first = q.length;
      NX.go('now'); await tick(); ANSWERS['only/holders'] = 403; await NX.get('only/holders').catch(() => 0);
      NX.go('map'); await tick(); const a = now(); answer(q.slice(0, first)); await tick(); const b = now(), n = q.length;
      unlock(); await tick(); answer(q.slice(first)); await tick(); out([a, b, [first, n], now()]);""")
    assert seen == [0, 1, 0] and late == [0, 1, 0], (seen, late)
    assert again_ == [3, 3] and back == [1, 1, 1], (again_, back)


def test_cells_asked_for_with_the_token_that_was_refused_are_asked_for_again_after_the_unlock():
    first, unlocked, late, asked, back = node(LATER + """STORE.planetai_admin = 'a word'; await boot(); const m = MADE[0], n = () => m.src.cells.data.features.length, [q, ask] = held();
      const answer = some => { for (const one of some) one.yes(KM(one.url)); };
      ANSWERS['place/kilometre'] = ask; again(); await tick(); const first = q.length;
      NX.go('now'); await tick(); ANSWERS['only/holders'] = 403; await NX.get('only/holders').catch(() => 0); NX.go('map'); await tick();
      $('nx-admin').value = 'another word'; for (const f of $('nx-unlock').on.submit) f({preventDefault() {}}); await tick(); const open = !NX.state.viewOnly;
      answer(q.slice(0, first)); await tick(); const late = n(), asked = q.length; answer(q.slice(first)); await tick(); out([first, open, late, asked, n()]);""")
    assert (first, unlocked, late) == (2, True, 0), (first, unlocked, late)
    assert asked == 4 and back == 2, (asked, back)


def test_a_read_that_fails_after_the_unlock_is_said():
    shut, said, back = node(LATER + """await boot(); const had = ANSWERS['geo/grid']; ANSWERS['geo/grid'] = 403; await again(); const a = shown();
      ANSWERS['geo/grid'] = 'down'; await unlock(); const b = [NX.state.viewOnly, shown(), $('nx-map-empty').innerHTML];
      ANSWERS['geo/grid'] = had; await again(); out([a, b, $('nx-map-frame').hidden]);""")
    assert "Press unlock" not in shut and "did not send its own cell" not in shut, shut
    assert said[0] is False and "did not send its own cell" in said[1] and said[2] == "", said
    assert back is False


def test_a_map_deleted_while_its_notes_are_asked_for_leaves_the_page():
    got = node(LATER + """ANSWERS['place/maps'] = {maps: [{id: 1, name: 'ours'}, {id: 2, name: 'more'}]}; ANSWERS['place/maps/2/marks'] = ANSWERS['place/maps/1/marks'];
      await boot(); const n = () => MADE[0].src.marks.data.features.length, a = n(); ANSWERS['place/maps/1/marks'] = 404; await again(); const b = n();
      ANSWERS['place/maps/2/marks'] = 'down'; await again(); out([a, b, n(), shown().includes('did not send the notes')]);""")
    assert got == [2, 1, 1, True], got


def test_a_refusal_takes_the_notes_off_the_map_while_another_answer_is_still_on_its_way():
    before, held, page = node(LATER + """await boot(); const m = MADE[0], [q, ask] = held(), notes = () => m.src.marks.data.features.length, a = notes();
      const asks = () => $('nx-map-panel').innerHTML.includes('What can we walk to?');
      ANSWERS['earth'] = ask; ANSWERS['place/maps'] = 403; ANSWERS['questions'] = 403; await again(); out([[a, true], [notes(), q.length > 0], asks()]);""")
    assert before[0] == 1 and held == [0, True] and page is False, (before, held, page)


def test_an_answer_asked_for_before_a_refusal_does_not_put_the_cells_back():
    got = node(LATER + """await boot(); const m = MADE[0], [q, ask] = held(); ANSWERS['place/kilometre'] = o => (o.url.includes('small') ? 403 : ask(o));
      await again(); const a = m.src.cells.data.features.length; q[0].yes(KM('street')); await tick(); press('size', 'street'); out([a, m.src.cells.data.features.length]);""")
    assert got == [0, 0], got


def test_a_new_radius_puts_the_cell_down_and_asks_for_the_other_size_again():
    same, small, street, asked = node(LATER + """await boot('#map/cell/small/12'); const m = MADE[0], chosen = () => m.src.chosen.data.features.length;
      await again(); const a = chosen(); let n = 0; ANSWERS['place/kilometre'] = o => { n++; return {...KM(o.url), radius_m: n > 1 || o.url.includes('small') ? 2000 : 1000}; };
      await again(); const b = chosen(); press('size', 'street'); out([a, b, m.src.cells.data.features.length, n]);""")
    assert (same, small, street) == (1, 0, 2) and 2 <= asked <= 4, (same, small, street, asked)


def test_a_base_that_arrives_later_is_drawn_on_the_map_that_is_open():
    before, after, seen = node(LATER + """META.on_disk = {vector: false, imagery: false, drone: false, glyphs: false}; await boot(); const m = MADE[0], ids = () => Object.keys(m.layers);
      const a = ids(); META.on_disk = {vector: true, imagery: true, drone: false, glyphs: false}; await again(); const b = ids(); press('base', 'satellite');
      out([a, b, [!!m.src.v, !!m.src.imagery, m.layers.imagery.layout.visibility, MADE.length]]);""")
    assert "imagery" not in before and after[:3] == ["under", "v-earth", "v-green"], (before, after)
    assert after.index("v-bldg") < after.index("imagery") < after.index("plan-green"), after
    assert seen == [True, True, "visible", 1], seen


def test_a_measure_or_a_scale_that_answers_late_says_nothing():
    late, cleared, bar = node(LATER + """await boot(); const m = MADE[0], [q, ask] = held(), at = (lng, lat) => m.emit('click', {lngLat: {lng, lat}, point: [1, 1]});
      ANSWERS['geo/measure'] = ask; press('tool', 'measure'); at(80.3, -21.5); at(80.31, -21.5); at(80.32, -21.5); await tick();
      q[1].yes({total_m: 700}); await tick(); q[0].no(); await tick(); const a = $('nx-map-panel').innerHTML;
      at(80.33, -21.5); await tick(); press('clear'); q[2].yes({total_m: 900}); await tick(); at(80.3, -21.5); at(80.31, -21.5); await tick(); const b = $('nx-map-panel').innerHTML;
      q.length = 0; const wait = globalThis.setTimeout; globalThis.setTimeout = f => { f(); return 0; }; m.emit('moveend'); m.emit('moveend'); globalThis.setTimeout = wait; await tick();
      q[1].yes({total_m: 200}); await tick(); q[0].yes({total_m: 900}); await tick(); out([a, b, $('nx-map-scale').innerHTML]);""")
    assert "700 m" in late and "did not measure" not in late, late
    assert "900 m" not in cleared and "Asking the node" in cleared, cleared
    assert "200 m" in bar, bar


def test_a_path_stops_at_the_200_points_the_node_takes():
    asked, panel = node("""await boot(); const m = MADE[0]; press('tool', 'measure');
      for (let i = 0; i < 203; i++) m.emit('click', {lngLat: {lng: 80 + i / 1000, lat: -21.5}, point: [1, 1]}); await tick();
      const last = CALLS.filter(c => c[0] === 'geo/measure').pop()[2]; out([last.split(';').length, $('nx-map-panel').innerHTML]);""")
    assert asked == 200 and "200 points" in panel and "231 m" in panel, (asked, panel)


def test_a_press_past_the_date_line_is_sent_as_the_node_takes_it():
    sent = node("""await boot(); const m = MADE[0], on = lng => ({lng, lat: 0, wrap: () => ({lng: ((lng + 180) % 360 + 360) % 360 - 180, lat: 0})}); press('tool', 'measure');
      m.emit('click', {lngLat: on(190), point: [1, 1]}); m.emit('click', {lngLat: on(-190), point: [1, 1]}); await tick(); out(CALLS.filter(c => c[0] === 'geo/measure').pop()[2]);""")
    assert sent.endswith("path=-170.000000,0.000000;170.000000,0.000000"), sent


YEARS = LATER + """ANSWERS.earth = {imagery: {sentinel: [2024, 2025], credit: ['Credit of the years']}}; let made = 0; const DATA = URL; globalThis.URL = class extends DATA { static createObjectURL() { return 'blob:' + ++made; } static revokeObjectURL() {} };
  await boot(); press('base', 'satellite'); const [q, ask] = held(), img = $('nx-map-year'); ANSWERS['earth/frame.png'] = ask; const see = () => [img.attrs.src || '', !!img.hidden, img.attrs.alt || ''];
"""


def test_a_year_shows_its_own_picture_and_never_the_one_before():
    waits, first, second, late = node(YEARS + """press('year', '2024'); const a = see(); await tick(); q[0].yes('one'); await tick(); const b = see();
      press('year', '2025'); const c = see(); await tick(); press('year', '2024'); await tick(); q[2].yes('two'); await tick(); q[1].no(); await tick(); out([a, b, c, [...see(), $('nx-map-missing').innerHTML]]);""")
    assert waits == ["", True, ""] and second == ["", True, ""], (waits, second)
    assert first == ["blob:1", False, "The satellite's picture of 2024, the ground around the node"], first
    assert late[:2] == ["blob:2", False] and "2025" not in late[3], late


def test_a_year_picture_that_does_not_open_is_said_and_put_away():
    before, after = node(YEARS + """press('year', '2024'); for (const f of img.on.error || []) f({}); const a = $('nx-map-missing').innerHTML; await tick(); q[0].yes('one'); await tick();
      for (const f of img.on.error || []) f({}); out([a, [...see(), $('nx-map-missing').innerHTML, $('nx-map-credit').textContent]]);""")
    assert "2024" not in before, before
    assert after[:2] == ["", True] and "the picture of 2024" in after[3] and "Copernicus" in after[4], after


def test_another_base_drops_the_year_that_is_still_on_its_way():
    got = node(YEARS + """press('year', '2024'); await tick(); press('base', 'plan'); press('base', 'satellite'); q[0].yes('one'); await tick(); out(see());""")
    assert got == ["", True, ""], got


def test_the_speed_check_tells_a_slow_machine_from_a_slow_map():
    """A slow reading counts against the map only when a plain colour is quick beside it, and a slow map never passes."""
    prog = """let fresh = 0;
    const copy = () => import(`./tools/frames.mjs?${fresh += 1}`);
    const run = async (map, plain, slow, own = copy(), takes = 5000) => { const { timed } = await own; let i = 0, j = 0, clock = 0;
      return timed({ frame: async () => { clock += takes; return map[Math.min(i++, map.length - 1)]; }, plain: async () => plain[Math.min(j++, plain.length - 1)],
        wait: async ms => { clock += ms; }, now: () => clock, slow }); };
    const all = [await run([30], [90]), await run([70], [17]), await run([70, 70, 70, 80, 70, 40], [83]), await run([70], [83]), await run([70], [83, 17]),
      await run([83, 67, 67, 67, 67, 50], [50]), await run([70], [33]), await run([0.9], [90], 1), await run([1.2], [17], 1),
      await run([83], [100, 17, 100]), await run([1000], [17], undefined, copy(), 45000)];
    const one = copy(); for (const [map, plain] of [[[83], [100]], [[83], [100]], [[83, 40], [100]], [[30], [100]], [[83], [17]]]) all.push(await run(map, plain, undefined, one));
    console.log(JSON.stringify(all.map(r => [r.verdict, r.gaps.length])));"""
    r = subprocess.run(["node", "--input-type=module", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    quick, slow_map, slow_then_quick, slow_machine, slow_once, no_room, never_room, own_quick, own_slow, stray, very_slow, *after = json.loads(r.stdout)
    assert quick == ["quick", 1] and slow_map == ["slow", 5], (quick, slow_map)
    assert slow_then_quick == ["quick", 6], slow_then_quick
    assert slow_machine[0] == "slow machine" and slow_machine[1] > 5, slow_machine
    assert slow_once[0] == "slow", slow_once
    assert no_room == ["quick", 6], f"a plain colour that takes the map's whole allowance is no quick machine: {no_room}"
    assert never_room[0] == "slow machine", never_room
    assert stray[0] == "slow machine", f"one quick plain colour among slow ones does not blame the map: {stray}"
    assert very_slow == ["slow", 5], f"a map so slow that its five readings outlast the wait keeps its name: {very_slow}"
    first, second, soon, at_once, still_slow = after
    assert first[0] == second[0] == "slow machine" and 1 < second[1] < first[1] / 3, f"the run has failed by then, the next ones wait less: {after}"
    assert soon == ["quick", 2] and at_once == ["quick", 1], after
    assert still_slow == ["slow", 5], f"a slow map keeps its name after a slow machine: {after}"
    assert own_quick == ["quick", 1] and own_slow == ["slow", 5], f"a check with a limit of its own: {own_quick}, {own_slow}"


def test_the_speed_check_ends_by_saying_whose_the_slowness_is():
    """Red for all but a pass. A machine that could not time it has a name of its own, and it never hides a slow drawing or another fault."""
    prog = (ROOT / "tools/frames.mjs").read_text() + """
const none = `a page: ${NOT_TIMED}, a`, slow = `a page: ${TOO_SLOW}, b`, other = 'a page: a drag did not move the plan';
const had = { readings: 6, plains: [133, 33, 40] };
console.log(JSON.stringify([[], [none], [none, slow], [none, other], [slow, other]].map(f => ending(f, had)).concat([ending([], { readings: 0, plains: [] })])));
"""
    r = subprocess.run(["node", "--input-type=module", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert not r.returncode, r.stderr
    ends = json.loads(r.stdout)
    assert [e["verdict"] for e in ends] == ["PASS", "NOT TIMED", "SLOW", "FAIL", "FAIL", "FAIL"], ends
    assert "33 to 133 ms" in ends[1]["why"], ends[1]
    assert "nothing was timed" in ends[5]["why"], ends[5]


def test_what_was_timed_is_counted():
    """So that a run that timed nothing cannot read as a pass, and one that could not time says what a plain colour took."""
    prog = (ROOT / "tools/frames.mjs").read_text() + """
const run = (f, p) => { let t = 0; return timed({ frame: async () => f, plain: async () => p, wait: async ms => { t += ms; }, now: () => t }); };
await run(20, 16); const one = JSON.stringify(seen); await run(90, 16); const two = JSON.stringify(seen); await run(90, 60);
console.log(JSON.stringify([JSON.parse(one), JSON.parse(two), seen.readings, [...new Set(seen.plains)]]));
"""
    r = subprocess.run(["node", "--input-type=module", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert not r.returncode, r.stderr
    assert json.loads(r.stdout) == [{"readings": 1, "plains": []}, {"readings": 2, "plains": []}, 3, [60]], r.stdout


def test_the_speed_check_is_never_green_without_a_browser():
    """Its first line is the verdict. The page's own check still says SKIPPED on a machine without one, and a part nobody knows is refused."""
    env = {k: v for k, v in os.environ.items() if k not in ("PLAYWRIGHT_ENTRY", "GITHUB_STEP_SUMMARY", "GITHUB_ACTIONS")}
    run = lambda *part: subprocess.run(["node", str(ROOT / "tools/next_check.mjs"), *part], capture_output=True, text=True, check=False, timeout=60, env=env)
    speed, page, wrong = run("speed"), run("page"), run("sped")
    assert speed.returncode == 1 and speed.stdout.startswith("speed check: FAIL, "), speed
    assert page.returncode == 0 and "SKIPPED" in page.stdout, page
    with tempfile.TemporaryDirectory() as d:
        shut = pathlib.Path(d) / "shut.mjs"
        shut.write_text("export const chromium = { launch: async () => { throw new Error('no browser here'); } };")
        for entry, why in ((shut.with_name("missing.mjs"), "missing.mjs"), (shut, "no browser here")):
            env["PLAYWRIGHT_ENTRY"] = entry.as_uri()
            broke, whole = run("speed"), run("page")
            assert broke.returncode == 1 and broke.stdout.startswith("speed check: FAIL, the run broke off: ") and why in broke.stdout.splitlines()[0], broke
            assert whole.returncode and why in whole.stderr, whole
    assert wrong.returncode and "sped" in wrong.stdout, wrong


def test_what_is_timed_runs_in_the_speed_part_alone():
    checks = {f.stem: f.read_text() for f in (ROOT / "tools/checks").glob("*.mjs")}
    times = {n for n, s in checks.items() if "timed(" in s}
    assert times == {"map-speed", "place-drag", "wall-scenes"} == {n for n, s in checks.items() if re.search(r"^export const .*\bspeed = true;", s, re.M)}, times
    jobs = (ROOT / ".github/workflows/visual.yml").read_text()
    assert re.search(r"part: \[page, speed,", jobs), "no job for the speed check"
    page, speed = (re.search(rf"if: [^\n]*matrix\.part == '{p}'\n(?:(?!      - ).*\n)*?        run: node tools/next_check\.mjs {p}\n", jobs) for p in ("page", "speed"))
    assert page and speed, "each job runs its own part"
    gate = jobs[jobs.index("- name: the visual gate"):]
    assert "matrix.part != 'speed'" in gate.split("run:")[0], "gate.sh has no part called speed"


# ---- the maps people and packs keep on this node ----
KEPT = """const dot = (id, map_id, colour) => ({id, map_id, kind: 'marker', colour, geometry: {type: 'Point', coordinates: [80.3, -21.5]}});
  ANSWERS['place/maps'] = {maps: [{id: 1, name: 'Ours <b>x</b>', agent: null, pack: null, marks: 1, colours: [2]}, {id: 2, name: 'Roads', agent: null, pack: 'bus-<i>stops', marks: 2, colours: [4, 5]}], palette: {2: '#ff0000', 4: '#00e5ff', 5: '#ff3dcb'}};
  ANSWERS['place/maps/1/marks'] = {marks: [dot(3, 1, 2)]}; ANSWERS['place/maps/2/marks'] = {marks: [dot(7, 2, 4), dot(8, 2, 5)]};
  const asked = id => CALLS.filter(c => c[0] === `place/maps/${id}/marks`).length, drawn = () => (MADE[0].src.marks.data || {features: []}).features.map(f => f.properties.id);
  const pane = () => $('nx-map-panel').innerHTML, legend = () => $('nx-map-legend').innerHTML.includes('notes, each in the colour');
  const sw = id => (pane().match(new RegExp(`<button[^>]*data-do="kept"[^>]*data-v="${id}"[^]*?</button>`)) || [''])[0], on = id => (sw(id).match(/aria-pressed="(\\w+)"/) || [])[1];
  const layers = async () => { press('panel'); press('tab', 'layers'); await tick(); };
"""


def test_a_map_a_pack_drew_starts_off_and_its_notes_are_not_asked_for():
    got = node(KEPT + "await boot(); await layers(); out([drawn(), asked(1), asked(2), on(1), on(2), legend()]);")
    assert got == [[3], 1, 0, "true", "false", True], got


def test_a_kept_map_has_a_switch_with_its_name_and_its_colours():
    ours, roads, said = node(KEPT + "await boot(); await layers(); out([sw(1), sw(2), pane()]);")
    assert "Ours &lt;b&gt;x" in ours and "#ff0000" in ours and "<b>Roads</b>" in roads, (ours, roads)
    assert re.findall(r'<span style="--h:([^"]+)"></span>', roads) == ["#00e5ff", "#ff3dcb"], roads
    assert re.findall(r'<span style="--h:([^"]+)"></span>', ours) == ["#ff0000"] and "gradient" not in roads, ours
    assert "2 notes, drawn by the bus &lt;i&gt;stops pack<" in roads and "1 note<" in ours and "pack" not in ours, (ours, roads)
    assert "Kept maps" in said and said.index("Kept maps") < said.index("No drawing on this map"), said


def test_an_agents_map_and_another_nodes_map_keep_their_own_rule():
    got = node(KEPT + """ANSWERS['place/maps'].maps = [{id: 1, name: 'Shade', agent: 'ask', pack: null, marks: 1, colours: [2]}, {id: 2, name: 'Theirs', agent: null, pack: null, from_node: 'a-child', marks: 2, colours: [4]}];
      await boot(); await layers(); out([on(1), on(2), sw(1), sw(2)]);""")
    assert got[:2] == ["false", "true"] and "drawn by an agent" in got[2] and "from another node" in got[3], got


def test_turning_a_kept_map_on_asks_for_its_notes_once_and_turning_it_off_takes_all_of_it_away():
    got = node(KEPT + """await boot(); await layers(); const now = () => [drawn(), asked(2), on(1), on(2), legend()], all = [];
      press('kept', '2'); await tick(); all.push(now()); press('kept', '2'); await tick(); all.push(now()); press('kept', '1'); await tick(); all.push(now()); out(all);""")
    assert got == [[[3, 7, 8], 1, "true", "true", True], [[3], 1, "true", "false", True], [[], 1, "false", "false", False]], got


def test_the_choice_of_kept_maps_survives_a_reload():
    kept = node(KEPT + "await boot(); await layers(); press('kept', '1'); press('kept', '2'); await tick(); out(STORE);")
    assert json.loads(kept["planetai_map_kept"]) == {"1": False, "2": True}, kept
    got = node(KEPT + f"Object.assign(STORE, {json.dumps(kept)}); await boot(); await layers(); out([drawn(), asked(1), asked(2), on(1), on(2)]);")
    assert got == [[7, 8], 0, 1, "false", "true"], got


def test_a_browser_that_keeps_nothing_still_has_switches_that_work():
    """Shut storage throws, and what an older page or a person left there may be anything."""
    look = node(LAYERS + """Object.defineProperty(globalThis, 'localStorage', {configurable: true, get() { throw new Error('shut'); }});
      await boot(); press('panel'); press('tab', 'layers'); await tick(); const look = () => ($('nx-map-panel').innerHTML.match(/data-v="a" aria-pressed="(\\w+)"/) || [null, null])[1]; const a = look(); press('layer', 'a'); const b = look(); press('layer', 'a'); out([a, b, look()]);""")
    assert look[0] == look[2] != look[1] and None not in look, look
    for broken in ("STORE.planetai_map_kept = 'not json';", "STORE.planetai_map_kept = 'null';", "STORE.planetai_map_kept = '[3]';"):
        got = node(KEPT + broken + """await boot(); await layers(); const a = [drawn(), on(1), on(2)]; press('kept', '2'); await tick(); const b = [drawn(), on(2)];
          await NX.map.reload(); await tick(); out([a, b, [drawn(), on(2)]]);""")
        assert got == [[[3], "true", "false"], [[3, 7, 8], "true"], [[3, 7, 8], "true"]], (broken, got)


def test_a_visitor_who_is_refused_the_kept_maps_sees_no_switch_and_no_heading():
    for answer in ("403", "{maps: [], palette: {}}"):
        got = node(KEPT + f"ANSWERS['place/maps'] = {answer}; await boot(); await layers(); out([pane(), drawn()]);")
        assert "Kept maps" not in got[0] and 'data-do="kept"' not in got[0] and got[1] == [], got


def test_the_kept_maps_have_their_switches_on_a_node_that_sent_no_layers():
    said = node(KEPT + "ANSWERS.layers = { layers: [] }; await boot(); await layers(); out(pane());")
    assert "has not sent its layers" in said and 'data-do="kept"' in said, said


def test_a_kept_map_turned_off_while_its_notes_are_on_their_way_stays_off():
    got = node(KEPT + """let land; const had = ANSWERS['place/maps/2/marks']; ANSWERS['place/maps/2/marks'] = () => new Promise(r => { land = () => r(had); });
      await boot(); await layers(); press('kept', '2'); await tick(); const a = [drawn(), on(2)]; press('kept', '2'); await tick(); land(); await tick(); out([a, drawn(), on(2)]);""")
    assert got == [[[3], "true"], [3], "false"], got


def test_a_kept_map_whose_notes_do_not_come_says_so_and_can_be_tried_again():
    got = node(KEPT + """const had = ANSWERS['place/maps/2/marks']; ANSWERS['place/maps/2/marks'] = 'down'; await boot(); await layers(); press('kept', '2'); await tick();
      const a = [drawn(), shown().includes('did not send the notes')]; ANSWERS['place/maps/2/marks'] = had; press('kept', '2'); await tick(); press('kept', '2'); await tick();
      out([a, drawn(), shown().includes('did not send the notes')]);""")
    assert got == [[[3], True], [3, 7, 8], False], got


def test_a_kept_map_refused_when_it_is_turned_on_takes_every_kept_map_away():
    got = node(KEPT + "await boot(); await layers(); ANSWERS['place/maps/2/marks'] = 403; ANSWERS['place/maps'] = 403; press('kept', '2'); await tick(); out([drawn(), pane()]);")
    assert got[0] == [] and 'data-do="kept"' not in got[1], got


def test_the_size_of_the_cells_is_a_choice_only_where_there_is_one():
    two, one, meta, street = node("""await boot(); const keys = () => $('nx-map-keys').innerHTML, a = keys();
      const both = $('nx-map-meta').innerHTML + $('nx-map-meta').textContent; press('size', 'street'); await tick(); const st = $('nx-map-meta').innerHTML + $('nx-map-meta').textContent;
      ANSWERS['place/kilometre'] = o => (o.url.includes('street') ? {cells: 'street', list: []} : KM(o.url)); await NX.map.reload(); await tick(); out([a, keys(), both, st]);""")
    assert "Cell size" in two and "Cell size" not in one and 'data-do="size"' not in one, one
    assert "188 m cells" in meta and "497" not in meta and "71 m cells" in street, (meta, street)


# ---- one wait a part: what the node has sent is drawn, and the rest is added when it lands ----

NEVER = "const never = () => new Promise(() => {}); "


def test_the_map_opens_while_the_slower_answers_are_still_coming():
    for slow in ("questions", "earth", "place/maps", "wall", "geo/rings"):
        n = node(NEVER + f"ANSWERS['{slow}'] = never; await boot(); out([MADE.length, $('nx-map-empty').innerHTML, $('nx-map-frame').hidden]);")
        assert n == [1, "", False], (slow, n)


def test_the_plan_goes_under_everything_when_it_lands_after_the_map_was_opened():
    """The satellite is up first because it is on disk. Nobody has chosen it, so the plan takes its place."""
    before, after, chosen = node(LATER + """const plan = ANSWERS['place/geojson']; let land; ANSWERS['place/geojson'] = () => new Promise(r => { land = () => r(plan); });
      await boot(); const base = () => ['plan', 'streets', 'satellite'].filter(b => new RegExp(`data-v="${b}" aria-pressed="true"`).test($('nx-map-keys').innerHTML));
      const a = [MADE.length, base()]; land(); await tick(); const b = [MADE.length, base()]; press('base', 'satellite'); await again(); out([a, b, base()]);""")
    assert before[0] == 1 and before[1] and before[1] != ["plan"], before
    assert after == [1, ["plan"]], after
    assert chosen == ["satellite"], chosen


def test_a_reader_who_has_moved_the_map_is_not_moved_back_by_a_late_ring():
    still, moved = [node("""const rings = ANSWERS['geo/rings']; let land; ANSWERS['geo/rings'] = () => new Promise(r => { land = () => r(rings); });
      await boot(); const m = MADE[0];""" + move + """const n = m.did.filter(d => d[0] === 'fit').length; land(); await tick();
      out(m.did.filter(d => d[0] === 'fit').length - n);""") for move in ("", "m.emit('movestart', { originalEvent: {} });")]
    assert (still, moved) == (1, 0), (still, moved)


def test_only_one_map_is_made_however_many_answers_land_while_its_library_loads():
    made = node("""delete globalThis.maplibregl; const els = [];
      document.createElement = () => new El(); document.head = { appendChild: el => els.push(el) };
      await boot(); const n = els.length; globalThis.maplibregl = { Map: FakeMap }; for (const el of els) el.onload(); await tick(); out([n, MADE.length]);""")
    assert made == [2, 1], made


def test_what_did_not_come_is_named_and_the_map_is_drawn():
    got = node(LATER + NEVER + "ANSWERS.questions = 500; await boot(); out([MADE.length, $('nx-map-missing').innerHTML]);")
    assert got[0] == 1 and "The node did not send the questions just now." in got[1], got


OPEN = ("health", "settings", "ask/status", "layers", "alerts", "issues", "ground/", "wall", "earth", "static/", "stats")


def test_a_visitor_gets_a_map_and_asks_for_nothing_closed():
    asked, drawn, fits, said, frame = node("""await boot(); const m = MADE[0], src = n => m.src[n].data.features.length;
      out([CALLS.map(c => c[0]), [src('node'), src('cells'), src('marks'), src('plan'), src('ring')], m.did.filter(d => d[0] === 'fit'), shown(), $('nx-map-frame').hidden]);""", token=False)
    shut = [a for a in asked if not a.startswith(OPEN)]
    assert not shut, shut
    assert drawn == [1, 0, 0, 0, 0] and frame is False, (drawn, frame)
    assert len(fits) == 1, fits
    assert "Press unlock" not in said and "SECRETCELL" not in said and "planetai run" not in said, said


def test_a_visitor_has_the_layers_and_none_of_the_tools_that_need_the_key():
    html, dock, head, scale, asked = node("""await boot(); const m = MADE[0]; m.emit('click', {lngLat: {lng: 80.3, lat: -21.5}, point: [1, 1]}); m.emit('moveend', {});
      for (const k of ['v', 'm']) for (const f of (document.on || {}).keydown || []) f({key: k, target: {}, preventDefault() {}}); await tick();
      out([$('nx-map-panel').innerHTML, $('nx-map-dock').innerHTML, $('nx-map-head').innerHTML, $('nx-map-scale').innerHTML, CALLS.map(c => c[0])]);""", token=False)
    assert "data-do=\"tool\"" not in html + dock + head, (html, dock, head)
    assert "What can we walk to?" not in html and not dock and not head and not scale, (html, dock, head, scale)
    assert not [a for a in asked if "measure" in a], asked


def test_a_node_with_no_place_says_so_to_a_visitor():
    said, frame = node("ANSWERS.wall = 409; await boot(); out([$('nx-map-empty').innerHTML, $('nx-map-frame').hidden]);", token=False)
    assert "has not said where it is" in said and frame is True, said


def test_an_answer_without_a_cell_says_the_same():
    said, frame = node("ANSWERS.wall = {scenes: []}; await boot(); out([$('nx-map-empty').innerHTML, $('nx-map-frame').hidden]);", token=False)
    assert "has not said where it is" in said and frame is True, said


def test_the_visitors_map_needs_a_key_only_where_sharing_is_shut():
    said = node("ANSWERS.wall = 401; ANSWERS['ground/meta'] = 401; await boot(); out($('nx-map-empty').innerHTML + MADE.length);", token=False)
    assert "Press unlock" in said and said.endswith("0"), said


def test_a_reader_with_a_key_is_never_read_as_a_visitor_first():
    """Nothing of the map is asked for until the node has answered who is reading."""
    early, later = node(LATER + """const load = boot(); const a = CALLS.map(c => c[0]); await load; out([a, CALLS.filter(c => c[0] === 'wall').length]);""")
    assert not [a for a in early if a.startswith(("wall", "ground", "place", "geo", "earth"))], early
    assert later == 1, later


def test_a_refused_key_leaves_the_visitors_map():
    asked, left, said = node(LATER + """await boot(); const m = MADE[0], src = n => m.src[n].data.features.length; ANSWERS['place/geojson'] = ANSWERS['questions'] = ANSWERS['geo/grid'] = ANSWERS['geo/rings'] = 403;
      await again(); const from = CALLS.length; await again(); out([CALLS.slice(from).map(c => c[0]), [src('node'), src('cells'), src('marks'), src('plan'), src('ring'), $('nx-map-frame').hidden], shown()]);""")
    assert not [a for a in asked if not a.startswith(OPEN)], asked
    assert left == [1, 0, 0, 0, 0, False] and "Press unlock" not in said, (left, said)


def test_a_visitor_can_go_back_to_the_node_and_around_it():
    keys, fits = node("await boot(); press('ring', 'node'); press('ring', 'around'); out([$('nx-map-keys').innerHTML, MADE[0].did.filter(d => d[0] === 'fit').map(d => JSON.stringify(d[1]))]);", token=False)
    assert "back to the node" in keys and "around it" in keys and "1 km" not in keys, keys
    assert len(fits) == 3 and fits[0] == fits[2] and fits[1] != fits[0], fits


def test_the_map_measures_itself_again_when_it_comes_back_into_view():
    a, b, hidden = node(LATER + """await boot(); const m = MADE[0], n = () => m.did.filter(d => d === 'resize').length, had = ['wall', 'ground/meta'].map(p => ANSWERS[p]);
      ANSWERS.wall = ANSWERS['ground/meta'] = 401; await again(); const a = n(), h = $('nx-map-frame').hidden; ANSWERS.wall = had[0]; ANSWERS['ground/meta'] = had[1]; await again(); out([a, n(), h]);""", token=False)
    assert hidden is True and b > a, (a, b, hidden)


AIR = """const air = kind => (((MADE[0].src.air || {}).data || {}).features || []).filter(f => f.properties.kind === kind); const wind = () => ($('nx-map-wind').innerHTML || '');"""
FIELD = AIR + "META.on_disk.wind = true;"


def test_the_map_starts_with_the_wind_and_what_is_upwind():
    said, hour, kinds, credit, legend = node(FIELD + """await boot(); out([wind(), NX.time(WIND.times[24]), ['edge', 'field', 'now', 'burning', 'station', 'smoke'].map(k => air(k).length), $('nx-map-credit').textContent, $('nx-map-legend').innerHTML]);""", token=False)
    assert f"The wind comes from the NE at 18 km/h, {hour}." in said, said
    assert "2 fires upwind in the last 24 hours, the nearest 31 km to the NE." in said, said
    assert "Smoke is arriving from the E, 40 to 80 km away." in said, said
    assert all(kinds), kinds
    assert "wind: Open-Meteo, CC BY 4.0" in said and "wind: Open-Meteo, CC BY 4.0" in credit, (said, credit)
    for words in (">the wind<", "upwind of here", "a fire upwind", "a station upwind", "smoke"):
        assert words in legend, (words, legend)


def test_without_the_wind_field_the_cells_own_direction_is_used():
    said, hour, asked, field_, now = node(AIR + """await boot(); out([wind(), NX.time(WALL.hours.buckets[22]), CALLS.map(c => c[0]), air('field').length, air('now').length]);""", token=False)
    assert f"The wind comes from the E at 14 km/h, {hour}." in said, said
    assert "ground/wind" not in asked and field_ == 0 and now == 1, (asked, field_, now)
    assert "wind: Open-Meteo, CC BY 4.0" in said, said


def test_stations_are_counted_by_where_the_wind_comes_from():
    said, got_ = node(AIR + "await boot(); out([wind(), air('station').map(f => f.properties.up)]);", token=False)
    assert '1 of 3 stations upwind. PM2.5 there is <span class="said">12 µg/m³</span>.' in said, said
    assert sorted(got_) == [0, 0, 1], got_


def test_hardly_any_wind_claims_nothing_upwind():
    said, kinds, ups = node(AIR + "WALL.hours.wind_kmh = WALL.hours.wind_kmh.map(v => v && 1); await boot(); out([wind(), ['edge', 'now', 'burning'].map(k => air(k).length), air('station').map(f => f.properties.up)]);", token=False)
    assert "There is hardly any wind" in said and "upwind" not in said, said
    assert kinds == [0, 0, 0] and ups == [0, 0, 0], (kinds, ups)


def test_a_wind_hour_that_is_old_or_missing_is_not_the_wind_now():
    for how in ("WALL.hours.wind_from = WALL.hours.wind_from.map(() => null);", "WALL.hours.buckets = WALL.hours.buckets.map((_, i) => ago(40 - i));"):
        said, kinds, credit = node(AIR + how + "await boot(); out([wind(), ['edge', 'now', 'burning'].map(k => air(k).length), $('nx-map-credit').textContent]);", token=False)
        assert "No wind for this hour" in said and "upwind" not in said and kinds == [0, 0, 0], (how, said, kinds)
        assert "Open-Meteo" not in said + credit, (said, credit)


def test_no_fire_and_no_smoke_are_different_things_to_say():
    """A count of nought is an answer. No smoke figure is not, so nothing is said of it."""
    none, kinds = node(AIR + "WALL.smoke = null; WALL.fires = {n: 0, km: null, to: null}; await boot(); out([wind(), ['burning', 'smoke'].map(k => air(k).length)]);", token=False)
    assert "No fire seen upwind in the last 24 hours." in none and "moke" not in none and kinds == [0, 0], (none, kinds)
    old = node(AIR + "WALL.fires = null; await boot(); out(wind());", token=False)
    assert "fire" not in old, old
    far = node(AIR + "WALL.fires = {n: 1, km: null, to: null}; await boot(); out([wind(), air('burning').length]);", token=False)
    assert "1 fire upwind in the last 24 hours." in far[0] and "31 km" not in far[0] and far[1] == 0, far


def test_a_node_that_does_not_send_its_fires_says_nothing_of_them():
    said = node(AIR + "delete WALL.fires; WALL.stations.forEach(s => delete s.now); await boot(); out(wind());", token=False)
    assert "fire" not in said and "1 of 3 stations upwind." in said and "PM2.5" not in said, said


def test_each_part_of_the_wind_waits_by_itself():
    first, then = node(LATER + AIR + """const wall = ANSWERS.wall(), [q, ask] = held(); ANSWERS.wall = ask; await boot(); const a = wind(); q.forEach(f => f.yes(wall)); await tick(); out([a, wind()]);""", token=False)
    assert "Looking for the wind" in first and "fire" not in first and "2 fires upwind" in then, (first, then)
    early = node(LATER + AIR + """const [q, ask] = held(); ANSWERS.wall = ask; await boot(); out(wind());""")
    assert "Looking for the wind" in early and "No wind" not in early, early


def test_the_wind_says_no_place():
    said = node(FIELD + "await boot(); out(wind() + shown());")
    for no in ("SECRETCELL", "OTHERCELL", "80.3", "21.5"):
        assert no not in said, (no, said)


def test_the_wind_can_be_brought_into_view():
    keys, before, fits = node(AIR + "await boot(); const a = MADE[0].did.filter(d => d[0] === 'fit').length; press('ring', 'wind'); out([$('nx-map-keys').innerHTML, a, MADE[0].did.filter(d => d[0] === 'fit').map(d => d[1])]);", token=False)
    assert 'data-v="wind"' in keys and "the wind" in keys and len(fits) == before + 1, (keys, before, len(fits))
    still = node(AIR + "WALL.hours.wind_from = WALL.hours.wind_from.map(() => null); await boot(); out($('nx-map-keys').innerHTML);", token=False)
    assert 'data-v="wind"' not in still, still


SENSORS = """const sensor = (id, silent, more = {}) => ({sensor_id: id, metric: 'pm25', name: id + ' name', indoor: false, local: true, silent_minutes: silent, lat: -21.51, lon: 80.31, ...more});
  ANSWERS.stats = () => [sensor('gate', 200), sensor('gate', 200, {metric: 'temp'}), sensor('roof', 90), sensor('bedroom', 900, {indoor: true}), sensor('far', 900, {local: false}), sensor('lost', 3000, {lat: null, lon: null})];"""


def test_a_community_node_with_its_key_marks_its_silent_sensors():
    said, dots, legend, text = node(AIR + SENSORS + "await boot(); out([wind(), air('silent').length, $('nx-map-legend').innerHTML, shown()]);", community=True)
    assert "2 of its own sensors are silent: lost name, for 2 days; gate name, for 3 hours." in said, said
    assert "One of them has no place on the map." in said and dots == 1, (said, dots)
    assert "a sensor that is silent" in legend, legend
    assert "bedroom" not in said + text and "roof" not in said and "far name" not in said, (said, text)
    assert said.index("silent") < said.index("The wind comes"), said


def test_a_community_node_whose_sensors_all_answer_says_so():
    said = node(AIR + SENSORS + "ANSWERS.stats = () => [sensor('gate', 5), sensor('bedroom', 900, {indoor: true})]; await boot(); out(wind());", community=True)
    assert "None of its own sensors is silent." in said, said
    nothing = node(AIR + SENSORS + "ANSWERS.stats = () => [sensor('bedroom', 900, {indoor: true})]; await boot(); out(wind());", community=True)
    assert "silent" not in nothing and "sensor" not in nothing, nothing


def test_only_a_community_node_with_its_key_marks_silent_sensors():
    for token, community in ((False, True), (True, False), (False, False)):
        said, dots, asked = node(AIR + SENSORS + "await boot(); out([wind() + shown(), air('silent').length, CALLS.map(c => c[0]).filter(p => p === 'stats').length]);", token=token, community=community)
        assert "silent" not in said and dots == 0 and asked == 0, (token, community, said, dots, asked)


def test_a_refused_key_takes_the_silent_sensors_with_it():
    said, dots = node(LATER + AIR + SENSORS + """await boot(); for (const p of ['place/geojson', 'questions', 'geo/grid', 'geo/rings', 'place/maps']) ANSWERS[p] = 403;
      await again(); out([wind() + shown(), air('silent').length]);""", community=True)
    assert "silent" not in said and dots == 0, (said, dots)


CELLS = """const patch = (id, i, j) => ({cell: id, state: i || j ? 'claimed' : 'home', ring: [id, ...[[-1, -1], [-1, 1], [1, 1], [1, -1]].flatMap(([b, a]) => [-21.5 + 0.01 * j + 0.005 * b, 80.3 + 0.01 * i + 0.005 * a])]});
  ANSWERS['place/cells'] = () => ({cells: [patch('SECRETCELL', 0, 0), patch('SECRET1', 1, 0), patch('SECRET2', 3, 0), patch('SECRET3', 0, 2), patch('SECRET4', 0, -4)]});
  const here = {lat: -21.5001, lon: 80.3001}, east = {lat: -21.5001, lon: 80.3301};
  const bare = () => air('bare').map(f => f.properties.far);"""
MARKED = AIR + SENSORS + CELLS


def test_the_cells_with_no_working_sensor_are_marked_the_furthest_first():
    said, marks, legend, text = node(MARKED + "ANSWERS.stats = () => [sensor('gate', 5, here)]; await boot(); out([wind(), bare(), $('nx-map-legend').innerHTML, shown()]);", community=True)
    assert ("4 of its 5 cells have no working outdoor sensor. Furthest from one first: 4.4 km, to the S of the node; 3.1 km, to the E; 2.2 km, to the N; and 1 more, nearer. "
            "This looks at distance only, and at nothing else.") in said, said
    assert sorted(marks) == [0, 0, 0, 1], marks
    assert "no working sensor, furthest is brightest" in legend and legend.count("no working sensor") == 1, legend
    assert "best" not in said + legend and "SECRET" not in text, (said, text)
    assert said.index("silent") < said.index("cells have no") < said.index("The wind comes"), said


def test_cells_as_far_as_each_other_are_told_together():
    said, marks = node(MARKED + """ANSWERS.stats = () => [sensor('gate', 5, {lat: -21.50001, lon: 80.30001})];
      ANSWERS['place/cells'] = () => ({cells: [patch('a', 0, 0), patch('b', 0, 4), patch('c', 0, -4), patch('d', 1, 0), patch('e', -1, 0), patch('f', 0, 1)]}); await boot(); out([wind(), bare()]);""", community=True)
    assert "Furthest from one first: 4.5 km, to the N and S of the node; 1.1 km, to the N; and 2 more, nearer." in said, said
    assert sorted(marks) == [0, 0, 0, 1, 1], marks


def test_a_silent_or_an_indoor_sensor_does_not_cover_its_cell():
    said, marks = node(MARKED + "ANSWERS.stats = () => [sensor('gate', 5, here), sensor('field', 91, east), sensor('bedroom', 5, {...east, indoor: true}), sensor('theirs', 5, {...east, local: false})]; await boot(); out([wind(), bare()]);", community=True)
    assert "4 of its 5 cells have no working outdoor sensor." in said and len(marks) == 4 and "bedroom" not in said, (said, marks)
    said, marks = node(MARKED + "ANSWERS.stats = () => [sensor('gate', 5, here), sensor('field', 90, east)]; await boot(); out([wind(), bare()]);", community=True)
    assert "3 of its 5 cells have no working outdoor sensor." in said and len(marks) == 3, (said, marks)


def test_with_no_working_sensor_there_is_no_order():
    for stats in ("[]", "[sensor('gate', 200, here)]"):
        said, marks, legend = node(MARKED + f"ANSWERS.stats = () => {stats}; await boot(); out([wind(), bare(), $('nx-map-legend').innerHTML]);", community=True)
        assert "No outdoor sensor of its own is working, so none of its 5 cells has one, and there is no distance to put them in order by." in said, said
        assert marks == [0] * 5 and "urthest" not in said + legend and "a cell with no working sensor" in legend, (marks, said, legend)


def test_when_every_cell_has_a_working_sensor_nothing_is_marked():
    said, marks, legend, keys = node(MARKED + "ANSWERS['place/cells'] = () => ({cells: [patch('a', 0, 0), patch('b', 3, 0)]}); ANSWERS.stats = () => [sensor('gate', 5, here), sensor('field', 5, east)]; await boot(); out([wind(), bare(), $('nx-map-legend').innerHTML, $('nx-map-keys').innerHTML]);", community=True)
    assert "Each of its 2 cells has a working outdoor sensor." in said and "urthest" not in said and "distance" not in said, said
    assert marks == [] and "working" not in legend and 'data-v="bare"' not in keys, (marks, legend, keys)


def test_a_sensor_whose_place_is_coarse_or_missing_does_not_count_for_a_cell():
    """Two decimals are about a kilometre, which is as wide as a cell, so the cell it stands in is not known."""
    for place, words in (("{lat: -21.5, lon: 80.33}", "One working sensor has no exact place here, so its cell may be among these."),
                         ("{lat: null, lon: null}", "One working sensor has no exact place here, so its cell may be among these.")):
        said, marks = node(MARKED + f"ANSWERS.stats = () => [sensor('gate', 5, here), sensor('mesh', 5, {place})]; await boot(); out([wind(), bare()]);", community=True)
        assert "4 of its 5 cells have no working outdoor sensor that the node can place." in said and words in said and len(marks) == 4, (said, marks)
    said, marks = node(MARKED + "ANSWERS.stats = () => [sensor('mesh', 5, {lat: -21.5, lon: 80.33}), sensor('lora', 5, {lat: null, lon: null}), sensor('gate', 200, here)]; await boot(); out([wind(), bare()]);", community=True)
    assert "The node does not know exactly where its 2 working outdoor sensors stand, so it cannot say which of its cells have none." in said, said
    assert marks == [] and "urthest" not in said, (marks, said)


def test_nothing_is_said_of_the_cells_until_both_answers_are_there():
    for gone in ("ANSWERS.stats = 500;", "ANSWERS['place/cells'] = 500;", "ANSWERS['place/cells'] = 404;", "ANSWERS['place/cells'] = () => ({cells: []});"):
        said, marks, legend = node(MARKED + f"ANSWERS.stats = () => [sensor('gate', 5, here)]; {gone} await boot(); out([wind(), bare(), $('nx-map-legend').innerHTML]);", community=True)
        assert "its cells" not in said and "working" not in said + legend and marks == [], (gone, said, marks)


def test_only_the_key_of_a_community_node_opens_the_cells_without_a_sensor():
    for token, community in ((False, True), (True, False), (False, False)):
        said, marks, asked, keys = node(MARKED + "await boot(); out([wind() + $('nx-map-legend').innerHTML, bare(), CALLS.map(c => c[0]).filter(p => p === 'place/cells' || p === 'stats'), $('nx-map-keys').innerHTML]);", token=token, community=community)
        assert "working" not in said and marks == [] and asked == [] and 'data-v="bare"' not in keys, (token, community, said, marks, asked)


def test_a_refused_key_takes_the_cells_without_a_sensor_with_it():
    for shut in ("['place/geojson', 'questions', 'geo/grid', 'geo/rings', 'place/maps']", "['place/cells']"):
        said, marks = node(LATER + MARKED + f"""ANSWERS.stats = () => [sensor('gate', 5, here)]; await boot(); for (const p of {shut}) ANSWERS[p] = 403;
          await again(); out([wind() + shown(), bare()]);""", community=True)
        assert "working outdoor sensor" not in said and marks == [], (shut, said, marks)


def test_the_cells_without_a_sensor_can_be_brought_into_view():
    keys, box = node(MARKED + "ANSWERS.stats = () => [sensor('gate', 5, here)]; await boot(); const keys = $('nx-map-keys').innerHTML; press('ring', 'bare'); out([keys, MADE[0].did.filter(d => d[0] === 'fit').pop()[1]]);", community=True)
    assert 'data-v="bare"' in keys and "cells with no working sensor" in keys, keys
    flat = [round(v, 3) for side in box for v in side]
    assert flat == [80.295, -21.545, 80.335, -21.475], flat


def test_the_arrow_of_the_wind_stays_in_sight_beside_the_node():
    # the map opens on the kilometre around the node, and its foot is under the tools
    far, under = node(FIELD + """await boot(); const at = WALL.centre, far = air('now').flatMap(f => f.geometry.coordinates.flat()).map(p => Math.hypot((p[0] - at[0]) * 111 * Math.cos(at[1] * Math.PI / 180), (p[1] - at[1]) * 111));
      const ids = Object.keys(MADE[0].layers); out([Math.max(...far), ids.indexOf('air-now-under') > -1 && ids.indexOf('air-now-under') < ids.indexOf('air-now')]);""", token=False)
    assert 0 < far < 0.4 and under, (far, under)


def test_the_wind_is_framed_clear_of_what_lies_over_the_map():
    """The legend, the keys and the credit lie over the map on a wide screen, and under it on a phone."""
    at = "const box = (n, x, y, w, h) => { $('nx-map-' + n).getBoundingClientRect = () => ({left: x, top: y, right: x + w, bottom: y + h, width: w, height: h}); };"
    pads = "press('ring', 'wind'); return MADE[0].did.filter(d => d[0] === 'fit').pop()[2].padding; };"
    wide, phone = node(AIR + at + "await boot(); const pad = () => {" + pads
        + "box('gl', 0, 0, 1200, 560); box('legend', 200, 12, 700, 120); box('keys', 12, 12, 184, 440); box('credit', 400, 500, 790, 40); box('dock', 200, 600, 900, 80); const a = pad();"
        + "box('gl', 0, 0, 360, 360); box('legend', 0, 700, 360, 100); box('keys', 0, 420, 360, 270); box('credit', 0, 360, 360, 60); box('dock', 0, 800, 360, 80); out([a, pad()]);", token=False)
    assert wide == {"top": 156, "left": 220, "bottom": 84, "right": 24}, wide
    assert phone == {"top": 24, "left": 24, "bottom": 24, "right": 24}, phone


def test_the_way_to_place_says_what_this_reader_comes_for():
    for words, token, community in (("What is this land like?", True, False), ("What is this land?", False, False), ("What is this land?", False, True), ("What do we know here?", True, True)):
        foot = node("await boot(); out($('nx-map-foot').innerHTML);", token=token, community=community)
        assert f"<b>{words}</b>" in foot, (words, foot)


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
        print("ok", name)
