#!/usr/bin/env python3
"""The loading drawing on the new page: it opens a layer only when the node's answer for it is in, holds for the theme's
time, ends on a press or on a failure, never plays for a poll, and leaves nothing behind."""
import html.parser
import json
import os
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STATIC = ROOT / "app" / "static"
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

# The stub has no tree, no clock and no layout: enough of each is added for the drawing.
MORE = """
let NOW = 1000; Date.now = () => NOW;
let HOLD = '3s'; globalThis.getComputedStyle = () => ({ getPropertyValue: n => (n === '--motion-asking-hold' ? HOLD : ''), transform: 'none', opacity: '1' });
globalThis.DOMMatrix = class { constructor() { this.b = 0; this.f = -35; } };      /* a character of the first drawing, caught a little over its sheet */
globalThis.innerWidth = 1280; globalThis.innerHeight = 800; globalThis.CSS = { escape: s => s };
const BOX = { left: 0, top: 0, width: 0, height: 0 };
Object.assign(El.prototype, { append(...c) { for (const e of c) { e.parent = this; (this.kids = this.kids || []).push(e); } },
  remove() { if (this.parent) this.parent.kids = this.parent.kids.filter(e => e !== this); this.parent = null; },
  getBoundingClientRect() { return this.rect || BOX; } });
Object.defineProperty(El.prototype, 'style', { get() { return this.css || (this.css = { setProperty(k, v) { this[k] = v; } }); } });
/* a sheet's characters are its only children that are not a class of the drawing; its svg is the text of it, as the page writes it */
const letter = c => { const e = new El(); e.className = ''; e.letter = c; e.outerHTML = `<i>${c}</i>`; return e; };
El.prototype.querySelectorAll = function (s) { return s === 'i' ? (this.kids || []).filter(e => e.letter) : []; };
El.prototype.insertAdjacentHTML = function (where, html) { if (where !== 'beforeend' || html.replace(/<i>.<[/]i>/g, '')) throw new Error('not characters: ' + html); this.append(...[...html.matchAll(/<i>(.)<[/]i>/g)].map(m => letter(m[1]))); };
Object.defineProperty(El.prototype, 'firstElementChild', { get() { const e = this; return { set outerHTML(v) { e.innerHTML = v; } }; } });
Object.defineProperty(El.prototype, 'offsetWidth', { get() { return 350; } });
document.body = new El(); document.createElement = () => new El();
/* the drawing as next.html writes it: a tree of its elements, found by class and copied as a browser does */
const kid = ([cls, words, kids, letters]) => { const e = new El(); e.className = cls; e.textContent = words; e.append(...kids.map(kid), ...[...letters].map(letter)); return e; };
const deep = (e, out = []) => { for (const k of e.kids || []) { out.push(k); deep(k, out); } return out; };
const draw = spec => { const root = kid(spec); Object.defineProperty(root, 'isConnected', { get() { return !!this.parent; } });
  root.cloneNode = () => draw(spec); root.querySelectorAll = s => deep(root).filter(e => e.className.split(' ').includes(s.slice(1))); root.querySelector = s => root.querySelectorAll(s)[0] || null;
  root.classList.remove = c => { root.className = root.className.split(' ').filter(x => x !== c).join(' '); }; return root; };
ELS['nx-load'] = draw(FIRST); document.body.append(ELS['nx-load']);
globalThis.addEventListener = (n, f, o) => { (EV[n] = EV[n] || []).push(f); if (o && o.signal) o.signal.addEventListener('abort', () => { EV[n] = EV[n].filter(g => g !== f); }); };
document.addEventListener = globalThis.addEventListener;
"""


