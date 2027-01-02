#!/usr/bin/env python3
"""The Wall of the page at /?layout=next, run for a day of its own time: the clock is made up, so nothing here waits.
It keeps a story on the screen while the node is gone and comes back, keeps its pause and its keys, stops while the
screen is hidden, and holds no more after a day than it did after its second round."""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

# A clock the test moves, in place of the machine's. Timers run in the order they fall due, with the page's promises
# let through between them.
SETUP = r"""
let NOW = Date.parse('2026-10-06T23:50:00Z'), SEQ = 0; const Real = Date, DUE = new Map();
globalThis.Date = class extends Real { constructor(...a) { a.length ? super(...a) : super(NOW); } static now() { return NOW; } };
globalThis.setTimeout = (f, ms = 0) => { DUE.set(++SEQ, { f, at: NOW + ms, every: 0 }); return SEQ; };
globalThis.setInterval = (f, ms) => { DUE.set(++SEQ, { f, at: NOW + ms, every: ms }); return SEQ; };
globalThis.clearTimeout = globalThis.clearInterval = id => { DUE.delete(id); };
const settle = async () => { for (let i = 0; i < 12; i++) await null; };
const advance = async (ms, each) => {
  const end = NOW + ms;
  for (;;) {
    let id = 0, first = null;
    for (const [k, t] of DUE) if (t.at <= end && (!first || t.at < first.at)) { id = k; first = t; }
    if (!first) break;
    NOW = first.at;
    if (first.every) first.at += first.every; else DUE.delete(id);
    first.f(); await settle(); if (each) each();
  }
  NOW = end; await settle();
};
const scene = (k, extra = {}) => ({ k, hue: '--d-heat', title: { en: 'Title ' + k }, figure: { value: 9, unit: 'h' }, word: 'live',
  says: { en: 'Says ' + k }, src: { en: 'made up' }, at: null, layers: [{ key: 'heat', figure: { value: 29, unit: '°C' }, state: 'live', at: null }], ...extra });
const SHEETS = { ...scene('sheets'), figure: { value: 3, unit: '' }, layers: ['heat', 'air', 'water'].map(key => ({ key, figure: null, state: 'absent' })) };
let SCENES = [SHEETS, scene('one'), scene('two'), scene('three')];
const layer = key => ({ key, name: { en: key }, colour: 'heat', state: 'live', time: {} });
ANSWERS = {
  health: { node: 'Test node', city: 'Sea', locale: 'en', tz: 'UTC' }, issues: { issues: {} }, alerts: [], actions: [],
  layers: () => ({ layers: ['heat', 'air', 'water'].map(layer), as_of: new Real(NOW).toISOString(), kind: 'home' }),
  wall: () => ({ scenes: SCENES }),
};
const all = ANSWERS;
globalThis.innerWidth = 1920; globalThis.innerHeight = 1080;
window.CSS = { supports: () => true }; window.Path2D = function () {};
const gone = () => { ANSWERS = { '*': 'down' }; };
const back_ = () => { ANSWERS = all; };
const stage = () => document.getElementById('nx-wstage').innerHTML;
const view = () => document.getElementById('nx-wview');
const k = () => (stage().match(/data-k="([^"]*)"/) || [])[1] || null;
const key = x => fire('keydown', { key: x, preventDefault() {} });
const click = async id => { for (const f of document.getElementById(id).on.click || []) await f({}); };
const listeners = () => Object.values(EV).reduce((n, l) => n + l.length, 0) + Object.values(ELS).reduce((n, e) => n + Object.values(e.on).reduce((m, l) => m + l.length, 0), 0);
const heads = new El(); document.getElementById('nx-wall').querySelector = s => (s === 'h1' ? heads : null);
const start = async () => { HISTORY[0] = '#wall'; await fire('DOMContentLoaded'); await settle(); await advance(1000); };
const out = v => console.log(JSON.stringify(v));
"""


