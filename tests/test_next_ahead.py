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
// the readout as the last whole drawing wrote it, before any hour is pressed
const drawn = () => (/id="nx-ahead-read"[^>]*>(.*?)<.p>/s.exec(next()) || ['', ''])[1];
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
    chart = got[got.index('id="nx-ahead-chart"'):]
    assert chart.index('id="nx-ahead-hand"') < chart.index(", arrows point where it goes") < chart.index("data-ahead="), "no line cuts a row's name"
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


def the_clock_moves_and_a_chosen_hour_stays():
    """The page stays open for hours: nothing chosen, it follows the clock; an hour chosen stays chosen while it is drawn."""
    later = """const real = Date.now; let passed = 0; Date.now = () => real() + passed;
      const later = async h => { passed = h * 36e5; NX.data.layers.as_of = new Date(Date.UTC(2026, 10, 3, 6, 10) + passed).toISOString(); NX.emit('data', NX.data); await settle(); };"""
    got = node(later + """await wake(); const seen = [plain(drawn()).slice(0, 16), /now 14:10/.test(plain(next()))];
      await later(7); seen.push(plain(drawn()).slice(0, 16), /now 21:10/.test(plain(next())), /now 14:10/.test(plain(next()))); out(seen);""")
    assert got == ["Tue 3 Nov, 15:00", True, "Tue 3 Nov, 22:00", True, False], got
    got = node(later + """await wake(); press('nx-next', key('ahead', 38)); FULL.sources[0].fetched = '2026-11-03T12:00:00Z';
      await later(7); const kept = plain(drawn()).slice(0, 16); await later(21); out([kept, plain(drawn()).slice(0, 16)]);""")
    assert got == ["Wed 4 Nov, 14:00", "Wed 4 Nov, 14:00"], got
    # within the hour only the mark and its words move: a full drawing would take the slider from the hand
    got = node(later + """await wake(); const box = document.getElementById('nx-next-in'); box.innerHTML = 'kept'; await later(0.3);
      out([next(), document.getElementById('nx-ahead-nowt').textContent]);""")
    assert got == ["kept", "now 14:28"], got


def a_forecast_every_three_hours():
    """BMKG alone writes every third hour: its line joins, its arrows show and the page opens on an hour that has values."""
    step = json.loads((ROOT / "tests" / "data" / "forecast" / "om_off.json").read_text())
    heat = next(f for f in step["figures"] if f["key"] == "heat")
    wind = json.loads(json.dumps(next(f for f in FULL["figures"] if f["key"] == "wind")))
    wind["step"], wind["hours"] = 3, [dict(wind["hours"][0], at=h["at"]) for h in heat["hours"]]
    step["figures"].append(wind)
    got = node(f"""ANSWERS.forecast = {json.dumps(step)}; await wake(); const opened = plain(drawn()), whole = next();
      press('nx-next', key('ahead', 18)); out([opened, whole, plain(readout())]);""")
    assert got[0].startswith("Tue 3 Nov, 17:00") and "Nothing" not in got[0], got[0]
    assert len(heat["hours"]) == 24 and got[1].count("nx-ah-dot") == 0 and got[1].count('class="nx-ah-next"') >= 2, "a forecast in loose points"
    assert got[1].count('class="nx-ah-arrow"') == 19, got[1].count('class="nx-ah-arrow"')  # 17:00 today to 23:00 on the third day
    assert "Nothing was read" not in got[2] and "every 3 hours" in got[2] and "20:00" in got[2], got[2]
    # a gap in what was measured is still a gap: two lines, and the one in the legend
    gap = node("ANSWERS['layers/heat/hours'] = {key:'heat', model:false, hours: hours(-8, 5, 30, [-2, -1])}; await wake(); out(next());")
    assert gap.count('class="nx-ah-line"') == 3, gap.count('class="nx-ah-line"')