class First(html.parser.HTMLParser):
    """The waiting drawing in next.html, as [class, words, children, characters]."""
    def __init__(self):
        super().__init__()
        self.open, self.tree, self.letter = [], None, False

    def handle_starttag(self, tag, attrs):
        self.letter = tag == "i"
        if tag == "div" and (self.open or dict(attrs).get("id") == "nx-load"):
            node = [dict(attrs)["class"], "", [], ""]
            if self.open:
                self.open[-1][2].append(node)
            else:
                self.tree = node
            self.open.append(node)

    def handle_data(self, data):
        if self.open:
            self.open[-1][3 if self.letter else 1] += data.strip()

    def handle_endtag(self, tag):
        self.letter = False
        if tag == "div" and self.open:
            self.open.pop()


_first = First()
_first.feed((STATIC / "next.html").read_text())
MORE = f"const FIRST = {json.dumps(_first.tree)};" + MORE

SETUP = """
const ONE = (key, more = {}) => ({ key, name: { en: key }, colour: 'air', state: 'live', figure: { value: 1, unit: 'x', dp: 0 }, drawing: { kind: 'hexagons' }, ...more });
let LAYERS = ['sky', 'satellite', 'heat', 'air', 'green', 'built', 'energy', 'land', 'sea', 'water', 'soil', 'ground'].map(k => ONE(k));
const node = () => { ANSWERS = { health: { node: 'Test node', locale: 'en' }, layers: { layers: LAYERS, as_of: '2026-10-06T11:00:00Z' }, issues: { issues: {} } }; };
node();
const stack = () => { const s = document.getElementById('nx-stack'); s.rect = { left: 40, top: 300, width: 700, height: 900 }; return s; };
const all = (e, out = []) => { for (const k of e.kids || []) { out.push(k); all(k, out); } return out; };
const loader = () => (document.body.kids || [])[0];
const some = c => all(loader() || new El()).filter(e => String(e.className || '').split(' ').includes(c));
const text = c => some(c).map(e => e.textContent).join('|');
const opened = () => some('nx-load-s').filter(e => !String(e.className).includes('wait')).map(e => e.dataset.layer);
const settle = () => new Promise(r => setImmediate(r));
const run = async (n = 1, ms = 1000 / 12) => { for (let i = 0; i < n; i++) { NOW += ms; for (const t of [...TIMERS.values()]) if (t.ms < 200) t.f(); await settle(); } };
const beats = () => [...TIMERS.values()].filter(t => t.ms < 200).length;
const listening = () => ['click', 'keydown', 'wheel', 'touchmove', 'scroll', 'resize'].reduce((n, k) => n + (EV[k] || []).length, 0);
const boot = async () => { use('next-loading.js'); await fire('DOMContentLoaded'); for (let i = 0; i < 6; i++) await settle(); };
const out = v => process.stdout.write(JSON.stringify(v) + String.fromCharCode(10), () => process.exit(0));
"""


def node(steps, before=""):
    prog = STUB + MORE + "\nuse('next-core.js', 'next-pile.js', 'next-stack.js');\n(async () => {" + SETUP + before + steps + "})().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_no_made_up_name_before_the_answer():
    names, says = node("""ANSWERS.health = ANSWERS.layers = ANSWERS.issues = () => new Promise(() => {}); use('next-loading.js'); fire('DOMContentLoaded');
      await run(6); out([some('nx-load-n').length, text('nx-load-h')]);""")
    assert names == 0 and says == "Asking the node", (names, says)


def test_opens_from_the_ground_up_and_only_what_arrived():
    order, early, names, waiting = node("""
      let come; LAYERS = [ONE('sky'), ONE('satellite', { drawing: { kind: 'outlines', href: '/layers/satellite/shape' } }), ONE('soil')]; node();
      ANSWERS['layers/satellite/shape'] = () => new Promise(r => { come = r; });
      stack(); await boot(); const seen = [];
      for (let i = 0; i < 40; i++) { await run(1); const now = opened(); if (now.length !== (seen[seen.length - 1] || []).length) seen.push(now); }
      const early = opened(), waiting = some('nx-load-s').length;
      out([seen[0], early, some('nx-load-n').map(e => e.textContent), waiting]);""")
    assert order == ["soil"] and early == ["soil", "sky"] and waiting == 3, (order, early, waiting)
    assert names == ["SOIL", "SATELLITE", "SKY"], names