def node(steps, narrow=False):
    prog = STUB + "\nuse('next-core.js', 'next-pile.js', 'next-stack.js', 'next-wall.js');\n(async () => {" + SETUP
    if narrow:                                      # the screen asks for less motion, and nothing else
        prog += "globalThis.matchMedia = q => ({ matches: /reduced-motion/.test(q), addEventListener() {} });\n"
    prog += steps + "})().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=200, cwd=ROOT)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_a_day_with_the_node_gone_an_hour_holds_no_more_and_always_has_a_story():
    got = node("""await start(); let empty = 0;
      const look = () => { if (!/nx-wscene/.test(stage())) empty++; };
      const size = () => [DUE.size, listeners(), Object.keys(ELS).length];
      const round = async () => { for (let i = 0; i < 1; i++) await advance(30000 + 3 * 14000, look); };
      await round(); await round(); const second = size();
      await advance(3 * 36e5, look); gone(); await advance(36e5 + 5 * 60000, look); const lost = /has not answered since/.test(stage()), story = k();
      back_(); await advance(10 * 60000, look); const healed = !/has not answered since/.test(stage());
      await advance(20 * 36e5, look); out([second, size(), lost, !!story, healed, empty]);""")
    second, last, lost, story, healed, empty = got
    assert last == second, ("timers, listeners, elements", second, last)
    assert lost and story and healed and empty == 0, got


def test_an_answer_that_is_an_hour_old_is_not_said_to_be_lost_at_once():
    early, late = node("""await start(); gone(); await advance(30 * 60000); const a = /has not answered/.test(stage());
      await advance(40 * 60000); out([a, /has not answered/.test(stage())]);""")
    assert (early, late) == (False, True), (early, late)


def test_the_day_changes_at_midnight():
    before, after = node("""await start(); const day = () => (stage().match(/nx-wread">read at <b>[^<]*<\\/b> on <b>([^<]*)/) || [])[1];
      const a = day(); await advance(20 * 60000); out([a, day()]);""")
    assert before == "Tue 6 Oct" and after == "Wed 7 Oct", (before, after)


def test_the_sheets_land_one_at_a_time_and_then_the_next_scene_comes():
    seen = node("""await start(); const seen = [];
      const n = () => (stage().match(/class="nx-wsheet/g) || []).length;
      for (let i = 0; i < 3; i++) { seen.push([k(), n()]); await advance(1500); }
      await advance(20000); seen.push([k(), n()]); out(seen);""")
    assert [s[1] for s in seen[:3]] == sorted({s[1] for s in seen[:3]}) and seen[0][0] == "sheets", seen
    assert seen[3][0] != "sheets", seen


# three sheets as the node sends them, the sky first and the ground last
PILE = r"""
SCENES = [{ ...scene('sheets'), figure: { value: 3, unit: '' }, layers: [
  { key: 'heat', figure: { value: 29.3, unit: '\u00b0C', dp: 1 }, state: 'live' }, { key: 'air', figure: { value: 16, unit: 'x' }, state: 'model' },
  { key: 'water', figure: null, state: 'absent' }] }, scene('one')];
const names = () => [...stage().matchAll(/class="nx-wn">([^<]*)/g)].map(m => m[1]);
const hand = () => (stage().match(/<div class="nx-whand[^]*?<\/div>/) || [''])[0];
"""


def test_the_sheets_land_from_the_ground_up():
    got = node(PILE + "await start(); const a = names(); await advance(1500); const b = names(); await advance(1500); out([a, b, names()]);")
    assert got == [["water"], ["water", "air"], ["water", "air", "heat"]], got


def test_the_sheet_that_landed_last_has_its_figure_large():
    got = node(PILE + "await start(); const a = hand(); await advance(1500); const b = hand(); await advance(1500); out([a, b, hand()]);")
    assert "water" in got[0] and "nx-whfig" not in got[0], got[0]              # nothing read, so no figure in its place
    assert re.search(r'nx-whfig"[^>]*>16<', got[1]) and "air" in got[1], got[1]
    assert re.search(r'nx-whfig"[^>]*>29\.3<', got[2]) and "heat" in got[2] and "live" in got[2], got[2]


def test_a_sheet_is_as_thick_as_a_card_and_the_house_is_marked_on_it():
    many, sides, home = node(PILE + """localStorage.setItem('planetai_act', 'x'); await start(); await advance(3000); const h = stage(), n = r => (h.match(r) || []).length;
      out([n(/class="nx-wsheet/g), n(/class="nx-wside"/g) + n(/class="nx-wside far"/g), n(/class="nx-wmark"/g)]);""")
    assert (many, sides, home) == (3, 6, 3), (many, sides, home)


