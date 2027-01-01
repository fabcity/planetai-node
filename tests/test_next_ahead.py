"""The foot of Now: the next three days by the hour, and what the readings say together (app/static/next-ahead.js).

Run with node against a stand-in for the page. The forecast is a recorded answer of the forecast pack.
"""
import json
import os
import pathlib
import re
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
    # the Wall says tomorrow from the last seven days, so this line names what it goes by
    assert re.search(r"Heat should pass 35 °C for 2 hours today[^.]*, by the forecast\.", got[0]), got[0][:400]
    calm = node("""const quiet = JSON.parse(JSON.stringify(FULL)); quiet.watches.forEach(w => { w.crosses = []; });
      quiet.days.forEach(d => Object.values(d.rows).forEach(r => { if (r.state) { r.state = 'under'; r.hours_over = 0; } }));
      ANSWERS.forecast = quiet; await wake(); out(plain(next()));""")
    assert "Nothing it watches for is expected in these three days." in calm
    # a figure that rounds to the line is still over it, and the fact says so
    near = node("""const near = JSON.parse(JSON.stringify(FULL)), heat = near.days[0].rows.heat;
      heat.value = 35.04; heat.state = 'over'; heat.hours_over = 1; heat.line = 35;
      ANSWERS.forecast = near; await wake(); out(plain(next()));""")
    assert "Heat just over 35 °C at most" in near and "35.0 °C" not in near, near[:600]
    # and the line keeps every decimal the pack gave it
    fine = node("""const near = JSON.parse(JSON.stringify(FULL)), heat = near.days[0].rows.heat;
      heat.value = 35.3; heat.state = 'over'; heat.hours_over = 1; heat.line = 35.25;
      ANSWERS.forecast = near; await wake(); out(plain(next()));""")
    assert "Heat just over 35.25 °C at most" in fine and "hour past 35.25 °C" in fine, fine[:600]
    # its name beside the chart stays inside the drawing, 7.2 a letter at 12 px
    for line in (35, 100.5, 35.25, 35.123456):
        drawn = node("""const near = JSON.parse(JSON.stringify(FULL));
          near.figures.find(f => f.key === 'heat').line = %s;
          ANSWERS.forecast = near; await wake(); out(next());""" % line)
        at = re.findall(r'class="nx-at nx-ay" x="([0-9.]+)"[^>]*>([^<]+)<', drawn)
        assert at and all(name == str(line) and float(x) >= 7.2 * len(name) for x, name in at), (line, at)
    # and on a phone it does not push the names of the rows under it to the right
    names = {}
    for line in (35, 35.123456):
        drawn = node("""const near = JSON.parse(JSON.stringify(FULL)); NARROW = true;
          near.figures.find(f => f.key === 'heat').line = %s;
          ANSWERS.forecast = near; await wake(); out(next());""" % line)
        assert 'viewBox="0 0 340 ' in drawn, drawn[:600]
        names[line] = re.findall(r'<text x="([0-9.]+)" y="[0-9.]+">([^<]*(?:arrows|drop|past)[^<]*)<', drawn)
    assert names[35] and names[35] == names[35.123456], names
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
    off = node(f"{OWN} ANSWERS.predict = {{state:'young', model:null, rows:[{row}]}}; await wake(); out(next());")
    assert "26 to 31" not in off
    ok = node(f"{OWN} ANSWERS.predict = {{state:'ok', model:{{name:'M'}}, rows:[{row}]}}; await wake(); out(plain(next()));")
    assert "26 to 31 °C" in ok and "25 to 32" not in ok and "Bedroom" not in ok


def recording_and_reload():
    got = node("""await wake(); const box = document.getElementById('nx-next-in'); box.innerHTML = 'kept'; NX.emit('data', NX.data); await settle(); out([next(), asked('forecast')]);""")
    assert got == ["kept", 1], "the same answer drawn again would take the slider from the hand"


