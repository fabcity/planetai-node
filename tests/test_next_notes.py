#!/usr/bin/env python3
"""The notes on the Map tab of the new page: drawn by hand or by keys, sent only when kept, taken away with time to
undo it, and never written over somebody else's change without asking."""
import json
import os
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

SETUP = r"""
const out = v => console.log(JSON.stringify(v));
const MADE = [], WAITING = [];
globalThis.setTimeout = (f, ms) => { WAITING.push({ f, ms }); return WAITING.length; };
globalThis.clearTimeout = n => { if (WAITING[n - 1]) WAITING[n - 1].f = null; };
const later = async () => { for (const t of WAITING.splice(0)) if (t.f) t.f(); await tick(); };
class FakeMap {
  constructor(o) { this.o = o; this.on_ = {}; this.src = {}; this.layers = {}; MADE.push(this); this.touchZoomRotate = { disableRotation() {} };
    Promise.resolve().then(() => this.emit('load')); }
  on(n, a, b) { (this.on_[n] = this.on_[n] || []).push(b || a); } once(n, f) { this.on(n, f); }
  emit(n, e) { for (const f of this.on_[n] || []) f(e || {}); }
  getSource(id) { return { setData: d => { this.src[id] = d; } }; }
  getLayer(id) { return this.layers[id]; } addLayer(l) { this.layers[l.id] = l; } addSource() {} setLayoutProperty() {} setPaintProperty() {}
  zoomIn() {} zoomOut() {} fitBounds() {} jumpTo() {} getZoom() { return 14; } getCanvas() { return new El(); } resize() {} remove() {}
  getCenter() { return { lng: CENTRE[0], lat: CENTRE[1] }; }
  project([x, y]) { return { x: x * 1e5, y: y * 1e5 }; } unproject([x, y]) { return { lng: x / 1e5, lat: y / 1e5 }; }
  queryRenderedFeatures() { return []; }
}
let CENTRE = [0, 0];
globalThis.maplibregl = { Map: FakeMap };
const WHEN = '2026-09-07T03:00:00+00:00';
const point = (x, y) => [x / 1e5, y / 1e5];
const mark = (id, more = {}) => ({ id, map_id: 1, kind: 'note', colour: 2, label: null, note: 'made-up <b>words</b>', capture_id: null, length_m: null, area_m2: null,
  drawn_by: 'Ayu', created_at: WHEN, updated_at: WHEN, geometry: { type: 'Point', coordinates: point(10, 10) }, ...more });
let MARKS = [mark(3)], MAPS = [{ id: 1, name: 'ours', agent: null, pack: null, from_node: null }];
const bodies = (path, method) => CALLS.filter(c => c[0] === path && (c[1].method || 'GET') === method).map(c => (typeof c[1].body === 'string' ? JSON.parse(c[1].body) : c[1].body || null));
const sent = method => CALLS.filter(c => (c[1].method || 'GET') === method).map(c => c[0]);
ANSWERS = { health: { node: 'Test node', locale: 'en' }, layers: { layers: [], as_of: WHEN }, issues: { issues: [] },
  'ground/meta': { layers: {}, on_disk: {}, fetch: {} }, 'place/geojson': { type: 'FeatureCollection', center: [0.001, 0.001], features: [{ properties: { kind: 'building' }, geometry: { type: 'Point', coordinates: [0, 0] } }] },
  'geo/grid': { res: 8, edge_m: 497, node: ['x', [0, 0], [0, .001], [.001, .001], [0, 0]], cells_ll: [] }, 'geo/rings': { rings: [] },
  questions: { questions: [] }, captures: [{ id: 7, kind: 'phone', note: 'a gate', ts: WHEN }],
  'place/maps': () => ({ maps: MAPS, palette: { 2: '#ffe600' } }), 'place/maps/1/marks': o => (o.method === 'POST'
    ? { mark: mark(4, { note: JSON.parse(o.body).properties.note }) } : { marks: MARKS }),
  'place/marks/3': o => (o.method === 'DELETE' ? { ok: true } : { mark: mark(3) }) };
const $ = id => document.getElementById(id);
const press = async (act, v) => { const t = new El(); t.dataset.do = act; if (v !== undefined) t.dataset.v = String(v); t.closest = () => t;
  for (const f of $('nx-map').on.click || []) f({ target: t, preventDefault() {} }); await tick(); };
const type = (id, value, what = 'input') => { for (const f of $('nx-map').on[what] || []) f({ target: { id, value } }); };
const hit = async (k, more = {}) => { await fire('keydown', { key: k, target: { tagName: 'BODY' }, preventDefault() {}, stopPropagation() {}, ...more }); await tick(); };
const tap = async (x, y) => { MADE[0].emit('click', { lngLat: { lng: x / 1e5, lat: y / 1e5 }, point: { x, y } }); await tick(); };
const tick = async () => { for (let i = 0; i < 40; i++) await new Promise(r => setImmediate(r)); };
const panel = () => $('nx-map-panel').innerHTML, dock = () => $('nx-map-dock').innerHTML;
const boot = async () => { HISTORY[0] = '#map'; STORE.planetai_actor = 'Made'; STORE.planetai_admin = 'a word';        /* notes belong to whoever has the key */
  await fire('DOMContentLoaded'); await tick(); await press('panel'); await press('tab', 'notes'); };
"""