def test_a_sheet_takes_more_of_its_colour_the_better_it_was_read():
    got = node(PILE + """await start(); await advance(3000); out([...stage().matchAll(/class="nx-wsheet[^"]*"[^>]*data-is="([^"]*)"/g)].map(m => m[1]));""")
    assert got == ["held", "model", "live"], got


def test_a_sheet_whose_figure_is_a_models_says_model():
    """The node sends a model's figure with the state `partial` and `model: true`: the Wall says what Now says."""
    got = node("""const f = { value: 9, unit: 'x', dp: 0, model: true };
      ANSWERS.layers = () => ({ layers: ['heat', 'air'].map(layer), as_of: new Real(NOW).toISOString(), kind: 'home' });
      SCENES = [{ ...scene('sheets'), layers: [{ key: 'heat', figure: f, state: 'partial' }, { key: 'air', figure: { value: 4, unit: 'x' }, state: 'partial' }] }];
      await start(); await advance(3000); const h = stage(), said = r => [...h.matchAll(r)].map(m => m[1]);
      out([said(/class="nx-wst"[^>]*>([^<]*)/g), said(/data-is="([^"]*)"/g), said(/class="nx-whword">([^<]*)/g)]);""")
    assert got == [["partial", "model"], ["partial", "model"], ["model"]], got


def test_a_sheet_describes_the_figure_it_holds():
    """The Wall's answer is lost and the layer moves on to a model's figure: the one in hand keeps its own label, day and word."""
    kept, new = node("""const f = (value, label, model) => ({ value, unit: 'x', dp: 0, model, label: { en: label } }), day = en => ({ en });
      const sheet = (figure, when) => [{ ...scene('sheets'), layers: [{ key: 'heat', figure, state: 'live', at: null, when: day(when) }] }];
      const said = () => [/nx-whfig"[^>]*>([^<]*)/, /nx-whunit">([^<]*)/, /nx-whword">([^<]*)/, /class="nx-wst"[^>]*>([^<]*)/].map(r => (stage().match(r) || [])[1]);
      SCENES = sheet(f(29, 'in the house', false), '4 Oct'); await start(); await advance(3000);
      all.wall = 'down'; all.layers = () => ({ layers: [{ ...layer('heat'), figure: f(40, 'in the street', true), time: { word: day('today') } }], as_of: new Real(NOW).toISOString(), kind: 'home' });
      await advance(6 * 60000); const kept = said();
      all.wall = () => ({ scenes: sheet(f(40, 'in the street', true), 'today') }); await advance(6 * 60000); out([kept, said()]);""")
    assert kept == ["29", "x in the house", "live, 4 Oct", "live"], kept
    assert new == ["40", "x in the street", "model, today", "model"], new


def test_a_sheet_keeps_its_day_when_only_the_layers_answer():
    """The Wall has never answered, so the page makes the sheets from the layers: the figure still says the day it is from."""
    got = node("""all.wall = 'down';
      all.layers = () => ({ layers: [{ ...layer('heat'), figure: { value: 29, unit: 'x', dp: 0 }, time: { word: { en: '4 Oct' } } }], as_of: new Real(NOW).toISOString(), kind: 'home' });
      await start(); await advance(3000); out((stage().match(/nx-whword">([^<]*)/) || [])[1]);""")
    assert got == "live, 4 Oct", got


def test_an_upright_screen_says_what_the_sheet_in_hand_holds_and_its_day():
    """In its own colour, sheet by sheet as they land. The drawing makes room for the longest line and keeps its size."""
    said, wide = node(PILE + """innerWidth = 375; innerHeight = 812;
      const [heat, air, water] = SCENES[0].layers; heat.figure.label = { en: 'años de imágenes de satélite guardadas' }; heat.when = { en: 'today' }; air.when = { en: '4 Oct' }; water.when = { en: 'today' };
      const said = () => [...stage().matchAll(/<text class="nx-wname( top)?"[^]*?<[/]text>/g)].map(m => (m[1] ? '* ' : '') + m[0].split(/<[^>]*>/).map(t => t.trim()).filter(Boolean).join(' | '));
      const wide = () => +stage().match(/nx-wart"><svg[^>]*viewBox="[^ ]+ [^ ]+ ([^ ]+)/)[1];
      await start(); const seen = [said()], w = [wide()]; for (let i = 0; i < 2; i++) { await advance(1500); seen.push(said()); w.push(wide()); } out([seen, w]);""")
    assert said == [["* water | not read"], ["water | not read", "* air | 16 x | model, 4 Oct"],
                    ["water | not read", "air | 16 x | model", "* heat | años de imágenes de satélite guardadas | 29.3 \u00b0C | live, today"]], said
    assert len(set(wide)) == 1 and wide[0] > 673, wide