def the_tabs_leave_out_a_hidden_part():
    """At the foot of the page the mark goes to the last part that is there, which on a node with nothing read together is the forecast."""
    got = node("""const E = id => document.getElementById(id), nav = E('nx-tabs');
      const link = id => { const e = new El(); e.attrs.href = '#' + id; return e; };
      const links = ['nx-now', 'nx-layers', 'nx-next', 'nx-numbers'].map(link); nav.querySelectorAll = () => links;
      for (const [i, id] of ['nx-now', 'nx-layers', 'nx-next', 'nx-numbers'].entries()) E(id).getBoundingClientRect = () => ({top: i * 500 - 1600});
      use('next-packs.js', 'next-now.js'); await wake(); E('nx-now').hidden = false; globalThis.innerHeight = 800; document.documentElement.scrollHeight = 2400; globalThis.scrollY = 1600;
      const marked = () => links.filter(l => l.attrs['aria-current']).map(l => l.attrs.href);
      E('nx-numbers').hidden = true; await fire('scroll'); const without = marked();
      E('nx-numbers').hidden = false; await fire('scroll'); const there = marked();
      globalThis.getComputedStyle = () => ({}); const hit = links[3]; press('nx-tabs', s => (s === 'a' ? hit : null));   // pressed, and then the part goes
      E('nx-numbers').hidden = true; await fire('scroll'); const gone = marked();
      for (const [i, id] of ['nx-now', 'nx-next', 'nx-layers', 'nx-numbers'].entries()) E(id).getBoundingClientRect = () => ({top: i * 500 - 900});   // a community node, where what comes next stands first
      globalThis.scrollY = 700; await fire('scroll'); out([without, there, gone, marked()]);""")
    assert got == [["#nx-next"], ["#nx-numbers"], ["#nx-next"], ["#nx-next"]], got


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
    assert "the day that ends at 06:00 and tomorrow" in text
    assert 'data-cross="swell"' not in html and 'nx-ah-watch on' in html, "it stands out, and is no key to an hour the chart does not have"
    # an answer kept from before 06:00 says nothing of that day once it has ended
    text, html = node(quiet % ("['2026-11-02']", late))
    assert "Nothing it watches for is expected" in text and "ends at" not in text, text[:300]


def a_source_with_nothing_yet():
    got = node("""const f = JSON.parse(JSON.stringify(FULL)); f.sources.push({sensor_id:'x', name:'Open-Meteo Marine forecast', absent:true});
      ANSWERS.forecast = f; await wake(); out(plain(next()));""")
    assert "Open-Meteo Marine forecast: nothing has arrived from it yet." in got, got[-600:]


def the_day_the_clocks_change():
    """Madrid, 25 October 2026: a day of 25 hours, with two o'clock twice."""
    moved = """const M = JSON.parse(JSON.stringify(FULL).replaceAll('2026-11-05', '2026-10-27').replaceAll('2026-11-04', '2026-10-26').replaceAll('2026-11-03', '2026-10-25').replaceAll('2026-11-02', '2026-10-24'));
      ANSWERS.health.tz = 'Europe/Madrid'; ANSWERS.layers.as_of = '2026-10-25T04:30:00Z';"""
    html = node(moved + "ANSWERS.forecast = M; await wake(); out(next());")
    six, noon = [float(x) for x in re.findall(r'text-anchor="middle" x="([\d.]+)" y="[\d.]+">(?:06|12)</text>', html)[:2]]
    second = float(re.search(r'class="nx-ah-rule" d="M([\d.]+) 6V', html).group(1))
    assert abs((second - six) / (noon - six) * 6 - 18) < .1, "06:00 stands an hour early on the day with 25 hours"
    text = node(moved + """M.days.forEach(d => Object.values(d.rows).forEach(r => { if (r.state) { r.state = 'under'; r.hours_over = 0; } }));
      M.watches = [{key:'swell', label:{en:'Big swell'}, line:2.5, unit:'m', sources:['x'], day_starts:6, crosses:['2026-10-24']}];
      ANSWERS.forecast = M; await wake(); out(plain(next()));""")
    assert "in the day that ends at 06:00" in text, "05:30 is still before 06:00: " + text[:200]