def test_eight_characters_on_every_sheet_before_any_script():
    sheets = [s for part in _first.tree[2] for s in part[2] if s[0] == "nx-load-s wait"]
    assert len(sheets) == 7 and all(re.fullmatch("[0-9a-f]{8}", s[3]) for s in sheets), [s[3] for s in sheets]
    css = (STATIC / "next-loading.css").read_text()
    assert re.search(r"(?m)^\.first \.nx-load-s i \{[^}]*animation: nx-load-fall", css), "the characters of the first drawing do not move"


def test_a_sheet_is_down_before_the_next_character_starts_over_it():
    css = (STATIC / "next-loading.css").read_text()
    climbs = re.findall(r"(?m)^@keyframes nx-load-climb-[a-g] .*", css)
    assert len(climbs) == 7
    for line in climbs:                                                     # a sheet climbs in 1500 ms, a character starts at 1000
        at = [float(p) * 15 for p in re.findall(r"([\d.]+)% \{", line)]
        assert any(999.99 < ms <= 1000 for ms in at) and not any(1000 < ms < 1001 for ms in at), at


def test_characters_come_to_a_layer_with_a_figure_and_go_when_its_drawing_is_there():
    seen, left = node("""
      LAYERS = [ONE('sky'), ONE('heat', { figure: null }), ONE('satellite', { drawing: { kind: 'outlines', href: '/layers/satellite/shape' } }), ONE('soil')]; node();
      ANSWERS['layers/satellite/shape'] = () => new Promise(() => {});      // the node never answers for this one
      stack(); await boot(); const seen = {};
      for (let i = 0; i < 150 && loader(); i++) { await run(1); for (const e of some('nx-load-s')) { const k = e.dataset.layer; if (!k) continue;
        const lit = e.querySelectorAll('i').filter(c => Number(c.style.opacity) === 1).length, open = !e.className.includes('wait'), s = seen[k] = seen[k] || { lit: 0, before: 0, open: false, after: 8 };
        s.lit = Math.max(s.lit, i < 6 ? 0 : lit); if (!open) s.before = Math.max(s.before, i < 6 ? 0 : lit); else { s.open = true; s.after = e.querySelectorAll('i').length; } } }
      out([seen, !!loader()]);""")
    assert not left, seen
    for key in ("soil", "sky"):
        assert seen[key] == {"lit": 8, "before": 8, "open": True, "after": 0}, (key, seen[key])
    assert seen["satellite"]["lit"] == 0 and not seen["satellite"]["open"], seen["satellite"]
    assert seen["heat"]["lit"] == 0, seen["heat"]


def test_holds_for_the_token_then_leaves_nothing():
    own = node("document.hidden = true; await boot(); out(listening());")      # what the bar listens to, with no drawing
    here_2900, here_late, ticks, listeners, marks = node("""stack(); await boot(); await run(34, 1000 / 12);
      const a = !!loader(); await run(60); out([a, !!loader(), beats(), listening(), document.getElementById('nx-stack').kids || []]);""")
    assert here_2900 and not here_late, (here_2900, here_late)
    assert ticks == 0 and listeners == own and marks == [], (ticks, listeners, own, marks)


def test_reduced_motion_has_no_hold():
    still_there, moved = node("""HOLD = '0s'; stack(); await boot(); await run(1); out([!!loader(), beats()]);""")
    assert not still_there and moved == 0, (still_there, moved)


def test_press_and_key_end_it():
    for name in ("click", "keydown", "wheel", "touchmove", "scroll", "resize", "hashchange"):
        there, after, ticks = node(f"""stack(); await boot(); await run(3); const a = !!loader(); await fire('{name}', {{ preventDefault() {{}} }});
          out([a, !!loader(), beats()]);""")
        assert there and not after and ticks == 0, (name, there, after, ticks)


