#!/usr/bin/env python3
"""The Data door of the page at /?layout=next: the week and its two ways of reading an hour, the five petals, the words
of an alert, the forecast's sentences, an empty ledger, and coming back from "if they all went quiet"."""
import json
import os
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STUB = (ROOT / "tests" / "nx_stub.js").read_text()

# A made-up node over open ocean: two hours of nothing in the yard, one station, one model.
SETUP = """
const HOURS = 48, buckets = Array.from({length: HOURS}, (_, i) => new Date(Date.parse('2026-10-04T12:00:00Z') + i * 36e5).toISOString());
const yard = buckets.map((_, i) => (i >= 5 && i <= 7 ? null : 10 + (i % 6))), room = buckets.map((_, i) => 8 + (i % 4));
const AS_OF = buckets[HOURS - 1];
const layer = (key, more = {}) => ({key, name: {en: 'Layer ' + key}, issue: null, colour: 'air', state: 'live', figure: null, licence: {name: 'CC BY 4.0'},
  time: {at: AS_OF, status: 'on_time', this_hour: true, beat: 'PT1H', word: {en: 'this hour'}},
  usable: {word: 'usable', dated: true, on_time: true, free: true, whole: true, agrees: true}, ...more});
ANSWERS = {health: {node: 'Test node', locale: 'en', tz: 'UTC'}, layers: {as_of: AS_OF, kind: 'home', layers: [layer('air', {issue: 'air'})]},
  issues: {issues: {air: {name: {en: 'Air'}, unit: 'µg/m³', dp: 0}}, metrics: {pm25: {unit: 'µg/m³', dp: 1, issue: 'air', label: 'PM2.5'}}, labels: {en: {room: 'house', yard: 'street', ring: 'ring'}},
    stations: [{sensor_id: 's1', name: 'Kit (Ocean Air)', local: true, km: 0, read: {pm25: {value: 9}}, attribution: 'Ocean Air'}], stations_silent: {stations: []}},
  alerts: [], actions: [], rho: {window_days: 30, alerts_act: 0, acted: 0}, effect: {days: 365, window_hours: 48, rules: []}, observations: [],
  'issues/days': {buckets, issues: {air: {series: {yard, room}, line: {value: 13}}}},
  series: {buckets: [AS_OF], outdoor: [12.5], indoor: [null], model: [null]}, predict: 404};
STORE.planetai_admin = 'x';
const wake = async () => { HISTORY[0] = '#data'; await fire('DOMContentLoaded'); await settle(); };
const settle = async () => { for (let i = 0; i < 40; i++) await null; };
const html = k => document.getElementById('nx-data-in-' + k).innerHTML;
const text = id => document.getElementById(id).textContent;
const send = async (kind, pick, more = {}) => { for (const f of document.getElementById('nx-data').on[kind] || []) await f({target: {closest: pick}, ...more}); await settle(); };
const press = (name, value, extra = {}) => send('click', sel => (sel.includes(`[data-${name}]`) ? {dataset: {[name]: value}, ...extra} : null));
const out = v => console.log(JSON.stringify(v));
"""


def node(steps):
    prog = STUB + "\nuse('next-core.js', 'next-stack.js', 'next-data.js');\n(async () => {" + SETUP + steps + "})().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_hour_is_the_same_under_the_finger_and_under_the_arrow_key():
    keys, finger, hole = node("""await wake();
      await send('input', s => (s === '[data-week]' ? {dataset: {week: 'air'}, value: 6} : null)); const keys = text('nx-data-out-air');
      await send('input', s => (s === '[data-week]' ? {dataset: {week: 'air'}, value: 0} : null));
      const plot = {dataset: {plot: 'air'}, getBoundingClientRect: () => ({left: 0, width: 1130})};
      await send('pointermove', s => (s === '[data-plot]' ? plot : null), {clientX: 190 + (1124 - 190) * 6 / 47});
      out([keys, text('nx-data-out-air'), html('week')]);""")
    assert keys == finger and "street no reading" in keys and "house" in keys, (keys, finger)
    assert hole.count('class="nx-d-gap" cx') >= 3 and hole.count('class="nx-d-ridge"') == 3, "a hole is not drawn across"