def a_scale_of_any_size():
    for top in ("1e4", "1e9", "1e17", "1e200"):
        html = node(f"""const f = JSON.parse(JSON.stringify(FULL)); f.figures[0].hours.forEach((h, i) => {{ h.value = i % 2 ? 0 : {top}; }});
          f.figures = f.figures.slice(0, 1); ANSWERS.forecast = f; await wake(); out(next());""")
        assert 2 <= html.count('class="nx-ay"') <= 9, (top, html.count('class="nx-ay"'))
    html = node("""const f = JSON.parse(JSON.stringify(FULL)); f.figures[0].hours.forEach((h, i) => { h.value = 1e17 + i % 2 * 16; });
      f.figures = f.figures.slice(0, 1); ANSWERS.forecast = f; await wake(); out(next());""")
    assert html.count('class="nx-ay"') <= 9


def a_node_that_answers_badly_is_asked_again():
    again = "const real = Date.now; Date.now = () => real() + 11 * 60e3; NX.emit('data', NX.data); await settle();"
    got = node("ANSWERS['layers/heat/hours'] = {key:'heat', model:false, hours: hours(-8, 5, 30.4)}; await wake(); ANSWERS['layers/heat/hours'] = 503;" + again
               + "NX.emit('data', NX.data); await settle(); out([next(), asked('forecast')]);")
    assert "data-heard=" in got[0] and got[1] == 3, "a 503 is a bad moment: the hours stay and it is asked again"


# a node's own model, on a reading that is not the one the issue is told in, as heat is: felt, and the sensors read temperature
OWN = """NX.data.issues = ANSWERS.issues = {order: ['warm', 'dust'], issues: {warm: {name: {en: 'Warmth'}, metric: 'felt', unit: '°C', dp: 0}, dust: {name: {en: 'Dust'}, metric: 'd', unit: 'u', dp: 0}},
  metrics: {t: {unit: '°C', issue: 'warm'}, wet: {unit: '%', issue: 'warm'}, d: {unit: 'u', issue: 'dust'}, gas: {unit: 'ohm', issue: null}}};"""


def row(sensor, metric, unit, today, tomorrow=None, indoor=True):
    span = lambda d: json.dumps({"low": d[0], "high": d[1], "shown": True}) if d else "null"
    return f"{{sensor: '{sensor}', indoor: {str(indoor).lower()}, metric: '{metric}', unit: '{unit}', today: {span(today)}, tomorrow: {span(tomorrow)}, why: null}}"


def days(rows, origin="2026-11-03", more=""):
    """Each day's card by its date, as words, and the whole part as it was written."""
    html = node(f"{OWN} {more} ANSWERS.predict = {{state:'ok', model:{{name:'M'}}, origin:'{origin}', rows:[{rows}]}}; await wake(); out(next());")
    cards = {c[:10]: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)) for c in html.split('data-date="')[1:]}
    return cards, html