def test_hidden_tab_ends_it_and_a_hidden_tab_never_starts_it():
    there, ticks = node("""stack(); await boot(); await run(2); document.hidden = true; await fire('visibilitychange'); out([!!loader(), beats()]);""")
    assert not there and ticks == 0
    assert node("""document.hidden = true; await boot(); out(!!loader());""") is False


def test_a_failure_ends_it_at_once():
    for bad in ("401", "503", "'down'"):
        there, ticks = node(f"""ANSWERS.layers = {bad}; ANSWERS.issues = {bad}; stack(); await boot(); await run(1); out([!!loader(), beats()]);""")
        assert not there and ticks == 0, (bad, there, ticks)


def test_a_recording_never_starts_it():
    assert node("""location.search = '?layout=next&fixture=night'; use('next-loading.js'); out(!!loader());""") is False


def test_a_poll_does_not_play_it():
    there, ticks = node("""stack(); await boot(); await fire('keydown', {}); await NX.load(); await run(2); out([!!loader(), beats()]);""")
    assert not there and ticks == 0


def test_a_token_typed_on_a_shut_page_plays_it_once_more():
    first, again = node("""ANSWERS.layers = ANSWERS.issues = 401; stack(); await boot(); await run(1); const a = !!loader();
      node(); document.getElementById('nx-admin').value = 'a-made-up-word'; await fire.call(null, 'x');
      for (const f of document.getElementById('nx-unlock').on.submit) f({ preventDefault() {} });
      out([a, !!loader()]);""")
    assert not first and again


def test_slow_node_is_said_at_five_and_eight_seconds():
    five, eight, said, ticks = node("""ANSWERS.health = ANSWERS.layers = ANSWERS.issues = () => new Promise(() => {});
      use('next-loading.js'); fire('DOMContentLoaded'); await run(1, 4900); const none = text('nx-load-p'); await run(1, 200); const five = text('nx-load-p');
      await run(1, 3100); out([none + '/' + five, text('nx-load-p'), document.getElementById('nx-say').textContent, !!loader()]);""")
    assert five == "/Still asking the node.", five
    assert eight == "The node is slow to answer. This page goes on asking." and said == eight and ticks, (eight, said)


def test_the_waiting_line_goes_once_the_node_has_answered():
    for late, line in ((5100, "Still asking the node."), (8100, "The node is slow to answer. This page goes on asking.")):
        before, named, after, said = node(f"""const held = {{ ...ANSWERS }}, go = []; for (const k of ['health', 'layers', 'issues']) ANSWERS[k] = () => new Promise(r => go.push(() => r(held[k])));
          stack(); use('next-loading.js'); fire('DOMContentLoaded'); await run(1, {late}); const before = text('nx-load-p');
          go.forEach(f => f()); for (let i = 0; i < 6; i++) await settle(); await run(1);
          const said = document.getElementById('nx-say').textContent, after = []; let named = 0;
          for (let i = 0; i < 150 && loader(); i++) {{ named = Math.max(named, some('nx-load-n').length); after.push(text('nx-load-p')); await run(1); }}
          out([before, named, [...new Set(after)], said]);""")
        assert before == line and named == 12, (before, named)
        assert after == [""], after
        assert said and said != line, said      # the page's own sentence, which the drawing leaves alone


def test_one_layer_and_none():
    for layers, count in (("[ONE('soil')]", 1), ("[]", 0)):
        n, gone = node(f"""LAYERS = {layers}; node(); stack(); await boot(); await run(2); const n = some('nx-load-s').length; await run(80); out([n, !loader()]);""")
        assert n == count and gone, (layers, n, gone)


def test_a_name_is_escaped():
    html = node("""LAYERS = [ONE('x', { name: { en: '<b>bold</b>' } })]; node(); stack(); await boot(); await run(2);
      out(some('nx-load-n').map(e => [e.textContent, e.innerHTML]));""")
    assert [[t.lower(), h] for t, h in html] == [["<b>bold</b>", ""]], html