def node(steps):
    prog = STUB + "\nuse('next-core.js','next-map.js','next-notes.js');\n(async () => {" + SETUP + steps + "})().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_one_row_of_tools_and_a_line_that_says_what_to_do():
    row, after = node("await boot(); const a = dock(); await press('tool', 'area'); out([a, dock()]);")
    words = [row.index(f">{w}<") for w in ("look", "measure", "point", "line", "area", "undo", "redo")]
    assert words == sorted(words) and "Press a cell to read it." in row, row
    assert "Press the map for each corner of the area" in after and 'data-v="area" aria-pressed="true"' in after, after


def test_the_list_says_who_and_when_and_takes_the_words_as_text():
    said = node("await boot(); out(panel());")
    assert "made-up &lt;b&gt;words&lt;/b&gt;" in said and "<b>words</b>" not in said, said
    assert "Ayu" in said and "7 Sep" in said and 'data-do="change" data-v="3"' in said, said
    empty = node("MARKS = []; await boot(); out(panel());")
    assert "No note yet" in empty, empty


def test_an_agents_drawing_is_read_and_not_changed():
    said = node("MAPS[0].agent = true; STORE.planetai_map_kept = '{\"1\":true}'; await boot(); out(panel());")
    assert "Drawn by an agent." in said and 'data-do="change"' not in said and 'data-do="remove"' not in said, said


def test_a_packs_drawing_is_changed_as_any_other_and_a_new_note_goes_to_a_persons_map():
    said, kept, made = node("""MAPS = [{ id: 2, name: 'Roads', agent: null, pack: 'roads', from_node: null }, ...MAPS]; MARKS = [mark(3, { map_id: 2 })]; STORE.planetai_map_kept = '{"2":true}'; ANSWERS['place/maps/2/marks'] = { marks: MARKS };
      await boot(); const said = panel(), note = async () => { await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'mine'); await press('keep'); }; await note(); const kept = sent('POST');
      MAPS = MAPS.slice(0, 1); ANSWERS['place/maps'] = o => (o.method === 'POST' ? { map: { id: 1 } } : { maps: MAPS, palette: {} }); await NX.map.reload(); await tick(); await note(); out([said, kept, sent('POST').slice(1)]);""")
    assert 'data-do="change"' in said and 'data-do="remove"' in said, said
    assert kept == ["place/maps/1/marks"] and made[0] == "place/maps", (kept, made)


def test_a_line_is_drawn_by_presses_and_sent_only_when_kept():
    before, asked, after, said = node("""await boot(); await press('tool', 'line'); await tap(100, 100); await tap(200, 100); await tap(200, 100);
      const before = sent('POST'); await press('keep'); const asked = panel(); type('nx-notes-words', 'a ditch'); await press('keep'); out([before, asked, bodies('place/maps/1/marks', 'POST'), panel()]);""")
    assert before == [] and "needs its words" not in said, (before, said)
    assert "a line in hand" in asked and 'id="nx-notes-words"' in asked, asked
    assert after == [{"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[0.001, 0.001], [0.002, 0.001]]}, "actor": "Made",
                      "properties": {"kind": "line", "note": "a ditch"}}], after
    assert "Note 4 is kept." in said, said


def test_an_area_is_drawn_with_the_keyboard_alone():
    body = node("""await boot(); await hit('a'); for (const c of [[100, 100], [200, 100], [200, 200]]) { CENTRE = point(...c); await hit('Enter'); }
      await hit('Enter'); type('nx-notes-words', 'a yard'); await press('keep'); out(bodies('place/maps/1/marks', 'POST')[0]);""")
    ring = body["geometry"]["coordinates"][0]
    assert body["geometry"]["type"] == "Polygon" and len(ring) == 4 and ring[0] == ring[-1] and body["properties"]["kind"] == "area", body


def test_a_drawing_begun_and_left_is_not_saved():
    posts, said = node("await boot(); await press('tool', 'line'); await tap(1, 1); await hit('Escape'); await press('tool', 'point'); await tap(5, 5); location.hash = '#now'; await fire('pagehide'); await tick(); out([sent('POST'), panel()]);")
    assert posts == [] and "a point in hand" in said, (posts, said)


def test_a_corner_is_moved_added_and_taken_away_by_hand_and_by_keys():
    moved, keys, added, fewer = node("""MARKS = [mark(3, { kind: 'line', geometry: { type: 'LineString', coordinates: [point(100, 100), point(200, 100), point(300, 100)] } })];
      await boot(); await press('change', 3); const line = () => MADE[0].src.hand.features.filter(f => f.geometry.type === 'Point').map(f => f.geometry.coordinates.map(v => Math.round(v * 1e5)));
      await tap(200, 100); await tap(200, 150); const moved = line(); await hit('.'); await hit('ArrowDown', { shiftKey: true }); const keys = line();
      await press('between'); const added = line(); await hit('Backspace'); out([moved, keys, added, line()]);""")
    assert moved == [[100, 100], [200, 150], [300, 100]], moved
    assert keys == [[100, 110], [200, 150], [300, 100]], keys
    assert added == [[100, 110], [150, 130], [200, 150], [300, 100]] and fewer == keys, (added, fewer)