def what_a_trusted_reader_saw_goes_at_once():
    # nothing of it waits for the new answers, which here never come
    trusted = OWN + " NX.state.viewOnly = false; ANSWERS.insights = {insights: [%s]}; ANSWERS.predict = {state:'ok', model:{name:'M'}, origin:'2026-11-03', rows:[%s]};" % (ONE % "null", row("Bedroom", "t", "°C", (26, 31)))
    never = "const get = NX.get; NX.get = () => new Promise(() => {});"
    got = node(f"""await wake(); {trusted} NX.emit('data', NX.data); await settle(); const saw = next().includes('26 to 31') && numbers().length > 0;
      {never} NX.state.viewOnly = true; NX.emit('data', NX.data); await settle(); out([saw, next().includes('26 to 31'), numbers().length > 0, next().includes('data-heard')]);""")
    assert got == [True, False, False, False], got
    # an answer asked for as a trusted reader that comes after the token went is not shown, and the page asks again
    got = node(f"""await wake(); {trusted} NX.emit('data', NX.data); await settle(); const real = Date.now; Date.now = () => real() + 11 * 60e3; const get = NX.get, held = []; NX.get = p => new Promise(r => held.push(() => r(get(p)))); NX.emit('data', NX.data); await settle();
      const answers = held.splice(0); NX.state.viewOnly = true; NX.emit('data', NX.data); await settle();
      answers.forEach(f => f()); await settle(); const late = [next().includes('26 to 31'), numbers().length > 0], again = held.length;
      NX.get = get; Object.assign(ANSWERS, {{insights: {{insights: []}}, predict: 404}}); held.splice(0).forEach(f => f()); await settle();
      out([answers.length, late, again, next().includes('<svg'), next().includes('26 to 31')]);""")
    assert got == [3, [False, False], 3, True, False], got


def the_nodes_own_model_says_the_day_it_was_run_for():
    both = row("Bedroom", "t", "°C", (26, 31), (25, 32))
    now, _ = days(both)
    assert "26 to 31 °C" in now["2026-11-03"] and "25 to 32 °C" in now["2026-11-04"] and "25 to 32" not in now["2026-11-03"], now
    old, html = days(both, "2026-11-02")
    assert "25 to 32 °C" in old["2026-11-03"] and "26 to 31" not in html, "yesterday's run read as today's"
    assert "26 to 31" not in days(both, "2026-10-30")[1]


def the_nodes_own_model_is_one_line_a_subject_and_names_no_sensor():
    rows = ", ".join([row("Bedroom", "t", "°C", (26, 31)), row("Kitchen", "t", "°C", (24, 29)), row("Kitchen", "wet", "%", (60, 90)), row("Kitchen", "gas", "ohm", (1000, 2000)), row("Kitchen", "d", "u", (1, 3)), row("Gate", "d", "u", (4, 9), indoor=False)])
    cards, html = days(rows)
    today = cards["2026-11-03"]
    assert "Warmth" in today and "24 to 31 °C" in today and "inside" in today and "model" in today, today
    assert "Dust" in today and "4 to 9 u" in today and "outside" in today and "1 to 3" not in today, ("the room stands in for the street", today)
    assert not any(w in html for w in ("Bedroom", "Kitchen", "Gate", "ohm", "60 to 90", "2,000", "What its own model expects")), "the list of sensors is on Now"
    # a community node never says a room, and a subject the forecast has already said is not said twice
    public, html = days(rows, more="ANSWERS.layers.kind = 'community';")
    assert "24 to 31" not in html and "4 to 9 u" in public["2026-11-03"] and "inside" not in public["2026-11-03"], public
    told, _ = days(rows, more="ANSWERS.forecast = {...FULL, lines: [{pack: 'p', id: 'p', title: {en: 'Modelled here'}, days: {'2026-11-03': {en: 'dust 4 to 9 u'}}}]};")
    assert told["2026-11-03"].count("4 to 9 u") == 1 and "24 to 31 °C" in told["2026-11-03"], told


def without_a_forecast_the_nodes_own_model_still_says_its_days():
    got = node(f"{OWN} ANSWERS.forecast = 503; ANSWERS.predict = {{state:'ok', model:{{name:'M'}}, origin:'2026-11-03', rows:[{row('Bedroom', 't', '°C', (26, 31), (25, 32))}]}}; await wake(); out(plain(next()));")
    assert "26 to 31 °C" in got and "25 to 32 °C" in got and "today" in got.lower() and "tomorrow" in got.lower() and "Bedroom" not in got, got