def test_the_drawing_is_hidden_from_a_reader_and_takes_no_focus():
    _, focus = node("""stack(); await boot(); await run(2); out([0, all(loader()).filter(e => e.focused).length]);""")
    assert '<div class="nx-load first" id="nx-load" aria-hidden="true">' in (STATIC / "next.html").read_text() and focus == 0


def test_no_satellite_picture():
    html = node("""LAYERS = [ONE('satellite', { drawing: { kind: 'picture', href: '/layers/satellite/frame' } })]; node();
      NXStack.face = () => '<g><clipPath id="nx-own"><path d="M0 0"/></clipPath><image href="blob:x" width="1"/><path class="nx-cells"/></g>';
      stack(); await boot(); await run(20); out(some('nx-load-s').map(e => e.innerHTML).join(''));""")
    assert "nx-cells" in html and "<image" not in html and "clipPath" not in html, html


# The page's own pile, laid out on Now: a sheet, a name and a card for each layer. Then the node goes quiet.
QUIET = """
const PAGE = s => { const R = (left, top, width, height) => ({ left, top, width, height });
  const plates = LAYERS.map((l, i) => { const svg = new El(); svg.rect = R(60, 320 + i * 40, 300, 110); const e = new El(); e.dataset.layer = l.key; e.closest = () => svg; return e; });
  const keys = LAYERS.map((l, i) => { const n = new El(); n.rect = R(430, 326 + i * 40, 90, 16); const e = new El(); e.dataset.layer = l.key; e.rect = R(420, 320 + i * 40, 260, 36); e.querySelector = () => n; return e; });
  s.querySelectorAll = q => (q.startsWith('.nx-plate') ? plates : q.startsWith('button') ? keys : []); return s; };
const $id = id => document.getElementById(id), key = () => $id('nx-again');
const press = async () => { let stopped = 0; for (const f of key().on.click || []) f({ stopPropagation() { stopped++; }, preventDefault() {} }); await settle(); return stopped; };
const down = () => { ANSWERS.layers = ANSWERS.issues = 'down'; };
let NEVER = () => { ANSWERS.health = ANSWERS.layers = ANSWERS.issues = () => new Promise(() => {}); };
/* the page is up, its pile is drawn, and the node has stopped answering */
const quiet = async () => { PAGE(stack()); await boot(); await fire('keydown', {}); down(); await NX.load(); for (let i = 0; i < 6; i++) await settle(); };
const at = e => (e.style.transform || '').match(/-?[\\d.]+/g).map(Number);
const bare = () => some('nx-load-s').filter(e => String(e.className).includes('wait')).length;
"""


def test_the_key_to_ask_again_shows_only_when_the_node_is_silent():
    got = node(QUIET + """PAGE(stack()); await boot(); await fire('keydown', {}); const a = key().hidden; down(); await NX.load(); const b = key().hidden;
      node(); ANSWERS.layers = 401; await NX.load(); const c = key().hidden; ANSWERS.layers = 503; await NX.load(); out([a, b, c, key().hidden]);""")
    assert got == [True, False, True, True], got
    html = (STATIC / "next.html").read_text()
    assert re.search(r'id="nx-say"[^>]*>[^<]*</p>\s*<button id="nx-again" class="nx-tool" type="button" hidden>Ask the node again</button>', html)
    assert "#nx-again[hidden]" in (STATIC / "next.css").read_text()


def test_a_press_asks_at_once_and_waits_until_it_is_answered():
    got = node(QUIET + """await quiet(); CALLS.length = 0; NEVER(); const stopped = await press(); const n = asked('layers');
      await press(); out([stopped, n, asked('layers'), key().attrs['aria-disabled']]);""")
    assert got == [1, 1, 1, "true"], got


def test_the_network_coming_back_counts_only_on_a_silent_page():
    got = node(QUIET + """PAGE(stack()); await boot(); await fire('keydown', {}); CALLS.length = 0; await fire('online'); await settle();
      const a = [asked('layers'), !!loader()]; down(); await NX.load(); CALLS.length = 0; NEVER(); await fire('online'); await settle();
      out([a, [asked('layers'), !!loader()]]);""")
    assert got == [[0, False], [1, True]], got