def test_undo_takes_back_a_corner_and_redo_puts_it_again():
    one, two = node("""await boot(); await press('tool', 'line'); await tap(100, 100); await tap(200, 100); const n = () => MADE[0].src.hand.features.filter(f => f.geometry.type === 'Point').length;
      await press('back'); const a = n(); await press('again'); out([a, n()]);""")
    assert (one, two) == (1, 2)


def test_escape_steps_back_once_each_time():
    steps = node("""await boot(); await press('full'); await press('tool', 'line'); await tap(100, 100); const at = () => [MADE[0].src.hand.features.length,
      /data-v="line" aria-pressed="true"/.test(dock()), /nx-map-tabs/.test(panel()), location.hash]; const s = [at()];
      for (let i = 0; i < 4; i++) { await hit('Escape'); s.push(at()); } out(s);""")
    assert steps == [[1, True, True, "#map/full"], [0, True, True, "#map/full"], [0, False, True, "#map/full"], [0, False, False, "#map/full"], [0, False, False, "#map"]], steps


def test_undo_within_eight_seconds_gives_back_the_same_note_and_sends_nothing():
    away, back, sends, waits = node("""await boot(); await press('remove', 3); const away = panel() + dock(); const waits = WAITING.map(t => t.ms); await press('undoremove'); await later();
      out([away, panel(), sent('DELETE'), waits]);""")
    assert "Note 3 is away" in away and "made-up" not in away and "Undo" in away and 8000 in waits, (away, waits)
    assert "3 · a point" in back and "7 Sep" in back and sends == [], (back, sends)


def test_the_delete_goes_when_undo_has_gone_and_at_once_when_the_page_is_left():
    before, after = node("await boot(); await press('remove', 3); const a = sent('DELETE'); await later(); out([a, sent('DELETE')]);")
    assert before == [] and after == ["place/marks/3"], (before, after)
    for leave in ("await fire('pagehide');", "location.hash = '#now';"):
        assert node("await boot(); await press('remove', 3); " + leave + " await tick(); out(sent('DELETE'));") == ["place/marks/3"], leave


def test_somebody_elses_change_shows_both_texts_and_asks_which_to_keep():
    said, first, again = node("""const theirs = mark(3, { note: 'their words', updated_at: '2026-09-07T04:00:00+00:00' });
      let n = 0; ANSWERS['place/marks/3'] = () => (n++ ? { mark: theirs } : 409); ANSWERS.body = { detail: { say: { en: 'Somebody changed it.' }, mark: theirs } };
      await boot(); await press('change', 3); type('nx-notes-words', 'my words'); await press('keep'); const said = panel(); await press('mine');
      const b = bodies('place/marks/3', 'PATCH'); out([said, b[0], b[1]]);""")
    for want in ("Somebody changed it.", "their words", "my words", "keep yours", "keep the one in the node"):
        assert want in said, (want, said)
    assert first["seen"] == "2026-09-07T03:00:00+00:00" and again["seen"] == "2026-09-07T04:00:00+00:00" and again["note"] == "my words", (first, again)


def test_two_quick_presses_keep_one_note():
    during, sends, after = node("""await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'once');
      const a = press('keep'), b = press('keep'); const during = panel(); await a; await b; await tick(); out([during, bodies('place/maps/1/marks', 'POST').length, panel()]);""")
    assert sends == 1, sends
    assert "keeping" in during and 'data-do="keep"' not in during, during
    assert "keeping" not in after, after


def test_a_drawing_begun_while_the_last_one_is_being_kept_stays_in_hand():
    said = node("""let answer; await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'the first');
      const plain = globalThis.fetch; globalThis.fetch = async (url, o) => { if (o && o.method === 'POST') await new Promise(r => { answer = r; }); return plain(url, o); };
      const a = press('keep'); await tick(); await press('drop'); await press('tool', 'point'); await tap(9, 9); type('nx-notes-words', 'the second');
      answer(); await a; await tick(); out(panel());""")
    assert "the second" in said and 'data-do="keep"' in said, said


def test_a_note_changed_since_it_was_read_is_not_deleted_and_says_so():
    asked, said = node("""const theirs = mark(3, { note: 'their words', updated_at: '2026-09-07T04:00:00+00:00' });
      ANSWERS['place/marks/3'] = 409; ANSWERS.body = { detail: { say: { en: 'Somebody else changed it.' }, mark: theirs } };
      await boot(); await press('remove', 3); MARKS = [theirs]; await later(); await tick(); out([CALLS.filter(c => c[1].method === 'DELETE').map(c => c[2]), panel() + dock()]);""")
    assert len(asked) == 1 and "seen=2026-09-07T03%3A00%3A00%2B00%3A00" in asked[0], asked
    assert "Note 3 is still here." in said and "Somebody else changed it." in said and "their words" in said, said
    left = node("""await boot(); await press('remove', 3); await fire('pagehide'); await tick(); out(CALLS.filter(c => c[1].method === 'DELETE').map(c => c[2]));""")
    assert "seen=" in left[0], left


