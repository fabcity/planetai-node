"""The foot of Now: the next three days by the hour, and what the readings say together (app/static/next-ahead.js).

Run with node against a stand-in for the page. The forecast is a recorded answer of the forecast pack.
"""
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.chdir(ROOT)
STUB = (ROOT / "tests" / "nx_stub.js").read_text()
FULL = json.loads((ROOT / "tests" / "data" / "forecast" / "full.json").read_text())

SETUP = """
const plain = s => s.replace(/<[^>]*>/g, '').replace(/&nbsp;/g, ' ').replace(/\\s+/g, ' ').trim();
const FULL = %s;
const LAYERS = [{key:'heat', name:'Heat', colour:'heat'}, {key:'air', name:'Air', colour:'air'}];
Object.assign(ANSWERS, {health: {node:'Test node', locale:'en', tz:'Asia/Makassar'},
  layers: {layers: LAYERS, as_of:'2026-11-03T06:10:00Z'}, issues: {issues: []}, forecast: FULL,
  insights: {insights: []}, predict: 404});
const at = h => new Date(Date.UTC(2026, 10, 3, h)).toISOString();
const hours = (from, to, value, skip = []) => { const list = [];
  for (let h = from; h <= to; h++) if (!skip.includes(h)) list.push({at: at(h), value, over: false}); return list; };
const next = () => document.getElementById('nx-next-in').innerHTML, numbers = () => document.getElementById('nx-numbers-in').innerHTML;
const readout = () => document.getElementById('nx-ahead-read').innerHTML;
const press = (id, pick) => document.getElementById(id).on.click.forEach(f => f({target: {closest: s => pick(s)}, preventDefault() {}}));
const key = (attr, value) => { const el = {dataset: {[attr]: String(value)}}; return s => (s.includes('data-' + attr) ? el : null); };
const settle = async () => { for (let i = 0; i < 12; i++) await new Promise(r => setTimeout(r, 0)); };
const wake = async () => { fire('DOMContentLoaded'); await settle(); };
const out = v => console.log(JSON.stringify(v));
""" % json.dumps(FULL)


def node(steps):
    prog = (STUB + "\n(async () => {" + SETUP + "use('next-core.js', 'next-stack.js', 'next-ahead.js');" + steps
            + "})().catch(e => { console.error(e); process.exit(1); });")
    ran = subprocess.run(["node", "-"], input=prog, capture_output=True, text=True, check=False, timeout=60)
    assert ran.returncode == 0, ran.stderr[-1500:]
    return json.loads(ran.stdout.strip().splitlines()[-1])


def no_forecast():
    got = node("ANSWERS.forecast = 404; await wake(); out(next());")
    assert "No forecast is read here." in got
    assert "<svg" not in got and "range" not in got, "an axis with nothing on it"
    got = node("ANSWERS.forecast = 'down'; await wake(); out(next());")
    assert "could not be read" in got and "<svg" not in got


def dotted_after_the_last_measured():
    # measured until 13:00 on the 3rd, local time (05:00Z); the forecast's first hour is 15:00
    got = node("ANSWERS['layers/heat/hours'] = {key:'heat', model:false, hours: hours(-8, 9, 30)}; await wake(); out(next());")
    # 09:00Z is 17:00 there: seventeen full hours into the day, and the dots start at the eighteenth
    assert 'data-heard="0-17"' in got, got[:1500]
    assert 'data-ahead-from="18"' in got
    none = node("await wake(); out(next());")
    assert "data-heard=" not in none and 'data-ahead-from="15"' in none


def one_hour_one_reading():
    got = node("""ANSWERS['layers/heat/hours'] = {key:'heat', model:false, hours: hours(-8, 5, 30.4)}; await wake();
      const range = document.getElementById('nx-ahead-hour'), read = [];
      for (const i of [3, 38]) {
        press('nx-next', key('ahead', i)); const finger = readout();
        press('nx-next', key('ahead', 20));
        range.value = String(i); document.getElementById('nx-next').on.input.forEach(f => f({target: Object.assign(range, {id: 'nx-ahead-hour'})}));
        read.push([finger, readout(), plain(readout()), range.attrs['aria-valuetext']]);
      }
      out(read);""")
    for finger, keys, words, said in got:
        assert finger == keys and words == said, (words, said)
    past, ahead = got[0][2], got[1][2]
    assert past.startswith("Tue 3 Nov, 03:00") and "Heat 30.4 °C" in past and "Measured here" in past, past
    assert "Open-Meteo" not in past
    assert ahead.startswith("Wed 4 Nov, 14:00") and "Open-Meteo forecast" in ahead and "read" in ahead, ahead
    for f in FULL["figures"]:
        assert f["label"]["en"] in ahead and f["unit"] in ahead, f["key"]