def test_the_pages_pile_steps_out_to_the_middle_and_empties_from_the_sky():
    got = node(QUIET + """await quiet(); NEVER(); await press();
      const n = some('nx-load-s').length, where = () => at(some('nx-load-s')[0]), start = where(), a = bare(), veil = () => some('nx-load-back')[0].style.opacity, clip = veil(), deep = [];
      const steps = [], beat = [...TIMERS.values()].filter(t => t.ms === 60).length;
      for (let i = 0; i < 5; i++) { await run(1, 60); deep.push(Number(veil() === '' ? 1 : veil())); steps.push([bare(), some('nx-load-q').filter(e => !String(e.className).includes('got')).length, where()]); }
      const white = some('nx-load-n').filter(e => String(e.className).includes('got')).length;
      out([n, start, a, clip, beat, steps, white, deep, [...TIMERS.values()].filter(t => t.ms === 60).length, bare()]);""")
    n, start, a, clip, beat, steps, white, clip2, left, waiting = got
    assert n == 12 and start == [60, 760] and a == 0 and clip == 0 and beat == 1, got[:5]
    assert [s[0] for s in steps] == [3, 6, 9, 12, 12] and [s[1] for s in steps] == [3, 6, 9, 12, 12], steps
    assert steps[-1][2] != start and white == 12 and clip2 == sorted(clip2) and clip2[-1] == 1 and left == 0 and waiting == 12, got[5:]


def test_a_tall_pile_is_emptied_by_the_time_it_arrives():
    got = node(QUIET + """await quiet(); const lot = NX.data.layers.layers; for (let i = lot.length; i < 26; i++) lot.push({ ...lot[0], key: 'more' + i });
      NEVER(); await press(); for (let i = 0; i < 5; i++) await run(1, 60); out([some('nx-load-s').length, bare()]);""")
    assert got == [26, 26], got


def test_the_answer_after_stepping_out_fills_the_pile_again_and_the_hold_counts_from_the_press():
    got = node(QUIET + """await quiet(); node(); await press(); for (let i = 0; i < 5; i++) await run(1, 60);
      await run(30); const a = [!!loader(), bare()]; await run(35); out([a, !!loader(), beats(), key().hidden, document.getElementById('nx-head').focused || 0]);""")
    assert got[0][0] and got[0][1] == 0 and got[1:] == [False, 0, True, 0], got


def test_a_node_that_stays_silent_leaves_the_page_as_it_was():
    got = node(QUIET + """await quiet(); document.activeElement = key(); down(); await press(); for (let i = 0; i < 8; i++) await run(1, 60);
      for (let i = 0; i < 4; i++) await settle(); out([!!loader(), beats(), key().hidden, key().focused || 0, key().attrs['aria-disabled'] || '']);""")
    assert got == [False, 0, False, 1, ""], got


def test_focus_goes_to_the_heading_when_the_key_is_gone():
    got = node(QUIET + """await quiet(); document.activeElement = key(); node(); await press(); await run(70);
      out([!!loader(), key().focused || 0, document.getElementById('nx-head').focused || 0]);""")
    assert got == [False, 0, 1], got


def test_a_press_or_a_key_ends_it_at_any_step():
    for steps in (0, 1, 3, 5, 7):
        got = node(QUIET + f"""await quiet(); NEVER(); await press(); for (let i = 0; i < {steps}; i++) await run(1, 60);
          await fire('keydown', {{}}); out([!!loader(), beats(), [...TIMERS.values()].filter(t => t.ms === 60).length]);""")
        assert got == [False, 0, 0], (steps, got)