def test_a_note_on_the_house_says_it_stays_in():
    said = node("MARKS = [mark(3, { on_house: true })]; await boot(); out(panel());")
    assert "stays in the node" in said, said
    assert "stays in the node" not in node("await boot(); out(panel());")


LOST = r"""
/* the node takes the first change it is sent and its answer never comes back */
const lose = (test, takes = () => {}) => { const plain = globalThis.fetch; let done = false;
  globalThis.fetch = async (url, o = {}) => { if (done || !test(String(url), o)) return plain(url, o);
    done = true; CALLS.push([String(url).slice(1).split('?')[0], o, String(url)]); takes(o); throw new TypeError('Failed to fetch'); }; };
const posted = (url, o) => o.method === 'POST' && url.endsWith('/marks');
const drawn = async words => { await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', words); };
"""


def test_a_network_lost_while_saving_keeps_the_words_and_says_it_does_not_know():
    said = node("""await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'keep me'); ANSWERS['place/maps/1/marks'] = 'down'; await press('keep'); out(panel());""")
    assert "keep me" in said and "may or may not be kept" in said and "did not answer" in said and "not saved" not in said, said


def test_a_note_the_node_took_without_an_answer_is_not_sent_twice():
    posts, said, dockd = node(LOST + """await boot(); await drawn('only once');
      lose(posted, o => { MARKS = [...MARKS, mark(4, { note: 'only once', drawn_by: 'Made', geometry: JSON.parse(o.body).geometry })]; });
      await press('keep'); await press('keep'); out([sent('POST').length, panel(), dock()]);""")
    assert posts == 1 and "Note 4 is kept." in said and "in hand" not in said, (posts, said)
    # and one the node never had is sent again
    posts, said = node(LOST + "await boot(); await drawn('twice'); lose(posted); await press('keep'); await press('keep'); out([sent('POST').length, panel()]);")
    assert posts == 2 and "Note 4 is kept." in said, (posts, said)


def test_words_changed_after_a_lost_answer_go_to_the_note_the_node_took():
    posts, patches = node(LOST + """ANSWERS['place/marks/4'] = () => ({ mark: mark(4) }); await boot(); await drawn('the first words');
      lose(posted, o => { MARKS = [...MARKS, mark(4, { note: 'the first words', drawn_by: 'Made', updated_at: 'then', geometry: JSON.parse(o.body).geometry })]; });
      await press('keep'); type('nx-notes-words', 'better words'); await press('keep'); out([sent('POST').length, bodies('place/marks/4', 'PATCH')]);""")
    assert posts == 1 and [(b["note"], b["seen"]) for b in patches] == [("better words", "then")], (posts, patches)


def test_a_change_the_node_took_without_an_answer_is_not_a_quarrel_with_oneself():
    patches, said = node(LOST + """await boot(); await press('change', 3); type('nx-notes-words', 'changed');
      lose((u, o) => o.method === 'PATCH', () => { MARKS = [mark(3, { note: 'changed', updated_at: 'after' })]; });
      await press('keep'); await press('keep'); out([sent('PATCH').length, panel()]);""")
    assert patches == 1 and "Note 3 is kept." in said and "being changed" not in said, (patches, said)


def test_nothing_is_sent_again_while_the_node_cannot_be_asked():
    posts, said = node(LOST + """await boot(); await drawn('hold on'); lose(posted); await press('keep'); ANSWERS['place/maps/1/marks'] = 'down';
      await press('keep'); out([sent('POST').length, panel()]);""")
    assert posts == 1 and "hold on" in said and "may or may not be kept" in said, (posts, said)


def test_notes_put_away_by_a_refusal_do_not_come_back_with_a_lost_answer():
    held, posts, said = node(LOST + """await boot(); NX.state.viewOnly = false; await drawn('hold on'); lose(posted); await press('keep'); const plain = globalThis.fetch;
      globalThis.fetch = async (url, o = {}) => { const r = await plain(url, o);
        if (String(url).endsWith('/marks') && o.method === 'GET') { NX.state.viewOnly = true; NX.map.got.marks = []; NX.map.got.maps = []; } return r; };
      await press('keep'); out([[NX.map.got.marks.length, NX.map.got.maps.length], sent('POST').length, panel()]);""")
    assert held == [0, 0] and posts == 1 and "hold on" in said and "Press unlock" in said, (held, posts, said)