def test_every_sheet_stays_inside_the_drawing_however_many_there_are():
    for many in (3, 8, 12, 16):
        got = node("""SCENES = [{ ...scene('sheets'), layers: Array.from({ length: %d }, (_, i) => ({ key: 'x' + i, figure: null, state: 'absent' })) }];
          await start(); await advance(30000); out([...stage().matchAll(/<g transform="translate\\(([\\d.-]+) ([\\d.-]+)\\)"[^>]*><g class="nx-wsheet/g)].map(m => [+m[1], +m[2]]));""" % many)
        assert len(got) == many, (many, got)
        assert min(y for _, y in got) >= 93 and min(x for x, _ in got) >= 175 and max(x for x, _ in got) <= 790, (many, got)


def test_the_wind_is_drawn_on_a_screen_that_has_no_token():
    h = node("""const l = { ...layer('heat'), figure: { value: 4 }, drawing: { kind: 'streams', values: { speed: 4, direction: 90 } } };
      ANSWERS.layers = () => ({ layers: [l], as_of: new Real(NOW).toISOString(), kind: 'home' }); SCENES = [scene('sheets')]; await start(); out(stage());""")
    assert h.count('class="nx-leaf"') == 4 and "nx-wplain" not in h, h[:800]
    assert "--wx:-160px;--wy:0px" in h, h[:800]                                # from the east, so they drift to the west


def test_a_scene_that_goes_gives_way():
    got = node("""await start(); await key('ArrowLeft'); await click('nx-wpause'); const a = k(); SCENES = [SHEETS, scene('one')];
      await advance(6 * 60000); out([a, k(), /nx-wscene/.test(stage()) && /class="here"/.test(stage())]);""")
    assert got[0] == "three" and got[1] in ("sheets", "one") and got[2] is True, got


def test_a_long_sentence_is_written_smaller():
    short, long = node("""SCENES = [scene('one', { says: { en: 'x'.repeat(80) } }), scene('two', { says: { en: 'x'.repeat(81) } })];
      await start(); await click('nx-wpause'); const a = stage(); await key('ArrowRight');
      out([/nx-wsay much/.test(a), /nx-wsay much/.test(stage())]);""")
    assert (short, long) == (False, True), (short, long)


def test_a_new_scene_before_the_one_on_screen_does_not_move_it():
    a, b = node("""await start(); await key('ArrowRight'); await click('nx-wpause'); const a = k();
      SCENES = [SHEETS, scene('new'), scene('one'), scene('two')]; await advance(6 * 60000); out([a, k()]);""")
    assert a == b == "one", (a, b)


def test_paused_stays_paused_after_a_new_answer():
    a, b, pressed = node("""await start(); await key('ArrowRight'); await click('nx-wpause'); const a = k();
      SCENES = [SHEETS, scene('one', { says: { en: 'New words' } }), scene('two')]; await advance(11 * 60000);
      out([a, [k(), /New words/.test(stage())], document.getElementById('nx-wpause').attrs['aria-pressed']]);""")
    assert b == [a, True] and pressed == "true", (a, b, pressed)


def test_a_hidden_tab_runs_no_scene_it_was_not_shown():
    a, b = node("""await start(); await key('ArrowRight'); const a = k(); document.hidden = true; await fire('visibilitychange');
      await advance(10 * 60000); document.hidden = false; await fire('visibilitychange'); await advance(500); out([a, k()]);""")
    assert a == b == "one", (a, b)