def test_no_stepping_where_the_pile_cannot_be_seen():
    for how in ("stack().rect = { left: 0, top: 0, width: 0, height: 0 };", "stack().rect = { left: 40, top: -20, width: 700, height: 900 };",
                "stack().rect = { left: 40, top: 700, width: 700, height: 900 };", "HOLD = '0s';", "$id('nx-now').hidden = true;"):
        got = node(QUIET + f"""await quiet(); {how} if ('{how[:4]}' !== 'stac') PAGE(document.getElementById('nx-stack'));
          let moved = 0; globalThis.scrollTo = () => {{ moved++; }}; scrollY = 500; NEVER(); await press(); const b = [...TIMERS.values()].filter(t => t.ms === 60).length;
          out([!!loader(), some('nx-load-s').length, b, moved]);""")
        assert got == [True, 7, 0, 0 if "nx-now" in how else 1], (how, got)


def test_its_own_scroll_to_the_top_does_not_end_it():
    got = node(QUIET + """await quiet(); NEVER(); globalThis.scrollTo = () => { scrollY = 0; }; scrollY = 80; await press();
      for (let i = 0; i < 5; i++) await run(1, 60); await fire('scroll'); const a = !!loader(); scrollY = 40; await fire('scroll'); out([a, !!loader()]);""")
    assert got == [True, False], got


# A small pile's host, and a clock for the wait before it appears.
SMALL = """
const WAITS = new Map(); let WID = 0;
globalThis.setTimeout = (f, ms) => { WAITS.set(++WID, { f, ms }); return WID; }; globalThis.clearTimeout = id => { WAITS.delete(id); };
const due = () => { for (const [id, w] of [...WAITS]) { WAITS.delete(id); w.f(); } };
let STILL = false; globalThis.matchMedia = q => ({ matches: STILL && q.includes('reduced-motion'), addEventListener() {} });
const host = () => { const e = new El(); e.g = []; e.querySelectorAll = () => { if (!e.g.length) e.g = (e.innerHTML.match(/<g class="nx-pile-s/g) || []).map(() => new El()); return e.g; }; return e; };
const up = e => e.g.findIndex(g => g.classList.contains('on'));
"""


def test_the_three_small_piles():
    got = node(SMALL + """NX.data.layers = { layers: LAYERS };
      out(['box', 'one', 'key'].map(kind => { const e = host(); NXPile.small(e, kind, 'air'); const before = e.innerHTML; const waits = [...WAITS.values()].map(w => w.ms);
        due(); return [before, waits, e.innerHTML]; }));""")
    for (before, waits, html), wide, sheets, shut, opened in zip(got, (210, 170, 28), (["ground", "water", "land", "built", "satellite"], ["ground", "air"], ["ground", "water", "heat", "sky"]), (14, 14, 26), ([100, 34, 0], [100, 34, 0], [90, 30, 0])):
        assert before == "" and waits[-1] == 400, (before, waits)
        assert re.findall(r'data-layer="(\w+)"', html) == sheets, html[:300]
        n = len(sheets)

        def lift(f):
            y = [0]
            for i in range(n - 1):
                d = abs(i - f)
                k = int(d)
                a, b = (opened[k] if k < 3 else 0), (opened[k + 1] if k + 1 < 3 else 0)
                y.append(y[-1] + shut + a + (b - a) * (d - k))
            return y
        h = max(lift(i / 3)[-1] for i in range(n * 3)) + 2 * 66.5 + 4
        box = [float(v) for v in re.search(r'viewBox="([^"]+)"', html).group(1).split()]
        assert f'width="{wide}"' in html and 'aria-hidden="true"' in html, html[:200]
        assert box[0] == -175 and box[2] == 350 and abs(box[3] - h) < 0.2 and abs(box[1] + (h - 66.5 - 2)) < 0.2, (box, h)
        assert html.count("<text") == 0 and ("nx-mid" in html) == (wide != 28), html[:400]


def test_a_sheet_with_no_drawing_is_an_outline():
    html = node(SMALL + """NX.data.layers = null; const e = host(); NXPile.small(e, 'box'); due(); out(e.innerHTML);""")
    assert html.count('class="nx-pile-s wait"') == 5 and "nx-mid" not in html, html[:300]