def test_a_map_the_node_made_without_an_answer_is_not_made_twice():
    made = node(LOST + """MAPS = []; ANSWERS['place/maps'] = o => (o.method === 'POST' ? { map: { id: 1 } } : { maps: MAPS, palette: {} });
      await boot(); await drawn('first'); lose((u, o) => o.method === 'POST' && u.endsWith('/maps'), () => { MAPS = [{ id: 1, name: 'Notes', agent: false, from_node: null }]; });
      await press('keep'); await press('keep'); out(sent('POST'));""")
    assert made == ["place/maps", "place/maps/1/marks"], made


def test_what_is_written_while_the_note_is_being_kept_stays_in_hand():
    said, patches = node("""let answer; ANSWERS['place/marks/4'] = () => ({ mark: mark(4) }); await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'the first');
      const plain = globalThis.fetch; globalThis.fetch = async (url, o) => { const r = await plain(url, o); if (o && o.method === 'POST') await new Promise(f => { answer = f; }); return r; };
      const a = press('keep'); await tick(); type('nx-notes-words', 'the first and more'); answer(); await a; await tick(); const said = panel();
      await press('keep'); await tick(); out([said, bodies('place/marks/4', 'PATCH')]);""")
    assert "the first and more" in said and "Note 4, being changed" in said and "still in hand" in said, said
    assert [(b["note"], b["seen"]) for b in patches] == [("the first and more", "2026-09-07T03:00:00+00:00")], patches


def test_each_note_taken_away_has_its_own_time_and_its_own_undo():
    both, sends, back = node("""MARKS = [mark(3), mark(5, { note: 'the fifth' })]; ANSWERS['place/marks/5'] = { ok: true }; await boot(); await press('remove', 3); await press('remove', 5);
      const both = [panel(), sent('DELETE')]; await press('undoremove', 3); const back = panel(); await later(); out([both, sent('DELETE'), back]);""")
    assert 'data-do="undoremove" data-v="3"' in both[0] and 'data-do="undoremove" data-v="5"' in both[0] and both[1] == [], both
    assert "Note 3 is back." in back and "Note 5 is away" in back and sends == ["place/marks/5"], (back, sends)
    assert sorted(node("""MARKS = [mark(3), mark(5)]; ANSWERS['place/marks/5'] = { ok: true }; await boot(); await press('remove', 3); await press('remove', 5);
      await fire('pagehide'); await tick(); out(sent('DELETE'));""")) == ["place/marks/3", "place/marks/5"]


def test_a_finished_drawing_lets_the_other_tools_work():
    first, still, words, back = node("""await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'a well'); await press('tool', 'measure');
      const at = () => MADE[0].src.hand.features[0].geometry.coordinates.map(v => Math.round(v * 1e5)); await tap(5, 5); await tap(300, 300); const first = [MADE[0].src.measure.features.length, at()];
      await press('tool', 'line'); await tap(400, 400); await press('tab', 'notes'); const still = [panel(), dock()]; const words = at(); await press('corner'); await tap(50, 60); out([first, still, words, [at(), dock()]]);""")
    assert first[0] > 0 and first[1] == [5, 5], first
    assert "a well" in still[0] and "Keep the drawing in hand or drop it" in still[1] and words == [5, 5], (still, words)
    assert back[0] == [50, 60] and 'data-v="point" aria-pressed="true"' in back[1], back


def test_escape_leaves_the_other_tool_before_it_drops_a_finished_drawing():
    one, two = node("""await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'a well'); await press('tool', 'measure');
      await hit('Escape'); await press('tab', 'notes'); const one = [panel(), dock()]; await hit('Escape'); out([one, panel()]);""")
    assert "a well" in one[0] and 'data-v="read" aria-pressed="true"' in one[1] and "a well" not in two, (one, two)


def test_escape_in_an_open_window_leaves_the_drawing_alone():
    said = node("""await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'a well');
      await hit('Escape', { target: { tagName: 'INPUT', closest: s => (s === 'dialog' ? {} : null) } }); await press('tab', 'notes'); out(panel());""")
    assert "a well" in said, said


def test_escape_in_a_field_keeps_the_note_and_still_puts_a_quarrel_down():
    for tag in ("INPUT", "TEXTAREA"):
        said = node("""await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'a well');
          for (let i = 0; i < 3; i++) await hit('Escape', { target: { tagName: '%s' } });
          await press('panel'); await press('tab', 'notes'); out(panel());""" % tag)
        assert "a well" in said, (tag, said)
    first, then = node("""ANSWERS['place/marks/3'] = 409; const plain = globalThis.fetch;
      globalThis.fetch = async (url, o = {}) => (o.method === 'PATCH' ? { ok: false, status: 409, json: async () => ({ detail: { say: 'somebody else changed it', mark: mark(3, { note: 'theirs' }) } }) } : plain(url, o));
      await boot(); await press('change', 3); type('nx-notes-words', 'mine'); await press('keep'); const first = panel();
      await hit('Escape', { target: { tagName: 'TEXTAREA' } }); out([first, panel()]);""")
    assert "theirs" in first and "theirs" not in then.split("in hand")[-1].split("<ul")[0] and "mine" in then, (first, then)