def test_keys_move_and_the_bar_goes_and_comes_back():
    got = node("""await start(); const seen = []; await advance(5000); seen.push(view().dataset.bar);
      await key('ArrowRight'); seen.push(view().dataset.bar, k()); await key('ArrowLeft'); seen.push(k()); await key(' ');
      seen.push(document.getElementById('nx-wpause').textContent); await advance(5000); seen.push(view().dataset.bar);
      await fire('pointermove'); seen.push(view().dataset.bar); await advance(2500); seen.push(view().dataset.bar); await advance(1000); seen.push(view().dataset.bar);
      await key('Escape'); seen.push(location.hash); out(seen);""")
    assert got == ["0", "1", "one", "sheets", "Play", "0", "1", "1", "0", "#now"], got


def test_reduced_motion_is_one_still_picture_changed_by_key():
    got = node("""await start(); const n = () => (stage().match(/class="nx-wsheet/g) || []).length; const a = [k(), n()];
      await advance(5 * 60000); const b = [k(), n()]; await key('ArrowRight'); out([a, b, k()]);""", narrow=True)
    assert got[0] == got[1] == ["sheets", 3] and got[2] == "one", got


def test_an_old_screen_gets_the_same_still_picture():
    got = node("""delete window.Path2D; await start(); const a = k(); await advance(5 * 60000); out([a, k(), (stage().match(/class="nx-wsheet/g) || []).length]);""")
    assert got == ["sheets", "sheets", 3], got


def test_leaving_stops_the_clock_and_coming_back_adds_no_listener():
    got = node("""await start(); const a = [DUE.size, listeners()]; location.hash = '#now'; await settle(); const away = [DUE.size, stage()];
      location.hash = '#wall'; await settle(); await advance(1000); out([a, away, [DUE.size, listeners()]]);""")
    a, away, again = got
    assert away[0] == a[0] - 1 and away[1] == "" and again == a, got


def test_the_nodes_words_are_escaped():
    text = node("""SCENES = [scene('one', { says: { en: '<b>x</b>' }, title: { en: '<i>' } })]; await start(); out(stage());""")
    assert "<b>x" not in text and "&lt;b&gt;x" in text and "<i>" not in text


def test_tomorrow_keeps_its_date_wherever_the_node_is():
    for tz in ("America/Los_Angeles", "Pacific/Kiritimati"):
        h = node(ONE + f"all.health = {{ ...all.health, tz: '{tz}' }}; out(await only(scene('one', {{ data: {json.dumps(DRAWN['rings'])} }})));")
        assert "Wed 7 Oct" in h, (tz, h[:300])


def test_a_scene_with_no_source_draws_no_empty_line():
    draw = """SCENES = [scene('one', { src: %s })]; await start(); out(stage());"""
    assert 'nx-wsrc' in node(draw % "{ en: 'made up' }")
    assert 'nx-wsrc' not in node(draw % "{ en: '', id: '', es: '' }")


def test_a_scene_that_stays_keeps_the_figures_it_came_with():
    """The Wall's answer is lost and a newer reading comes: the drawing goes on saying what its sentence says."""
    kept, new = node("""const street = v => ({ issues: { heat: { unit: '°C', dp: 0, stack: { yard: { value: v } } } } });
      all.layers = () => ({ layers: [{ ...layer('heat'), issue: 'heat' }], as_of: new Real(NOW).toISOString(), kind: 'home' });
      all.issues = street(34); SCENES = [scene('feels', { figure: { value: 34, unit: '°C' } })]; await start();
      all.wall = 'down'; all.issues = street(40); await advance(6 * 60000); const kept = stage();
      all.wall = () => ({ scenes: [scene('feels', { figure: { value: 40, unit: '°C' } })] }); await advance(6 * 60000); out([kept, stage()]);""")
    assert "street 34°C" in kept and "40°C" not in kept, kept[-900:]
    assert "street 40°C" in new, new[:900]


def test_a_drawing_never_says_another_figure_than_its_sentence():
    """The scenes are kept from before, and the first reading to stand beside them is newer: only a drawing holding the scene's own figure is drawn."""
    late, same = node("""const street = v => ({ issues: { heat: { unit: '°C', dp: 0, stack: { yard: { value: v } } } } });
      all.layers = () => ({ layers: [{ ...layer('heat'), issue: 'heat' }], as_of: new Real(NOW).toISOString(), kind: 'home' });
      all.issues = { issues: {} }; SCENES = [scene('feels', { figure: { value: 34, unit: '°C' } })]; await start();
      all.wall = 'down'; all.issues = street(40); await advance(6 * 60000); const late = stage();
      all.wall = () => ({ scenes: [scene('feels', { figure: { value: 40, unit: '°C' } })] }); all.issues = street(40.4); await advance(6 * 60000); out([late, stage()]);""")
    assert 'data-k="feels"' in late and "street 40°C" not in late, late[-900:]
    assert "street 40°C" in same, same[:900]