def a_route_that_fails_keeps_what_was_read():
    again = """const real = Date.now; Date.now = () => real() + 11 * 60e3; NX.emit('data', NX.data); await settle();"""
    measured = "ANSWERS['layers/heat/hours'] = {key:'heat', model:false, hours: hours(-8, 5, 30.4)}; await wake();"
    got = node(measured + "ANSWERS['layers/heat/hours'] = 'down';" + again + "ANSWERS['layers/heat/hours'] = 404; NX.emit('data', NX.data); await settle(); out([next(), asked('forecast')]);")
    assert got[1] == 3, "an hours route that is down is asked again at the next look"
    got = node(measured + "ANSWERS['layers/heat/hours'] = 'down';" + again + "out(next());")
    assert "data-heard=" in got, "the measured hours went out with one lost answer"
    got = node(measured + "ANSWERS.forecast = 'down';" + again + "out([plain(next()), next()]);")
    assert "<svg" in got[1] and "could not be read just now" in got[0], "an old forecast that does not say it is old"
    # what a trusted reader saw does not stay for the next one
    got = node("""ANSWERS.insights = {insights: [%s]}; await wake(); NX.state.viewOnly = false; NX.emit('data', NX.data); await settle(); const saw = numbers().length > 0;
      NX.state.viewOnly = true; ANSWERS.forecast = 'down'; ANSWERS.insights = 'down'; NX.emit('data', NX.data); await settle();
      out([saw, next().includes('<svg'), document.getElementById('nx-numbers').hidden]);""" % (ONE % "null"))
    assert got == [True, False, True], got


def a_warning_for_a_day_ahead():
    got = node("""const f = JSON.parse(JSON.stringify(FULL)); f.days[1].warnings = [
        {hazard:'heat', state:'draft', sent:null, live:true, texts:{en:'Heat tomorrow afternoon <b>.\\nDrink water.', id:'Panas besok.', es:'Calor.'}},
        {hazard:'rain', state:'sent', sent:'2026-11-03T05:00:00Z', live:true, texts:{en:'Heavy rain tomorrow.'}}];
      ANSWERS.forecast = f; await wake(); out([plain(next()), next()]);""")
    assert "Heat tomorrow afternoon &lt;b&gt;. not sent" in got[0], got[0][:1500]
    assert "Heavy rain tomorrow. sent" in got[0] and "Drink water" not in got[0]


def a_warning_day_still_running():
    # before 06:00 a rule can list yesterday's date: that day is still running, and the page says until when
    quiet = """const f = JSON.parse(JSON.stringify(FULL));
      f.days.forEach(d => Object.values(d.rows).forEach(r => { if (r.state) { r.state = 'under'; r.hours_over = 0; } }));
      f.watches = [{key:'swell', label:{en:'Big swell'}, line:2.5, unit:'m', sources:['x'], day_starts:6, crosses:%s}];
      ANSWERS.layers.as_of = '%s'; ANSWERS.forecast = f; await wake(); out([plain(next()), next()]);"""
    early, late = "2026-11-02T19:00:00Z", "2026-11-03T06:10:00Z"     # 03:00 and 14:10 there
    text, html = node(quiet % ("['2026-11-02']", early))
    assert "Big swell passes 2.5 m in the day that ends at 06:00." in text, text[:300]
    assert "2 Nov" not in text and "Nothing it watches for" not in text
    assert 'data-cross="swell"' not in html, "a key to an hour the chart does not have"
    text, html = node(quiet % ("['2026-11-02', '2026-11-04']", early))
    assert "Big swell should pass 2.5 m tomorrow." in text, text[:300]
    assert "the day that ends at 06:00 and tomorrow" in text and 'data-cross="swell"' in html
    # an answer kept from before 06:00 says nothing of that day once it has ended
    text, html = node(quiet % ("['2026-11-02']", late))
    assert "Nothing it watches for is expected" in text and "ends at" not in text, text[:300]


def a_source_with_nothing_yet():
    got = node("""const f = JSON.parse(JSON.stringify(FULL)); f.sources.push({sensor_id:'x', name:'Open-Meteo Marine forecast', absent:true});
      ANSWERS.forecast = f; await wake(); out(plain(next()));""")
    assert "Open-Meteo Marine forecast: nothing has arrived from it yet." in got, got[-600:]


def main():
    for check in (the_clock_moves_and_a_chosen_hour_stays, a_forecast_every_three_hours, a_route_that_fails_keeps_what_was_read,
                  a_warning_for_a_day_ahead, a_warning_day_still_running, a_source_with_nothing_yet, the_tabs_leave_out_a_hidden_part, no_forecast, dotted_after_the_last_measured, one_hour_one_reading, warnings_and_days, insights,
                  model_only_when_ready, recording_and_reload):
        check()
        print(f"  {check.__name__.replace('_', ' '):50s} ok")
    print("PASS: the foot of Now")


if __name__ == "__main__":
    sys.exit(main())
