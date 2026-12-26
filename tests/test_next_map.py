#!/usr/bin/env python3
"""The Map tab of the new page: its bases and their credits, a cell read the same as on Place, the keys and fingers
that move it, and that nothing is asked of another host and no coordinate is printed."""
import json
import os
import pathlib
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
  constructor(o) { this.o = o; this.did = []; this.src = {}; this.layers = {}; this.on_ = {}; this.zoom = 14; MADE.push(this);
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
  'place/maps': {maps: [{id: 1, name: 'ours'}]}, 'place/maps/1/marks': {marks: [{id: 3, kind: 'pin', colour_hex: '#ff0000', geometry: {type: 'Point', coordinates: [80.3, -21.5]}}]},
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


def test_a_cell_reads_the_same_here_and_on_place():
    said = node("await boot('#map/cell/small/12'); out(shown());")
    for want in ("Cell 12", "Houses among green", "buildings on the map", ">109<", "more only the satellite counts", ">57<", ">1,012<", ">512<", "places the map names",
                 "under a roof", "13 %", "green cover", "19 %", "188 m"):
        assert want in said, (want, said)
    assert "Warung &lt;b&gt;x" in said and "<b>x</b>" not in said


def test_one_number_per_layer_and_only_the_nodes_own():
    said = node("await boot('#map/cell/small/12'); out(shown());")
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


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
        print("ok", name)
