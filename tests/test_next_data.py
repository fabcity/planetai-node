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
    prog = STUB + "\nuse('next-core.js', 'next-stack.js', 'next-packs.js', 'next-data.js');\n(async () => {" + SETUP + steps + "})().catch(e => { console.error(e); process.exit(1); });"
    r = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert r.returncode == 0, r.stderr[-1500:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_the_hour_is_the_same_under_the_finger_and_under_the_arrow_key():
    keys, finger, hole = node("""await wake();
      await send('input', s => (s === '[data-week]' ? {dataset: {week: 'air'}, value: 6} : null)); const keys = text('nx-data-out-air');
      await send('input', s => (s === '[data-week]' ? {dataset: {week: 'air'}, value: 0} : null));
      const plot = {dataset: {plot: 'air'}, getBoundingClientRect: () => ({left: 0, width: 1130})};
      await send('pointermove', s => (s === '[data-plot]' ? plot : null), {clientX: 236 + (1100 - 236) * 6 / 47});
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


def test_a_count_of_member_alerts_never_contradicts_an_empty_ledger():
    led = [node(f"""ANSWERS.layers.kind = 'community'; ANSWERS.rho = {{window_days: 30, alerts_act: 276, acted: 27{more}}}; await wake(); out(html('ledger'));""")
           for more in (", counts: ['members']", "")]
    for page in led:                                   # with `counts` said, and from a node that does not say it yet
        assert "Of 276 alerts that asked for something on the member nodes in the last 30 days, 27 were acted on." in page, page
        assert "This node has no alert of its own in its ledger." in page and "nx-d-month" not in page, page
        assert "no alert in its ledger" not in page, page


def test_a_house_reads_its_count_as_its_own():
    page = node("""ANSWERS.rho = {window_days: 30, alerts_act: 3, acted: 1, counts: ['own']};
      ANSWERS.alerts = [{id: 1, ts: AS_OF, rule_id: 'air-quality/indoor_spike', level: 'act', text: 'x', buttons: []}]; await wake(); out(html('ledger'));""")
    assert "Of 3 alerts that asked for something in the last 30 days, 1 were acted on." in page and "nx-d-month" in page
    assert "of its own" not in page and "member" not in page, page


def test_the_nodes_own_words_name_a_reading_and_a_rule_and_colour_it():
    ledger, age = node("""ANSWERS.layers.layers = [layer('air', {issue: 'air', pack: 'air-quality', colour: 'air'})];
      ANSWERS.alerts = [{id: 1, ts: AS_OF, rule_id: 'air-quality/indoor_spike', name: 'a jump in dust', level: 'warn', text: 'x', buttons: []},
        {id: 2, ts: AS_OF, rule_id: 'sensor_silent', level: 'info', text: 'x', buttons: []}];
      ANSWERS.observations = [{sensor_id: 'ee', name: 'Picture', kind: 'map', metric: 'built_frac', value: 0.906, ts: AS_OF, label: 'built', unit: '%', shown: '91'},
        {sensor_id: 'ee', name: 'Picture', kind: 'map', metric: 'crop_frac', value: 0.5, ts: AS_OF}];
      await wake(); out([html('ledger'), html('age')]);""")
    assert "a jump in dust" in ledger and "indoor spike" not in ledger, ledger
    assert {v: k for k, v in re.findall(r'<li data-colour="([^"]+)"><button[^>]*data-rule="([^"]+)"', ledger)} == {
        "air-quality/indoor_spike": "air", "sensor_silent": "none"}, ledger
    assert "<dt>built</dt><dd><b>91</b> %</dd>" in age and "<dt>crop frac</dt>" in age and "0.906" not in age, age


def test_a_plain_count_in_a_source_card_has_its_commas():
    age = node("""ANSWERS.observations = ['12345', '0.5', '1,234', '-4567.80'].map((shown, i) => (
        {sensor_id: 'm' + i, name: 'Map ' + i, kind: 'map', metric: 'n' + i, value: 1, ts: AS_OF, label: 'n' + i, unit: '', shown}));
      await wake(); out(html('age'));""")
    got = dict(re.findall(r"<dt>(n\d)</dt><dd><b>([^<]*)</b>", age))
    assert got == {"n0": "12,345", "n1": "0.5", "n2": "1,234", "n3": "-4,567.80"}, got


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


def test_each_row_of_the_week_says_the_hours_past_the_line_and_the_highest_hour():
    wide, narrow, none = node("""const w = {yard: {past: 5, high: 15, at: buckets[3]}, room: {past: 0, high: 11, at: buckets[2]}};
      ANSWERS['issues/days'].issues.air.window = w; await wake(); const wide = html('week');
      NARROW = true; NXData.draw(); const narrow = html('week');
      NARROW = false; ANSWERS['issues/days'].issues.air.window = {yard: null, room: null}; ANSWERS.layers.as_of = '2026-10-07T00:00:00Z';
      NXData.draw(); await settle(); out([wide, narrow, html('week')]);""")
    for page in (wide, narrow):
        for words in ("5 h past", "0 h past", "highest 15 µg/m³", "4 Oct at 15:00"):
            assert words in page, (words, page[:400])
        assert page.count('class="nx-d-peak"') == 2
    assert 'class="nx-d-past"' in narrow and 'class="nx-d-past"' not in wide
    assert "h past" not in none and "highest" not in none and "nx-d-peak" not in none, "nothing heard, nothing said"


def test_a_reading_names_its_kind_short_and_in_words_and_says_nothing_about_outside():
    page = node("""Object.assign(ANSWERS.issues.metrics.pm25, {short: 'PM2.5', words: 'fine dust'}); await wake(); out(html('read'));""")
    assert re.search(r'class="nx-d-kshort">PM2\.5</span>.*?<b>12\.5</b>.*?class="nx-d-kname">fine dust</span>.*?1 source, 1 here', page, re.S), page
    assert "outside" not in page


def test_one_source_very_far_away_never_presses_the_others_into_one_point():
    def who(live, quiet):
        page = node(f"""ANSWERS.issues.metrics.noise = {{unit: 'dB', dp: 0, issue: null, label: 'noise'}};
          ANSWERS.issues.stations = {json.dumps(live)}.map((km, i) => ({{sensor_id: 'f' + i, name: 'Kit ' + i + ' (Ocean Air)', local: false, km, read: {{noise: {{}}}}}}));
          ANSWERS.issues.stations_silent = {{stations: {json.dumps(quiet)}.map((km, i) => ({{sensor_id: 'q' + i, name: 'Quiet ' + i + ' (Ocean Air)', local: false, km, read: {{}}}}))}};
          await wake(); out(html('who'));""")
        near, _, apart = page.partition("FARTHER AWAY")
        marks = [(float(x), int(k)) for x, k in re.findall(r'<text x="([\d.]+)" y="[\d.]+" text-anchor="middle">(\d+)</text>', near) if float(x) >= 380]
        return near, apart, marks
    near, apart, marks = who([6.6, 12], [28, 3000])
    assert [k for _, k in marks] == [0, 5, 10, 15, 20, 25, 30], marks
    assert "Quiet 1 (Ocean Air), 3,000 km, sending nothing" in apart and "Quiet 1" not in near and "Quiet 0" in near
    near, apart, marks = who([6.6, 2500], [])              # one that sends and stands far is drawn whole, with its distance
    assert "Kit 1 (Ocean Air), 2,500 km" in apart and "2,500 km</text>" in apart and marks[-1][1] == 10
    for live in ([40, 180, 700], [300], [8, 60, 290, 1400, 6000]):         # spread out, or alone: the line takes a longer step
        _, apart, marks = who(live, [])
        assert not apart and 3 <= len(marks) <= 14 and marks[-1][1] >= live[-1], (live, marks)
        assert all(b[0] - a[0] >= 40 for a, b in zip(marks, marks[1:])), marks


def test_sources_close_in_distance_keep_their_labels_apart_and_hold_only_what_they_send():
    page = node("""ANSWERS.issues.metrics.pressure = {unit: 'kPa', dp: 1, issue: null, label: 'pressure'};
      ANSWERS.issues.metrics.noise = {unit: 'dB', dp: 0, issue: null, label: 'noise'};
      ANSWERS.issues.stations = [6.6, 7.5, 6.9, 7.0].map((km, i) => ({sensor_id: 'f' + i, name: 'Far kit (Ocean Air)', local: false, km, read: i ? {noise: {}} : {pm25: {}, pressure: {}}}));
      ANSWERS.issues.stations_silent = {stations: [{sensor_id: 'q', name: 'Quiet (Ocean Air)', local: false, km: 6.6, read: {}}]};
      await wake(); out(html('who'));""")
    spots = [(float(x), float(y)) for x, y in re.findall(r'<text class="nx-d-km" x="([\d.]+)" y="([\d.]+)"', page)]
    assert len(spots) == 4
    assert all(abs(a[0] - b[0]) >= 60 or abs(a[1] - b[1]) >= 14 for i, a in enumerate(spots) for b in spots[i + 1:]), spots
    first = page.split('class="nx-d-src"')[1]
    assert first.count('class="nx-d-petal"') == 2 and first.count('class="nx-d-nil"') == 1 and ">OA<" in first
    assert page.count('class="nx-d-lead"') == 4 and 'class="nx-d-mute"' in page
    hues = re.findall(r'class="nx-chip" data-kind="(\w+)"[^>]*data-colour="(\w+)"><svg', page)
    assert len(hues) == 3 and len({h for k, h in hues}) == 3, hues


def test_a_day_of_the_calendar_holds_a_dot_for_each_act():
    page = node("""ANSWERS.alerts = [{id: 1, ts: AS_OF, rule_id: 'a/b', level: 'warn', text: 't', buttons: []}];
      ANSWERS.actions = ['acted', 'acted', 'done', 'acknowledged'].map(stage => ({alert_id: 1, ts: AS_OF, stage}));
      await wake(); out(html('ledger'));""")
    assert page.count('class="nx-d-done"') == 3 and page.count('class="nx-d-said"') == 1


def test_the_key_of_the_flower_stands_beside_the_first_group():
    page = node("await wake(); out(html('use'));")
    assert re.search(r'class="nx-d-usetop">.*nx-d-keyflower.*<section class="nx-d-group" data-word="usable"', page, re.S), page[:600]


def test_the_address_of_a_part_opens_it_once_it_is_drawn():
    seen = node("""NARROW = true; globalThis.requestAnimationFrame = f => f(); const seen = [];
      document.getElementById('nx-data-ledger').scrollIntoView = () => seen.push(html('ledger'));
      HISTORY[0] = '#data/ledger'; await fire('DOMContentLoaded'); await settle(); out(seen);""")
    assert len(seen) == 1 and "nx-d-cal" in seen[0], (len(seen), [x[:80] for x in seen])


DIAL = """const DAY = 864e5, AT = Date.parse(AS_OF);
  const aged = (i, age, due, status) => layer('L' + i, {time: {at: new Date(AT - age).toISOString(), due: due == null ? null : new Date(AT - age + due).toISOString(),
    status, this_hour: age <= 36e5, beat: 'PT1H', word: {en: 'x'}}});"""


def test_no_petal_and_no_hexagon_lies_on_the_ring_words_or_over_now():
    for n in (1, 7, 15, 30):
        page = node(DIAL + f"""ANSWERS.layers.layers = Array.from({{length: {n}}}, (_, i) => aged(i, [6e4, DAY / 3, 20 * DAY, 200 * DAY, 2000 * DAY][i % 5], 366 * DAY, 'on_time'));
          await wake(); out(html('now'));""")
        cx, cy, r0 = (float(x) for x in re.search(r'class="nx-d-mid" data-at="([\d.]+) ([\d.]+) ([\d.]+)"', page).groups())
        shapes = re.findall(r'class="nx-d-(?:wedge|end)"[^>]* d="([^"]+)"', page)
        assert len(shapes) == 2 * n, (n, len(shapes))
        for d in shapes:
            for x, y in ((float(a), float(b)) for a, b in re.findall(r'[ML](-?[\d.]+) (-?[\d.]+)', d)):
                assert ((x - cx) ** 2 + (y - cy) ** 2) ** .5 > r0 - 7, (n, "over the middle word", d)
                assert not (y < cy - r0 and abs(x - cx) < 14), (n, "on the ring words", d)


def test_a_petal_runs_to_when_the_next_reading_is_due_and_a_very_old_one_is_due_again():
    page = node(DIAL + """ANSWERS.layers.layers = [aged(0, 6e4, 36e5, 'on_time'), aged(1, 6e4, 40 * DAY, 'on_time'), aged(2, 90 * DAY, DAY, 'history'), aged(3, DAY, null, 'once')];
      await wake(); out(html('now'));""")
    cx, cy = (float(x) for x in re.search(r'class="nx-d-mid" data-at="([\d.]+) ([\d.]+)', page).groups())
    reach = [max(((float(x) - cx) ** 2 + (float(y) - cy) ** 2) ** .5 for x, y in re.findall(r'[ML](-?[\d.]+) (-?[\d.]+)', d))
             for d in re.findall(r'class="nx-d-wedge"[^>]* d="([^"]+)"', page)]
    assert reach[1] > reach[0] + 30, reach
    assert "1 is due again" in page and page.count("due again</span>") == 1, page[:300]


def test_a_layer_with_nothing_to_judge_says_so_once():
    page = node("""const no = {word: 'not_yet', dated: false, on_time: false, free: true, whole: null, agrees: null};
      ANSWERS.layers.layers = [layer('a', {state: 'absent', time: null, usable: no}), layer('b', {time: null, usable: no})]; await wake(); out(html('use'));""")
    cards = re.findall(r"<summary.*?</summary>", page, re.S)
    assert cards[0].count("nothing to judge yet") == 1 and "nothing to judge yet" not in cards[1] and "not dated" in cards[1], cards


def test_on_a_phone_the_open_key_stands_in_the_header():
    shell, body, hidden, after, shut = node("""NARROW = true; await wake(); const key = document.getElementById('nx-data-open-use');
      const shell = document.getElementById('nx-data').innerHTML, body = html('use'), hidden = key.hidden;
      await press('open', 'use'); out([shell, body, hidden, html('use'), key.hidden]);""")
    head = re.search(r'id="nx-data-use"><h2.*?</h2>', shell, re.S)[0]
    assert 'data-open="use"' in head and 'id="nx-data-open-use"' in head, head
    assert hidden is False and "<button" not in body and shut is True and "nx-d-group" in after, (hidden, body)


def test_how_to_read_opens_in_place_and_stays_open():
    before, after = node("""await wake(); const before = ['week', 'use', 'now'].map(html);
      for (const k of ['week', 'use', 'now']) await press('how', k); NXData.draw(); await press('quiet', ''); out([before, ['week', 'use', 'now'].map(html)]);""")
    for shut, opened in zip(before, after):
        assert re.search(r'<details class="nx-d-read-this"><summary data-how="\w+">how to read this</summary><p>\w', shut), shut[-500:]
        assert '<details class="nx-d-read-this" open>' in opened, opened[-500:]


def test_a_round_that_fails_keeps_what_was_drawn():
    got = node("""ANSWERS.predict = {state: 'learning'}; await wake(); const keys = ['week', 'age', 'ledger', 'use', 'read'].filter(k => html(k)), a = keys.map(html);
      for (const k of ['issues/days', 'observations', 'rho', 'effect', 'predict', 'series']) ANSWERS[k] = 'down';
      ANSWERS.layers = {...ANSWERS.layers, as_of: new Date(Date.parse(AS_OF) + 6e5).toISOString()}; await NX.load(); await settle();
      out([keys, a, keys.map(html), text('nx-data-late')]);""")
    assert len(got[0]) >= 2, got[0]
    assert got[1] == got[2], [b[:300] for a, b in zip(got[1], got[2]) if a != b]
    assert "did not answer everything" in got[3], got[3]


def test_readings_on_their_way_are_loading_and_never_missing():
    before, after = node("""const kept = NX.kept, held = [];
      NX.kept = (...a) => new Promise(go => held.push(() => go(kept(...a))));
      await wake(); const before = html('read'); held.forEach(go => go()); await settle(); out([before, html('read')]);""")
    assert "LOADING" in before and "no reading" not in before and "NOT THIS DAY" not in before, before[:900]
    assert "Asking the node for its latest readings." in before and "Asking the node" not in after and "LOADING" not in after, after[:600]


def test_a_forecast_that_did_not_arrive_is_not_a_node_without_one():
    down, none = node("ANSWERS.predict = 'down'; await wake(); out(document.getElementById('nx-data').innerHTML + html('age'));"), node("await wake(); out(html('age'));")
    assert "runs no forecast" not in down and "did not send its forecast" in down, down[:300]
    assert "runs no forecast" in none


def test_alerts_that_did_not_arrive_are_never_a_node_without_alerts():
    first = node("ANSWERS.alerts = 'down'; ANSWERS.actions = 'down'; await wake(); out([html('ledger'), text('nx-data-late')]);")
    assert "no alert" not in first[0] and "did not send its alerts" in first[0] and "nx-d-month" not in first[0], first[0][:400]
    assert "did not answer everything" in first[1]
    kept = node("""ANSWERS.alerts = [{id: 1, ts: AS_OF, rule_id: 'air/smoke', level: 'act', text: 'smoke'}]; await wake(); const a = html('ledger');
      ANSWERS.alerts = 'down'; ANSWERS.actions = 'down'; await NX.load(); await settle(); const b = html('ledger'), late = text('nx-data-late');
      ANSWERS.alerts = []; ANSWERS.actions = []; await NX.load(); await settle(); out([a, b, late, html('ledger'), text('nx-data-late')]);""")
    assert kept[0] == kept[1] and "did not answer everything" in kept[2]
    assert "raised no alert yet" in kept[3] and not kept[4], kept[4]
    answers = node("ANSWERS.alerts = [{id: 1, ts: AS_OF, rule_id: 'air/smoke', level: 'act', text: 'smoke'}]; ANSWERS.actions = 'down'; await wake(); out(html('ledger'));")
    assert "did not send what was answered" in answers and "nx-d-month" in answers


def test_the_calendar_holds_thirty_days_and_every_alert_of_them():
    page = node("""ANSWERS.alerts = Array.from({length: 300}, (_, i) => ({id: i, ts: new Date(Date.parse(AS_OF) - (i < 290 ? i * 6e4 : 20 * 864e5)).toISOString(), rule_id: 'air/smoke', level: 'warn', text: 'x'}));
      ANSWERS.alerts.push({id: 999, ts: '2024-01-05T00:00:00Z', rule_id: 'air/smoke', level: 'warn', text: 'old'}); await wake(); out(html('ledger'));""")
    days = [int(n) for n in re.findall(r'class="nx-d-cal" data-n="(\d+)"', page)]
    assert 30 <= len(days) <= 36, len(days)
    assert sum(days) == 300, sum(days)
    assert "The last 200 alerts" in page and "may have had more" not in page
    full = node("""ANSWERS.alerts = Array.from({length: 500}, (_, i) => ({id: i, ts: new Date(Date.parse(AS_OF) - i * 6e5).toISOString(), rule_id: 'air/smoke', level: 'warn', text: 'x'})); await wake(); out(html('ledger'));""")
    assert "2 Oct 2026 and the days before it may have had more" in full, full[-900:]


def test_a_source_with_no_distance_is_never_set_at_zero():
    given = """ANSWERS.issues.metrics.noise = {unit: 'dB', dp: 0, issue: null, label: 'noise'};
      ANSWERS.issues.stations = [6.6, null].map((km, i) => ({sensor_id: 'f' + i, name: 'Kit ' + i + ' (Ocean Air)', local: false, km, read: {noise: {}}}));
      ANSWERS.issues.stations_silent = {stations: [{sensor_id: 'q', name: 'Quiet (Ocean Air)', local: false, km: null, read: {}}]};
      await wake(); out(html('who'));"""
    wide, phone = node(given), node("NARROW = true; " + given.replace("await wake();", "await wake(); await press('open', 'who');"))
    assert wide.count('class="nx-d-km"') == 1 and "DISTANCE UNKNOWN" in wide and "Kit 1 (Ocean Air), distance unknown" in wide, wide[:900]
    assert "Quiet (Ocean Air), distance unknown, sending nothing" in wide and "null" not in wide
    assert re.findall(r'class="nx-d-km"[^>]*>([^<]+)<', phone) == ["6.6 km", "km unknown"], phone[:900]


def test_a_forecast_says_how_far_off_it_has_been():
    page = node("""ANSWERS.predict = {state: 'ok', model: {name: 'M1'}, rows: [{metric: 'pm25', indoor: false, unit: 'µg/m³',
      today: {shown: true, low: 8, high: 14, model: 2.14, naive: 3.41, days: 9}, tomorrow: {shown: true, low: 9, high: 15, model: null, naive: null, days: 0}}]}; await wake(); out(html('age'));""")
    assert "today 8 to 14, tomorrow 9 to 15 µg/m³" in page, page[-600:]
    assert "Today: off by 2.1 µg/m³ on average, scored on 9 days. Repeating the day before: off by 3.4 µg/m³." in page
    assert "Tomorrow: off" not in page


def test_a_forecast_kept_from_another_day_says_which_day_it_means():
    given = """const day = more => ({shown: true, low: 8, high: 14, model: 2.14, naive: null, days: 9, ...more});
      ANSWERS.predict = {state: 'ok', origin: '%s', model: {name: 'M1'}, rows: [{metric: 'pm25', indoor: false, unit: 'µg/m³', today: day({}), tomorrow: day({low: 9, high: 15})}]};
      await wake(); out(html('age'));"""
    same, late, old = (node(given % d) for d in ("2026-10-06", "2026-10-05", "2026-10-03"))
    assert "today 8 to 14, tomorrow 9 to 15 µg/m³" in same, same[-600:]
    assert "5 Oct 8 to 14, today 9 to 15 µg/m³" in late and "5 Oct: off by 2.1" in late and "Today: off by 2.1" in late, late[-600:]
    assert "3 Oct 8 to 14, 4 Oct 9 to 15 µg/m³" in old and "today" not in old.lower(), old[-600:]


def test_figures_that_did_not_arrive_are_never_called_none():
    page = node("ANSWERS.observations = 'down'; await wake(); out(html('age'));")
    assert "holds no model" not in page and "did not send its model, map and satellite figures" in page, page
    assert "runs no forecast" in page


def test_today_is_the_day_on_the_clock_of_the_node():
    page = node("""const at = (id, ts) => ({sensor_id: id, name: id, kind: 'model', metric: 'pm25', value: 1, ts});
      ANSWERS.observations = [at('a', '2026-10-05T23:30:00Z')]; await wake(); out(html('age'));""")
    assert "5 Oct 2026" in page and "today" not in page, page[:900]
    page = node("""ANSWERS.observations = [{sensor_id: 'a', name: 'a', kind: 'model', metric: 'pm25', value: 1, ts: '2026-10-06T00:30:00Z'}]; await wake(); out(html('age'));""")
    assert "today, 6 Oct" in page, page[:900]


def test_what_a_token_read_goes_when_the_node_refuses_the_token():
    got = node("""const obs = [{sensor_id: 'a', name: 'Private source', kind: 'model', metric: 'pm25', value: 1, ts: AS_OF}];
      ANSWERS.observations = obs; await wake(); const a = html('age');
      ANSWERS.observations = 'down'; ANSWERS.layers = {...ANSWERS.layers, as_of: '2026-10-06T12:00:00Z'}; await NX.load(); await settle(); const b = html('age');
      ANSWERS.rho = opt => (opt.headers['Authorization'] || opt.headers.authorization || Object.keys(opt.headers).length ? 401 : {window_days: 30, alerts_act: 0, acted: 0});
      ANSWERS.layers = {...ANSWERS.layers, as_of: '2026-10-06T13:00:00Z'}; await NX.load(); await settle(); await settle(); out([a, b, html('age')]);""")
    assert "Private source" in got[0] and "Private source" in got[1]     # the same reader keeps it through a lost answer
    assert "Private source" not in got[2] and "did not send its model" in got[2], got[2]


def test_what_a_token_read_goes_at_once_when_the_node_refuses_it_elsewhere():
    """Another part of the page is refused: the week read before that is not on screen while Data asks again."""
    a, b, asked = node("""const obs = [{sensor_id: 'a', name: 'Private source', kind: 'model', metric: 'pm25', value: 1, ts: AS_OF}];
      ANSWERS.observations = obs; await wake(); const a = html('age'); const real = globalThis.fetch; let held = 0;
      globalThis.fetch = (u, o) => (String(u).startsWith('/observations') ? (held++, new Promise(() => {})) : real(u, o));
      ANSWERS.alerts = 401; await NX.load(); await settle(); out([a, html('age'), held]);""")
    assert "Private source" in a and "Private source" not in b, b[:600]
    assert asked == 1, "asked again once, as who is left"


def test_what_a_token_read_goes_at_once_when_datas_own_read_is_refused():
    """One of Data's own reads is refused, and the answers asked again as who is left are still to come."""
    a, b, again = node("""const obs = [{sensor_id: 'a', name: 'Private source', kind: 'model', metric: 'pm25', value: 1, ts: AS_OF}];
      ANSWERS.observations = obs; await wake(); const a = html('age'); const real = globalThis.fetch; let held = 0;
      const mine = o => !!((o || {}).headers || {}).authorization;
      globalThis.fetch = (u, o) => (String(u).startsWith('/observations') && !mine(o) ? (held++, new Promise(() => {})) : real(u, o));
      ANSWERS.rho = o => (mine(o) ? 401 : {window_days: 30, alerts_act: 0, acted: 0});
      ANSWERS.layers = {...ANSWERS.layers, as_of: '2026-10-06T12:00:00Z'}; await NX.load(); await settle(); await settle(); out([a, html('age'), held]);""")
    assert "Private source" in a and "Private source" not in b, b[:600]
    assert again >= 1


def test_a_late_answer_to_the_same_token_leaves_the_newer_one():
    """One token, then another, then the first again inside one reading: only the last asking counts."""
    got = node("""const src = n => [{sensor_id: 'a', name: n, kind: 'model', metric: 'pm25', value: 1, ts: AS_OF}]; const real = globalThis.fetch, waits = []; let hold = false;
      globalThis.fetch = (u, o) => (hold && String(u).startsWith('/observations') ? new Promise(yes => waits.push(n => { ANSWERS.observations = src(n); yes(real(u, o)); })) : real(u, o));
      STORE.planetai_admin = 'a'; await wake(); hold = true;
      for (const t of ['b', 'c', 'b']) { STORE.planetai_admin = t; NXData.draw(); await settle(); }
      waits[2]('Newer source'); await settle(); await settle(); const a = html('age'); waits[0]('Older source'); await settle(); await settle(); out([waits.length, a, html('age')]);""")
    assert got[0] == 3 and "Newer source" in got[1], got[0]
    assert "Newer source" in got[2] and "Older source" not in got[2], got[2][:600]


def test_a_late_answer_thrown_away_does_not_take_the_reading_held():
    """One token's reading is held, another token's comes late and is thrown away. The next failed read keeps the first."""
    held, late, after = node("""const src = n => [{sensor_id: 'a', name: n, kind: 'model', metric: 'pm25', value: 1, ts: AS_OF}]; const real = globalThis.fetch, waits = []; let hold = false;
      globalThis.fetch = (u, o) => (hold && String(u).startsWith('/observations') ? new Promise(yes => waits.push(n => { ANSWERS.observations = n; yes(real(u, o)); })) : real(u, o));
      const as = async t => { STORE.planetai_admin = t; NXData.draw(); await settle(); };
      STORE.planetai_admin = 'a'; await wake(); hold = true; await as('b'); await as('c');
      waits[1](src('Held source')); await settle(); await settle(); const held = html('age');
      STORE.planetai_admin = 'b'; waits[0](src('Other source')); await settle(); await settle(); STORE.planetai_admin = 'c'; const late = html('age');
      ANSWERS.layers = {...ANSWERS.layers, as_of: '2026-10-06T12:00:00Z'}; await NX.load(); await settle(); waits[2]('down'); await settle(); await settle();
      out([held, late, html('age')]);""")
    assert "Held source" in held and "Held source" in late and "Other source" not in late, late[:600]
    assert "Held source" in after and "Other source" not in after, after[:600]


def test_an_early_answer_to_went_quiet_never_lands_on_a_later_press():
    got = node("""await wake(); const real = NX.get, waits = []; NX.get = p => (p.startsWith('layers?quiet') ? new Promise((yes, no) => waits.push([yes, no])) : real(p));
      press('quiet', 'P1D'); press('quiet', ''); press('quiet', 'P1D'); await settle();
      waits[0][1](new Error('late')); await settle(); const now = html('now');
      waits[1][1](new Error('this one')); await settle(); out([waits.length, now, html('now')]);""")
    assert got[0] == 2 and "did not answer that question" not in got[1] and "did not answer that question" in got[2], got[0]


def test_what_each_pack_reads_is_drawn_here_with_the_packs_that_read_nothing_yet():
    page, folded = node("""ANSWERS.issues.sections = [
        {id: 's1', pack: 'council', stage: 'observe', title: {en: 'Open motions'}, expected: 2, missing: [{label: {en: 'votes'}, unit: '', place: 1}], readouts: [{value: 4, dp: 0, unit: 'motions', label: {en: 'open motions'}, sign: 1}]},
        {id: 's2', pack: 'nobody', stage: 'observe', title: {en: 'Nobody yet'}, expected: 1, readouts: []}, {id: 's3', pack: 'council', stage: 'measure', title: {en: 'Elsewhere'}, expected: 1, readouts: []}];
      ANSWERS.packs = [{id: 'council', name: 'Banyan council'}]; await wake(); const all = html('packs');
      out([all, document.getElementById('nx-data').innerHTML.includes('#nx-data-packs')]);""")
    words = re.sub(r"<[^>]+>", " ", page)
    assert all(w in words for w in ("Banyan council", "Open motions", "votes", "No reading yet")) and "nx-signrow" in page and "Elsewhere" not in words, words[:600]
    assert "Nobody yet" in words and folded, "a pack with nothing read has no place in Data, or the part has no way there"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