def test_the_petals_are_the_verdict_of_the_same_answer():
    page = node("""const all = [];
      for (let n = 0; n < 16; n++) { const [on_time, free, whole, agrees] = [8, 4, 2, 1].map(b => !!(n & b));
        const word = on_time && free && (whole || agrees) ? 'usable' : 'with_care';
        all.push(layer('L' + n, {usable: {word, dated: true, on_time, free, whole, agrees}})); }
      ANSWERS.layers.layers = all; await wake(); out(html('use'));""")
    groups = {w: body for w, body in re.findall(r'data-word="(\w+)">(.*?)</section>', page, re.S)}
    for n in range(16):
        on_time, free, whole, agrees = (bool(n & b) for b in (8, 4, 2, 1))
        word = "usable" if on_time and free and (whole or agrees) else "with_care"
        card = re.search(rf'data-layer="L{n}">.*?</summary>', groups[word], re.S)
        assert card, (n, word)
        drawn = dict(re.findall(r'data-q="(\w+)" data-v="(\w+)"', card[0]))
        want = {"dated": True, "on_time": on_time, "whole": whole, "agrees": agrees, "free": free}
        assert drawn == {k: "yes" if v else "no" for k, v in want.items()}, (n, drawn)


def test_an_alerts_words_and_the_households_note_are_shown_as_text():
    page = node("""ANSWERS.alerts = [{id: 1, ts: AS_OF, rule_id: 'air/<b>_rule', level: 'warn', text: '<b>loud</b> air', buttons: []}];
      ANSWERS.actions = [{alert_id: 1, ts: AS_OF, stage: 'acted', note: '<b>shut</b> the window'}];
      await wake(); await press('rule', 'air/<b>_rule'); out(html('ledger'));""")
    assert "&lt;b&gt;loud&lt;/b&gt; air" in page and "&lt;b&gt;shut&lt;/b&gt; the window" in page
    assert "<b>loud" not in page and "<b>shut" not in page and "<b> rule" not in page


def test_a_screen_that_only_reads_sees_no_alert():
    page = node("""delete STORE.planetai_admin; ANSWERS.alerts = [{id: 1, ts: AS_OF, rule_id: 'a/b', text: 'a secret'}]; await wake(); out(html('ledger'));""")
    assert "secret" not in page and "nx-d-month" not in page and "unlock" in page


def test_every_state_of_the_forecast_says_one_sentence():
    said = {"off": "No forecasting model is set", "no-answer": "did not answer", "no-model": "model is loaded",
            "young": "too few readings", "ok": "forecasts this node"}
    for state, words in said.items():
        page = node(f"""ANSWERS.predict = {{state: '{state}', model: {{name: 'M1'}}, rows: []}}; await wake(); out(html('age'));""")
        assert [w for w in said.values() if w in page] == [words], (state, page)
    page = node("await wake(); out(html('age'));")
    assert "runs no forecast" in page


def test_no_alerts_says_so_and_draws_an_empty_calendar():
    page = node("await wake(); out(html('ledger'));")
    assert "raised no alert yet" in page and "nx-d-month" in page
    days = re.findall(r'class="nx-d-cal" data-n="(\d+)"', page)
    assert len(days) >= 28 and set(days) == {"0"}, days


def test_back_from_went_quiet_puts_the_page_as_it_was():
    before, during, after, asked_for = node("""const awake = ANSWERS.layers;
      const asleep = {as_of: '2026-10-07T11:00:00Z', kind: 'home', layers: [layer('air', {time: {at: AS_OF, status: 'due', this_hour: false, beat: 'PT1H'}})]};
      ANSWERS.layers = () => (CALLS[CALLS.length - 1][2].includes('quiet=') ? asleep : awake);
      await wake(); const before = html('now'); await press('quiet', 'P1D'); const during = html('now'); await press('quiet', '');
      out([before, during, html('now'), CALLS.filter(c => c[2].includes('quiet=')).map(c => c[2])]);""")
    assert asked_for == ["/layers?quiet=P1D"], asked_for
    assert "1 is due again" in during and "0 are due again" in before and after == before


def test_a_node_with_nothing_says_what_is_missing_and_draws_no_empty_frame():
    pages = node("""ANSWERS.issues = {issues: {}, metrics: {}, stations: [], stations_silent: {stations: []}};
      ANSWERS.layers = {as_of: AS_OF, kind: 'home', layers: []}; ANSWERS['issues/days'] = {buckets, issues: {}};
      await wake(); out(['read', 'week', 'who', 'age', 'use', 'now'].map(html));""")
    for page in pages:
        assert "<svg" not in page and "<p" in page, page


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