def test_one_corner_has_nothing_to_put_a_corner_between():
    said, n, moved = node("""await boot(); await press('tool', 'line'); await tap(100, 100); await hit('.'); const said = panel(); await hit('+');
      const pts = () => MADE[0].src.hand.features.filter(f => f.geometry.type === 'Point').map(f => f.geometry.coordinates.map(v => Math.round(v * 1e5)));
      const n = pts(); await tap(150, 100); out([said, n, pts()]);""")
    assert "Corner 1 is picked" in said and 'data-do="between"' not in said and n == [[100, 100]] and moved == [[150, 100]], (said, n, moved)


PHOTO = r"""
const photo = new File(['made'], 'gate.jpg', { type: 'image/jpeg' });
const chosen = async () => { for (const f of $('nx-map').on.change || []) f({ target: { id: 'nx-notes-file', files: [photo], value: '' } }); await tick(); };
ANSWERS.captures = o => (o.method === 'POST' ? { capture: { id: 9 } } : [{ id: 7, kind: 'phone', note: 'a gate', ts: WHEN }]);
"""


def test_a_photo_from_the_device_goes_with_the_note_and_not_before():
    before, said, order, body = node(PHOTO + """await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'the gate'); await chosen();
      const before = sent('POST'), said = panel(); await press('keep'); await tick(); out([before, said, sent('POST'), bodies('place/maps/1/marks', 'POST')[0]]);""")
    assert before == [] and "gate.jpg" in said, (before, said)
    assert order == ["captures", "place/maps/1/marks"] and body["properties"]["image"] == 9, (order, body)
    assert node(PHOTO + """await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'x'); await chosen(); type('nx-notes-photo', '', 'change');
      await press('keep'); await tick(); out(sent('POST'));""") == ["place/maps/1/marks"]


def test_a_photo_the_node_refuses_stops_the_note_and_is_not_sent_again_once_taken():
    said, first, all_ = node(PHOTO + """await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'the gate'); await chosen(); const good = ANSWERS.captures;
      ANSWERS.captures = 413; await press('keep'); await tick(); const said = panel(), first = sent('POST'); ANSWERS.captures = good;
      const marks = ANSWERS['place/maps/1/marks']; ANSWERS['place/maps/1/marks'] = 422; await press('keep'); await tick();
      ANSWERS['place/maps/1/marks'] = marks; await press('keep'); await tick(); out([said, first, sent('POST')]);""")
    assert "The photo is not saved" in said and "the gate" in said and first == ["captures"], (said, first)
    assert all_ == ["captures", "captures", "place/maps/1/marks", "place/maps/1/marks"], all_


def test_a_photo_chosen_while_another_is_on_its_way_is_the_one_the_note_gets():
    order, body = node(PHOTO + """let n = 8; ANSWERS.captures = o => (o.method === 'POST' ? { capture: { id: ++n } } : []);
      await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'the gate'); await chosen();
      const plain = globalThis.fetch; let let_go, held = false;
      globalThis.fetch = async (url, o = {}) => { if (o.method === 'POST' && String(url).endsWith('captures') && !held) { held = true; await new Promise(r => { let_go = r; }); } return plain(url, o); };
      const kept = press('keep'); await tick(); const other = new File(['new'], 'well.jpg', { type: 'image/jpeg' });
      for (const f of $('nx-map').on.change) f({ target: { id: 'nx-notes-file', files: [other], value: '' } });
      let_go(); await kept; await tick(); out([sent('POST'), bodies('place/maps/1/marks', 'POST')]);""")
    assert order == ["captures", "captures", "place/maps/1/marks"] and [b["properties"]["image"] for b in body] == [10], (order, body)


def test_a_photo_with_no_answer_is_said_to_be_unknown():
    said, posts = node(PHOTO + """await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'the gate'); await chosen();
      ANSWERS.captures = 'down'; await press('keep'); await tick(); out([panel(), sent('POST')]);""")
    assert "The photo may already be in the node" in said and "The photo is not saved" not in said and "the note was not sent" in said, said
    assert posts == ["captures"], posts


def test_a_photo_older_than_the_list_stays_chosen():
    said = node("MARKS = [mark(3, { capture_id: 2 })]; await boot(); await press('change', 3); out(panel());")
    assert 'value="2" selected' in said and said.count('value="2"') == 1, said
    said = node("MARKS = [mark(3, { capture_id: 7 })]; await boot(); await press('change', 3); out(panel());")
    assert 'value="7" selected' in said and said.count('value="7"') == 1, said


def test_a_note_kept_while_the_map_is_reading_is_read_again():
    said = node("""await boot(); let free; const plain = globalThis.fetch; let held = true;
      globalThis.fetch = async (url, o = {}) => { const r = await plain(url, o); if (held && String(url).endsWith('/marks') && (o.method || 'GET') === 'GET') { held = false; await new Promise(f => { free = f; }); } return r; };
      const old = NX.map.reload(); await tick(); MARKS = [mark(3), mark(8, { note: 'the newest' })]; const more = NX.map.reload(); await tick(); free(); await old; await more; await tick(); out(panel());""")
    assert "the newest" in said, said