def test_the_small_opening_climbs_to_the_sky_and_down():
    seen, shift = node(SMALL + """const e = host(); NXPile.small(e, 'key'); due(); const seen = [up(e)];
      for (let i = 0; i < 20; i++) { await run(1); if (up(e) !== seen[seen.length - 1]) seen.push(up(e)); }
      out([seen, e.g.map(g => g.attrs.transform)]);""")
    assert seen[:8] == [0, 1, 2, 3, 2, 1, 0, 1], seen
    assert shift[0] == "translate(0 0.0)" and all(t.startswith("translate(0 -") for t in shift[1:]), shift


def test_with_less_motion_the_small_pile_stands():
    there, ticks, on = node(SMALL + """STILL = true; const e = host(); NXPile.small(e, 'box'); due(); out([e.innerHTML.length > 0, beats(), up(e)]);""")
    assert there and ticks == 0 and on == -1


def test_no_timer_outlives_a_small_pile():
    got = node(SMALL + """const out_ = [], base = (EV.visibilitychange || []).length, heard = () => (EV.visibilitychange || []).length - base;
      let e = host(), stop = NXPile.small(e, 'key'); stop(); out_.push([WAITS.size, beats()]);
      e = host(); stop = NXPile.small(e, 'key'); due(); stop(); out_.push([beats(), heard()]);
      e = host(); NXPile.small(e, 'key'); due(); e.isConnected = false; await run(1); out_.push([beats(), heard()]);
      e = host(); e.isConnected = false; NXPile.small(e, 'key'); due(); out_.push([e.innerHTML, beats()]);
      e = host(); stop = NXPile.small(e, 'key'); due(); document.hidden = true; await fire('visibilitychange'); out_.push([beats(), WAITS.size]);
      document.hidden = false; await fire('visibilitychange'); out_.push([beats(), WAITS.size]); stop(); out(out_);""")
    assert got == [[0, 0], [0, 0], [0, 0], ["", 0], [0, 0], [1, 0]], got


def test_each_waiting_sentence_has_its_small_pile():
    read = lambda name: (STATIC / name).read_text()
    for name, sentence in (("next-data.js", "Asking the node for its week."), ("next-data.js", "Asking the node for its latest readings."), ("next-data.js", "Asking the node for its models."),
                           ("next-notes.js", "Asking the node."), ("next-map.js", "Asking the node."),
                           ("report.js", "The node is writing the report."), ("report.html", "The node is writing the report.")):
        assert re.search(r'<nx-pile data-v="key"></nx-pile>[^\n]{0,40}' + re.escape(sentence) + r'|' + re.escape(sentence) + r'[\s\S]{0,400}<nx-pile data-v="key">', read(name)), (name, sentence)
    assert '<nx-pile data-v="key"></nx-pile>…' in read("next-core.js")
    assert '<nx-pile data-v="box">' in read("next-map.js") and '<nx-pile data-v="box">' in read("next-place.js")
    assert "NXLoad" not in read("next-pile.js") and "small: NXPile.small" in read("next-loading.js")


def test_served_and_linked():
    page = (STATIC / "next.html").read_text()
    main = (ROOT / "app" / "main.py").read_text()
    ui = (ROOT / "tools" / "check_ui.py").read_text()
    for name in ("next-loading.js", "next-loading.css"):
        assert f"static/{name}" in page and f'"{name}":' in main and name.split(".")[0] in ui, name
    report = (STATIC / "report.html").read_text()
    for html in (page, report):
        assert "static/next-pile.js" in html
    assert page.index("static/next-pile.js") < page.index("static/next-loading.js")
    assert '"next-pile.js":' in main and ui.count('"next-pile.js"') == 2
    code = (STATIC / "next-loading.js").read_text()
    assert "3000" not in code and "--motion-asking-hold" in code


if __name__ == "__main__":
    failed = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print("ok  ", name)
            except Exception as e:      # noqa: BLE001
                failed += 1
                print("FAIL", name, str(e)[:300])
    sys.exit(1 if failed else 0)
