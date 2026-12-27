#!/usr/bin/env python3
"""The loading drawing on the new page: it opens a layer only when the node's answer for it is in, holds for the theme's
time, ends on a press or on a failure, never plays for a poll, and leaves nothing behind."""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STATIC = ROOT / "app" / "static"
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

# The stub has no tree, no clock and no layout: enough of each is added for the drawing.
MORE = """
let NOW = 1000; Date.now = () => NOW;
let HOLD = '3s'; globalThis.getComputedStyle = () => ({ getPropertyValue: n => (n === '--motion-asking-hold' ? HOLD : '') });
globalThis.innerWidth = 1280; globalThis.innerHeight = 800; globalThis.CSS = { escape: s => s };
const BOX = { left: 0, top: 0, width: 0, height: 0 };
Object.assign(El.prototype, { append(...c) { for (const e of c) { e.parent = this; (this.kids = this.kids || []).push(e); } },
  remove() { if (this.parent) this.parent.kids = this.parent.kids.filter(e => e !== this); this.parent = null; },
  getBoundingClientRect() { return this.rect || BOX; } });
Object.defineProperty(El.prototype, 'style', { get() { return this.css || (this.css = { setProperty(k, v) { this[k] = v; } }); } });
document.body = new El(); document.createElement = () => new El();
globalThis.addEventListener = (n, f, o) => { (EV[n] = EV[n] || []).push(f); if (o && o.signal) o.signal.addEventListener('abort', () => { EV[n] = EV[n].filter(g => g !== f); }); };
document.addEventListener = globalThis.addEventListener;
"""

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
const boot = async () => { const before = listening(); use('next-loading.js'); await fire('DOMContentLoaded'); for (let i = 0; i < 6; i++) await settle(); return before; };
const out = v => process.stdout.write(JSON.stringify(v) + String.fromCharCode(10), () => process.exit(0));
"""


def node(steps, before=""):
    prog = STUB + MORE + "\nuse('next-core.js', 'next-stack.js');\n(async () => {" + SETUP + before + steps + "})().catch(e => { console.error(e); process.exit(1); });"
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


def test_holds_for_the_token_then_leaves_nothing():
    here_2900, here_late, ticks, listeners, before, marks = node("""stack(); const before = await boot(); await run(34, 1000 / 12);
      const a = !!loader(); await run(60); out([a, !!loader(), beats(), listening(), before, document.getElementById('nx-stack').kids || []]);""")
    assert here_2900 and not here_late, (here_2900, here_late)
    assert ticks == 0 and listeners == before and marks == [], (ticks, listeners, before, marks)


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
    assert eight == "The node did not answer. This page asks it again by itself." and said == eight and ticks, (eight, said)


def test_one_layer_and_none():
    for layers, count in (("[ONE('soil')]", 1), ("[]", 0)):
        n, gone = node(f"""LAYERS = {layers}; node(); stack(); await boot(); await run(2); const n = some('nx-load-s').length; await run(80); out([n, !loader()]);""")
        assert n == count and gone, (layers, n, gone)


def test_a_name_is_escaped():
    html = node("""LAYERS = [ONE('x', { name: { en: '<b>bold</b>' } })]; node(); stack(); await boot(); await run(2);
      out(some('nx-load-n').map(e => [e.textContent, e.innerHTML]));""")
    assert [[t.lower(), h] for t, h in html] == [["<b>bold</b>", ""]], html


def test_the_drawing_is_hidden_from_a_reader_and_takes_no_focus():
    hidden, focus = node("""stack(); await boot(); await run(2); out([loader().attrs['aria-hidden'], all(loader()).filter(e => e.focused).length]);""")
    assert hidden == "true" and focus == 0


def test_no_satellite_picture():
    html = node("""LAYERS = [ONE('satellite', { drawing: { kind: 'picture', href: '/layers/satellite/frame' } })]; node();
      NXStack.face = () => '<g><clipPath id="nx-own"><path d="M0 0"/></clipPath><image href="blob:x" width="1"/><path class="nx-cells"/></g>';
      stack(); await boot(); await run(20); out(some('nx-load-s').map(e => e.innerHTML).join(''));""")
    assert "nx-cells" in html and "<image" not in html and "clipPath" not in html, html


def test_served_and_linked():
    page = (STATIC / "next.html").read_text()
    main = (ROOT / "app" / "main.py").read_text()
    ui = (ROOT / "tools" / "check_ui.py").read_text()
    for name in ("next-loading.js", "next-loading.css"):
        assert f"static/{name}" in page and f'"{name}":' in main and name.split(".")[0] in ui, name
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