def test_a_photo_the_node_holds_becomes_part_of_the_note():
    body = node("""await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'the gate'); type('nx-notes-photo', '7', 'change'); await press('keep');
      out(bodies('place/maps/1/marks', 'POST')[0]);""")
    assert body["properties"] == {"kind": "note", "note": "the gate", "image": 7}, body


def test_a_node_with_no_map_of_its_own_makes_one_for_the_first_note():
    made = node("""MAPS = []; ANSWERS['place/maps'] = o => (o.method === 'POST' ? { map: { id: 1, name: 'Notes' } } : { maps: MAPS, palette: {} });
      await boot(); await press('tool', 'point'); await tap(5, 5); type('nx-notes-words', 'first'); await press('keep'); out([bodies('place/maps', 'POST'), sent('POST')]);""")
    assert made == [[{"name": "Notes", "actor": "Made"}], ["place/maps", "place/maps/1/marks"]], made


FILES = r"""
const SAVED = [], head = () => $('nx-map-head').innerHTML;
document.createElement = () => { const a = new El(); a.click = () => SAVED.push([a.download, a.href]); return a; };
URL.createObjectURL = () => 'blob:made'; URL.revokeObjectURL = () => {};
const plain = globalThis.fetch;
globalThis.fetch = async (url, opt) => Object.assign(await plain(url, opt), { blob: async () => 'the file' });
const EDITOR = 'https://www.openstreetmap.org/edit#map=17/0.00000/0.00000';
const view = (state, more = {}) => ({ state, at: WHEN, took_s: 3, changed: null, why: null, again_at: null, editor: EDITOR, ...more });
const redraws = async (...answers) => { let n = 0; ANSWERS['place/redraw'] = o => (o.method === 'POST' ? view('running') : answers[Math.min(n++, answers.length - 1)]);
  await boot(); await press('redraw'); const first = head(); await later(); return [first, head()]; };
"""


def test_the_editor_opens_only_after_the_line_has_been_read_and_pressed():
    before, asked, after = node(FILES + "ANSWERS['place/redraw'] = view('idle'); await boot(); const a = head(); const n = sent('GET').filter(p => p === 'place/redraw').length; await press('missing'); out([a, n, head()]);")
    assert "Add what the map is missing" in before and "openstreetmap" not in before and "href" not in before and asked == 0, before
    assert "This change is public" in after and "in your own name" in after, after
    assert 'href="https://www.openstreetmap.org/edit' in after and 'rel="noreferrer noopener"' in after and 'target="_blank"' in after, after


def test_no_other_address_is_ever_made_into_the_editors_link():
    for editor in ("null", "'https://example.org/edit'"):
        said = node(FILES + f"ANSWERS['place/redraw'] = view('idle', {{ editor: {editor} }}); await boot(); await press('missing'); out(head());")
        assert "href" not in said and "no editor to open" in said, (editor, said)


def test_a_redraw_says_it_has_begun_and_then_what_changed():
    first, last = node(FILES + "out(await redraws(view('done', { changed: { buildings: 3, roads: 1, names: 0 } })));")
    assert "being brought in" in first, first
    assert "Drawn again. Changed: 3 buildings, 1 road, 0 names." in last, last
    _, none = node(FILES + "out(await redraws(view('done', { changed: { buildings: 0, roads: 0, names: 0 } })));")
    assert "Nothing on the public map had changed" in none, none


def test_a_redraw_that_fails_says_why_and_that_the_old_map_is_here():
    _, last = node(FILES + "out(await redraws(view('failed', { why: { en: 'The public map could not be brought in.' }, changed: { buildings: 0, roads: 0, names: 0 } })));")
    assert "could not be brought in" in last and "The old map is still here." in last, last
    _, cut = node(FILES + "out(await redraws(view('idle')));")
    assert "restarted" in cut and "Press Redraw" in cut, cut
    _, lost = node(FILES + "out(await redraws('down'));")
    assert "did not answer" in lost, lost


def test_a_redraw_too_soon_or_already_running_says_so():
    soon = node(FILES + """ANSWERS['place/redraw'] = () => 429; ANSWERS.body = { detail: { say: { en: 'It can be brought in again every ten minutes.' }, again_at: '2026-09-07T03:10:00+00:00' } };
      await boot(); await press('redraw'); out(head());""")
    assert "every ten minutes" in soon and "Try again at 03:10." in soon, soon
    busy = node(FILES + """let n = 0; ANSWERS['place/redraw'] = o => (o.method === 'POST' ? 409 : n++ ? view('done', { changed: { buildings: 1, roads: 0, names: 0 } }) : view('running'));
      ANSWERS.body = { detail: { say: { en: 'The map is being brought in already.' } } };
      await boot(); await press('redraw'); const a = head(); await later(); out([a, head()]);""")
    assert "already" in busy[0] and "1 building" in busy[1], busy


