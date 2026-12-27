#!/usr/bin/env python3
"""The Map tab of the new page: its bases and their credits, a cell read the same as on Place, the keys and fingers
that move it, and that nothing is asked of another host and no coordinate is printed."""
import json
import os
import pathlib
import re
import subprocess
import sys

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
  constructor(o) { this.o = o; this.did = []; this.src = {}; this.layers = {}; this.on_ = {}; for (const l of ((o.style || {}).layers || [])) this.layers[l.id] = {...l}; this.zoom = 14; MADE.push(this);
    this.touchZoomRotate = {disableRotation: () => this.did.push('norotate')}; Promise.resolve().then(() => this.emit('load')); }
  on(n, a, b) { (this.on_[n] = this.on_[n] || []).push(b || a); } once(n, f) { this.on(n, f); }
  emit(n, e) { for (const f of this.on_[n] || []) f(e || {}); }
  addSource(id, s) { this.src[id] = s; } getSource(id) { return this.src[id] && {setData: d => { this.src[id].data = d; }}; }
  addLayer(l) { this.layers[l.id] = l; } getLayer(id) { return this.layers[id]; }
  setLayoutProperty(id, k, v) { this.layers[id].layout = {...this.layers[id].layout, [k]: v}; }
  setPaintProperty(id, k, v) { this.layers[id].paint = {...this.layers[id].paint, [k]: v}; }
  zoomIn() { this.did.push('in'); } zoomOut() { this.did.push('out'); } fitBounds(b) { this.did.push(['fit', b]); }
  jumpTo() {} getCenter() { return {lng: 0, lat: 0}; } getZoom() { return this.zoom; }
  unproject([x]) { return {lng: x / 1e5, lat: -21.5}; } queryRenderedFeatures() { return this.hit || []; }
  getCanvas() { return new El(); } resize() {} remove() { this.gone = true; }
}
globalThis.maplibregl = {Map: FakeMap};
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
    {key: 'trees', ask: {en: 'Trees near homes?'}, state: 'waits', reads: ['green'], lacks: 'green', answer: null}]}};
const $ = id => document.getElementById(id);
const press = (act, v) => { const t = new El(); t.dataset.do = act; if (v !== undefined) t.dataset.v = v; t.closest = () => t;
  for (const f of $('nx-map').on.click || []) f({target: t, preventDefault() {}}); };
const tick = async () => { for (let i = 0; i < 30; i++) await new Promise(r => setImmediate(r)); };
const shown = () => ['meta', 'empty', 'missing', 'keys', 'legend', 'panel', 'credit', 'scale'].map(n => $('nx-map-' + n).innerHTML + $('nx-map-' + n).textContent).join('\n');
const boot = async (hash = '#map') => { HISTORY[0] = hash; await fire('DOMContentLoaded'); await tick(); };
"""


def node(steps):
    prog = STUB + "\nuse('next-core.js','next-map.js');\n(async () => {" + SETUP + steps + "})().catch(e => { console.error(e); process.exit(1); });"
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
    said = node("ANSWERS['place/geojson'] = 401; ANSWERS['geo/rings'] = 401; ANSWERS['geo/grid'] = 401; await boot(); out(shown() + MADE.length);")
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


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
        print("ok", name)