KEYED = """localStorage.setItem('planetai_act', 'x'); const mine = opt => !!(opt.headers || {}).authorization;
  all.wall = opt => ({ scenes: [scene(mine(opt) ? 'own' : 'open')] });"""


def test_scenes_a_token_read_go_when_the_node_refuses_the_token():
    got = node(KEYED + """await start(); const a = k(); all.wall = 'down'; await advance(6 * 60000); const b = k();
      all.alerts = 401; await advance(6 * 60000); out([a, b, k(), NX.state.phase, NX.state.viewOnly]);""")
    assert got == ["own", "own", "sheets", "ready", True], got


OPENED = """const own = opt => !!(opt.headers || {}).authorization;
      all.layers = () => ({ layers: [{ ...layer('heat'), issue: 'heat' }], as_of: new Real(NOW).toISOString(), kind: 'home' });
      all.issues = opt => ({ issues: own(opt) ? { heat: { unit: '°C', dp: 0, stack: { room: { value: 40 }, yard: { value: 34 } } } } : {} });
      SCENES = [scene('feels', { figure: { value: 34, unit: '°C' } })]; await start(); const before = stage();
      all.wall = 'down'; localStorage.setItem('planetai_act', 'x'); await advance(6 * 60000); const mine = stage();"""


def test_a_figure_a_token_read_leaves_an_open_scene_when_the_token_is_refused():
    """The scene came with no token and the Wall does not answer. What a token added to it goes with the token."""
    for refusal in ("all.alerts = 401; await advance(6 * 60000);", "all['place/gaps'] = 401; await NX.get('place/gaps').catch(() => {}); await advance(1000);"):
        before, mine, after, who = node(OPENED + refusal + "out([before, mine, stage(), NX.state.viewOnly]);")
        assert "40°C" not in before and "40°C" in mine, (refusal, mine[-600:])
        assert who is True and "40°C" not in after and 'data-k="feels"' in after, (refusal, after[-600:])


def test_a_token_refused_as_the_node_goes_silent_takes_its_figures_off_the_wall():
    """The node refuses the token and then answers nothing, so nobody without a token has read these figures."""
    mine, after, phase, who = node(OPENED + """const real_ = globalThis.fetch;
      globalThis.fetch = (u, o) => (own(o || {}) ? real_(u, o) : Promise.reject(new TypeError('down')));
      all.layers = 401; await advance(6 * 60000); await advance(1000); out([mine, stage(), NX.state.phase, NX.state.viewOnly]);""")
    assert "40°C" in mine and (phase, who) == ("silent", True), (phase, who)
    assert "40°C" not in after, after[-600:]


def test_scenes_asked_for_with_a_refused_token_are_not_drawn_when_they_come_late():
    got = node(KEYED + """await start(); const real = globalThis.fetch; let let_go = null;
      const slow = all.wall; globalThis.fetch = (u, o) => (String(u).startsWith('/wall') && !let_go
        ? new Promise(yes => { const r = real(u, o); let_go = () => yes(r); }) : real(u, o));
      await advance(5 * 60000 + 2000); const held = !!let_go;
      all.alerts = 401; await NX.load(); await settle(); let_go(); await settle(); await settle(); await advance(2000); out([held, k(), NX.state.viewOnly]);""")
    assert got == [True, "open", True], got


def test_a_screen_the_node_refuses_keeps_no_scene():
    text = node("""await start(); await key('ArrowRight'); ANSWERS = { ...all, wall: 403 }; await advance(11 * 60000); out(stage());""")
    assert 'data-k="one"' not in text and 'data-k="sheets"' in text, text[:200]