def test_the_files_are_the_cell_and_the_notes_and_none_with_coordinates():
    pane, saved, asked = node(FILES + """ANSWERS['frame/cell.svg'] = {}; ANSWERS['frame/cell.png'] = {}; ANSWERS['place/maps/1/notes.csv'] = {};
      await boot(); await press('tab', 'files'); const a = panel(); for (const b of ['frame/cell.svg', 'frame/cell.png', 'place/maps/1/notes.csv']) await press('save', b);
      out([a, SAVED, CALLS.filter(c => /^frame\\/cell|notes\\.csv$/.test(c[0])).map(c => c[2].replace(/\\?.*/, ''))]);""")
    assert [s[0] for s in saved] == ["cell.svg", "cell.png", "notes-1.csv"], saved
    assert asked == ["/frame/cell.svg", "/frame/cell.png", "/place/maps/1/notes.csv"], asked
    assert "Off here: it would carry where the house is." in pane and "notes are not in it" in pane, pane
    assert not any(f"data-v=\"place/geojson" in pane or f".{k}\"" in pane for k in ("geojson", "kml", "gpx")), pane


def test_a_file_the_node_cannot_make_says_why():
    said = node(FILES + """ANSWERS['frame/cell.png'] = () => 404; ANSWERS.body = { detail: 'No satellite picture covers these cells yet.' };
      await boot(); await press('tab', 'files'); await press('save', 'frame/cell.png'); out([panel(), SAVED]);""")
    assert "No satellite picture covers these cells yet." in said[0] and said[1] == [], said


def test_a_file_that_breaks_off_halfway_is_said_and_nothing_is_saved():
    said, saved = node(FILES + """globalThis.fetch = async (url, opt) => Object.assign(await plain(url, opt), { blob: async () => { throw new TypeError('cut short'); } });
      ANSWERS['frame/cell.svg'] = {}; await boot(); await press('tab', 'files'); await press('save', 'frame/cell.svg'); await tick(); out([panel(), SAVED]);""")
    assert "The node did not answer." in said and saved == [], (said, saved)


def test_enter_past_the_date_line_measures_from_where_the_node_counts():
    sent = node("""await boot(); MADE[0].getCenter = () => ({lng: 190, lat: 0, wrap: () => ({lng: -170, lat: 0})}); await hit('m'); await hit('Enter'); await hit('Enter');
      out(CALLS.filter(c => c[0] === 'geo/measure').pop()[2]);""")
    assert sent.endswith("path=-170.000000,0.000000;-170.000000,0.000000"), sent


def test_a_refusal_takes_the_maps_with_their_notes():
    got = node("""await boot(); const n = () => [NX.map.got.maps.length, NX.map.got.marks.length]; const a = n(); ANSWERS['place/maps'] = 403;
      for (const t of [...TIMERS.values()]) await t.f(); await tick(); out([a, n()]);""")
    assert got[0][0] and got[0][1] and got[1] == [0, 0], got


def test_a_list_with_a_map_turned_off_says_which_one_and_does_not_say_there_is_no_note():
    said = node("MAPS = [{ id: 1, name: 'Roads <i>', agent: null, pack: 'roads', marks: 2, from_node: null }]; await boot(); out(panel());")
    assert "No note yet" not in said and "Roads &lt;i&gt;" in said and "layers" in said and 'data-v="3"' not in said, said
    assert "No note yet" in node("MAPS = [{ id: 1, name: 'Roads', agent: null, pack: 'roads', marks: 0, from_node: null }]; MARKS = []; await boot(); out(panel());")


def test_a_note_kept_on_a_map_that_was_off_turns_the_map_on():
    posts, said, choice, marks = node("""STORE.planetai_map_kept = '{"1":false}'; await boot(); const before = NX.map.got.marks.length; await press('tool', 'point'); await tap(5, 5);
      type('nx-notes-words', 'seen at once'); await press('keep'); out([[before, sent('POST').length], panel(), STORE.planetai_map_kept, NX.map.got.marks.map(m => m.id)]);""")
    assert posts == [0, 1] and "Note 4 is kept." in said and json.loads(choice) == {"1": True} and 3 in marks, (posts, said, choice, marks)


def test_looking_for_a_lost_note_does_not_put_the_notes_of_an_off_map_on_the_map():
    """The page reads every map to find the note, and then shows only the maps that are on."""
    posts, said, marks = node(LOST + """MAPS = [...MAPS, { id: 2, name: 'Roads', agent: null, pack: 'roads', from_node: null }]; ANSWERS['place/maps/2/marks'] = { marks: [mark(9, { map_id: 2 })] };
      await boot(); await drawn('only once');
      lose(posted, o => { MARKS = [...MARKS, mark(4, { note: 'only once', drawn_by: 'Made', geometry: JSON.parse(o.body).geometry })]; });
      await press('keep'); type('nx-notes-words', 'only once, and more'); await press('keep'); out([sent('POST').length, panel(), NX.map.got.marks.map(m => m.id)]);""")
    assert posts == 1 and 9 not in marks and 4 in marks, (posts, marks)


for name, fn in list(globals().items()):
    if name.startswith("test_"):
        fn()
        print("ok", name)