def the_hours_of_a_day_are_upright_bars_on_the_week_grids_hours():
    series = [6.0 + (h % 12) for h in range(24)]; series[7] = 21.0; series[3] = None
    draw = lambda shape, vals, more="": "{shape:'%s', series:{dust:%s}, line:15, unit:'u'%s}" % (shape, json.dumps(vals), more)
    html = node(f"ANSWERS.insights = {{insights: [{ONE % 'null'}]}}; ANSWERS.insights.insights[0].draw = {draw('dust', series)}; await wake(); out(numbers());")
    svg = html[html.index("<svg"):html.index("</svg>")]
    assert svg.count('class="nx-ah-bar') == 23 and svg.count("nx-ah-worst") == 1, svg[:400]
    assert "nx-ah-spoke" not in svg and svg.count("nx-limit") == 1 and "line 15" in svg, svg[:400]
    width = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
    assert width and int(width[1]) == 640 and int(width[2]) <= 200, ("the hours of a day take more than a quarter of a screen", width and width[0])
    assert all(f">{h}</text>" in svg for h in ("00", "06", "12", "18")), svg[-600:]


def the_hours_of_a_day_come_right_after_the_week():
    def page(shapes):
        return node(f"const one = {ONE % 'null'}; ANSWERS.insights = {{insights: {json.dumps(shapes)}.map(shape => ({{...one, draw: {{shape, start: '2026-11-01T00:00:00Z', line: 5, series: ['over', 'dust'].includes(shape) ? {{a: [3, 6]}} : {{a: [3, 6], b: [2, 5]}}}}}}))}}; await wake(); out(numbers());")
    html = page(["over", "acts", "roofs", "dust"])
    assert re.findall(r'data-draw="(\w+)"', html) == ["over", "dust", "acts", "roofs"] and "data-hours" in html, html[:400]
    html = page(["lag", "acts", "dust"])
    assert re.findall(r'data-draw="(\w+)"', html) == ["lag", "acts", "dust"] and "data-hours" not in html, ("without the week there is nothing to stand under", html[:400])


def a_zero_is_a_reading():
    flat = node("""ANSWERS.insights = {insights: [{key: 'k', pack: null, figure: {value: 1, unit: '', dp: 0, model: false}, says: {en: 'S'}, from: {since: '2026-11-01', to: '2026-11-03', status: 'on_time', word: {en: 'this week'}},
      opens: null, draw: {shape: 'lag', start: '2026-10-27T09:00:00+08:00', series: {a: Array.from({length: 24}, (_, i) => i % 6 - 3), b: Array(24).fill(null)}}}]}; await wake(); out(numbers());""")
    lines = re.findall(r'<path class="nx-ah-line" d="M([^"]*L[^"]*)"', flat)
    assert len(lines) == 1, "a line broken wherever the value was 0"


def main():
    for check in (the_clock_moves_and_a_chosen_hour_stays, a_forecast_every_three_hours, a_route_that_fails_keeps_what_was_read,
                  a_warning_for_a_day_ahead, a_warning_day_still_running, a_source_with_nothing_yet, the_tabs_leave_out_a_hidden_part, no_forecast, dotted_after_the_last_measured, one_hour_one_reading, warnings_and_days, insights,
                  model_only_when_ready, recording_and_reload, the_day_the_clocks_change, a_scale_of_any_size, a_node_that_answers_badly_is_asked_again,
                  what_a_trusted_reader_saw_goes_at_once, the_nodes_own_model_says_the_day_it_was_run_for, the_nodes_own_model_is_one_line_a_subject_and_names_no_sensor,
                  without_a_forecast_the_nodes_own_model_still_says_its_days, the_hours_of_a_day_are_upright_bars_on_the_week_grids_hours, the_hours_of_a_day_come_right_after_the_week, a_zero_is_a_reading):
        check()
        print(f"  {check.__name__.replace('_', ' '):50s} ok")
    print("PASS: the foot of Now")


if __name__ == "__main__":
    sys.exit(main())