DRAWN = {
    "hours": {"shape": "hours", "line": 32, "unit": "°C", "hours": [22, 23, 0, 1], "places": [
        {"key": "room", "label": {"en": "in the house"}, "values": [30, 30.5, None, 31]},
        {"key": "yard", "label": {"en": "in the street"}, "values": [28, 27, 26, 34]}]},
    "rings": {"shape": "rings", "line": 32, "unit": "°C", "date": "2026-10-07", "places": [
        {"key": "yard", "label": {"en": "in the street"}, "values": [27] * 20 + [34] * 4}]},
    "week": {"shape": "week", "line": 32, "unit": "°C", "places": [
        {"key": "room", "label": {"en": "in the house"}, "over": [True] * 2 + [False] * 160 + [None] * 6, "n": 2, "of": 162},
        {"key": "yard", "label": {"en": "in the street"}, "over": [True] * 5 + [False] * 163, "n": 5, "of": 168}]},
    "fill": {"shape": "fill", "line": 15, "unit": "µg/m³", "places": [
        {"key": "room", "label": {"en": "in the house"}, "value": 18}, {"key": "yard", "label": {"en": "in the street"}, "value": 9}]},
    "parts": {"shape": "parts", "parts": [{"figure": {"value": 31.4, "unit": "°C"}, "label": {"en": "the ground <b>"}},
                                            {"figure": {"value": "3–6", "unit": "km"}, "label": {"en": "away"}}]},
    "rose": {"shape": "rose", "sector": 1, "parts": [{"figure": {"value": 2, "unit": "m"}, "label": {"en": "swell"}}]},
    "dots": {"shape": "dots", "line": 15, "dots": [{"value": v, "over": v > 15, "ringed": v == 8} for v in (8, 20, 11)]},
}
ONE = "const only = async s => { SCENES = [s]; await start(); return stage(); };"


def drawn(shape):
    return node(ONE + f"""const h = await only(scene('one', {{ data: {json.dumps(DRAWN[shape])} }}));
      const n = c => (h.match(new RegExp('class="' + c + '"', 'g')) || []).length;
      out({{ h, red: n('nx-wred'), fill: n('nx-wfill'), empty: n('nx-wempty'), slot: n('nx-wslot'), big: /nx-wfig/.test(h) }});""")


def test_the_last_day_is_hills_with_its_hours_its_degrees_and_its_line():
    got = drawn("hours")
    h = got["h"]
    assert "nx-warea" in h and "nx-wrow" in h and "nx-wstreet" in h and "nx-wown" in h, h[:200]
    assert "own line" in h and "22:00" in h and ">30°<" in h and "34° <tspan>in the street" in h and not got["big"], h


def test_the_words_of_the_line_stand_where_no_curve_goes_over_it():
    day = dict(DRAWN["hours"], hours=list(range(24)))
    for first, upright in ((34, True), (28, True), (34, False), (28, False)):   # over the line in the first half of the day, then in the second
        values = [first] * 12 + [62 - first] * 12
        data = dict(day, places=[{"key": "yard", "label": {"en": "in the street"}, "values": values}])
        h = node(ONE + f"""globalThis.innerWidth = {390 if upright else 1280}; globalThis.innerHeight = 800;
          out(await only(scene('one', {{ data: {json.dumps(data)} }})));""")
        words = re.findall(r'class="nx-wovert" x="(\d+)"[^>]*>([^<]*)', h)
        end = 440 if upright else 740
        half = 70 + (end - 70) / 2
        size = 135 if upright else 250                                          # two short lines on a phone, one long one on a screen
        assert len(words) == (2 if upright else 1), words
        for x, _ in words:
            assert (int(x) > half if first == 34 else int(x) + size < half + 20), (first, upright, words)


def test_tomorrow_is_a_ring_of_the_hours_the_node_has():
    got = drawn("rings")
    assert (got["red"], got["fill"], got["big"]) == (4 + 1, 20 + 1, False), (got["red"], got["fill"], got["big"], got["h"][:300])   # one more of each in the key
    assert got["h"].count(">27<") == 20 and got["h"].count(">34<") == 4 and "Wed 7 Oct" in got["h"]


def test_the_week_has_a_hexagon_for_every_hour_in_each_place():
    got = drawn("week")
    assert (got["red"], got["empty"], got["slot"]) == (7, 323, 6), (got["red"], got["empty"], got["slot"])


def test_fine_dust_has_a_cluster_for_each_distance_full_at_the_line():
    got = drawn("fill")
    assert (got["red"], got["fill"], got["slot"]) == (3, 15 + 9, 6), (got["red"], got["fill"], got["slot"])
    assert "in the house 18".replace("in ", "in ") in got["h"] and "house 18" in got["h"]