def warnings_and_days():
    got = node("await wake(); out([plain(next()), next()]);")
    assert "What the node watches for" in got[0]
    for d in FULL["days"]:
        assert f'data-date="{d["date"]}"' in got[1]
    assert "Heat should pass 35 °C for 2 hours today" in got[0], got[0][:400]
    calm = node("""const quiet = JSON.parse(JSON.stringify(FULL)); quiet.watches.forEach(w => { w.crosses = []; });
      quiet.days.forEach(d => Object.values(d.rows).forEach(r => { if (r.state) { r.state = 'under'; r.hours_over = 0; } }));
      ANSWERS.forecast = quiet; await wake(); out(plain(next()));""")
    assert "Nothing it watches for is expected in these three days." in calm
    # a card that crosses is a key and goes to its first hour past the line; the other is flat
    assert 'data-cross="heat"' in got[1] and 'data-cross="air"' not in got[1]


ONE = """{key:'a', pack:null, figure:{value:14, unit:'h', dp:0, model:false}, says:{en:'Past the line for 14 hours.'},
  from:{since:'2026-11-01', to:'2026-11-03', status:'on_time', word:{en:'this week'}}, opens:%s, draw:null}"""


def insights():
    none = node("await wake(); out([document.getElementById('nx-numbers').hidden, document.getElementById('nx-numbers-tab').hidden]);")
    assert none == [True, True], "a heading with nothing under it"
    got = node(f"""ANSWERS.insights = {{insights: [{ONE % "null"}, {ONE % "{door:'data', at:'week/air'}"}]}}; await wake();
      out([document.getElementById('nx-numbers').hidden, document.getElementById('nx-numbers-tab').hidden, numbers()]);""")
    assert got[:2] == [False, False]
    flat, opens = got[2].split("<article")[1:]
    assert "<a " not in flat and "<button" not in flat and "14" in flat
    assert 'href="#data/week/air"' in opens
    # every picture the node can send is drawn, and one it does not know is left out
    shapes = node("""const wk = Array.from({length: 168}, (_, i) => i % 24 === 5 ? null : 10 + i % 24), start = '2026-10-27T09:00:00+08:00';
      const D = [['over', {a: wk}], ['lag', {a: wk, b: wk}], ['cool', {a: wk, b: wk}], ['acts', {a: [12], b: [9]}], ['air', {a: [5], b: [4]}],
        ['roofs', {a: [240], b: [209]}], ['du' + 'st', {a: wk.slice(0, 24)}], ['unheard of', {a: wk}]];
      ANSWERS.insights = {insights: D.map(([shape, series], i) => ({key: 'k' + i, pack: null, figure: {value: i, unit: '', dp: 0, model: false}, says: {en: 'S'},
        from: {since: '2026-11-01', to: '2026-11-03', status: 'on_time', word: {en: 'this week'}}, opens: null, draw: {shape, line: 15, start, series}}))};
      await wake(); out(numbers().split('<article').slice(1).map(a => [a.includes('<svg'), /NaN|undefined/.test(a)]));""")
    assert shapes == [[True, False]] * 7 + [[False, False]], shapes


def model_only_when_ready():
    row = "{sensor:'Bedroom', indoor:true, metric:'t', unit:'°C', today:{low:26,high:31,shown:true}, tomorrow:{low:25,high:32,shown:false}, why:null}"
    off = node(f"ANSWERS.predict = {{state:'young', model:null, rows:[{row}]}}; await wake(); out(next());")
    assert "Bedroom" not in off
    ok = node(f"ANSWERS.predict = {{state:'ok', model:{{name:'M'}}, rows:[{row}]}}; await wake(); out(plain(next()));")
    assert "Bedroom" in ok and "26 to 31 °C today" in ok and "25 to 32" not in ok


def recording_and_reload():
    got = node("""await wake(); const box = document.getElementById('nx-next-in'); box.innerHTML = 'kept'; NX.emit('data', NX.data); await settle(); out([next(), asked('forecast')]);""")
    assert got == ["kept", 1], "the same answer drawn again would take the slider from the hand"


def the_tabs_leave_out_a_hidden_part():
    """At the foot of the page the mark goes to the last part that is there, which on a node with nothing read together is the forecast."""
    got = node("""const E = id => document.getElementById(id), nav = E('nx-tabs');
      const link = id => { const e = new El(); e.attrs.href = '#' + id; return e; };
      const links = ['nx-now', 'nx-layers', 'nx-next', 'nx-numbers'].map(link); nav.querySelectorAll = () => links;
      for (const [i, id] of ['nx-now', 'nx-layers', 'nx-next', 'nx-numbers'].entries()) E(id).getBoundingClientRect = () => ({top: i * 500 - 1600});
      use('next-now.js'); await wake(); E('nx-now').hidden = false; globalThis.innerHeight = 800; document.documentElement.scrollHeight = 2400; globalThis.scrollY = 1600;
      const marked = () => links.filter(l => l.attrs['aria-current']).map(l => l.attrs.href);
      E('nx-numbers').hidden = true; await fire('scroll'); const without = marked();
      E('nx-numbers').hidden = false; await fire('scroll'); out([without, marked()]);""")
    assert got == [["#nx-next"], ["#nx-numbers"]], got


def main():
    for check in (the_tabs_leave_out_a_hidden_part, no_forecast, dotted_after_the_last_measured, one_hour_one_reading, warnings_and_days, insights,
                  model_only_when_ready, recording_and_reload):
        check()
        print(f"  {check.__name__.replace('_', ' '):50s} ok")
    print("PASS: the foot of Now")


if __name__ == "__main__":
    sys.exit(main())