def test_further_figures_the_side_and_the_stations_are_drawn_as_sent():
    parts, rose, dots = drawn("parts")["h"], drawn("rose")["h"], drawn("dots")["h"]
    assert ">31.4<" in parts and ">3–6<" in parts and "&lt;b&gt;" in parts and "<b>" not in parts.split("<svg", 1)[1], parts
    assert re.search(r'class="nx-wlabel"[^>]*>NE<', rose) and "swell" in rose, rose
    assert dots.count("nx-wmine") == 1 and all(f">{v}<" in dots for v in (8, 20, 11)), dots


def test_a_scene_says_its_day_and_how_it_was_got():
    h = node(ONE + "out(await only(scene('one', { at: '2026-10-05', word: 'model' })));")
    assert '<p class="nx-wwhen"><b>Mon 5 Oct</b><span data-word="model">' in h, h


KM = {"list": [{"n": 1, "kind": {"key": "green", "en": "Fields"}, "outline": [[0, 90], [80, -40], [-80, -40], [0, 90]]}],
      "kinds": [{"key": "green", "en": "Fields and <trees>", "n": 1}]}
KMS = f"""let asked = 0; all['place/kilometre'] = () => {{ asked++; return {json.dumps(KM)}; }}; SCENES = [scene('kilometre')];"""


def test_the_kilometre_is_cell_by_cell_in_the_nodes_words_asked_once_an_answer():
    got = node(KMS + """localStorage.setItem('planetai_act', 'x'); await start(); await advance(60000); const a = asked; const h = stage();
      await advance(5 * 60000); out([a, asked, h]);""")
    first, later, h = got
    assert (first, later) == (1, 2), got[:2]
    assert '<b>1</b> Fields and' in h, h           # the count is the node's own `n`
    assert 'data-kind="green"' in h and "Fields and &lt;trees&gt;" in h and "M0 -90L80 40" in h, h


def test_the_first_kilometre_is_waited_for_longer_than_the_rest():
    """The node works the cells out from its whole map the first time, which takes longer than the page gives a reading."""
    kilometre, rest = node("AbortSignal.timeout = ms => ({ ms });" + KMS + """localStorage.setItem("planetai_act", "x"); await start(); await advance(60000);
      const ms = p => CALLS.filter(x => x[0].startsWith(p)).map(x => x[1].signal.ms); out([ms('place/kilometre'), ms('wall')]);""")
    assert kilometre and min(kilometre) >= 60_000, kilometre
    assert rest and set(rest) == {20_000}, rest


def test_with_no_token_the_kilometre_is_not_asked_for():
    asked_, h = node(KMS + "ANSWERS.alerts = 401; localStorage.removeItem('planetai_act'); await start(); NX.state.viewOnly = true; await advance(6 * 60000); out([asked, stage()]);")
    assert asked_ == 0 and 'data-kind=' not in h, (asked_, h)


def test_a_late_no_to_an_older_token_leaves_the_cells_a_newer_one_read():
    h = node(KMS + """localStorage.setItem('planetai_act', 'old'); const real = globalThis.fetch; let no = null;
      globalThis.fetch = (u, o) => (String(u).startsWith('/place/kilometre') && !no ? new Promise((_, bad) => { no = () => bad(new TypeError('late')); }) : real(u, o));
      await start(); const held = !!no; localStorage.setItem('planetai_act', 'new'); await advance(6 * 60000); const a = stage();
      no(); await settle(); fire('resize'); NX.emit('frame'); await settle(); out([held, a, stage()]);""")
    assert h[0] and 'data-kind=' in h[1], h[1][:600]
    assert 'data-kind=' in h[2], h[2][:600]


def test_cells_already_read_are_not_drawn_on_a_screen_that_lost_its_token():
    h = node(KMS + "localStorage.setItem('planetai_act', 'x'); await start(); NX.state.viewOnly = true; await advance(1000); out(stage());")
    assert 'data-kind=' not in h, h


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("ok  ", name)
            except AssertionError as e:
                failed += 1
                print("FAIL", name, str(e)[:600])
    sys.exit(1 if failed else 0)
